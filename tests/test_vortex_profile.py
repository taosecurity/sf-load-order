"""Tests for --vortex-profile, --vortex-exports, --vortex-stamp, --vortex-modlist and the deployed-profile check.
Synthetic data only: every file is built in a temp folder; no real Vortex export or game file is read."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sf_load_order import cli, inputs, paths  # noqa: E402
from tests import fixtures  # noqa: E402

PROFILE = "Test-Profile"


def args(*argv):
    return cli.parser().parse_args(list(argv))


def modlist(path, mods):
    """mods: [(vortexId, enabled, [plugins])], in the extension's modlist shape."""
    out = [{"name": mid, "game": "starfield", "source": "nexus", "enabled": on, "vortexId": mid,
            "installedGame": "starfield", "archive": mid + ".7z", "plugins": list(pl)} for mid, on, pl in mods]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f)
    return path


class Base(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.t = self._t.name
        self.env = {"LOCALAPPDATA": os.path.join(self.t, "LocalAppData"), "APPDATA": os.path.join(self.t, "AppData"),
                    "ProgramFiles(x86)": os.path.join(self.t, "PF86")}
        # Data deploys ModA and ModB; staging holds ModA, ModB and ModC (ModC is another profile's mod)
        self.data, _ = fixtures.game(os.path.join(self.t, "Game"), {
            "ModA.esm": {"masters": ["Starfield.esm"]}, "ModB.esp": {"masters": ["ModA.esm"], "kind": "L"}})
        self.staging = os.path.join(self.t, "Staging")
        fixtures.plugin(os.path.join(self.staging, "moda-1", "ModA.esm"), masters=["Starfield.esm"])
        fixtures.plugin(os.path.join(self.staging, "modb-2", "ModB.esp"), masters=["ModA.esm"], kind="L")
        fixtures.plugin(os.path.join(self.staging, "modc-3", "ModC.esm"), masters=["Starfield.esm"])
        self.exports = os.path.join(self.t, "Exports")
        os.makedirs(os.path.join(self.exports, "old"))

    def tearDown(self):
        self._t.cleanup()

    def export_set(self, stamp, entries, mods, folder=None, plugins=True, profile=PROFILE):
        folder = folder or self.exports
        base = os.path.join(folder, f"vortex-starfield-{profile}-")
        fixtures.vortex_loadorder(base + f"loadorder-backup-{stamp}.json", entries)
        modlist(base + f"modlist-backup-{stamp}.json", mods)
        if plugins:
            fixtures.plugins_txt(base + f"plugins-{stamp}.txt",
                                 [(e[0], e[1]) for e in entries if e[0] not in fixtures.OFFICIAL])
        return base

    def deployed_set(self, stamp="20261101-100000", **kw):
        return self.export_set(stamp, [("Starfield.esm", True), ("ModA.esm", True, "moda-1"),
                                       ("ModB.esp", True, "modb-2")],
                               [("moda-1", True, ["ModA.esm"]), ("modb-2", True, ["ModB.esp"])], **kw)

    def other_set(self, stamp="20261102-100000", **kw):
        """A profile with ModA, ModC and ModD: ModB in Data isn't its own, ModC isn't in Data (only in staging), and
        ModD is nowhere."""
        return self.export_set(stamp, [("Starfield.esm", True), ("ModA.esm", True, "moda-1"),
                                       ("ModC.esm", True, "modc-3"), ("ModD.esm", True, "modd-4")],
                               [("moda-1", True, ["ModA.esm"]), ("modc-3", True, ["ModC.esm"]),
                                ("modd-4", True, ["ModD.esm"])], **kw)

    def read(self, *argv):
        return inputs.read(args(*argv), env=self.env, drives=[], registry=lambda: None)

    def ok(self, *argv):
        lo, err = self.read(*argv)
        self.assertIsNone(err)
        return lo

    def common(self):
        return ["--vortex-exports", self.exports, "--data", self.data, "--vortex-staging", self.staging]


class FindSet(Base):
    def test_newest_complete_set_wins(self):
        self.deployed_set("20261101-100000")
        self.other_set("20261102-100000")
        # a newer stamp with only a loadorder file is not a complete set
        fixtures.vortex_loadorder(os.path.join(self.exports, f"vortex-starfield-{PROFILE}-loadorder-backup-"
                                                             "20261103-100000.json"), [("Starfield.esm", True)])
        lo = self.ok("--vortex-profile", PROFILE, *self.common())
        self.assertEqual(lo._vortex_profile["stamp"], "20261102-100000")
        self.assertEqual(lo.profile, PROFILE)
        self.assertTrue(lo.files["vortex_modlist"].endswith("modlist-backup-20261102-100000.json"))

    def test_stamp_picks_an_older_set_from_old(self):
        self.deployed_set("20261101-100000", folder=os.path.join(self.exports, "old"))
        self.other_set("20261102-100000")
        lo = self.ok("--vortex-profile", PROFILE, "--vortex-stamp", "20261101-100000", "--vortex-exports",
                     self.exports, "--vortex-exports", os.path.join(self.exports, "old"), "--data", self.data,
                     "--vortex-staging", self.staging)
        self.assertEqual(lo._vortex_profile["stamp"], "20261101-100000")
        self.assertTrue(lo._vortex_profile["deployed"])

    def test_profile_name_is_exact(self):
        """A profile whose name starts with another's ("Test-Profile-2") isn't picked for "Test-Profile"."""
        self.other_set("20261105-100000", profile=PROFILE + "-2")
        self.deployed_set("20261101-100000")
        lo = self.ok("--vortex-profile", PROFILE, *self.common())
        self.assertEqual(lo._vortex_profile["stamp"], "20261101-100000")

    def test_unknown_stamp_and_bad_stamp(self):
        self.deployed_set()
        lo, err = self.read("--vortex-profile", PROFILE, "--vortex-stamp", "20250101-000000", *self.common())
        self.assertIsNone(lo)
        self.assertIn("20261101-100000", err)
        lo, err = self.read("--vortex-profile", PROFILE, "--vortex-stamp", "yesterday", *self.common())
        self.assertIn("isn't a stamp", err)

    def test_no_set_for_the_profile(self):
        self.deployed_set()
        lo, err = self.read("--vortex-profile", "Nobody", *self.common())
        self.assertIsNone(lo)
        self.assertIn("Nobody", err)
        self.assertIn(self.exports, err)

    def test_default_folder_from_the_extension_settings(self):
        self.deployed_set(folder=os.path.join(self.exports, "old"))
        settings = paths.vortex_export_settings(self.env)
        os.makedirs(os.path.dirname(settings))
        with open(settings, "w", encoding="utf-8") as f:
            json.dump({"enabled": True, "folder": self.exports, "recommendedFolder": ""}, f)
        lo = self.ok("--vortex-profile", PROFILE, "--data", self.data, "--vortex-staging", self.staging)
        self.assertEqual(lo._vortex_profile["stamp"], "20261101-100000")  # found in old\

    def test_no_settings_file_names_the_fix(self):
        lo, err = self.read("--vortex-profile", PROFILE, "--data", self.data)
        self.assertIsNone(lo)
        self.assertIn("--vortex-exports", err)
        self.assertIn("modlist-backup-auto-export.json", err)

    def test_missing_exports_folder(self):
        lo, err = self.read("--vortex-profile", PROFILE, "--vortex-exports", os.path.join(self.t, "nope"))
        self.assertIn("is not a folder", err)

    def test_bad_modlist_is_refused(self):
        base = self.deployed_set()
        with open(base + "modlist-backup-20261101-100000.json", "w", encoding="utf-8") as f:
            f.write("{not json")
        lo, err = self.read("--vortex-profile", PROFILE, *self.common())
        self.assertIsNone(lo)
        self.assertIn("isn't a Modlist Backup modlist export", err)


class Options(Base):
    def test_profile_refuses_a_second_source(self):
        self.deployed_set()
        for extra in (["--plugins-txt", "x.txt"], ["--mo2", self.t], ["--vortex-loadorder", "x.json"]):
            lo, err = self.read("--vortex-profile", PROFILE, *extra, *self.common())
            self.assertIsNone(lo)
            self.assertIn("can't be combined with " + extra[0], err)

    def test_profile_only_options_need_the_profile(self):
        for extra in (["--vortex-exports", self.exports], ["--vortex-stamp", "20261101-100000"]):
            lo, err = self.read(*extra, "--plugins-txt", "x.txt")
            self.assertIn("works only with --vortex-profile", err)

    def test_modlist_with_a_plain_loadorder(self):
        base = self.deployed_set()
        lo = self.ok("--vortex-loadorder", base + "loadorder-backup-20261101-100000.json", "--vortex-modlist",
                     base + "modlist-backup-20261101-100000.json", "--data", self.data,
                     "--vortex-staging", self.staging)
        self.assertEqual([m["vortexId"] for m in lo._vortex_modlist], ["moda-1", "modb-2"])
        self.assertIsNone(getattr(lo, "_vortex_profile", None))
        lo, err = self.read("--vortex-modlist", base + "modlist-backup-20261101-100000.json")
        self.assertIn("works only with --vortex-loadorder", err)

    def test_same_findings_as_vortex_loadorder(self):
        """--vortex-profile reads the set's loadorder file exactly as --vortex-loadorder reads it."""
        base = self.deployed_set()
        a = self.ok("--vortex-profile", PROFILE, *self.common())
        b = self.ok("--vortex-loadorder", base + "loadorder-backup-20261101-100000.json", "--data", self.data,
                    "--vortex-staging", self.staging)
        self.assertEqual([(p.name, p.enabled, p.path, p.kind) for p in a.plugins],
                         [(p.name, p.enabled, p.path, p.kind) for p in b.plugins])
        self.assertEqual([f.text for f in inputs.findings(a)], [f.text for f in inputs.findings(b)])


class Deployed(Base):
    def test_deployed_profile(self):
        self.deployed_set()
        lo = self.ok("--vortex-profile", PROFILE, *self.common())
        vp = lo._vortex_profile
        self.assertIs(vp["deployed"], True)
        self.assertEqual((vp["extra_plugins"], vp["extra_mods"], vp["missing_plugins"]), ([], [], []))
        self.assertFalse(any("another profile" in f.text for f in inputs.findings(lo)))

    def test_a_creations_blueprintships_file_isnt_a_stray_plugin(self):
        # 0.4.2 (Round 4 C2): the game places every BlueprintShips- file itself, so a Creation's one in Data that the
        # load order doesn't list doesn't make the profile "not deployed"
        self.deployed_set()
        fixtures.plugin(os.path.join(self.data, "BlueprintShips-SFTA06.esm"))
        lo = self.ok("--vortex-profile", PROFILE, *self.common())
        vp = lo._vortex_profile
        self.assertEqual(vp["extra_plugins"], [])
        self.assertIs(vp["deployed"], True)

    def test_other_profile_deployed_gives_one_caution(self):
        self.other_set()
        lo = self.ok("--vortex-profile", PROFILE, *self.common())
        vp = lo._vortex_profile
        self.assertIs(vp["deployed"], False)
        self.assertEqual(vp["extra_plugins"], ["ModB.esp"])
        self.assertEqual(vp["missing_plugins"], ["ModC.esm", "modd.esm"])  # modd: no file, so the export's case
        fs = inputs.findings(lo)
        self.assertEqual([f.level for f in fs if "another profile" in f.text], ["caution"])
        self.assertFalse([f for f in fs if f.level == "problem"], [f.text for f in fs])  # no "not in Data" wall
        # 0.2.2: the caution names the skipped checks and both fixes
        c = next(f for f in fs if "another profile" in f.text)
        for words in ("order, patch, archive, loose-file, mod-rule, record and recommended-order checks were "
                      "skipped", "only the plugin names and the known clashes were checked"):
            self.assertIn(words, c.text)
        self.assertIn(f"Deploy the profile {PROFILE} in Vortex", c.fix)
        self.assertIn("pass --data with a folder that holds this profile's files", c.fix)
        # ModC points at its staging folder, and its header is read there (0.5.0)
        modc = next(p for p in lo.plugins if p.name == "ModC.esm")
        self.assertEqual(modc.path, os.path.join(self.staging, "modc-3", "ModC.esm"))
        self.assertEqual((modc.kind, modc.masters, modc.master), ("F", ["Starfield.esm"], True))
        sf = next(p for p in lo.plugins if p.name == "Starfield.esm")
        self.assertEqual(sf.kind, "F")

    def test_other_profile_caution_for_candidate(self):
        """Code review round 1, 2026-11-23: a candidate run got the check command's caution, which says the archive
        and loose-file checks were skipped, though candidate compares the build with the staging folders."""
        self.other_set()
        a = cli.candidate_parser().parse_args(["Build.zip", "--vortex-profile", PROFILE, *self.common()])
        lo, err = inputs.read(a, env=self.env, drives=[], registry=lambda: None)
        self.assertIsNone(err)
        c = next(f for f in inputs.findings(lo) if "another profile" in f.text)
        self.assertEqual(c.level, "caution")
        self.assertIn("the build is compared with this profile's mods in their staging folders", c.text)
        self.assertNotIn("checks were skipped", c.text)
        self.assertIn(f"Deploy the profile {PROFILE} in Vortex", c.fix)

    def test_other_profile_candidate_compares_its_creations_archives(self):
        """0.5.4: the archive of a Creation in Data is compared, the archives of the deployed profile's mods there
        aren't (ModB isn't in this profile, and ModA's staging folder has no archive), and the caution says so.
        README, Known limits: a mod's archive that loads with a Creation is read only from Data, so ModC's isn't
        compared here, and one that a mod of the deployed profile put there is (SFBGS901 - Main01.ba2, ModB's)."""
        fixtures.plugin(os.path.join(self.data, "SFBGS901.esm"), masters=["Starfield.esm"])
        for folder, plugin, path in ((self.data, "SFBGS901", "creation"), (self.data, "ModA", "moda"),
                                     (self.data, "ModB", "modb"),
                                     (os.path.join(self.staging, "modc-3"), "ModC", "modc")):
            fixtures.ba2(os.path.join(folder, plugin + " - Main.ba2"), {f"scripts\\{path}.pex": b"installed"})
        fixtures.ba2(os.path.join(self.staging, "modc-3", "SFBGS901 - Main01.ba2"), {"scripts\\limit.pex": b"installed"})
        fixtures.ba2(os.path.join(self.data, "SFBGS901 - Main01.ba2"), {"scripts\\other.pex": b"installed"})
        self.export_set("20261102-100000", [("Starfield.esm", True), ("SFBGS901.esm", True, None),
                                            ("ModA.esm", True, "moda-1"), ("ModC.esm", True, "modc-3")],
                        [("moda-1", True, ["ModA.esm"]), ("modc-3", True, ["ModC.esm"])])
        build = os.path.join(self.t, "Build-1.0.zip")
        with zipfile.ZipFile(build, "w") as zf:
            for path in ("creation", "moda", "modb", "modc", "limit", "other"):
                zf.writestr(f"scripts/{path}.pex", b"build")
        out = os.path.join(self.t, "out")
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stdout(io.StringIO()) as text, \
                mock.patch("sf_load_order.paths.shell_documents", return_value=os.path.join(self.t, "Documents")):
            code = cli.main(["candidate", build, "--vortex-profile", PROFILE, *self.common(), "--no-state",
                             "--depth", "light", "--out", out])
        self.assertEqual(code, 0, text.getvalue())
        with open(os.path.join(out, "report.json"), encoding="utf-8") as f:
            found = json.load(f)["findings"]
        self.assertEqual([(f["data"]["mod"], f["data"]["paths"]) for f in found if f["data"].get("kind") == "script"],
                         [("modc-3", ["scripts\\modc.pex"]), ("SFBGS901.esm", ["scripts\\creation.pex", "scripts\\other.pex"])])
        c = next(f["text"] for f in found if "another profile" in f["text"])
        self.assertIn("in their staging folders, and with the archives of its plugins that no mod ships (such as "
                      "Creations), not with anything else in Data,", c)

    def test_other_profile_shared_plugin_points_at_staging(self):
        """Code review 2026-11-23: a plugin both profiles have points at this profile's staging copy, not at
        Data (the deployed profile's copy, maybe another version), and its header is read there."""
        fixtures.plugin(os.path.join(self.staging, "moda-1", "ModA.esm"), masters=["Starfield.esm", "ModC.esm"])
        self.other_set()
        lo = self.ok("--vortex-profile", PROFILE, *self.common())
        moda = next(p for p in lo.plugins if p.name.lower() == "moda.esm")
        self.assertEqual(os.path.normcase(moda.path), os.path.normcase(os.path.join(self.staging, "moda-1",
                                                                                     "ModA.esm")))
        self.assertEqual((moda.kind, moda.masters), ("F", ["Starfield.esm", "ModC.esm"]))

    def test_other_profile_mods_follow_the_modlist(self):
        """Bug hunt 2026-11-23: with the staging folder known only from the deployment record (no --vortex-staging,
        no default), a profile that isn't deployed still reads its own plugins from staging, and its mods are the
        modlist's enabled ones, not the deployed profile's."""
        os.makedirs(os.path.join(self.staging, "modf-6", "textures"))
        with open(os.path.join(self.staging, "modf-6", "textures", "f.dds"), "wb") as f:
            f.write(b"F")
        self.export_set("20261102-100000", [("Starfield.esm", True), ("ModA.esm", True, "moda-1"),
                                            ("ModC.esm", True, "modc-3")],
                        [("moda-1", True, ["ModA.esm"]), ("modc-3", True, ["ModC.esm"]), ("modf-6", True, []),
                         ("modb-2", False, ["ModB.esp"])])
        with open(os.path.join(self.data, "vortex.deployment.starfield-data-folder.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"stagingPath": self.staging, "files": [
                {"relPath": "ModA.esm", "source": "moda-1"}, {"relPath": "ModB.esp", "source": "modb-2"},
                {"relPath": "textures\\e.dds", "source": "mode-5"}]}, f)
        fixtures.plugins_txt(paths.default_plugins_txt(self.env), [("ModA.esm", True), ("ModB.esp", True)])
        lo = self.ok("--vortex-profile", PROFILE, "--vortex-exports", self.exports, "--data", self.data)
        self.assertIs(lo._vortex_profile["deployed"], False)
        modc = next(p for p in lo.plugins if p.name == "ModC.esm")
        self.assertEqual(modc.path, os.path.join(self.staging, "modc-3", "ModC.esm"))
        on = {m.id: m.path for m in lo.mods if m.enabled}
        self.assertEqual(sorted(on), ["moda-1", "modc-3", "modf-6"])
        self.assertEqual(on["modf-6"], os.path.join(self.staging, "modf-6"))
        # the game's Plugins.txt is the deployed profile's, so its difference isn't reported
        self.assertIs(lo._vortex_profile["plugins_txt_matches"], False)
        fs = inputs.findings(lo)
        self.assertFalse(any("differs from the game's Plugins.txt" in f.text for f in fs))
        # 0.2.2 bug hunt: the record's mode-5 is the deployed profile's mod, so no note says it was added to this one
        self.assertFalse(any("added from Vortex's deployment record" in f.text for f in fs), [f.text for f in fs])

    def test_deployed_profile_keeps_the_added_from_the_record_note(self):
        """A deployed profile's mods with no plugin are still added from the record, with the note."""
        self.deployed_set()
        with open(os.path.join(self.data, "vortex.deployment.starfield-data-folder.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"stagingPath": self.staging, "files": [
                {"relPath": "ModA.esm", "source": "moda-1"}, {"relPath": "ModB.esp", "source": "modb-2"},
                {"relPath": "textures\\g.dds", "source": "modg-7"}]}, f)
        modlist(os.path.join(self.exports, f"vortex-starfield-{PROFILE}-modlist-backup-20261101-100000.json"),
                [("moda-1", True, ["ModA.esm"]), ("modb-2", True, ["ModB.esp"]), ("modg-7", True, [])])
        lo = self.ok("--vortex-profile", PROFILE, *self.common())
        self.assertIs(lo._vortex_profile["deployed"], True)
        self.assertTrue(any("added from Vortex's deployment record" in f.text for f in inputs.findings(lo)))

    def test_deployment_record_naming_a_mod_not_enabled(self):
        self.deployed_set()
        with open(os.path.join(self.data, "vortex.deployment.starfield-data-folder.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"stagingPath": self.staging, "files": [
                {"relPath": "ModA.esm", "source": "moda-1"}, {"relPath": "ModB.esp", "source": "modb-2"},
                {"relPath": "textures\\c.dds", "source": "modc-3"}]}, f)
        lo = self.ok("--vortex-profile", PROFILE, *self.common())
        self.assertIs(lo._vortex_profile["deployed"], False)
        self.assertEqual(lo._vortex_profile["extra_mods"], ["modc-3"])

    def test_plugins_txt_matches(self):
        self.deployed_set()
        live = paths.default_plugins_txt(self.env)
        fixtures.plugins_txt(live, [("ModA.esm", True), ("ModB.esp", True)])
        lo = self.ok("--vortex-profile", PROFILE, *self.common())
        self.assertIs(lo._vortex_profile["plugins_txt_matches"], True)
        fixtures.plugins_txt(live, [("ModA.esm", True), ("ModB.esp", False)])
        lo = self.ok("--vortex-profile", PROFILE, *self.common())
        self.assertIs(lo._vortex_profile["plugins_txt_matches"], False)
        self.assertTrue(any("differs from the game's Plugins.txt" in f.text for f in inputs.findings(lo)))

    def test_no_plugins_file_leaves_the_field_out(self):
        self.deployed_set(plugins=False)
        fixtures.plugins_txt(paths.default_plugins_txt(self.env), [("ModA.esm", True)])
        lo = self.ok("--vortex-profile", PROFILE, *self.common())
        self.assertNotIn("plugins_txt_matches", lo._vortex_profile)


