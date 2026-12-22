"""Tests for inputs (Plugins.txt, Vortex Load Order export, MO2) and paths (Data folder detection).
Synthetic data only: every file is built in a temp folder; no real game, Vortex or MO2 file is read."""
import argparse
import json
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sf_load_order import cli, inputs, model, order, paths, writers  # noqa: E402
from tests import fixtures  # noqa: E402

OFF = fixtures.OFFICIAL  # Starfield, ShatteredSpace, SFBGS003/004/006/007/008


def args(*argv):
    return cli.parser().parse_args(list(argv))


def write(path, text, encoding="utf-8"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding=encoding) as f:
        f.write(text)
    return path


def gaming_root(drive, *folders):
    """A .GamingRoot file: 'RGBX', a 4-byte count, then UTF-16 names each ending in a zero character."""
    body = b"".join((f + "\0").encode("utf-16-le") for f in folders)
    with open(os.path.join(drive, ".GamingRoot"), "wb") as f:
        f.write(b"RGBX" + struct.pack("<I", len(folders)) + body)


class Base(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.t = self._t.name
        # an empty environment: no Steam, no Game Pass, no Plugins.txt unless a test makes them
        self.env = {"LOCALAPPDATA": os.path.join(self.t, "LocalAppData"), "APPDATA": os.path.join(self.t, "AppData"),
                    "ProgramFiles(x86)": os.path.join(self.t, "PF86")}
        self.drives = []

    def tearDown(self):
        self._t.cleanup()

    def read(self, *argv):
        return inputs.read(args(*argv), env=self.env, drives=self.drives, registry=lambda: None)

    def ok(self, *argv):
        lo, err = self.read(*argv)
        self.assertIsNone(err)
        return lo

    def by_name(self, lo, name):
        return next(p for p in lo.plugins if p.name == name)


class PluginsTxt(Base):
    def setUp(self):
        super().setUp()
        self.data, _ = fixtures.game(os.path.join(self.t, "Game"), {
            "ModA.esm": {"masters": ["Starfield.esm"], "kind": "L"},
            "ModB.esm": {"masters": ["Starfield.esm", "ModA.esm"], "kind": "M"},
            "Off.esm": {}, "Mine-ShatteredSpace.esm": {}})
        fixtures.plugin(os.path.join(self.data, "BlueprintShips-Starfield.esm"))
        fixtures.plugin(os.path.join(self.data, "SFBGS099.esm"))
        self.pt = write(os.path.join(self.t, "Plugins.txt"),
                        "# comment\n*moda.esm\n*ModB.esm\nOff.esm\n*Missing.esm\n*Mine-ShatteredSpace.esm\n"
                        "*ShatteredSpace.esm\n*BlueprintShips-Mine.esm\n*ModA.esm\n\n", encoding="utf-8-sig")

    def test_order_and_rules(self):
        lo = self.ok("--plugins-txt", self.pt, "--data", self.data)
        self.assertEqual(lo.source, "plugins.txt")
        # SFBGS099.esm is a Creation in Data that Plugins.txt doesn't list, so it doesn't load (0.4.2)
        self.assertEqual(lo.enabled(), OFF + ["ModA.esm", "ModB.esm", "Missing.esm",
                                              "BlueprintShips-Starfield.esm"])
        self.assertEqual([p.name for p in lo.plugins if not p.enabled], ["Off.esm"])
        self.assertEqual(sorted(p.name for p in lo.plugins if p.dropped),
                         ["BlueprintShips-Mine.esm", "Mine-ShatteredSpace.esm"])
        self.assertEqual([p.name for p in lo.plugins if p.official and p.listed], ["ShatteredSpace.esm"])
        self.assertIsNone(lo.mods)
        self.assertTrue(lo.mods_note)
        self.assertEqual(lo.files, {"plugins_txt": self.pt})

    def test_case_from_data_and_headers(self):
        lo = self.ok("--plugins-txt", self.pt, "--data", self.data)
        a = self.by_name(lo, "ModA.esm")  # listed as moda.esm
        self.assertEqual(a.path, os.path.join(self.data, "ModA.esm"))
        self.assertEqual((a.kind, a.masters), ("L", ["Starfield.esm"]))
        self.assertEqual(self.by_name(lo, "ModB.esm").kind, "M")
        self.assertIsNone(self.by_name(lo, "Missing.esm").kind)

    def test_findings(self):
        lo = self.ok("--plugins-txt", self.pt, "--data", self.data)
        fs = inputs.findings(lo)
        self.assertTrue(all(f.section == "inputs" for f in fs))
        missing = [f for f in fs if "wasn't found" in f.text]
        self.assertEqual([(f.level, f.plugins) for f in missing], [("problem", ["Missing.esm"])])
        dropped = sorted(f.plugins[0] for f in fs if "removes this name" in f.text)
        self.assertEqual(dropped, ["BlueprintShips-Mine.esm", "Mine-ShatteredSpace.esm"])
        self.assertTrue(all(f.level == "problem" for f in fs if "removes this name" in f.text))  # both enabled
        self.assertTrue(any("ShatteredSpaceAddon.esm" in f.fix for f in fs if f.plugins == ["Mine-ShatteredSpace.esm"]))
        self.assertTrue(any("listed twice" in f.text and f.level == "caution" for f in fs))

    def test_disabled_dropped_name_is_a_note(self):
        pt = write(os.path.join(self.t, "P2.txt"), "*ModA.esm\nMine-ShatteredSpace.esm\n")
        lo = self.ok("--plugins-txt", pt, "--data", self.data)
        fs = [f for f in inputs.findings(lo) if "removes this name" in f.text]
        self.assertEqual([(f.level, f.plugins) for f in fs], [("note", ["Mine-ShatteredSpace.esm"])])
        self.assertIn("even if you enable it", fs[0].text)

    def test_default_plugins_txt(self):
        write(paths.default_plugins_txt(self.env), "*ModA.esm\n")
        lo = self.ok("--data", self.data)
        self.assertEqual(lo.files["plugins_txt"], os.path.join(self.env["LOCALAPPDATA"], "Starfield", "Plugins.txt"))
        self.assertIn("ModA.esm", lo.enabled())

    def test_no_default_plugins_txt_is_an_error(self):
        lo, err = self.read()
        self.assertIsNone(lo)
        self.assertIn(paths.default_plugins_txt(self.env), err)
        self.assertIn("Fix:", err)
        self.assertIn("--plugins-txt", err)

    def test_missing_plugins_txt_named(self):
        bad = os.path.join(self.t, "nope.txt")
        lo, err = self.read("--plugins-txt", bad)
        self.assertIsNone(lo)
        self.assertIn(bad, err)

    def test_bad_data_is_an_error(self):
        lo, err = self.read("--plugins-txt", self.pt, "--data", os.path.join(self.t, "nowhere"))
        self.assertIsNone(lo)
        self.assertIn("nowhere", err)
        self.assertIn("--data", err)

    def test_no_data_found(self):
        lo = self.ok("--plugins-txt", self.pt)
        self.assertIsNone(lo.data)
        self.assertTrue(all(p.path is None and p.kind is None for p in lo.plugins))
        fs = inputs.findings(lo)
        self.assertFalse([f for f in fs if "wasn't found" in f.text and "Data folder wasn't" not in f.text])
        self.assertTrue(any(f.level == "caution" and "Data folder wasn't found" in f.text for f in fs))

    def test_cli_pipeline_runs(self):
        out = os.path.join(self.t, "out")
        code, report = cli.run(args("--plugins-txt", self.pt, "--data", self.data, "--out", out, "--depth", "light"))
        self.assertEqual(code, 0)
        self.assertEqual(report.load_order.source, "plugins.txt")


class Rules(unittest.TestCase):
    def test_dropped(self):
        self.assertEqual([inputs.dropped_name(n) for n in ["A-Constellation.esm", "x-sfta01.esm",
                                                           "ShatteredSpaceAddon.esm", "BlueprintShips-X.esm",
                                                           "Foo.esm", "A-SFBGS003.esp"]],
                         [True, True, False, True, False, True])

    def test_official(self):
        # 0.4.2: only the files on OFFICIAL_ORDER are official; any other SFBGS file is a Creation the player added,
        # which the game lists in Plugins.txt (0.4.1 counted every SFBGS plus three characters)
        self.assertEqual([inputs.is_official(n) for n in ["OldMars.esm", "SFBGS050.esm", "SFBGS0AB.esm",
                                                          "SFBGS009.esm", "BlueprintShips-SFBGS050.esm",
                                                          "BlueprintShips-SFBGS009.esm", "BlueprintShips-Mine.esm",
                                                          "sfta01.esm", "ModA.esm"]],
                         [True, True, False, False, True, False, False, False, False])
        self.assertTrue(inputs.placed_by_game("BlueprintShips-SFBGS009.esm"))
        self.assertFalse(inputs.placed_by_game("SFBGS009.esm"))

    def test_a_creations_sfbgs_file_keeps_its_place_in_plugins_txt(self):
        # 0.4.2: the game's own Plugins.txt lists a Creation's SFBGS file among the mods; it loads there, only when
        # listed and enabled, and isn't counted official
        with tempfile.TemporaryDirectory() as d:
            for n in ["Starfield.esm", "SFBGS003.esm", "SFBGS009.esm", "SFBGS00B.esm", "ModA.esm"]:
                fixtures.plugin(os.path.join(d, n))
            present = inputs.listing(d)
            plugins, _ = inputs.build_order([("ModA.esm", True), ("SFBGS009.esm", True)], present,
                                            lambda n: os.path.join(d, present[n]))
        self.assertEqual([(p.name, p.official) for p in plugins],
                         [("Starfield.esm", True), ("SFBGS003.esm", True), ("ModA.esm", False),
                          ("SFBGS009.esm", False)])

    def test_a_listed_creations_blueprint_file_loads_last(self):
        # 0.4.2 review round 1: a listed, enabled Creation's BlueprintShips file goes last with the official ones
        # (the game removes its Plugins.txt line, so a listed line for it is ignored); a disabled Creation's doesn't load
        with tempfile.TemporaryDirectory() as d:
            names = ["Starfield.esm", "SFBGS009.esm", "BlueprintShips-SFBGS009.esm", "sfta06.esm",
                     "BlueprintShips-sfta06.esm", "SFBGS00B.esm", "BlueprintShips-SFBGS00B.esm", "ModA.esm"]
            for n in names:
                fixtures.plugin(os.path.join(d, n))
            for i, n in enumerate(["BlueprintShips-sfta06.esm", "BlueprintShips-SFBGS009.esm"]):
                os.utime(os.path.join(d, n), (1_000_000 + i, 1_000_000 + i))
            present = inputs.listing(d)
            plugins, _ = inputs.build_order([("SFBGS009.esm", True), ("BlueprintShips-SFBGS009.esm", True),
                                             ("ModA.esm", True), ("sfta06.esm", True), ("SFBGS00B.esm", False)],
                                            present, lambda n: os.path.join(d, present[n]))
        self.assertEqual([(p.name, p.enabled, p.official) for p in plugins],
                         [("Starfield.esm", True, True), ("SFBGS009.esm", True, False), ("ModA.esm", True, False),
                          ("sfta06.esm", True, False), ("SFBGS00B.esm", False, False),
                          ("BlueprintShips-sfta06.esm", True, True), ("BlueprintShips-SFBGS009.esm", True, True)])

    def test_a_creation_listed_twice_uses_its_first_line(self):
        # 0.4.2 review round 2: the first line counts, so a Creation first listed disabled keeps its BlueprintShips
        # file out of the load order
        present = {n.lower(): n for n in ["Starfield.esm", "SFBGS021.esm", "BlueprintShips-SFBGS021.esm"]}
        plugins, _ = inputs.build_order([("SFBGS021.esm", False), ("SFBGS021.esm", True)], present, lambda n: None)
        self.assertEqual([(p.name, p.enabled) for p in plugins], [("Starfield.esm", True), ("SFBGS021.esm", False)])

    def test_a_creations_listed_blueprint_line_is_never_a_dropped_mod(self):
        # 0.4.2 review round 4: a listed BlueprintShips line for a disabled Creation, or for one not in Data, is
        # Bethesda's file, not a mod name the game drops, so it gets no "rename it" problem and stays out of the order
        from sf_load_order.model import LoadOrder
        present = {n.lower(): n for n in ["Starfield.esm", "SFBGS021.esm", "BlueprintShips-SFBGS021.esm"]}
        for listed in ([("SFBGS021.esm", False), ("BlueprintShips-SFBGS021.esm", True)],
                       [("SFBGS022.esm", True), ("BlueprintShips-SFBGS022.esm", True)],
                       [("BlueprintShips-sfta07.esm", True)]):
            plugins, _ = inputs.build_order(listed, present, lambda n: "Data/" + present[n] if n in present else None)
            self.assertFalse([p.name for p in plugins if p.dropped], listed)
            self.assertFalse([p.name for p in plugins if p.name.lower().startswith("blueprintships-")], listed)
            lo = LoadOrder("plugins.txt", data="Data", plugins=plugins)
            self.assertFalse([f for f in inputs.findings(lo) if f.level == "problem"], listed)
        # a mod's own BlueprintShips file keeps 0.4.1's handling: its listed place, dropped
        plugins, _ = inputs.build_order([("BlueprintShips-Mine.esm", True)], present, lambda n: None)
        self.assertEqual([(p.name, p.dropped) for p in plugins], [("Starfield.esm", False),
                                                                 ("BlueprintShips-Mine.esm", True)])

    def test_a_creation_outside_data_is_a_note_not_a_problem(self):
        # 0.4.2 review round 2: the game keeps Creations from its Creations menu in My Games\Starfield\Data, so a
        # Creation that isn't found is one note; a mod missing from Data stays a problem
        from sf_load_order.model import LoadOrder, Plugin
        lo = LoadOrder("plugins.txt", data="Data", plugins=[
            Plugin("Starfield.esm", True, official=True, path="Data/Starfield.esm"), Plugin("SFBGS021.esm", True),
            Plugin("sfta06.esm", True), Plugin("SFBGS022.esm", False), Plugin("Gone.esm", True)])
        fs = inputs.findings(lo)
        self.assertEqual([(f.level, f.plugins) for f in fs],
                         [("problem", ["Gone.esm"]), ("note", ["SFBGS021.esm", "sfta06.esm"])])
        self.assertIn("My Games\\Starfield\\Data", fs[1].text)

    def test_official_order(self):
        present = {n.lower(): n for n in ["SFBGS008.esm", "Constellation.esm", "Starfield.esm", "SFBGS0ZZ.esm",
                                          "BlueprintShips-SFBGS003.esm", "BlueprintShips-Starfield.esm",
                                          "SFBGS003.esm", "OldMars.esm"]}
        plugins, _ = inputs.build_order([], present, lambda n: None)
        # BlueprintShips files not found on disk: by name
        self.assertEqual([p.name for p in plugins],
                         ["Starfield.esm", "Constellation.esm", "OldMars.esm", "SFBGS003.esm", "SFBGS008.esm",
                          "BlueprintShips-SFBGS003.esm", "BlueprintShips-Starfield.esm"])  # SFBGS0ZZ: a Creation
        self.assertTrue(all(p.official and not p.listed for p in plugins))

    def test_official_order_is_the_games_own_across_sizes(self):
        # 0.4.4: SFBGS00D and SFBGS050 (full plugins) come right after ShatteredSpace, before SFBGS003 and the rest
        # (SFSearch 2.6.3's list; the game's log has 00 Starfield, 01 ShatteredSpace, 02 SFBGS00D, 03 SFBGS050)
        self.assertEqual(inputs.OFFICIAL_ORDER,
                         ["starfield.esm", "constellation.esm", "oldmars.esm", "shatteredspace.esm", "sfbgs00d.esm",
                          "sfbgs050.esm", "sfbgs003.esm", "sfbgs004.esm", "sfbgs006.esm", "sfbgs007.esm",
                          "sfbgs008.esm", "sfbgs047.esm"])
        names = ["SFBGS047.esm", "SFBGS003.esm", "SFBGS050.esm", "SFBGS00D.esm", "ShatteredSpace.esm", "Starfield.esm"]
        plugins, _ = inputs.build_order([], {n.lower(): n for n in names}, lambda n: None)
        self.assertEqual([p.name for p in plugins],
                         ["Starfield.esm", "ShatteredSpace.esm", "SFBGS00D.esm", "SFBGS050.esm", "SFBGS003.esm",
                          "SFBGS047.esm"])

    def test_blueprint_oldest_file_first(self):
        """The game appends BlueprintShips files after all others, oldest file first, wherever they are listed."""
        with tempfile.TemporaryDirectory() as d:
            names = ["Starfield.esm", "BlueprintShips-Starfield.esm", "BlueprintShips-SFBGS003.esm", "SFBGS003.esm",
                     "ModA.esm"]
            for n in names:
                fixtures.plugin(os.path.join(d, n))
            os.utime(os.path.join(d, "BlueprintShips-Starfield.esm"), (3_000_000, 3_000_000))
            os.utime(os.path.join(d, "BlueprintShips-SFBGS003.esm"), (1_000_000, 1_000_000))
            present = {n.lower(): n for n in names}
            plugins, _ = inputs.build_order([("BlueprintShips-Starfield.esm", True), ("ModA.esm", True)], present,
                                            lambda n: os.path.join(d, present[n]))
        self.assertEqual([p.name for p in plugins],
                         ["Starfield.esm", "SFBGS003.esm", "ModA.esm", "BlueprintShips-SFBGS003.esm",
                          "BlueprintShips-Starfield.esm"])


class Vortex(Base):
    def setUp(self):
        super().setUp()
        self.data, _ = fixtures.game(os.path.join(self.t, "Game"), {
            "ModA.esm": {"masters": ["Starfield.esm"]}, "CamelCase_Patch.esp": {"kind": "L"}})
        self.staging = os.path.join(self.t, "Staging")
        fixtures.plugin(os.path.join(self.staging, "moda-1", "ModA.esm"))
        write(os.path.join(self.staging, "moda-1", "textures", "a.dds"), "x")
        fixtures.plugin(os.path.join(self.staging, "patch-2", "CamelCase_Patch.esp"))
        fixtures.plugin(os.path.join(self.staging, "undeployed-3", "NotDeployed.esm"))
        self.lof = fixtures.vortex_loadorder(os.path.join(self.t, "loadorder.json"), [
            ("Starfield.esm", True), ("ShatteredSpace.esm", True), ("ModA.esm", True, "moda-1"),
            ("CamelCase_Patch.esp", True, "patch-2"), ("NotDeployed.esm", True, "undeployed-3"),
            ("Gone.esm", False, "gone-4")])

    def test_case_recovery_and_mods(self):
        lo = self.ok("--vortex-loadorder", self.lof, "--data", self.data, "--vortex-staging", self.staging)
        self.assertEqual(lo.source, "vortex")
        self.assertEqual([p.name for p in lo.plugins if p.listed and not p.official],
                         ["ModA.esm", "CamelCase_Patch.esp", "NotDeployed.esm", "gone.esm"])
        self.assertEqual(self.by_name(lo, "CamelCase_Patch.esp").path, os.path.join(self.data, "CamelCase_Patch.esp"))
        self.assertEqual(self.by_name(lo, "CamelCase_Patch.esp").kind, "L")
        nd = self.by_name(lo, "NotDeployed.esm")  # case from staging; not in Data, so not deployed
        self.assertIsNone(nd.path)
        self.assertEqual([(m.id, m.enabled, m.plugins, m.path) for m in lo.mods], [
            ("moda-1", True, ["ModA.esm"], os.path.join(self.staging, "moda-1")),
            ("patch-2", True, ["CamelCase_Patch.esp"], os.path.join(self.staging, "patch-2")),
            ("undeployed-3", True, ["NotDeployed.esm"], os.path.join(self.staging, "undeployed-3")),
            ("gone-4", False, ["gone.esm"], None)])
        self.assertTrue(all(m.priority is None for m in lo.mods))
        self.assertEqual(lo.files["vortex_staging"], self.staging)
        fs = inputs.findings(lo)
        miss = [f for f in fs if "wasn't found" in f.text]
        self.assertEqual([f.plugins for f in miss], [["NotDeployed.esm"]])
        self.assertIn("Deploy", miss[0].fix)

    def test_mod_id_with_leading_space_finds_its_staging_folder(self):
        """The raw modId names the staging folder: one whose name starts with a space is found (0.1.1)."""
        fixtures.plugin(os.path.join(self.staging, " spaced-5", "SpacedMod.esm"))
        lof = fixtures.vortex_loadorder(os.path.join(self.t, "spaced.json"), [
            ("Starfield.esm", True), ("SpacedMod.esm", True, " spaced-5")])
        lo = self.ok("--vortex-loadorder", lof, "--data", self.data, "--vortex-staging", self.staging)
        self.assertEqual([(m.id, m.plugins, m.path) for m in lo.mods],
                         [("spaced-5", ["SpacedMod.esm"], os.path.join(self.staging, " spaced-5"))])  # id trimmed

    def test_mod_id_with_trailing_space_falls_back_to_trimmed_folder(self):
        """Windows drops a trailing space from a folder name: "ModT-7 " finds the folder ModT-7, as in 0.1.0."""
        fixtures.plugin(os.path.join(self.staging, "ModT-7", "ModT.esm"))
        lof = fixtures.vortex_loadorder(os.path.join(self.t, "trail.json"), [
            ("Starfield.esm", True), ("ModT.esm", True, "ModT-7 ")])
        lo = self.ok("--vortex-loadorder", lof, "--data", self.data, "--vortex-staging", self.staging)
        self.assertEqual([(m.id, m.path) for m in lo.mods], [("ModT-7", os.path.join(self.staging, "ModT-7"))])

    def test_trimmed_and_untrimmed_ids_are_one_mod(self):
        """Two plugins of one mod, one export entry with " 8" and one with "8": one mod, not two."""
        fixtures.plugin(os.path.join(self.staging, "8", "A8.esm"))
        fixtures.plugin(os.path.join(self.staging, "8", "B8.esm"))
        lof = fixtures.vortex_loadorder(os.path.join(self.t, "dup.json"), [
            ("Starfield.esm", True), ("A8.esm", True, "8"), ("B8.esm", True, " 8")])
        lo = self.ok("--vortex-loadorder", lof, "--data", self.data, "--vortex-staging", self.staging)
        self.assertEqual([(m.id, sorted(m.plugins)) for m in lo.mods], [("8", ["A8.esm", "B8.esm"])])

    def test_spaced_folder_and_plain_id_are_one_mod_with_the_folder(self):
        """Folder " 7" exists; the export says " 7" for one plugin and "7" for the other: one mod, with the folder."""
        fixtures.plugin(os.path.join(self.staging, " 7", "A7.esm"))
        fixtures.plugin(os.path.join(self.staging, " 7", "B7.esm"))
        lof = fixtures.vortex_loadorder(os.path.join(self.t, "sp7.json"), [
            ("Starfield.esm", True), ("A7.esm", True, " 7"), ("B7.esm", True, "7")])
        lo = self.ok("--vortex-loadorder", lof, "--data", self.data, "--vortex-staging", self.staging)
        self.assertEqual([(m.id, sorted(m.plugins), m.path) for m in lo.mods],
                         [("7", ["A7.esm", "B7.esm"], os.path.join(self.staging, " 7"))])

    def test_spaced_folder_found_whatever_the_entry_order(self):
        """As above with the plain "7" entry first: both plugins still get their real case from the folder."""
        fixtures.plugin(os.path.join(self.staging, " 7", "A7.esm"))
        fixtures.plugin(os.path.join(self.staging, " 7", "B7.esm"))
        lof = fixtures.vortex_loadorder(os.path.join(self.t, "sp7r.json"), [
            ("Starfield.esm", True), ("B7.esm", True, "7"), ("A7.esm", True, " 7")])
        lo = self.ok("--vortex-loadorder", lof, "--data", self.data, "--vortex-staging", self.staging)
        self.assertEqual([(m.id, sorted(m.plugins)) for m in lo.mods], [("7", ["A7.esm", "B7.esm"])])

    @unittest.skipUnless(os.name == "nt", "Windows drops trailing dots; elsewhere Mod9. and Mod9 are two folders")
    def test_trailing_dot_id_finds_the_windows_folder(self):
        """Windows drops a trailing dot: modId "Mod9." finds the folder Mod9 (0.1.1)."""
        fixtures.plugin(os.path.join(self.staging, "Mod9", "Nine.esm"))
        lof = fixtures.vortex_loadorder(os.path.join(self.t, "dot.json"), [
            ("Starfield.esm", True), ("Nine.esm", True, "Mod9.")])
        lo = self.ok("--vortex-loadorder", lof, "--data", self.data, "--vortex-staging", self.staging)
        self.assertEqual([m.path for m in lo.mods], [os.path.join(self.staging, "Mod9")])

    def test_default_staging_from_appdata(self):
        s = paths.default_vortex_staging(self.env)
        fixtures.plugin(os.path.join(s, "moda-1", "ModA.esm"))
        lo = self.ok("--vortex-loadorder", self.lof, "--data", self.data)
        self.assertEqual(lo.mods[0].path, os.path.join(self.env["APPDATA"], "Vortex", "starfield", "mods", "moda-1"))

    def test_staging_missing_is_a_note(self):
        lo = self.ok("--vortex-loadorder", self.lof, "--data", self.data)
        self.assertTrue(all(m.path is None for m in lo.mods))
        self.assertEqual(self.by_name(lo, "notdeployed.esm").path, None)  # no Data copy, no staging: lower case
        notes = [f for f in inputs.findings(lo) if "staging folder" in f.text]
        self.assertEqual([f.level for f in notes], ["note"])

    def test_staging_from_deployment_record_no_note(self):
        """No --vortex-staging and no default folder, but the deployment record names a staging folder that
        exists: enrich() finds it, so the 'staging folder wasn't found' note must not appear."""
        with open(os.path.join(self.data, "vortex.deployment.starfield-data-folder.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"stagingPath": self.staging, "files": [{"relPath": "ModA.esm", "source": "moda-1"}]}, f)
        lo = self.ok("--vortex-loadorder", self.lof, "--data", self.data)
        self.assertEqual(lo.files["vortex_staging"], self.staging)
        self.assertEqual([f for f in inputs.findings(lo) if "staging folder" in f.text], [])

    def test_deployed_mod_with_plugin_off_is_enabled(self):
        """A mod in the deployment record is deployed even when its only plugin is off on the Load Order page."""
        lof = fixtures.vortex_loadorder(os.path.join(self.t, "off.json"), [
            ("Starfield.esm", True), ("ModA.esm", False, "moda-1"), ("Gone.esm", False, "gone-4")])
        with open(os.path.join(self.data, "vortex.deployment.starfield-data-folder.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"stagingPath": self.staging, "files": [{"relPath": "ModA.esm", "source": "moda-1"},
                                                              {"relPath": "textures\\a.dds", "source": "moda-1"}]}, f)
        lo = self.ok("--vortex-loadorder", lof, "--data", self.data, "--vortex-staging", self.staging)
        mods = {m.id: m.enabled for m in lo.mods}
        self.assertEqual(mods, {"moda-1": True, "gone-4": False})  # gone-4 isn't deployed
        self.assertFalse(self.by_name(lo, "ModA.esm").enabled)  # the plugin flag is untouched

    def test_not_json(self):
        bad = write(os.path.join(self.t, "bad.json"), "{nope")
        lo, err = self.read("--vortex-loadorder", bad)
        self.assertIsNone(lo)
        self.assertIn(bad, err)
        self.assertIn("Modlist Backup", err)

    def test_wrong_shape(self):
        bad = write(os.path.join(self.t, "obj.json"), json.dumps({"loadOrder": []}))
        lo, err = self.read("--vortex-loadorder", bad)
        self.assertIsNone(lo)
        self.assertIn("isn't a Vortex load order export", err)

    def test_missing_file(self):
        lo, err = self.read("--vortex-loadorder", os.path.join(self.t, "none.json"))
        self.assertIsNone(lo)
        self.assertIn("none.json", err)

    def test_vortex_own_export_wrapper(self):
        """0.4.2: Vortex's own Load Order Export wraps the list ({"version", "loadOrderId", "entries"}); 0.4.1
        refused it. It reads exactly like the bare list of the same entries."""
        wrapped = fixtures.vortex_loadorder(os.path.join(self.t, "own-export.json"), [
            ("Starfield.esm", True), ("ShatteredSpace.esm", True), ("ModA.esm", True, "moda-1"),
            ("CamelCase_Patch.esp", True, "patch-2"), ("NotDeployed.esm", True, "undeployed-3"),
            ("Gone.esm", False, "gone-4")], wrapped=True)
        args = ("--data", self.data, "--vortex-staging", self.staging)
        lo = self.ok("--vortex-loadorder", wrapped, *args)
        plain = self.ok("--vortex-loadorder", self.lof, *args)
        self.assertEqual([(p.name, p.enabled) for p in lo.plugins], [(p.name, p.enabled) for p in plain.plugins])
        self.assertEqual([(m.id, m.plugins) for m in lo.mods], [(m.id, m.plugins) for m in plain.mods])

    def test_wrapper_without_an_entry_list_is_refused(self):
        bad = write(os.path.join(self.t, "w.json"), json.dumps({"version": 1, "loadOrderId": "default",
                                                                "entries": {"name": "ModA.esm"}}))
        lo, err = self.read("--vortex-loadorder", bad)
        self.assertIsNone(lo)
        self.assertIn("isn't a Vortex load order export", err)


class MO2(Base):
    def setUp(self):
        super().setUp()
        self.data, _ = fixtures.game(os.path.join(self.t, "Game"), {"InData.esm": {}})
        self.inst = fixtures.mo2(os.path.join(self.t, "MO2"), "Default", [
            ("Low Mod", True, {"Shared.esm": {"kind": "F"}, "textures\\y.dds": b"y"}),
            ("Off Mod", False, {"OffOnly.esm": {}, "Shared.esm": {"kind": "M"}}),
            ("High Mod", True, {"Shared.esm": {"kind": "L"}, "Extra.esm": {}}),
        ])
        prof = os.path.join(self.inst, "profiles", "Default")
        write(os.path.join(prof, "plugins.txt"), "*Shared.esm\n*Extra.esm\n*InData.esm\n*Lost.esm\nOffOnly.esm\n")
        write(os.path.join(prof, "loadorder.txt"), "Starfield.esm\nExtra.esm\nShared.esm\nOffOnly.esm\n")
        with open(os.path.join(prof, "modlist.txt"), "a", encoding="utf-8") as f:
            f.write("+Stuff_separator\n*DLC: ShatteredSpace\n+No Folder\n")

    def test_priority_and_winner(self):
        lo = self.ok("--mo2", self.inst, "--data", self.data)
        self.assertEqual((lo.source, lo.profile), ("mo2", "Default"))
        self.assertEqual([(m.name, m.enabled, m.priority) for m in lo.mods],
                         [("No Folder", True, 0), ("Low Mod", True, 1), ("Off Mod", False, 2), ("High Mod", True, 3)])
        shared = self.by_name(lo, "Shared.esm")
        self.assertEqual(shared.path, os.path.join(self.inst, "mods", "High Mod", "Shared.esm"))
        self.assertEqual(shared.kind, "L")  # the High Mod copy was read
        self.assertEqual(self.by_name(lo, "InData.esm").path, os.path.join(self.data, "InData.esm"))
        self.assertIsNone(self.by_name(lo, "OffOnly.esm").path)  # only in a disabled mod
        self.assertEqual(lo.mods[3].plugins, ["Extra.esm", "Shared.esm"])

    def test_loadorder_txt_order(self):
        lo = self.ok("--mo2", self.inst, "--data", self.data)
        self.assertEqual([p.name for p in lo.plugins if p.listed and not p.official],
                         ["Extra.esm", "Shared.esm", "OffOnly.esm", "InData.esm", "Lost.esm"])
        self.assertEqual([p.name for p in lo.plugins if not p.enabled], ["OffOnly.esm"])
        self.assertEqual(set(lo.files), {"plugins_txt", "modlist", "loadorder_txt", "modorganizer_ini"})

    def test_findings(self):
        lo = self.ok("--mo2", self.inst, "--data", self.data)
        fs = inputs.findings(lo)
        self.assertEqual([f.plugins for f in fs if "wasn't found" in f.text], [["Lost.esm"]])
        self.assertTrue(any("No Folder" in f.text for f in fs))

    def test_overwrite_wins(self):
        fixtures.plugin(os.path.join(self.inst, "overwrite", "Extra.esm"), kind="M")
        lo = self.ok("--mo2", self.inst, "--data", self.data)
        self.assertEqual(lo.mods[-1].name, "Overwrite")
        self.assertEqual(self.by_name(lo, "Extra.esm").path, os.path.join(self.inst, "overwrite", "Extra.esm"))

    def test_profile_option_and_errors(self):
        os.makedirs(os.path.join(self.inst, "profiles", "Other"))
        lo, err = self.read("--mo2", self.inst, "--profile", "Other", "--data", self.data)
        self.assertIsNone(lo)
        self.assertIn("plugins.txt", err)
        lo, err = self.read("--mo2", self.inst, "--profile", "Nope", "--data", self.data)
        self.assertIn("--profile", err)
        self.assertIn(os.path.join(self.inst, "profiles"), err)
        lo, err = self.read("--mo2", os.path.join(self.t, "NoMO2"))
        self.assertIn("NoMO2", err)
        os.remove(os.path.join(self.inst, "ModOrganizer.ini"))
        lo, err = self.read("--mo2", self.inst)
        self.assertIn("ModOrganizer.ini", err)
        self.assertIn("--profile", err)

    def test_gamepath_hint(self):
        game = os.path.dirname(self.data)
        write(os.path.join(self.inst, "ModOrganizer.ini"), "[General]\nselected_profile=@ByteArray(Default)\n"
              f"gamePath=@ByteArray({game.replace(chr(92), chr(92) * 2)})\n")  # MO2 doubles backslashes only
        lo = self.ok("--mo2", self.inst)
        self.assertEqual(lo.data, os.path.join(game, "Data"))

    def test_base_directory_moves_the_default_folders(self):
        """0.3.1: with base_directory set and mod_directory, profiles_directory and overwrite_directory left out, MO2
        uses %BASE_DIR%\\mods, \\profiles and \\overwrite (0.3.0 looked in the instance folder)."""
        fixtures.plugin(os.path.join(self.inst, "overwrite", "Extra.esm"), kind="M")
        inst = os.path.join(self.t, "Instance")
        os.makedirs(inst)
        write(os.path.join(inst, "ModOrganizer.ini"), "[General]\nselected_profile=@ByteArray(Default)\n[Settings]\n"
              f"base_directory={self.inst.replace(chr(92), chr(92) * 2)}\n")
        lo = self.ok("--mo2", inst, "--data", self.data)
        self.assertEqual(self.by_name(lo, "Shared.esm").path, os.path.join(self.inst, "mods", "High Mod", "Shared.esm"))
        self.assertEqual(self.by_name(lo, "Extra.esm").path, os.path.join(self.inst, "overwrite", "Extra.esm"))
        # a relative value is read from the instance folder (MO2 writes doubled backslashes; Linux CI needs slashes)
        sep = "\\\\" if os.name == "nt" else "/"
        write(os.path.join(inst, "ModOrganizer.ini"), "[General]\nselected_profile=@ByteArray(Default)\n[Settings]\n"
              f"mod_directory=..{sep}MO2{sep}mods\nprofiles_directory=../MO2/profiles\n")
        lo = self.ok("--mo2", inst, "--data", self.data)
        self.assertEqual(self.by_name(lo, "Shared.esm").path, os.path.join(self.inst, "mods", "High Mod", "Shared.esm"))

    def test_backslash_ini_on_any_system(self):
        """0.3.2: a ModOrganizer.ini copied from Windows (backslashes in its folder values) is split into folders on
        Linux too; 0.3.1 read '..\\MO2\\mods' there as one odd folder name."""
        inst = os.path.join(self.t, "Instance")
        os.makedirs(inst)
        write(os.path.join(inst, "ModOrganizer.ini"), "[General]\nselected_profile=@ByteArray(Default)\n[Settings]\n"
              "mod_directory=..\\\\MO2\\\\mods\nprofiles_directory=..\\\\MO2\\\\profiles\n")
        lo = self.ok("--mo2", inst, "--data", self.data)
        self.assertEqual(self.by_name(lo, "Shared.esm").path, os.path.join(self.inst, "mods", "High Mod", "Shared.esm"))
        # sf-mod-check --mo2 reads backslashes as they are, so off Windows it isn't given this instance
        self.assertEqual(lo.mo2_instance, inst if os.name == "nt" else None)
        # a relative base_directory with backslashes, used through %BASE_DIR% (0.3.2 review)
        write(os.path.join(inst, "ModOrganizer.ini"), "[General]\nselected_profile=@ByteArray(Default)\n[Settings]\n"
              "base_directory=..\\\\MO2\nmod_directory=%BASE_DIR%\\\\mods\nprofiles_directory=%BASE_DIR%\\\\profiles\n")
        lo = self.ok("--mo2", inst, "--data", self.data)
        self.assertEqual(self.by_name(lo, "Shared.esm").path, os.path.join(self.inst, "mods", "High Mod", "Shared.esm"))

    def test_no_modlist(self):
        os.remove(os.path.join(self.inst, "profiles", "Default", "modlist.txt"))
        lo = self.ok("--mo2", self.inst, "--data", self.data)
        self.assertIsNone(lo.mods)
        self.assertIn("modlist.txt", lo.mods_note)


class DocumentsFolder(Base):
    """Documents\\My Games\\Starfield\\Data, where the game keeps the Creations from its Creations menu (0.5.0)."""

    def setUp(self):
        super().setUp()
        self.data, _ = fixtures.game(os.path.join(self.t, "Game"), {"ModA.esm": {"masters": ["roomy.esm"]}})
        self.env["USERPROFILE"] = os.path.join(self.t, "User")
        self.docs = os.path.join(self.t, "User", "Documents", "My Games", "Starfield", "Data")
        self.pt = write(os.path.join(self.t, "Plugins.txt"),
                        "*SFBGS021.esm\n*roomy.esm\n*BlueprintShips-roomy.esm\nidle.esm\n*ModA.esm\n")

    def creations(self):
        fixtures.plugin(os.path.join(self.docs, "SFBGS021.esm"), masters=["Starfield.esm"], kind="M")
        for n in ("Roomy.esm", "BlueprintShips-Roomy.esm", "Idle.esm", "BlueprintShips-Idle.esm", "NotListed.esm"):
            fixtures.plugin(os.path.join(self.docs, n), masters=["Starfield.esm"])

    def kinds(self, lo):
        return {f.data.get("kind"): f for f in inputs.findings(lo) if f.data.get("kind")}

    def check(self, lo):
        self.assertEqual(lo.documents, self.docs)
        mods = [p for p in lo.plugins if p.name not in OFF]
        self.assertEqual([(p.name, p.enabled) for p in mods],
                         [("SFBGS021.esm", True), ("Roomy.esm", True), ("Idle.esm", False), ("ModA.esm", True),
                          ("BlueprintShips-Roomy.esm", True)])  # the Creation's ship file loads last, whatever its name
        self.assertTrue(mods[-1].official and not any(p.dropped for p in mods))
        self.assertEqual((mods[0].path, mods[0].kind, mods[0].masters),
                         (os.path.join(self.docs, "SFBGS021.esm"), "M", ["Starfield.esm"]))
        fs = inputs.findings(lo)
        self.assertFalse([f.text for f in fs if f.level == "problem"])
        note = self.kinds(lo)["documents"]
        self.assertEqual((note.level, note.plugins),
                         ("note", ["SFBGS021.esm", "Roomy.esm", "Idle.esm", "BlueprintShips-Roomy.esm"]))
        self.assertIn(self.docs, note.text)

    def test_plugins_txt(self):
        self.creations()
        self.check(self.ok("--plugins-txt", self.pt, "--data", self.data))

    def test_vortex(self):
        self.creations()
        path = fixtures.vortex_loadorder(os.path.join(self.t, "lo.json"), [
            ("SFBGS021.esm", True), ("roomy.esm", True), ("Idle.esm", False), ("ModA.esm", True)])
        self.check(self.ok("--vortex-loadorder", path, "--data", self.data))

    def test_mo2_mods_win_over_both_folders(self):
        self.creations()
        fixtures.plugin(os.path.join(self.data, "Roomy.esm"))
        inst = fixtures.mo2(os.path.join(self.t, "MO2"), "Default", [("M", True, {"Roomy.esm": {"kind": "L"}})])
        prof = os.path.join(inst, "profiles", "Default")
        write(os.path.join(prof, "plugins.txt"), "*SFBGS021.esm\n*Roomy.esm\n")
        write(os.path.join(prof, "loadorder.txt"), "SFBGS021.esm\nRoomy.esm\n")
        lo = self.ok("--mo2", inst, "--data", self.data)
        self.assertEqual(self.by_name(lo, "Roomy.esm").path, os.path.join(inst, "mods", "M", "Roomy.esm"))
        self.assertEqual(self.by_name(lo, "SFBGS021.esm").path, os.path.join(self.docs, "SFBGS021.esm"))
        self.assertNotIn("both-folders", self.kinds(lo))

    def test_a_plugin_in_both_folders_names_both(self):
        self.creations()
        fixtures.plugin(os.path.join(self.data, "Roomy.esm"), masters=["Starfield.esm"])
        lo = self.ok("--plugins-txt", self.pt, "--data", self.data)
        self.assertEqual(self.by_name(lo, "Roomy.esm").path, os.path.join(self.data, "Roomy.esm"))
        f = self.kinds(lo)["both-folders"]
        self.assertEqual((f.level, f.plugins, f.data["same"]), ("note", ["Roomy.esm"], True))
        fixtures.plugin(os.path.join(self.data, "Roomy.esm"), masters=["Starfield.esm"], author="older")
        f = self.kinds(self.ok("--plugins-txt", self.pt, "--data", self.data))["both-folders"]
        self.assertEqual((f.level, f.data["same"]), ("caution", False))
        self.assertIn(self.data, f.text)
        self.assertIn(self.docs, f.text)
        self.assertIn("isn't proven", f.text)
        # sf-mod-check gets the Creations folder for the others read from it, and compares its copy of this one too
        self.assertIn("record checks can use the one in Documents", f.text)
        os.remove(os.path.join(self.docs, "BlueprintShips-Roomy.esm"))
        write(self.pt, "*Roomy.esm\n*ModA.esm\n")  # nothing else enabled comes from there: records use Data's copy
        lo = self.ok("--plugins-txt", self.pt, "--data", self.data)
        self.assertEqual([p.name for p in lo.plugins if p.enabled and lo.in_documents(p)], [])
        self.assertNotIn("record checks", self.kinds(lo)["both-folders"].text)

    def test_only_windows_own_documents_folder_counts(self):
        # an old Documents folder (OneDrive's, or the one before a move) can still hold Creations the game never reads
        self.creations()
        moved = os.path.join(self.t, "D", "Docs")
        with mock.patch.object(paths, "shell_documents", return_value=moved), \
                mock.patch.dict(os.environ, {"USERPROFILE": self.env["USERPROFILE"]}):
            self.assertEqual(inputs._my_games(None), [os.path.join(moved, "My Games", "Starfield")])
        with mock.patch.object(paths, "shell_documents", return_value=None), \
                mock.patch.dict(os.environ, {"USERPROFILE": self.env["USERPROFILE"]}):
            self.assertEqual(inputs._my_games(None)[0], os.path.dirname(self.docs))

    def test_without_the_folder(self):
        lo = self.ok("--plugins-txt", self.pt, "--data", self.data)
        self.assertIsNone(lo.documents)
        self.assertEqual(self.kinds(lo), {})
        self.assertNotIn("documents", model.Report("test", lo).to_dict()["load_order"])
        self.assertIn("no such folder was found", next(f.text for f in inputs.findings(lo) if "Creation" in f.text))

    def test_not_read_when_the_data_folder_is_not_found(self):
        # the official masters' files are then unknown, so a Creation's masters would all be reported as missing
        self.creations()
        fixtures.plugin(os.path.join(self.docs, "Isles.esm"), masters=["Starfield.esm", "ShatteredSpace.esm"])
        pt = write(os.path.join(self.t, "Creations.txt"), "*SFBGS021.esm\n*Isles.esm\n")
        vortex = fixtures.vortex_loadorder(os.path.join(self.t, "lo.json"), [
            ("SFBGS021.esm", True), ("Isles.esm", True)])
        for argv in (("--plugins-txt", pt), ("--vortex-loadorder", vortex)):
            with self.subTest(argv[0]):
                lo = self.ok(*argv)
                ctx = cli.Context(args(*argv), lo, model.Report(tool_version="test"))
                order.run(ctx)
                self.assertEqual([f.text for f in ctx.report.findings], [])
                self.assertEqual((lo.data, lo.documents), (None, None))
                self.assertEqual([f.level for f in inputs.findings(lo) if "Data folder wasn't found" in f.text],
                                 ["caution"])

    def test_data_option_naming_the_folder_itself(self):
        self.creations()
        lo = self.ok("--plugins-txt", self.pt, "--data", self.docs)
        self.assertEqual((lo.data, lo.documents), (self.docs, None))


class TestFile(Base):
    """sTestFile lines in StarfieldCustom.ini: the game (and MO2) skip Plugins.txt (G18)."""

    def setUp(self):
        super().setUp()
        self.data, _ = fixtures.game(os.path.join(self.t, "Game"), {"ModA.esm": {}})
        self.pt = write(os.path.join(self.t, "Plugins.txt"), "*ModA.esm\n")
        self.env["USERPROFILE"] = os.path.join(self.t, "User")
        self.ini = os.path.join(self.t, "User", "Documents", "My Games", "Starfield", "StarfieldCustom.ini")

    def caution(self, lo):
        return [f for f in inputs.findings(lo) if f.data.get("kind") == "stestfile"]

    def test_lines_give_one_caution(self):
        write(self.ini, "[General]\nsTestFile1=Mine.esm\nsTestFile2 = Other.esp\nsTestFile3=\n[Other]\nsTestFile4=No.esm\n")
        got = self.caution(self.ok("--plugins-txt", self.pt, "--data", self.data))
        self.assertEqual(len(got), 1)
        f = got[0]
        self.assertEqual(f.level, "caution")
        self.assertEqual(f.data["plugins"], ["Mine.esm", "Other.esp"])
        self.assertEqual(f.data["ini"], self.ini)
        self.assertIn("skip Plugins.txt", f.text)
        self.assertIn("Remove the sTestFile lines", f.fix)

    def test_no_lines_or_no_ini_give_nothing(self):
        self.assertEqual(self.caution(self.ok("--plugins-txt", self.pt, "--data", self.data)), [])
        write(self.ini, "[General]\nsStartingConsoleCommand=x\nsTestFile1=\n")
        self.assertEqual(self.caution(self.ok("--plugins-txt", self.pt, "--data", self.data)), [])

    def test_moved_documents_folder(self):
        # code review round 4: Windows's Documents folder can be moved to another drive
        moved = os.path.join(self.t, "D", "Docs")
        ini = write(os.path.join(moved, "My Games", "Starfield", "StarfieldCustom.ini"), "[General]\nsTestFile1=M.esm\n")
        lo = self.ok("--plugins-txt", self.pt, "--data", self.data)
        self.assertEqual(inputs.test_files(lo, self.env), [])
        got = inputs.test_files(lo, self.env, documents=moved)
        self.assertEqual([f.data["ini"] for f in got], [ini])

    def test_mo2_local_ini(self):
        inst = fixtures.mo2(os.path.join(self.t, "MO2"), "Default", [("M", True, {"ModA.esm": {}})])
        prof = os.path.join(inst, "profiles", "Default")
        write(self.ini, "[General]\nsTestFile1=Global.esm\n")
        write(os.path.join(prof, "StarfieldCustom.ini"), "[General]\nsTestFile1=Local.esm\n")
        # the profile doesn't use local INIs: the one in Documents counts
        got = self.caution(self.ok("--mo2", inst, "--data", self.data))
        self.assertEqual(got[0].data["plugins"], ["Global.esm"])
        write(os.path.join(prof, "settings.ini"), "[General]\nLocalSettings=true\n")
        got = self.caution(self.ok("--mo2", inst, "--data", self.data))
        self.assertEqual(got[0].data["plugins"], ["Local.esm"])
        self.assertEqual(got[0].data["ini"], os.path.join(prof, "StarfieldCustom.ini"))


class DataDetection(Base):
    def steam_data(self, lib):
        d = os.path.join(lib, "steamapps", "common", "Starfield", "Data")
        os.makedirs(d)
        return d

    def test_vdf_reader(self):
        vdf = write(os.path.join(self.t, "libraryfolders.vdf"),
                    '"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"C:\\\\Program Files (x86)\\\\Steam"\n'
                    '\t\t"apps"\n\t\t{\n\t\t\t"1716740"\t\t"123"\n\t\t}\n\t}\n\t"1"\n\t{\n\t\t"path"\t\t'
                    '"E:\\\\Games\\\\SteamLibrary"\n\t}\n}\n')
        self.assertEqual(paths.vdf_library_paths(vdf),
                         [os.path.normpath(r"C:\Program Files (x86)\Steam"), os.path.normpath(r"E:\Games\SteamLibrary")])
        old = write(os.path.join(self.t, "old.vdf"),
                    '"LibraryFolders"\n{\n\t"TimeNextStatsReport"\t\t"1"\n\t"1"\t\t"D:\\\\SteamLibrary"\n}\n')
        self.assertEqual(paths.vdf_library_paths(old), [os.path.normpath(r"D:\SteamLibrary")])
        self.assertEqual(paths.vdf_library_paths(os.path.join(self.t, "none.vdf")), [])

    def test_steam_library_from_vdf(self):
        steam = os.path.join(self.env["ProgramFiles(x86)"], "Steam")
        lib = os.path.join(self.t, "Lib2")
        want = self.steam_data(lib)
        write(os.path.join(steam, "steamapps", "libraryfolders.vdf"),
              '"libraryfolders" { "0" { "path" "%s" } "1" { "path" "%s" } }'
              % (steam.replace("\\", "\\\\"), lib.replace("\\", "\\\\")))
        self.assertEqual(paths.find_data(env=self.env, drives=[], registry=lambda: None)[:2], (want, "Steam install"))

    def test_registry_steam_first(self):
        reg = os.path.join(self.t, "RegSteam")
        want = self.steam_data(reg)
        self.steam_data(os.path.join(self.env["ProgramFiles(x86)"], "Steam"))
        self.assertEqual(paths.find_data(env=self.env, drives=[], registry=lambda: reg)[0], want)

    def test_gamepass_default_and_gamingroot(self):
        d1, d2 = os.path.join(self.t, "D1"), os.path.join(self.t, "D2")
        os.makedirs(d1)
        os.makedirs(d2)
        gaming_root(d2, "\\My Games")
        want = os.path.join(d2, "My Games", "Starfield", "Content", "Data")
        os.makedirs(want)
        self.assertEqual(paths.gaming_root_folders(d2), ["My Games"])
        self.assertIn(os.path.join(d1, "XboxGames", "Starfield", "Content", "Data"), paths.gamepass_candidates([d1, d2]))
        self.assertEqual(paths.find_data(env=self.env, drives=[d1, d2], registry=lambda: None)[:2],
                         (want, "Game Pass install"))
        xg = os.path.join(d1, "XboxGames", "Starfield", "Content", "Data")
        os.makedirs(xg)
        self.assertEqual(paths.find_data(env=self.env, drives=[d1, d2], registry=lambda: None)[0], xg)

    def test_order_given_hint_steam_gamepass(self):
        d = os.path.join(self.t, "D")
        gp = os.path.join(d, "XboxGames", "Starfield", "Content", "Data")
        os.makedirs(gp)
        kw = dict(env=self.env, drives=[d], registry=lambda: None)
        self.assertEqual(paths.find_data(**kw)[0], gp)
        steam = self.steam_data(os.path.join(self.env["ProgramFiles(x86)"], "Steam"))
        self.assertEqual(paths.find_data(**kw)[0], steam)  # Steam before Game Pass
        hint = os.path.join(self.t, "Hint")
        os.makedirs(hint)
        self.assertEqual(paths.find_data(hint=hint, hint_why="MO2's gamePath", **kw)[:2], (hint, "MO2's gamePath"))
        given = os.path.join(self.t, "Given")
        os.makedirs(given)
        self.assertEqual(paths.find_data(given, hint, "MO2's gamePath", **kw)[:2], (given, "given with --data"))

    def test_nothing_found(self):
        data, why, tried = paths.find_data(env=self.env, drives=[os.path.join(self.t, "X")], registry=lambda: None)
        self.assertIsNone(data)
        self.assertEqual(len(tried), 2)  # one Steam place, one Game Pass place

    def test_read_uses_detection(self):
        steam = self.steam_data(os.path.join(self.env["ProgramFiles(x86)"], "Steam"))
        fixtures.plugin(os.path.join(steam, "Starfield.esm"))
        pt = write(os.path.join(self.t, "Plugins.txt"), "")
        lo = self.ok("--plugins-txt", pt)
        self.assertEqual(lo.data, steam)
        self.assertEqual(self.by_name(lo, "Starfield.esm").kind, "F")


class NotWindows(Base):
    """Off Windows LOCALAPPDATA and APPDATA aren't set: no default path may be made up relative to the current
    folder, and the state folder falls back to the XDG place."""

    def test_no_localappdata_no_default_plugins_txt(self):
        self.env = {}
        self.assertIsNone(paths.default_plugins_txt(self.env))
        self.assertIsNone(paths.default_vortex_staging(self.env))
        lo, err = self.read()
        self.assertIsNone(lo)
        self.assertIn("LOCALAPPDATA isn't set", err)
        self.assertIn("--plugins-txt", err)

    def test_vortex_without_appdata(self):
        self.env = {}
        data, _ = fixtures.game(os.path.join(self.t, "G"), {"ModA.esm": {}})
        lof = fixtures.vortex_loadorder(os.path.join(self.t, "lo.json"), [("ModA.esm", True, "moda-1")])
        lo = self.ok("--vortex-loadorder", lof, "--data", data)
        notes = [f for f in inputs.findings(lo) if "staging folder" in f.text]
        self.assertEqual(len(notes), 1)
        self.assertIn("APPDATA isn't set", notes[0].text)

    def test_default_state(self):
        self.assertEqual(paths.default_state({"LOCALAPPDATA": self.t}), os.path.join(self.t, "sf-load-order"))
        if os.name != "nt":
            self.assertEqual(paths.default_state({"XDG_STATE_HOME": self.t}), os.path.join(self.t, "sf-load-order"))
            self.assertEqual(paths.default_state({}),
                             os.path.join(os.path.expanduser("~"), ".local", "state", "sf-load-order"))

    def test_child_folder_any_case(self):
        os.makedirs(os.path.join(self.t, "St", "MyMod-12"))
        self.assertEqual(os.path.normcase(paths.child_folder(os.path.join(self.t, "St"), "mymod-12")),
                         os.path.normcase(os.path.join(self.t, "St", "MyMod-12")))  # Windows keeps the given case
        self.assertIsNone(paths.child_folder(os.path.join(self.t, "St"), "other"))
        self.assertIsNone(paths.child_folder(os.path.join(self.t, "none"), "x"))


class BadNames(Base):
    """A name holding a line break, a NUL or a folder separator is left out with a caution naming its file, so it
    can never add lines to the plugins.txt or loadorder.txt the tool writes."""

    def setUp(self):
        super().setUp()
        self.data, _ = fixtures.game(os.path.join(self.t, "Game"), {"ModA.esm": {"masters": ["Starfield.esm"]}})

    def check(self, lo, source_file, *bad):
        names = [p.name for p in lo.plugins]
        for b in bad:
            self.assertNotIn(b, names)
        self.assertIn("ModA.esm", lo.enabled())
        for p in lo.plugins:
            self.assertFalse(inputs.bad_name(p.name), p.name)
        cautions = [f for f in inputs.findings(lo) if f.level == "caution" and "can't be plugin file names" in f.text]
        self.assertEqual(len(cautions), 1, [f.text for f in inputs.findings(lo)])
        self.assertIn(source_file, cautions[0].text)
        self.assertEqual(sorted(cautions[0].data["names"]), sorted(bad))
        lines = writers.plugins_txt_lines(lo, [p.name for p in lo.plugins]) + \
            writers.loadorder_txt_lines(lo, [p.name for p in lo.plugins])
        self.assertFalse([x for x in lines if "\r" in x or "\n" in x or "\0" in x or "Injected" in x], lines)

    def test_plugins_txt(self):
        pt = os.path.join(self.t, "Plugins.txt")
        with open(pt, "wb") as f:
            f.write(b"*ModA.esm\r\n*Bad\0Name.esm\r\n*sub/Injected.esm\r\n*sub\\Other.esm\r\n")
        lo = self.ok("--plugins-txt", pt, "--data", self.data)
        self.check(lo, pt, "Bad\0Name.esm", "sub/Injected.esm", "sub\\Other.esm")

    def test_vortex_export(self):
        lof = os.path.join(self.t, "lo.json")
        with open(lof, "w", encoding="utf-8") as f:
            json.dump([{"enabled": True, "id": "Starfield.esm", "name": "Starfield.esm", "locked": True},
                       {"enabled": True, "id": "moda.esm", "name": "moda.esm", "modId": "ModA"},
                       {"enabled": True, "id": "x", "name": "evil.esm\r\n*Injected.esm", "modId": "Evil"},
                       {"enabled": True, "id": "y", "name": "nul\0.esm", "modId": "Evil"}], f)
        lo = self.ok("--vortex-loadorder", lof, "--data", self.data)
        self.check(lo, lof, "evil.esm\r\n*Injected.esm", "nul\0.esm")
        self.assertFalse(any("Injected" in p for m in lo.mods or [] for p in m.plugins))

    def test_mo2_files(self):
        mo2 = fixtures.mo2(os.path.join(self.t, "mo2"), "Default",
                           [("ModA", True, {"ModA.esm": {"masters": ["Starfield.esm"]}})])
        prof = os.path.join(mo2, "profiles", "Default")
        with open(os.path.join(prof, "plugins.txt"), "ab") as f:
            f.write(b"*..\\Injected.esm\r\n")
        with open(os.path.join(prof, "loadorder.txt"), "ab") as f:
            f.write(b"a/Injected.esm\n")
        lo = self.ok("--mo2", mo2, "--data", self.data)
        names = [p.name for p in lo.plugins]
        self.assertNotIn("..\\Injected.esm", names)
        self.assertNotIn("a/Injected.esm", names)
        cautions = [f for f in inputs.findings(lo) if "can't be plugin file names" in f.text]
        self.assertEqual(sorted(os.path.basename(f.data["file"]) for f in cautions), ["loadorder.txt", "plugins.txt"])


if __name__ == "__main__":
    unittest.main()