class Run(Base):
    """The whole run: report.json gains vortex_profile, and records and patches are skipped when not deployed."""

    def run_tool(self, *argv):
        out = os.path.join(self.t, "out")
        a = args("--vortex-profile", PROFILE, *self.common(), "--depth", "light", "--no-state", "--quiet",
                 "--out", out, *argv)
        os.makedirs(out, exist_ok=True)  # main() makes it; this calls run()
        saved = inputs.read
        inputs.read = lambda a_, env=None, drives=None, registry=None: saved(a_, self.env, [], lambda: None)
        try:
            code, report = cli.run(a)
        finally:
            inputs.read = saved
        self.assertEqual(code, 0)
        self.assertIn("json", report.outputs, report.sections.get("report"))
        with open(report.outputs["json"], encoding="utf-8") as f:
            return report, json.load(f)

    def test_report_json_and_skips(self):
        self.other_set()
        report, d = self.run_tool("--depth", "medium")  # the last --depth wins
        self.assertEqual(d["vortex_profile"]["name"], PROFILE)
        self.assertIs(d["vortex_profile"]["deployed"], False)
        # 0.2.2: every check that reads the profile's files is skipped; inputs and clashes still run
        for s in ("order", "patches", "archives", "loose", "rules", "records", "recommend"):
            self.assertEqual(d["sections"][s]["status"], "skipped", s)
            self.assertIn("another profile", d["sections"][s]["why"])
        self.assertEqual(d["sections"]["inputs"]["status"], "done")
        self.assertEqual(d["sections"]["clashes"]["status"], "done")
        self.assertIn("another profile", d["patches"]["not_checked"])
        for k in ("order", "archives", "loose", "recommend"):
            self.assertNotIn(k, d.get("results") or {})
        self.assertFalse(d.get("rules"))
        self.assertIn("recommended", d)  # code review round 1: the docs say null, and so does report.json
        self.assertIsNone(d["recommended"])
        self.assertNotIn("vortex_json", d.get("outputs") or {})
        mods = [p for p in d["load_order"]["plugins"] if not p.get("official")]
        self.assertTrue(mods)
        self.assertEqual({p["name"]: p["kind"] for p in mods},  # modd.esm has no file to read
                         {"ModA.esm": "F", "ModC.esm": "F", "modd.esm": None})
        self.assertEqual([f["level"] for f in d["findings"] if "another profile" in f["text"]], ["caution"])

    def test_other_profile_known_clash_goes_by_the_header(self):
        """0.4.4 judged the game's order by the file name here: ModC.esp has the master flag, so the game loads it
        before the plain ModA.esp listed above it, and as a patch it doesn't settle their clash."""
        for mod, name, flags in (("moda-1", "ModA.esp", 0), ("modc-3", "ModC.esp", fixtures.FLAG_MASTER)):
            with open(fixtures.plugin(os.path.join(self.staging, mod, name)), "r+b") as f:
                f.seek(8)
                f.write(flags.to_bytes(4, "little"))
        self.export_set("20261102-100000", [("Starfield.esm", True), ("ModA.esp", True, "moda-1"),
                                            ("ModC.esp", True, "modc-3")],
                        [("moda-1", True, ["ModA.esp"]), ("modc-3", True, ["ModC.esp"])])
        cl = os.path.join(self.t, "clashes.json")
        with open(cl, "w", encoding="utf-8") as f:
            json.dump([{"plugins": ["ModA.esp"], "level": "problem", "note": "Same quests.",
                        "fixed_by": "ModC.esp"}], f)
        _report, d = self.run_tool("--clashes", cl)
        self.assertIs(d["vortex_profile"]["deployed"], False)
        f = [f for f in d["findings"] if "Same quests." in f["text"]][0]
        self.assertEqual(f["level"], "problem")
        self.assertIn("the game loads ModC.esp with the master plugins, before ModA.esp", f["fix"])

    def test_other_profile_loose_pairs_ignore_data(self):
        """Bug hunt 2026-11-23: when Data holds another profile, its loose copies don't say which of this profile's
        copies wins."""
        for mod, body in (("moda-1", b"A"), ("modc-3", b"C")):
            os.makedirs(os.path.join(self.staging, mod, "textures"))
            with open(os.path.join(self.staging, mod, "textures", "t.dds"), "wb") as f:
                f.write(body)
        os.makedirs(os.path.join(self.data, "textures"), exist_ok=True)
        with open(os.path.join(self.data, "textures", "t.dds"), "wb") as f:
            f.write(b"A")
        self.other_set()
        report, d = self.run_tool()
        # 0.2.2: the loose-file check is skipped, so no pair is judged from another profile's files
        self.assertEqual(d["sections"]["loose"]["status"], "skipped")
        self.assertFalse([f for f in d["findings"] if f["section"] in ("loose", "rules", "archives")])

    def test_other_profile_with_the_same_plugins_ignores_data(self):
        """Code review round 2: a profile that isn't deployed but has the same plugins in Data (it differs only by a
        mod with no plugin) still doesn't read Data's loose files as its own."""
        self.deployed_set()
        with open(os.path.join(self.data, "vortex.deployment.starfield-data-folder.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"stagingPath": self.staging, "files": [
                {"relPath": "ModA.esm", "source": "moda-1"}, {"relPath": "ModB.esp", "source": "modb-2"},
                {"relPath": "textures\\c.dds", "source": "modc-3"}]}, f)
        os.makedirs(os.path.join(self.data, "textures"), exist_ok=True)
        with open(os.path.join(self.data, "textures", "c.dds"), "wb") as f:
            f.write(b"C")
        report, d = self.run_tool()
        self.assertIs(d["vortex_profile"]["deployed"], False)
        self.assertEqual(d["sections"]["loose"]["status"], "skipped")
        self.assertNotIn("loose", d.get("results") or {})

    def test_deployed_runs_patches(self):
        self.deployed_set()
        report, d = self.run_tool()
        self.assertIs(d["vortex_profile"]["deployed"], True)
        self.assertNotEqual(d["sections"]["patches"]["status"], "skipped")


if __name__ == "__main__":
    unittest.main()
