"""Tests for `sf-load-order candidate <zip>...` (sf_load_order.candidate). Synthetic data only (tests.fixtures).

MO2 setup (all enabled):
  MasterMod  MasterMod.esm, meshes\\m.nif "master"
  OtherMod   OtherMod.esm, scripts\\shared.pex "x", meshes\\diff.nif "theirs", meshes\\same.nif "same",
             "OtherMod - Main.ba2" holding meshes\\arc.nif "theirs"
  OldBuild   Build.esm (the installed copy of the build), meshes\\diff.nif "old"
The build: Build-1.0.zip = Data\\Build.esm (master MasterMod.esm), Data\\scripts\\shared.pex "x", Data\\meshes\\diff.nif
"mine", Data\\meshes\\same.nif "same", Data\\meshes\\m.nif "over", Data\\scripts\\part.pex "p", Data\\readme.txt,
"Build - Main.ba2" holding meshes\\arc.nif "mine"; Build-Part-1.0.zip = BuildPart.esm and "BuildPart - Main.ba2"
holding scripts\\part.pex "p".
"""
import filecmp
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sf_load_order import candidate, cli, sfmodcheck  # noqa: E402
from tests import fixtures  # noqa: E402
from tests.test_vortex_deploy import record  # noqa: E402


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


def make_zip(path, members):
    """members: {name in the zip: bytes, or ("ba2", {path: bytes}), or ("plugin", masters)}."""
    tmp = path + ".parts"
    os.makedirs(tmp, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in members.items():
            if isinstance(content, tuple) and content[0] == "ba2":
                f = os.path.join(tmp, os.path.basename(name))
                fixtures.ba2(f, content[1])
                zf.write(f, name)
            elif isinstance(content, tuple) and content[0] == "plugin":
                f = os.path.join(tmp, os.path.basename(name))
                fixtures.plugin(f, masters=content[1])
                zf.write(f, name)
            else:
                zf.writestr(name, content)
    return path


class Setup(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.t = self._t.name
        self.data = os.path.join(self.t, "game", "Data")
        fixtures.plugin(os.path.join(self.data, "Starfield.esm"))
        self.mo2 = os.path.join(self.t, "mo2")
        fixtures.mo2(self.mo2, "Default", [
            ("MasterMod", True, {"MasterMod.esm": {}, "meshes\\m.nif": b"master"}),
            ("OtherMod", True, {"OtherMod.esm": {}, "scripts\\shared.pex": b"x", "meshes\\diff.nif": b"theirs",
                                "meshes\\same.nif": b"same"}),
            ("OldBuild", True, {"Build.esm": {"masters": ("MasterMod.esm",)}, "meshes\\diff.nif": b"old"}),
        ])
        fixtures.ba2(os.path.join(self.mo2, "mods", "OtherMod", "OtherMod - Main.ba2"), {"meshes\\arc.nif": b"theirs"})
        self.main = make_zip(os.path.join(self.t, "Build-1.0.zip"), {
            "Data/Build.esm": ("plugin", ("MasterMod.esm",)),
            "Data/scripts/shared.pex": b"x", "Data/meshes/diff.nif": b"mine", "Data/meshes/same.nif": b"same",
            "Data/meshes/m.nif": b"over", "Data/scripts/part.pex": b"p", "Data/readme.txt": b"r",
            "Data/Build - Main.ba2": ("ba2", {"meshes\\arc.nif": b"mine"})})
        self.part = make_zip(os.path.join(self.t, "Build-Part-1.0.zip"), {
            "BuildPart.esm": ("plugin", ("Build.esm",)),
            "BuildPart - Main.ba2": ("ba2", {"scripts\\part.pex": b"p"})})
        self.out = os.path.join(self.t, "out dir")

    def tearDown(self):
        self._t.cleanup()

    def run_candidate(self, *extra, zips=None):
        code, out, err = run_cli("candidate", *(zips or [self.main, self.part]), "--mo2", self.mo2, "--data",
                                 self.data, "--no-state", "--out", self.out, *extra)
        j = None
        if os.path.isfile(os.path.join(self.out, "report.json")):
            with open(os.path.join(self.out, "report.json"), encoding="utf-8") as f:
                j = json.load(f)
        return code, out, j

    def kinds(self, j):
        return {(f["level"], f["data"].get("kind"), f["data"].get("mod"), f["data"].get("where"))
                for f in j["findings"] if f["section"] == "candidate" and f["data"].get("kind")}


class Medium(Setup):
    def test_findings(self):
        code, out, j = self.run_candidate()
        self.assertEqual(code, 0, out)
        self.assertIn("RESULT:", out)
        k = self.kinds(j)
        self.assertIn(("problem", "script", "OtherMod", "loose"), k)        # identical script: still a problem
        self.assertIn(("problem", "differ", "OtherMod", "loose"), k)
        self.assertIn(("problem", "differ", "OtherMod", "archive"), k)      # archived copy differs
        self.assertIn(("note", "same", "OtherMod", "loose"), k)
        self.assertIn(("caution", "master-differ", "MasterMod", "loose"), k)
        self.assertNotIn(("problem", "differ", "MasterMod", "loose"), k)  # built on: never a problem

    def test_installed_copy_left_out(self):
        _code, _out, j = self.run_candidate()
        self.assertEqual(j["candidate"]["replaced"], ["OldBuild"])
        named = [f for f in j["findings"] if "OldBuild" in f["text"]]
        self.assertEqual(len(named), 1)  # only the note saying it was left out
        self.assertEqual(named[0]["level"], "note")
        self.assertIn("left out as this build's own older copy", named[0]["text"])

    def test_own_parts(self):
        _code, _out, j = self.run_candidate()
        own = [f for f in j["findings"] if "more than one part of this build" in f["text"]]
        self.assertEqual(len(own), 1)
        self.assertEqual(own[0]["level"], "problem")
        self.assertEqual(own[0]["data"]["paths"], ["scripts\\part.pex"])

    def test_report_shape(self):
        _code, _out, j = self.run_candidate()
        self.assertEqual(set(j["sections"]), {"inputs", "candidate"})
        c = j["candidate"]
        self.assertEqual(c["plugins"], ["Build.esm", "BuildPart.esm"])
        self.assertEqual(c["depth"], "medium")
        self.assertEqual(c["masters"], ["mastermod.esm"])
        self.assertGreater(c["shared"], 0)
        self.assertEqual(c["findings"]["problem"], sum(1 for f in j["findings"] if f["level"] == "problem"
                                                       and f["section"] == "candidate"))
        with open(os.path.join(self.out, "report.txt"), encoding="utf-8") as f:
            txt = f.read()
        self.assertIn("The new build against the installed mods", txt)
        self.assertNotIn("Suggested order", txt)
        self.assertNotIn("Record conflicts", txt)

    def test_archives_copied_to_numbered_names(self):
        self.run_candidate()
        work = os.path.join(self.out, "work", "candidate")
        self.assertTrue(os.path.isfile(os.path.join(work, "0.ba2")))
        self.assertTrue(os.path.isfile(os.path.join(work, "1.ba2")))
        self.assertFalse(os.path.exists(os.path.join(work, "Build - Main.ba2")))

    def test_strict(self):
        code, _out, _j = self.run_candidate("--strict")
        self.assertEqual(code, 1)

    def test_loose_part_installed_copy_left_out(self):
        # a build part with no plugin: its installed older version is found by the zip's name without the version
        mo2 = os.path.join(self.t, "mo2b")
        fixtures.mo2(mo2, "Default", [
            ("Build-Loose-0.9", True, {"scripts\\loose.pex": b"old", "meshes\\l.nif": b"old"}),
            ("OtherMod", True, {"OtherMod.esm": {}, "scripts\\shared.pex": b"x"})])
        z = make_zip(os.path.join(self.t, "Build-Loose-1.0.zip"), {"scripts/loose.pex": b"new",
                                                                    "meshes/l.nif": b"new"})
        code, out, _err = run_cli("candidate", z, "--mo2", mo2, "--data", self.data, "--no-state", "--out", self.out)
        self.assertEqual(code, 0, out)
        with open(os.path.join(self.out, "report.json"), encoding="utf-8") as f:
            j = json.load(f)
        self.assertEqual(j["candidate"]["replaced"], ["Build-Loose-0.9"])
        self.assertEqual(j["candidate"]["findings"]["problem"], 0)

    def test_wrapper_folder_read_as_data(self):
        z = make_zip(os.path.join(self.t, "Wrapped-1.0.zip"), {"Wrapped/Wrapped.esm": ("plugin", ()),
                                                                "Wrapped/scripts/shared.pex": b"x"})
        _code, _out, j = self.run_candidate(zips=[z])
        self.assertEqual(j["candidate"]["plugins"], ["Wrapped.esm"])
        self.assertIn(("problem", "script", "OtherMod", "loose"), self.kinds(j))

    def test_one_zip_loose_and_archived_is_one_part(self):
        z = make_zip(os.path.join(self.t, "Solo-1.0.zip"), {
            "Solo.esm": ("plugin", ()), "scripts/solo.pex": b"s",
            "Solo - Main.ba2": ("ba2", {"scripts\\solo.pex": b"s"})})
        _code, _out, j = self.run_candidate(zips=[z])
        self.assertFalse([f for f in j["findings"] if "more than one part of this build" in f["text"]])

    def test_no_clash_is_clean(self):
        z = make_zip(os.path.join(self.t, "Clean-1.0.zip"), {"Clean.esm": ("plugin", ()),
                                                              "meshes/clean.nif": b"c"})
        code, out, j = self.run_candidate("--strict", zips=[z])
        self.assertEqual(code, 0, out)
        self.assertEqual(j["candidate"]["shared"], 0)
        self.assertEqual(j["candidate"]["findings"]["problem"], 0)


class Light(Setup):
    def test_names_only(self):
        _code, _out, j = self.run_candidate("--depth", "light")
        k = self.kinds(j)
        self.assertIn(("problem", "script", "OtherMod", "loose"), k)
        self.assertIn(("caution", "light", "OtherMod", "loose"), k)
        self.assertNotIn(("note", "same", "OtherMod", "loose"), k)
        self.assertFalse(any(x[1] == "differ" for x in k))


class SevenZip(Setup):
    """A .7z or .rar is read through 7-Zip; the tests stand in a fake 7-Zip run for it (a real one is tried too)."""

    def fake(self, members, listed=None, fail=None):
        """members {name: bytes} are what 'x' writes; listed is what 'l' prints (default: the members)."""
        calls = []

        def run7z(exe, args):
            calls.append(args)
            r = mock.Mock(returncode=0, stdout="", stderr="")
            if fail == args[0]:
                r.returncode = 2
                r.stderr = "ERROR: Wrong password"
            elif args[0] == "l":
                r.stdout = "".join(f"Path = {n}\nSize = 1\n\n" for n in (listed if listed is not None else members))
            else:
                dest = [a for a in args if a.startswith("-o")][0][2:]
                for n, data in members.items():
                    f = os.path.join(dest, *n.replace("\\", "/").split("/"))
                    os.makedirs(os.path.dirname(f), exist_ok=True)
                    with open(f, "wb") as fh:
                        fh.write(data)
            return r
        return calls, mock.patch.object(candidate, "_run_7z", run7z), \
            mock.patch.object(candidate, "find_7z", lambda: "7z.exe")

    def members_of(self, zpath):
        with zipfile.ZipFile(zpath) as zf:
            return {i.filename: zf.read(i) for i in zf.infolist() if not i.is_dir()}

    def kinds_of(self, zips):
        return self.kinds(self.run_candidate("--depth", "light", zips=zips)[2])

    def test_7z_gives_the_zip_findings(self):
        want = self.kinds_of([self.main])
        sz = os.path.join(self.t, "Build-1.0.7z")
        with open(sz, "wb") as f:
            f.write(b"7z\xbc\xaf")
        calls, a, b = self.fake(self.members_of(self.main))
        with a, b:
            code, out, j = self.run_candidate("--depth", "light", zips=[sz])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.kinds(j), want)
        self.assertTrue(want)
        self.assertEqual(j["candidate"]["zips"][0]["format"], "7z")
        self.assertTrue(j["candidate"]["zips"][0]["path"].endswith("Build-1.0.7z"))
        self.assertEqual([c[0] for c in calls], ["l", "x"])
        self.assertIn("-p", calls[1])

    def test_zip_format_key(self):
        _c, _o, j = self.run_candidate("--depth", "light")
        self.assertEqual({z["format"] for z in j["candidate"]["zips"]}, {"zip"})

    def test_rar_format(self):
        rar = os.path.join(self.t, "Build-1.0.rar")
        with open(rar, "wb") as f:
            f.write(b"Rar!")
        _calls, a, b = self.fake(self.members_of(self.main))
        with a, b:
            code, _out, j = self.run_candidate("--depth", "light", zips=[rar])
        self.assertEqual(code, 0)
        self.assertEqual(j["candidate"]["zips"][0]["format"], "rar")

    def test_no_7zip(self):
        sz = os.path.join(self.t, "Mod.7z")
        with open(sz, "wb") as f:
            f.write(b"7z\xbc\xaf")
        with mock.patch.object(candidate, "find_7z", lambda: None):
            code, out, _j = self.run_candidate(zips=[sz])
        self.assertEqual(code, 2)
        self.assertIn("needs 7-Zip", out)
        self.assertIn("https://www.7-zip.org", out)

    def test_unsafe_member_refused(self):
        sz = os.path.join(self.t, "Mod.7z")
        with open(sz, "wb") as f:
            f.write(b"7z\xbc\xaf")
        calls, a, b = self.fake({"a.txt": b"x"}, listed=["Data/ok.esm", "../evil.dll"])
        with a, b:
            code, out, _j = self.run_candidate(zips=[sz])
        self.assertEqual(code, 2)
        self.assertIn("unsafe path", out)
        self.assertEqual([c[0] for c in calls], ["l"])  # nothing was unpacked

    def test_failed_unpack(self):
        sz = os.path.join(self.t, "Mod.7z")
        with open(sz, "wb") as f:
            f.write(b"7z\xbc\xaf")
        _calls, a, b = self.fake({"a.txt": b"x"}, fail="x")
        with a, b:
            code, out, _j = self.run_candidate(zips=[sz])
        self.assertEqual(code, 2)
        self.assertIn("couldn't unpack Mod.7z: ERROR: Wrong password", out)

    def test_old_timestamp_repacks(self):
        """A file dated before 1980 (7-Zip keeps the archive's date) is repacked, not a traceback."""
        sz = os.path.join(self.t, "Build-1.0.7z")
        with open(sz, "wb") as f:
            f.write(b"7z\xbc\xaf")
        _calls, a, b = self.fake(self.members_of(self.main))
        with a, b:
            fake_x = candidate._run_7z

            def dated(exe, args):
                r = fake_x(exe, args)
                if args[0] == "x":
                    dest = [x for x in args if x.startswith("-o")][0][2:]
                    for folder, _d, files in os.walk(dest):
                        for fn in files:
                            os.utime(os.path.join(folder, fn), (0, 0))
                return r
            with mock.patch.object(candidate, "_run_7z", dated):
                code, out, j = self.run_candidate("--depth", "light", zips=[sz])
        self.assertEqual(code, 0, out)
        self.assertEqual(j["sections"]["candidate"]["status"], "done", j["sections"]["candidate"])
        self.assertEqual(j["candidate"]["zips"][0]["format"], "7z")

    def test_repack_error_is_a_clear_refusal(self):
        sz = os.path.join(self.t, "Mod.7z")
        with open(sz, "wb") as f:
            f.write(b"7z\xbc\xaf")
        _calls, a, b = self.fake({"a.txt": b"x"})
        with a, b, mock.patch.object(candidate.zipfile.ZipFile, "write", side_effect=FileNotFoundError("too long")):
            code, out, _j = self.run_candidate(zips=[sz])
        self.assertEqual(code, 2)
        self.assertIn("couldn't be read back", out)
        self.assertIn("shorter --out folder", out)

    def test_unsafe_member_names(self):
        for bad in ("../x", "a/../x", "/x", "C:/x", "a\\..\\x"):
            self.assertTrue(candidate._unsafe_member(bad), bad)
        for ok in ("x", "Data/a..b.esm", "Data\\x.esm"):
            self.assertFalse(candidate._unsafe_member(ok), ok)

    @unittest.skipUnless(candidate.find_7z(), "7-Zip isn't installed")
    def test_real_7zip(self):
        import subprocess
        exe = candidate.find_7z()
        src = os.path.join(self.t, "srcfiles")
        with zipfile.ZipFile(self.main) as zf:
            zf.extractall(src)
        sz = os.path.join(self.t, "Build-1.0.7z")
        subprocess.run([exe, "a", sz, os.path.join(src, "*")], check=True, capture_output=True)
        self.assertEqual(self.kinds_of([sz]), self.kinds_of([self.main]))


class BadZips(Setup):
    def test_missing_zip(self):
        code, out, _j = self.run_candidate(zips=[os.path.join(self.t, "nope.zip")])
        self.assertEqual(code, 2)
        self.assertIn("doesn't exist", out)

    def test_not_a_zip(self):
        p = os.path.join(self.t, "fake.zip")
        with open(p, "wb") as f:
            f.write(b"not a zip")
        code, out, _j = self.run_candidate(zips=[p])
        self.assertEqual(code, 2)
        self.assertIn("isn't a readable .zip", out)

    def test_traversal_names_write_nothing_outside(self):
        z = os.path.join(self.t, "Evil-1.0.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("../../escaped.esm", b"x")
            zf.writestr("../escaped - Main.ba2", b"x")
            zf.writestr("Evil.esm", b"TES4")
        code, _out, _j = self.run_candidate(zips=[z])
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(os.path.join(self.t, "escaped.esm")))
        self.assertFalse(os.path.exists(os.path.join(self.out, "escaped - Main.ba2")))
        self.assertFalse(os.path.exists(os.path.join(self.out, "work", "escaped.esm")))

    def test_same_archive_name_in_two_zips(self):
        """Code review round 2: two zips shipping one archive name is a problem, not an idle archive."""
        z1 = make_zip(os.path.join(self.t, "Dup-1.0.zip"), {"Dup.esm": ("plugin", ()),
                                                            "Dup - Main.ba2": ("ba2", {"meshes\\a.nif": b"1"})})
        z2 = make_zip(os.path.join(self.t, "Dup-Old-0.9.zip"), {"Dup - Main.ba2": ("ba2", {"meshes\\a.nif": b"2"})})
        _code, _out, j = self.run_candidate(zips=[z1, z2])
        texts = {(f["level"], f["text"]) for f in j["findings"]}
        self.assertTrue(any(lv == "problem" and "1 archive name(s) are in more than one zip" in t for lv, t in texts))
        self.assertFalse(any("don't load with any of its plugins" in t for _lv, t in texts))

    def test_fomod_caution(self):
        z = make_zip(os.path.join(self.t, "Fomod-1.0.zip"), {"fomod/ModuleConfig.xml": b"<config/>",
                                                              "Fomod.esm": ("plugin", ())})
        _code, _out, j = self.run_candidate(zips=[z])
        self.assertTrue(any("installer (fomod)" in f["text"] and f["level"] == "caution" for f in j["findings"]))

    def test_fomod_option_folders_not_claimed_checked(self):
        z = make_zip(os.path.join(self.t, "Opt-1.0.zip"), {"fomod/ModuleConfig.xml": b"<config/>",
                                                           "Core/Opt.esm": ("plugin", ()),
                                                           "Core/Scripts/shared.pex": b"pex"})
        _code, _out, j = self.run_candidate(zips=[z])
        texts = [f["text"] for f in j["findings"] if "installer (fomod)" in f["text"]]
        self.assertEqual(len(texts), 1)
        self.assertIn("the 2 file(s) in its option folders weren't compared", texts[0])
        self.assertNotIn("every file in it was checked", texts[0])
        self.assertEqual(j["candidate"]["zips"][0]["not_compared"], 2)


class ManagedCreations(unittest.TestCase):
    """0.5.3 missed these without a word: with MO2 or Vortex, the archives of enabled plugins no enabled mod ships
    (such as Creations) are compared too, from Data and from the Creations folder in Documents."""

    def run_build(self, t, data, source, masters=("Starfield.esm",)):
        z = make_zip(os.path.join(t, "Build-1.0.zip"), {"Build.esm": ("plugin", masters),
                                                        "scripts/data.pex": b"build", "scripts/docs.pex": b"build",
                                                        "scripts/off.pex": b"build", "scripts/mod.pex": b"build"})
        out = os.path.join(t, "out")
        with mock.patch("sf_load_order.paths.shell_documents", return_value=os.path.join(t, "Documents")):
            code, text, _e = run_cli("candidate", z, *source, "--data", data, "--no-state", "--depth", "light",
                                     "--out", out)
        self.assertEqual(code, 0, text)
        with open(os.path.join(out, "report.json"), encoding="utf-8") as f:
            return [(f["data"]["mod"], f["data"]["count"], f["data"]["paths"])
                    for f in json.load(f)["findings"] if f["data"].get("kind") == "script"]

    def game(self, t):
        data, _ = fixtures.game(os.path.join(t, "game"), {"SFBGS901.esm": {}, "SFBGS903.esm": {}, "ModA.esm": {}})
        docs = os.path.join(t, "Documents", "My Games", "Starfield", "Data")
        fixtures.plugin(os.path.join(docs, "SFBGS902.esm"))
        for folder, plugin, path in ((data, "SFBGS901", "data"), (docs, "SFBGS902", "docs"),
                                     (data, "SFBGS903", "off"), (data, "ModA", "mod")):  # ModA: the deployed copy
            fixtures.ba2(os.path.join(folder, plugin + " - Main.ba2"), {f"scripts\\{path}.pex": b"installed"})
        return data

    WANT = [("ModA", 1, ["scripts\\mod.pex"]), ("SFBGS901.esm", 1, ["scripts\\data.pex"]),
            ("SFBGS902.esm", 1, ["scripts\\docs.pex"])]
    ON = [("SFBGS901.esm", True), ("SFBGS902.esm", True), ("SFBGS903.esm", False), ("ModA.esm", True)]

    def test_mo2(self):
        with tempfile.TemporaryDirectory() as t:
            data = self.game(t)
            inst = fixtures.mo2(os.path.join(t, "mo2"), "Default", [("ModA", True, {"ModA.esm": {}})])
            fixtures.ba2(os.path.join(inst, "mods", "ModA", "ModA - Main.ba2"), {"scripts\\mod.pex": b"installed"})
            prof = os.path.join(inst, "profiles", "Default")
            fixtures.plugins_txt(os.path.join(prof, "plugins.txt"), self.ON)
            with open(os.path.join(prof, "loadorder.txt"), "w", encoding="utf-8") as f:
                f.write("".join(n + "\n" for n, _on in self.ON))
            self.assertEqual(self.run_build(t, data, ["--mo2", inst]), self.WANT)

    def test_vortex(self):
        with tempfile.TemporaryDirectory() as t:
            data = self.game(t)
            staging = os.path.join(t, "Staging")
            fixtures.plugin(os.path.join(staging, "ModA", "ModA.esm"))
            fixtures.ba2(os.path.join(staging, "ModA", "ModA - Main.ba2"), {"scripts\\mod.pex": b"installed"})
            entries = [("Starfield.esm", True)] + [(n, on, "ModA" if n == "ModA.esm" else None)
                                                    for n, on in self.ON]
            lof = fixtures.vortex_loadorder(os.path.join(t, "lo.json"), entries)
            got = self.run_build(t, data, ["--vortex-loadorder", lof, "--vortex-staging", staging])
            self.assertEqual(got, self.WANT)

    def test_the_builds_older_plugin_put_into_data_by_hand(self):
        """It is the older copy of the build, not a conflict with it."""
        with tempfile.TemporaryDirectory() as t:
            data = self.game(t)
            fixtures.plugin(os.path.join(data, "Build.esm"))
            fixtures.ba2(os.path.join(data, "Build - Main.ba2"), {"scripts\\data.pex": b"older"})
            inst = fixtures.mo2(os.path.join(t, "mo2"), "Default", [("ModA", True, {"ModA.esm": {}})])
            prof = os.path.join(inst, "profiles", "Default")
            on = [("SFBGS901.esm", True), ("Build.esm", True), ("ModA.esm", True)]
            fixtures.plugins_txt(os.path.join(prof, "plugins.txt"), on)
            with open(os.path.join(prof, "loadorder.txt"), "w", encoding="utf-8") as f:
                f.write("".join(n + "\n" for n, _on in on))
            # ModA's folder has no archive, so the game loads the one in Data
            self.assertEqual(self.run_build(t, data, ["--mo2", inst]),
                             [("ModA.esm", 1, ["scripts\\mod.pex"]), ("SFBGS901.esm", 1, ["scripts\\data.pex"])])
            with open(os.path.join(t, "out", "report.json"), encoding="utf-8") as f:
                j = json.load(f)
            self.assertEqual(j["candidate"]["replaced"], ["Build.esm"])
            self.assertEqual(j["candidate"]["mods_checked"], 2)  # ModA and the Creation

    def test_mo2_mod_that_replaces_a_creations_archive(self):
        """MO2 lays the mods' folders over the game's, so a mod with no plugin of its own can replace a Creation's
        archive or add one: the build is compared with what the game loads, not with the copy that is hidden."""
        with tempfile.TemporaryDirectory() as t:
            data = self.game(t)
            inst = fixtures.mo2(os.path.join(t, "mo2"), "Default", [
                ("Low", True, {}), ("High", True, {}), ("Off", False, {}), ("Build-0.9", True, {})])
            for mod, archive, path in (("Low", "SFBGS901 - Main", "data"), ("High", "SFBGS901 - Main", "mod"),
                                       ("High", "SFBGS901 - Main01", "docs"), ("Off", "SFBGS901 - Main02", "off"),
                                       ("Build-0.9", "SFBGS901 - Main", "off")):  # the last: the build's older copy
                fixtures.ba2(os.path.join(inst, "mods", mod, archive + ".ba2"), {f"scripts\\{path}.pex": b"installed"})
            prof = os.path.join(inst, "profiles", "Default")
            fixtures.plugins_txt(os.path.join(prof, "plugins.txt"), [("SFBGS901.esm", True)])
            with open(os.path.join(prof, "loadorder.txt"), "w", encoding="utf-8") as f:
                f.write("SFBGS901.esm\n")
            self.assertEqual(self.run_build(t, data, ["--mo2", inst]),
                             [("High", 2, ["scripts\\docs.pex", "scripts\\mod.pex"])])

    def split(self, t, mods):
        """ShipPack.esm in one mod's folder, and its archives in the folders of mods that have no plugin."""
        fixtures.plugin(os.path.join(mods, "ShipPack", "ShipPack.esm"))
        for mod, archive, path in (("ShipPack", "ShipPack - Main", "data"), ("Files", "ShipPack - Main01", "docs"),
                                   ("Off", "ShipPack - Main02", "off"), ("Files", "NotOn - Main", "mod")):
            fixtures.ba2(os.path.join(mods, mod, archive + ".ba2"), {f"scripts\\{path}.pex": b"installed"})

    SPLIT = [("Files", 1, ["scripts\\docs.pex"]), ("ShipPack", 1, ["scripts\\data.pex"])]

    def test_mo2_archive_in_another_mods_folder_than_its_plugin(self):
        """0.5.3 missed it without a word: the game loads an archive with its plugin, whichever mods hold the two."""
        with tempfile.TemporaryDirectory() as t:
            data, _ = fixtures.game(os.path.join(t, "game"), {})
            inst = fixtures.mo2(os.path.join(t, "mo2"), "Default", [
                ("ShipPack", True, {"ShipPack.esm": {}}), ("Files", True, {}), ("Off", False, {})])
            self.split(t, os.path.join(inst, "mods"))
            self.assertEqual(self.run_build(t, data, ["--mo2", inst]), self.SPLIT)
            # a build with ShipPack.esm as its master is built on both of them
            self.assertEqual(self.run_build(t, data, ["--mo2", inst], ("Starfield.esm", "ShipPack.esm")), [])

    def test_vortex_archive_in_another_mods_folder_than_its_plugin(self):
        """Vortex's deployment record in Data names the mods that have no plugin."""
        with tempfile.TemporaryDirectory() as t:
            data, _ = fixtures.game(os.path.join(t, "game"), {"ShipPack.esm": {}})
            staging = os.path.join(t, "Staging")
            self.split(t, staging)
            record(data, staging, [("ShipPack.esm", "ShipPack"), ("ShipPack - Main.ba2", "ShipPack"),
                                   ("ShipPack - Main01.ba2", "Files")])
            lof = fixtures.vortex_loadorder(os.path.join(t, "lo.json"),
                                            [("Starfield.esm", True), ("ShipPack.esm", True, "ShipPack")])
            self.assertEqual(self.run_build(t, data, ["--vortex-loadorder", lof, "--vortex-staging", staging]),
                             self.SPLIT)

    def mo2_order(self, t, mods, archives, on):
        """An MO2 instance with these mods (lowest priority first), {(mod, archive): script name} and plugin order."""
        inst = fixtures.mo2(os.path.join(t, "mo2"), "Default", mods)
        for (mod, archive), path in archives.items():
            fixtures.ba2(os.path.join(inst, "mods", mod, archive + ".ba2"), {f"scripts\\{path}.pex": b"installed"})
        prof = os.path.join(inst, "profiles", "Default")
        fixtures.plugins_txt(os.path.join(prof, "plugins.txt"), [(n, True) for n in on])
        with open(os.path.join(prof, "loadorder.txt"), "w", encoding="utf-8") as f:
            f.write("".join(n + "\n" for n in on))
        return inst

    def test_mo2_archive_hidden_by_a_mod_of_higher_priority(self):
        """MO2 gives the game one copy of each archive name, so the build is compared with that one only."""
        for order, want in ((("Files", "ShipPack"), [("ShipPack", 1, ["scripts\\data.pex"])]),
                            (("ShipPack", "Files"), [("Files", 1, ["scripts\\docs.pex"])])):
            with self.subTest(order), tempfile.TemporaryDirectory() as t:
                data, _ = fixtures.game(os.path.join(t, "game"), {})
                inst = self.mo2_order(t, [(m, True, {"ShipPack.esm": {}} if m == "ShipPack" else {}) for m in order],
                                      {("ShipPack", "ShipPack - Main"): "data", ("Files", "ShipPack - Main"): "docs"},
                                      ["ShipPack.esm"])
                self.assertEqual(self.run_build(t, data, ["--mo2", inst]), want)

    def test_mo2_build_on_a_mod_that_also_replaces_a_creations_archive(self):
        """The build has the mod's own plugin as a master, so it is built on that mod: no problem."""
        with tempfile.TemporaryDirectory() as t:
            data = self.game(t)
            inst = self.mo2_order(t, [("ModA", True, {"ModA.esm": {}})], {("ModA", "SFBGS901 - Main"): "mod"},
                                  ["SFBGS901.esm", "ModA.esm"])
            self.assertEqual(self.run_build(t, data, ["--mo2", inst], ("Starfield.esm", "ModA.esm")), [])

    def test_mo2_mod_with_only_a_creations_plugin(self):
        """A cleaned copy of a Creation's plugin: the game still loads the Creation's archive from Data."""
        with tempfile.TemporaryDirectory() as t:
            data = self.game(t)
            inst = self.mo2_order(t, [("Cleaned", True, {"SFBGS901.esm": {}})], {}, ["SFBGS901.esm"])
            self.assertEqual(self.run_build(t, data, ["--mo2", inst]), [("SFBGS901.esm", 1, ["scripts\\data.pex"])])

    def test_mo2_started_from_mo2_with_another_plugin_in_the_older_copy(self):
        """Started from MO2, Data also shows the mods' own files. The older copy's other plugin (one that this build no
        longer has, say) goes away with it, so its archive there isn't a conflict with the build."""
        with tempfile.TemporaryDirectory() as t:
            data = self.game(t)
            inst = self.mo2_order(t, [("OldBuild", True, {"Build.esm": {}, "BuildAddon.esm": {}}),
                                      ("ModA", True, {"ModA.esm": {}})],
                                  {("OldBuild", "BuildAddon - Main"): "data", ("ModA", "ModA - Main"): "mod"},
                                  ["Build.esm", "BuildAddon.esm", "ModA.esm"])
            for mod in ("OldBuild", "ModA"):
                shutil.copytree(os.path.join(inst, "mods", mod), data, dirs_exist_ok=True)
            self.assertEqual(self.run_build(t, data, ["--mo2", inst]), [("ModA", 1, ["scripts\\mod.pex"])])

    def test_mod_that_holds_an_archive_of_the_build(self):
        """That archive isn't compared (it loads with the build's plugin), but the mod's other files are, and the mod
        isn't left out as the build's older copy: it can be another author's, or MO2's Overwrite folder."""
        with tempfile.TemporaryDirectory() as t:
            data, _ = fixtures.game(os.path.join(t, "game"), {"Build.esm": {}})
            archives = {("OldBuild", "Build - Main"): "data", ("Its textures", "Build - Main01"): "docs"}
            inst = self.mo2_order(t, [("OldBuild", True, {"Build.esm": {}}), ("Its textures", True, {})], archives,
                                  ["Build.esm"])
            staging = os.path.join(inst, "mods")
            os.makedirs(os.path.join(staging, "Its textures", "scripts"))
            with open(os.path.join(staging, "Its textures", "scripts", "off.pex"), "wb") as f:
                f.write(b"installed")
            record(data, staging, [("Build.esm", "OldBuild"), ("Build - Main.ba2", "OldBuild"),
                                   ("Build - Main01.ba2", "Its textures"), ("scripts\\off.pex", "Its textures")])
            lof = fixtures.vortex_loadorder(os.path.join(t, "lo.json"),
                                            [("Starfield.esm", True), ("Build.esm", True, "OldBuild")])
            for source in (["--mo2", inst], ["--vortex-loadorder", lof, "--vortex-staging", staging]):
                with self.subTest(source[0]):
                    self.assertEqual(self.run_build(t, data, source), [("Its textures", 1, ["scripts\\off.pex"])])
                    with open(os.path.join(t, "out", "report.json"), encoding="utf-8") as f:
                        self.assertEqual(json.load(f)["candidate"]["replaced"], ["OldBuild"])

    def test_known_limit_archive_that_loads_with_a_master_of_the_build(self):
        """README, Known limits: the mod counts as the plugin its archive loads with, so a build that has that plugin
        as a master gets a note or a caution about the mod, not a problem."""
        with tempfile.TemporaryDirectory() as t:
            data, _ = fixtures.game(os.path.join(t, "game"), {})
            inst = self.mo2_order(t, [("ShipPack", True, {"ShipPack.esm": {}}), ("Files", True, {})],
                                  {("ShipPack", "ShipPack - Main"): "other", ("Files", "ShipPack - Main01"): "data"},
                                  ["ShipPack.esm"])
            self.assertEqual(self.run_build(t, data, ["--mo2", inst], ("Starfield.esm", "ShipPack.esm")), [])
            with open(os.path.join(t, "out", "report.json"), encoding="utf-8") as f:
                self.assertIn(("Files", "master"), [(x["data"].get("mod"), x["data"].get("kind"))
                                                    for x in json.load(f)["findings"]])

    def test_known_limit_archive_with_an_official_files_name(self):
        """README, Known limits: a mod's replacement for one of the game's own archives isn't compared."""
        with tempfile.TemporaryDirectory() as t:
            data = self.game(t)
            inst = self.mo2_order(t, [("HD", True, {})], {("HD", "Starfield - Main"): "mod"}, ["SFBGS901.esm"])
            self.assertEqual(self.run_build(t, data, ["--mo2", inst]), [("SFBGS901.esm", 1, ["scripts\\data.pex"])])

    def test_known_limits_of_a_mod_that_replaces_a_creations_archive(self):
        """README, Known limits: with MO2 the mod counts as the Creation it replaces an archive of (a caution, not a
        problem, for a build on that Creation), and with Vortex its archive in Data goes by the Creation's name, also
        when the mod is the build's older copy. The last goes for MO2 too when it started sf-load-order."""
        with tempfile.TemporaryDirectory() as t:
            data = self.game(t)
            inst = fixtures.mo2(os.path.join(t, "mo2"), "Default", [("High", True, {})])
            fixtures.ba2(os.path.join(inst, "mods", "High", "SFBGS901 - Main.ba2"), {"scripts\\mod.pex": b"installed"})
            prof = os.path.join(inst, "profiles", "Default")
            fixtures.plugins_txt(os.path.join(prof, "plugins.txt"), [("SFBGS901.esm", True)])
            with open(os.path.join(prof, "loadorder.txt"), "w", encoding="utf-8") as f:
                f.write("SFBGS901.esm\n")
            self.assertEqual(self.run_build(t, data, ["--mo2", inst], ("Starfield.esm", "SFBGS901.esm")), [])
            with open(os.path.join(t, "out", "report.json"), encoding="utf-8") as f:
                self.assertIn(("High", "master"), [(x["data"].get("mod"), x["data"].get("kind"))
                                                   for x in json.load(f)["findings"]])
            staging = os.path.join(t, "Staging")
            for folder in (data, os.path.join(staging, "Build-0.9")):
                fixtures.ba2(os.path.join(folder, "SFBGS901 - Main.ba2"), {"scripts\\data.pex": b"older"})
            older = self.mo2_order(os.path.join(t, "2"), [("Build-0.9", True, {})],
                                   {("Build-0.9", "SFBGS901 - Main"): "data"}, ["SFBGS901.esm"])
            self.assertEqual(self.run_build(t, data, ["--mo2", older]), [("SFBGS901.esm", 1, ["scripts\\data.pex"])])
            record(data, staging, [("SFBGS901 - Main.ba2", "Build-0.9")])
            lof = fixtures.vortex_loadorder(os.path.join(t, "lo.json"),
                                            [("Starfield.esm", True), ("SFBGS901.esm", True, None)])
            self.assertEqual(self.run_build(t, data, ["--vortex-loadorder", lof, "--vortex-staging", staging]),
                             [("SFBGS901.esm", 1, ["scripts\\data.pex"])])
            with open(os.path.join(t, "out", "report.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["candidate"]["replaced"], ["Build-0.9"])


class PluginsTxt(unittest.TestCase):
    def test_data_loose_files(self):
        with tempfile.TemporaryDirectory() as t:
            data, ptxt = fixtures.game(os.path.join(t, "game"), {"Other.esm": {}})
            os.makedirs(os.path.join(data, "meshes"))
            with open(os.path.join(data, "meshes", "x.nif"), "wb") as f:
                f.write(b"data copy")
            z = make_zip(os.path.join(t, "New-1.0.zip"), {"New.esm": ("plugin", ()), "meshes/x.nif": b"new copy"})
            out = os.path.join(t, "out")
            code, text, _e = run_cli("candidate", z, "--plugins-txt", ptxt, "--data", data, "--no-state",
                                     "--out", out)
            self.assertEqual(code, 0, text)
            with open(os.path.join(out, "report.json"), encoding="utf-8") as f:
                j = json.load(f)
            self.assertTrue(any(f["data"].get("kind") == "differ" and f["data"].get("mod") == "the Data folder"
                                for f in j["findings"]))
            self.assertTrue(any("plain Plugins.txt" in f["text"] for f in j["findings"]))

    def test_a_loose_file_is_said_to_be_in_the_folder_it_is_in(self):
        """0.5.2: a loose file in the Creations folder was "shipped by the Data folder (loose) (loose)"."""
        with tempfile.TemporaryDirectory() as t:
            data, ptxt = fixtures.game(os.path.join(t, "game"), {"Other.esm": {}, "Base.esm": {}})
            fixtures.ba2(os.path.join(data, "Base - Main.ba2"), {"meshes\\base.nif": b"base"})
            creations = os.path.join(t, "Documents", "My Games", "Starfield", "Data")
            for folder, names in ((data, ("indata.pex", "both.pex")), (creations, ("indocs.pex", "both.pex"))):
                os.makedirs(os.path.join(folder, "scripts"))
                for n in names:
                    with open(os.path.join(folder, "scripts", n), "wb") as f:
                        f.write(b"installed")
            os.makedirs(os.path.join(creations, "meshes"))
            with open(os.path.join(creations, "meshes", "base.nif"), "wb") as f:
                f.write(b"base")
            z = make_zip(os.path.join(t, "New-1.0.zip"), dict(
                {"New.esm": ("plugin", ("Base.esm",)), "meshes/base.nif": b"base"},
                **{f"scripts/{n}.pex": b"new" for n in ("indata", "indocs", "both")}))
            out = os.path.join(t, "out")
            with mock.patch("sf_load_order.paths.shell_documents", return_value=os.path.join(t, "Documents")):
                code, text, _e = run_cli("candidate", z, "--plugins-txt", ptxt, "--data", data, "--no-state",
                                         "--out", out)
            self.assertEqual(code, 0, text)
            with open(os.path.join(out, "report.json"), encoding="utf-8") as f:
                j = json.load(f)
        got = {f["data"]["mod"]: f for f in j["findings"] if f["data"].get("kind") == "script"}
        self.assertEqual({k: f["data"]["count"] for k, f in got.items()},
                         {"the Data folder": 2, "the Creations folder in Documents": 1})
        for owner, f in got.items():
            self.assertIn(f"are also shipped by {owner} (loose): whichever copy wins", f["text"])
        # a master's loose file in either folder is the master's, when its archive ships the same path
        self.assertEqual({f["data"]["mod"]: f["level"] for f in j["findings"] if f["data"].get("kind") == "master"},
                         {"Base.esm": "note", "the Creations folder in Documents": "note"})
        self.assertNotIn("(loose) (loose)", json.dumps(j))
        self.assertNotIn("(loose) ships a loose", json.dumps(j))

    def test_a_differing_file_in_the_creations_folder_isnt_the_mod_managers(self):
        """0.5.2: a mod manager deploys into Data, so its rules don't settle a copy in the Creations folder."""
        with tempfile.TemporaryDirectory() as t:
            data, ptxt = fixtures.game(os.path.join(t, "game"), {"Other.esm": {}})
            creations = os.path.join(t, "Documents", "My Games", "Starfield", "Data")
            for folder, names in ((data, ("indata",)), (creations, ("indocs", "archived"))):
                os.makedirs(os.path.join(folder, "meshes"))
                for n in names:
                    with open(os.path.join(folder, "meshes", n + ".nif"), "wb") as f:
                        f.write(b"installed")
            ba2 = os.path.join(t, "New - Main.ba2")
            fixtures.ba2(ba2, {"meshes\\archived.nif": b"new"})
            with open(ba2, "rb") as f:
                packed = f.read()
            z = make_zip(os.path.join(t, "New-1.0.zip"), {
                "New.esm": ("plugin", ("Starfield.esm",)), "meshes/indata.nif": b"new", "meshes/indocs.nif": b"new",
                "New - Main.ba2": packed})
            out = os.path.join(t, "out")
            with mock.patch("sf_load_order.paths.shell_documents", return_value=os.path.join(t, "Documents")):
                code, text, _e = run_cli("candidate", z, "--plugins-txt", ptxt, "--data", data, "--no-state",
                                         "--out", out)
            self.assertEqual(code, 0, text)
            with open(os.path.join(out, "report.json"), encoding="utf-8") as f:
                got = {(f["data"]["mod"], f["data"]["kind"]): f for f in json.load(f)["findings"]
                       if f["data"].get("kind") in ("differ", "hidden")}
        docs = "the Creations folder in Documents"
        self.assertEqual(set(got), {("the Data folder", "differ"), (docs, "differ"), (docs, "hidden")})
        self.assertIn("the mod manager's rules decide", got["the Data folder", "differ"]["text"])
        self.assertIn("both copies stay installed, and which one the game uses isn't proven: meshes\\indocs.nif",
                      got[docs, "differ"]["text"])
        self.assertIn("this build's copy never shows", got[docs, "hidden"]["text"])
        for kind in ("differ", "hidden"):
            f = got[docs, kind]
            self.assertNotIn("mod manager", f["text"] + f["fix"])
            self.assertTrue(f["fix"].startswith("Remove the copy in that folder (Documents\\My Games\\Starfield\\Data)"),
                            f["fix"])

    def test_upgrade_over_its_older_copy(self):
        """0.2.2: with a plain Plugins.txt and the build's older copy installed, Data's loose files aren't compared
        (no script or differ problem for the older copy's files) and one data-unsorted caution says so."""
        with tempfile.TemporaryDirectory() as t:
            data, ptxt = fixtures.game(os.path.join(t, "game"), {"New.esm": {}})
            os.makedirs(os.path.join(data, "scripts"))
            with open(os.path.join(data, "scripts", "new_quest.pex"), "wb") as f:
                f.write(b"old pex")
            z = make_zip(os.path.join(t, "New-1.1.zip"), {"New.esm": ("plugin", ()),
                                                          "Scripts/new_quest.pex": b"new pex"})
            out = os.path.join(t, "out")
            code, text, _e = run_cli("candidate", z, "--plugins-txt", ptxt, "--data", data, "--no-state",
                                     "--out", out)
            self.assertEqual(code, 0, text)
            with open(os.path.join(out, "report.json"), encoding="utf-8") as f:
                j = json.load(f)
            mine = [f for f in j["findings"] if f["data"].get("mod") == "the Data folder"]
            self.assertEqual(mine, [])
            uns = [f for f in j["findings"] if f["data"].get("kind") == "data-unsorted"]
            self.assertEqual([(f["level"], f["data"]["replaced"]) for f in uns], [("caution", ["New.esm"])])
            self.assertIn("weren't compared", uns[0]["text"])
            self.assertIn("--vortex-profile", uns[0]["fix"])
            self.assertFalse(any("installed copy of this build" in f["text"] for f in j["findings"]))


class Heavy(Setup):
    def test_cleaning_findings(self):
        prog = sfmodcheck.Program("C:\\fake\\sf-mod-check.exe", "--sf-mod-check")
        seen = []

        def fake_check(_prog, path, data, masters_dir=None):
            self.assertIsNone(masters_dir)
            seen.append((os.path.basename(path), data))
            return {"exit": 0, "result": "RESULT: OK", "records": 9, "overrides": 4, "itms": 2 if "Part" not in path
                    else 0, "deleted": {"REFR": 3} if "Part" not in path else {}, "errors": 0, "warnings": 1,
                    "why": None}
        with mock.patch.object(sfmodcheck, "find", return_value=(prog, None)), \
                mock.patch.object(sfmodcheck, "version", return_value=None), \
                mock.patch.object(sfmodcheck, "too_old", return_value=None), \
                mock.patch.object(sfmodcheck, "run_check", side_effect=fake_check):
            _code, _out, j = self.run_candidate("--depth", "heavy")
        # BuildPart.esm's master Build.esm is a part of this build, and Data would give the check the wrong one
        self.assertEqual(sorted(n for n, _d in seen), ["Build.esm"])
        self.assertTrue(all(d == self.data for _n, d in seen))
        texts = {(f["level"], f["text"]) for f in j["findings"]}
        self.assertTrue(any(lv == "problem" and "Build.esm deletes records (3 REFR)" in t for lv, t in texts))
        self.assertTrue(any(lv == "caution" and "Build.esm has 2 record(s) identical" in t for lv, t in texts))
        self.assertTrue(any(lv == "caution" and "skipped BuildPart.esm: its master Build.esm is a part of this build"
                            in t for lv, t in texts))
        self.assertIn("Build.esm", j["candidate"]["heavy"])

    def test_unread_output_is_not_clean(self):
        prog = sfmodcheck.Program("C:\\fake\\sf-mod-check.exe", "--sf-mod-check")

        def fake_check(_prog, _path, _data, masters_dir=None):
            return {"exit": 0, "result": "", "records": None, "overrides": None, "itms": None, "deleted": {},
                    "errors": None, "warnings": None, "why": None}
        with mock.patch.object(sfmodcheck, "find", return_value=(prog, None)), \
                mock.patch.object(sfmodcheck, "version", return_value=None), \
                mock.patch.object(sfmodcheck, "too_old", return_value=None), \
                mock.patch.object(sfmodcheck, "run_check", side_effect=fake_check):
            _code, _out, j = self.run_candidate("--depth", "heavy")
        texts = [f["text"] for f in j["findings"]]
        self.assertFalse(any("nothing to clean" in t for t in texts))
        self.assertTrue(any("couldn't check Build.esm: its output couldn't be read" in t for t in texts))

    def test_other_profile_deployed(self):
        from types import SimpleNamespace
        found = []
        rep = SimpleNamespace(vortex_profile={"name": "B", "deployed": False}, add=found.append)
        ctx = SimpleNamespace(args=SimpleNamespace(), load_order=SimpleNamespace(data=self.data), report=rep)
        with mock.patch.object(sfmodcheck, "find") as find, mock.patch.object(sfmodcheck, "run_check") as rc:
            out = candidate._heavy(ctx, {"plugins": [{"name": "Build.esm", "copy": "x", "masters": []}]}, rep)
        find.assert_not_called()
        rc.assert_not_called()
        self.assertIn("another profile", out["why"])
        self.assertTrue(any("Deploy B in Vortex" in (f.fix or "") for f in found))

    def test_no_program(self):
        with mock.patch.object(sfmodcheck, "find", return_value=(None, None)):
            _code, _out, j = self.run_candidate("--depth", "heavy")
        self.assertTrue(any("cleaning check (--depth heavy) didn't run" in f["text"] for f in j["findings"]))


def _field(name, winner_too=False, minor=False):
    return {"Field": name, "WinnerChangedToo": winner_too, "LoserValue": "a", "WinnerValue": "b",
            "Differences": [{"Text": f"{name} differs", "Minor": minor}], "LoserChanges": [{"Text": "c", "Minor": minor}]}


def _lost(fk, loser, winner, fields, rtype="Npc", edid="Rec", loser_official=False):
    return {"formKey": fk, "RecordType": rtype, "EditorID": edid, "Loser": loser, "LoserOfficial": loser_official,
            "Winner": winner, "Fields": fields}


class FakeProgram:
    """The records tests' fake sf-mod-check (tests.test_records.FAKE), written to <t>\\bin."""

    def __init__(self, t):
        self.bin = os.path.join(t, "bin")
        os.makedirs(self.bin, exist_ok=True)

    def write(self, **cfg):
        from tests import test_records as tr
        with open(os.path.join(self.bin, "fake_smc.py"), "w", encoding="utf-8") as f:
            f.write(tr.FAKE)
        with open(os.path.join(self.bin, "fake.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        script = os.path.join(self.bin, "fake_smc.py")
        if os.name == "nt":
            cmd = os.path.join(self.bin, "sf-mod-check.cmd")
            with open(cmd, "w", encoding="utf-8", newline="\r\n") as f:
                f.write(f'@echo off\n"{sys.executable}" -I "{script}" %*\nexit /b %ERRORLEVEL%\n')
            return cmd
        cmd = os.path.join(self.bin, "sf-mod-check")
        with open(cmd, "w", encoding="utf-8", newline="\n") as f:
            f.write(f'#!/bin/sh\nexec "{sys.executable}" -I "{script}" "$@"\n')
        os.chmod(cmd, 0o755)
        return cmd

    def calls(self):
        p = os.path.join(self.bin, "calls.jsonl")
        if not os.path.exists(p):
            return []
        with open(p, encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def plugins_seen(self):
        with open(os.path.join(self.bin, "plugins-seen.txt"), encoding="utf-8") as f:
            return [x.strip() for x in f if x.strip() and not x.startswith("#")]


class Records(unittest.TestCase):
    """0.2.3 (G02): candidate runs sf-mod-check conflict with the build's plugins loading last and reports the
    records they share with installed mods. On 0.2.2 there is no candidate.records key and no shared-records finding.

    Plain setup: Data has New.esm (the installed older copy of the build, which the build replaces in place), Other.esm and Third.esm, enabled in that
    order; the build is New-1.1.zip (New.esm) and New-Part-1.1.zip (NewPart.esm, master New.esm)."""

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.t = self._t.name
        self.data, self.ptxt = fixtures.game(os.path.join(self.t, "game"),
                                             {"New.esm": {}, "Other.esm": {}, "Third.esm": {}})
        self.zips = [make_zip(os.path.join(self.t, "New-1.1.zip"), {"New.esm": ("plugin", ())}),
                     make_zip(os.path.join(self.t, "New-Part-1.1.zip"), {"NewPart.esm": ("plugin", ("New.esm",))})]
        self.out = os.path.join(self.t, "out")
        self.fake = FakeProgram(self.t)
        lo = [(n, True, []) for n in fixtures.OFFICIAL] + [("Other.esm", False, []), ("Third.esm", False, []),
                                                           ("New.esm", False, []), ("NewPart.esm", False, ["New.esm"])]
        self.cj = {"generated": "x", "loadOrder": [{"FileName": n, "Official": o, "Masters": m} for n, o, m in lo],
                   "loadOrderProblems": [], "itms": [], "typeChanges": [], "Errors": [], "UnreadableFields": {},
                   "lost": [
                       _lost("000801:Other.esm", "Other.esm", "New.esm", [_field("Name"), _field("Keywords")],
                             edid="OtherNpc"),
                       _lost("000802:Other.esm", "Other.esm", "NewPart.esm", [_field("Value", winner_too=True)],
                             rtype="Weapon", edid="OtherGun"),
                       _lost("000803:Third.esm", "Third.esm", "New.esm", [_field("Name", minor=True)],
                             edid="ThirdThing"),
                       _lost("000100:Starfield.esm", "Starfield.esm", "New.esm", [_field("Name")],
                             loser_official=True, edid="Vanilla"),
                       _lost("000804:Other.esm", "Other.esm", "Third.esm", [_field("Name")], edid="ModVsMod"),
                       _lost("000805:New.esm", "New.esm", "NewPart.esm", [_field("Name")], edid="OwnParts"),
                       _lost("000806:Other.esm", "Other.esm", "New.esm", [_field("NavMeshes")],
                             rtype="NavigationMeshInfoMap", edid=None),
                   ]}

    def tearDown(self):
        self._t.cleanup()

    def run(self, result=None):
        with mock.patch.dict(os.environ, {"PATH": os.path.join(tempfile.gettempdir(), "no-such-folder")}):
            return super().run(result)  # never a real sf-mod-check from PATH

    def go(self, *extra, prog=None, args=None):
        a = args or ["--plugins-txt", self.ptxt, "--data", self.data]
        if prog:
            a += ["--sf-mod-check", prog]
        code, text, _e = run_cli("candidate", *self.zips, *a, "--no-state", "--out", self.out, *extra)
        self.assertEqual(code, 0, text)
        with open(os.path.join(self.out, "report.json"), encoding="utf-8") as f:
            j = json.load(f)
        return j

    def shared(self, j):
        return [f for f in j["findings"] if f["data"].get("kind") == "shared-records"]

    def test_shared_records(self):
        j = self.go(prog=self.fake.write(conflicts=self.cj))
        conflict = [c for c in self.fake.calls() if c and c[0] == "conflict"]
        self.assertEqual(len(conflict), 1)
        c = conflict[0]
        self.assertIn("--no-assets", c)
        extra = c[c.index("--extra-data") + 1]
        self.assertEqual(sorted(os.listdir(extra)), ["New.esm", "NewPart.esm"])
        self.assertEqual(c[c.index("--data") + 1], self.data)
        # the installed copy of the build is left out, and the build takes its place (round 2)
        self.assertEqual(self.fake.plugins_seen(), ["*New.esm", "*NewPart.esm", "*Other.esm", "*Third.esm"])
        rec = j["candidate"]["records"]
        self.assertEqual(rec["status"], "done")
        self.assertEqual(rec["shared_records"], 3)
        self.assertEqual([(m["plugin"], m["records"], m["forwardable"], m["choice"], m["no_effect"])
                          for m in rec["mods"]], [("Other.esm", 2, 1, 1, 0), ("Third.esm", 1, 0, 0, 1)])
        fs = self.shared(j)
        self.assertEqual([(f["level"], f["data"]["plugin"]) for f in fs], [("caution", "Other.esm"),
                                                                          ("note", "Third.esm")])
        self.assertIn("This build and Other.esm both include 2 record(s) that at least one of them changes. ",
                      fs[0]["text"])
        self.assertIn("1 with fields a conflict patch can forward (Forwardable), 1 where both", fs[0]["text"])
        self.assertIn("OtherNpc (Npc)", fs[0]["text"])
        self.assertIn("sf-mod-check patch", fs[0]["fix"])
        self.assertIn("This build and Third.esm both include 1 record(s), with no difference that matters (No effect)",
                      fs[1]["text"])
        for f in fs:  # the build's copy of a cell or another parent record can be unchanged
            self.assertNotIn("This build changes", f["text"])
        self.assertFalse(any(x in f["text"] for f in j["findings"] for x in ("Vanilla", "ModVsMod", "OwnParts")))
        with open(os.path.join(self.out, "report.txt"), encoding="utf-8") as f:
            self.assertIn("Record check (sf-mod-check conflict): 3 records shared with 2 installed plugins.", f.read())

    def test_dependent_part_given_first(self):
        # code review round 1: NewPart.esm masters New.esm, so it loads after it whatever order the zips come in
        self.zips.reverse()
        self.go(prog=self.fake.write(conflicts=self.cj))
        self.assertEqual(self.fake.plugins_seen(), ["*New.esm", "*NewPart.esm", "*Other.esm", "*Third.esm"])

    def test_build_takes_old_copys_place(self):
        # code review round 2: an installed patch built on the old copy keeps loading after the build
        data, ptxt = fixtures.game(os.path.join(self.t, "game2"),
                                   {"New.esm": {}, "Patch.esm": {}, "Other.esm": {}})
        self.go(prog=self.fake.write(conflicts=self.cj), args=["--plugins-txt", ptxt, "--data", data])
        self.assertEqual(self.fake.plugins_seen(), ["*New.esm", "*NewPart.esm", "*Patch.esm", "*Other.esm"])

    def test_new_mod_loads_last(self):
        data, ptxt = fixtures.game(os.path.join(self.t, "game2"), {"Other.esm": {}, "Third.esm": {}})
        self.go(prog=self.fake.write(conflicts=self.cj), args=["--plugins-txt", ptxt, "--data", data])
        self.assertEqual(self.fake.plugins_seen(), ["*Other.esm", "*Third.esm", "*New.esm", "*NewPart.esm"])

    def test_build_plugin_not_loaded(self):
        # code review round 2: sf-mod-check skips a plugin whose master is missing and still exits 0
        self.zips = [make_zip(os.path.join(self.t, "Needs-1.0.zip"), {"Needs.esm": ("plugin", ("Framework.esm",))})]
        self.cj["lost"] = []
        j = self.go(prog=self.fake.write(conflicts=self.cj))
        rec = j["candidate"]["records"]
        self.assertEqual(rec["not_loaded"], ["Needs.esm"])
        texts = [f["text"] for f in j["findings"]]
        self.assertTrue(any("didn't load Needs.esm (its master(s) Framework.esm aren't installed or aren't enabled)" in t
                            for t in texts))
        self.assertFalse(any("share no changed records" in t for t in texts))

    def test_the_record_check_gets_the_creations_in_documents(self):
        # code review round 7: sf-mod-check never got a Creation that is only in Documents, so it skipped the installed
        # mods built on it, and the report said that the build shares no records with them
        prof = os.path.join(self.t, "prof")
        docs = os.path.join(prof, "Documents", "My Games", "Starfield", "Data")
        for n in ("Roomy.esm", "Off.esm", "Both.esm", "NewPart.esm"):
            fixtures.plugin(os.path.join(docs, n))
        fixtures.plugin(os.path.join(self.data, "Both.esm"))
        with open(self.ptxt, "a", encoding="utf-8") as f:
            f.write("*Roomy.esm\nOff.esm\n*Both.esm\n*NewPart.esm\n")
        with mock.patch("sf_load_order.paths.shell_documents", return_value=os.path.join(prof, "Documents")):
            self.go(prog=self.fake.write(conflicts=self.cj))
        call = [c for c in self.fake.calls() if c[0] == "conflict"][0]
        extra = call[call.index("--extra-data") + 1]
        # not the one that is off, not the one Data has too, and NewPart.esm is the build's copy
        self.assertEqual(sorted(os.listdir(extra)), ["New.esm", "NewPart.esm", "Roomy.esm"])
        self.assertFalse(filecmp.cmp(os.path.join(extra, "NewPart.esm"), os.path.join(docs, "NewPart.esm"), shallow=False))
        self.assertIn("*Roomy.esm", self.fake.plugins_seen())

    def test_heavy_finds_a_master_in_the_creations_folder(self):
        # code review round 6: the cleaning check looked in Data only, and its missing master counted as an error in
        # the build
        prof = os.path.join(self.t, "prof")
        docs = os.path.join(prof, "Documents", "My Games", "Starfield", "Data")
        fixtures.plugin(os.path.join(docs, "Roomy.esm"))
        with open(self.ptxt, "a", encoding="utf-8") as f:
            f.write("*Roomy.esm\n")
        self.zips = [make_zip(os.path.join(self.t, "Needs-1.0.zip"), {"Needs.esm": ("plugin", ("Roomy.esm",))})]
        self.cj["lost"] = []
        with mock.patch("sf_load_order.paths.shell_documents", return_value=os.path.join(prof, "Documents")):
            self.go("--depth", "heavy", prog=self.fake.write(conflicts=self.cj))
        check = [c for c in self.fake.calls() if c[0] == "check"][0]
        self.assertEqual(check[check.index("--masters-dir") + 1], docs)

    def test_disabled_mod_not_named(self):
        # code review round 2: the mod named is the enabled one that supplies the plugin
        mo2 = os.path.join(self.t, "mo2")
        fixtures.mo2(mo2, "Default", [("OldOther", False, {"Other.esm": {}}), ("OtherMod", True, {"Other.esm": {}}),
                                      ("ThirdMod", True, {"Third.esm": {}})])
        data = os.path.join(self.t, "mo2game", "Data")
        for n in ("Starfield.esm", "Other.esm", "Third.esm"):
            fixtures.plugin(os.path.join(data, n))
        j = self.go(prog=self.fake.write(conflicts=self.cj), args=["--mo2", mo2, "--data", data])
        self.assertEqual([f["data"]["mod"] for f in self.shared(j)], ["OtherMod", "ThirdMod"])

    def test_build_loses_records(self):
        # code review round 1: an installed mod that wins over the build gets the reverse wording
        self.cj["lost"] = [_lost("000801:Other.esm", "New.esm", "Other.esm", [_field("Name")], edid="OtherNpc"),
                           _lost("000802:Other.esm", "Other.esm", "New.esm", [_field("Name")], edid="OtherTwo"),
                           _lost("000803:Third.esm", "New.esm", "Third.esm", [_field("Name")], edid="ThirdThing")]
        j = self.go(prog=self.fake.write(conflicts=self.cj))
        fs = {f["data"]["plugin"]: f for f in self.shared(j)}
        self.assertEqual((fs["Third.esm"]["data"]["build_wins"], fs["Third.esm"]["data"]["build_loses"]), (0, 1))
        self.assertIn("Third.esm loads after the build and wins them, so the build's changes to them are lost",
                      fs["Third.esm"]["text"])
        self.assertNotIn("the build wins them", fs["Third.esm"]["text"])
        self.assertIn("The build wins 1 of them (Other.esm's changes are lost) and Other.esm wins 1",
                      fs["Other.esm"]["text"])

    def test_a_creations_records_are_shared_records(self):
        # code review round 9: sf-mod-check calls every Creation official, so candidate said that a build overriding a
        # Creation's record shares no changed records with the installed mods
        self.cj["loadOrder"].insert(len(fixtures.OFFICIAL), {"FileName": "SFBGS901.esm", "Official": True, "Masters": []})
        self.cj["lost"] = [_lost("000801:SFBGS901.esm", "SFBGS901.esm", "New.esm", [_field("Name")],
                                 loser_official=True, edid="CreationNpc"),
                           _lost("000100:Starfield.esm", "Starfield.esm", "New.esm", [_field("Name")],
                                 loser_official=True, edid="Vanilla")]
        j = self.go(prog=self.fake.write(conflicts=self.cj))
        self.assertFalse(any("share no changed records" in f["text"] for f in j["findings"]))
        self.assertEqual([(m["plugin"], m["creation"], m["records"]) for m in j["candidate"]["records"]["mods"]],
                         [("SFBGS901.esm", True, 1)])
        f, = self.shared(j)
        self.assertEqual((f["level"], f["plugins"]), ("caution", ["SFBGS901.esm"]))
        self.assertIn("This build includes 1 record(s) that the Creation SFBGS901.esm changes", f["text"])
        self.assertIn("CreationNpc (Npc)", f["text"])
        self.assertNotIn("the build wins", f["text"])  # sf-mod-check's order isn't the player's
        self.assertIn("See which one loads later in your order", f["fix"])

    def test_a_creations_blueprintships_file_wins_whatever_the_order(self):
        # code review round 9, the same skip: the game loads this file after every mod
        ships = _lost("000802:SFBGS901.esm", "New.esm", "BlueprintShips-SFBGS901.esm", [_field("Name")], edid="AShip")
        self.cj["lost"] = [dict(ships, WinnerOfficial=True)]
        f, = self.shared(self.go(prog=self.fake.write(conflicts=self.cj)))
        self.assertIn("BlueprintShips-SFBGS901.esm loads after the build and wins them", f["text"])
        self.assertNotIn("a conflict patch can forward", f["text"])
        self.assertIn("Nothing to change in the load order", f["fix"])

    def test_a_creation_counts_as_a_mod_plugin(self):
        self.cj["loadOrder"].insert(len(fixtures.OFFICIAL), {"FileName": "SFBGS901.esm", "Official": True, "Masters": []})
        self.cj["lost"] = []
        j = self.go(prog=self.fake.write(conflicts=self.cj))
        self.assertTrue(any("share no changed records with the installed mods" in f["text"] and
                            "3 mod plugin(s) loaded" in f["text"] for f in j["findings"]))

    def test_nothing_shared(self):
        self.cj["lost"] = []
        j = self.go(prog=self.fake.write(conflicts=self.cj))
        self.assertEqual(self.shared(j), [])
        self.assertTrue(any("share no changed records with the installed mods" in f["text"] and
                            "2 mod plugin(s) loaded" in f["text"] for f in j["findings"]))
        self.assertEqual(j["candidate"]["records"]["status"], "done")

    def test_max_memory_passed(self):
        self.go("--max-memory", "8", prog=self.fake.write(conflicts=self.cj))
        c = [c for c in self.fake.calls() if c and c[0] == "conflict"][0]
        self.assertEqual(c[c.index("--max-memory") + 1], "8")

    def test_light_doesnt_run(self):
        j = self.go("--depth", "light", prog=self.fake.write(conflicts=self.cj))
        self.assertEqual(self.fake.calls(), [])
        self.assertIsNone(j["candidate"]["records"])
        self.assertTrue(any("--depth light compares file names only" in f["text"] for f in j["findings"]))

    def test_no_program(self):
        j = self.go()
        rec = j["candidate"]["records"]
        self.assertEqual(rec["status"], "skipped")
        self.assertIn("wasn't found", rec["why"])
        self.assertTrue(any(f["level"] == "caution" and f["text"].startswith(candidate.REC_SKIPPED)
                            and "--sf-mod-check" in (f["fix"] or "") for f in j["findings"]))

    def test_failed_run(self):
        j = self.go(prog=self.fake.write(conflicts=None, exit=2, result="RESULT: CANNOT CHECK (bad)"))
        rec = j["candidate"]["records"]
        self.assertEqual((rec["status"], rec["exit"]), ("failed", 2))
        self.assertTrue(any(f["text"].startswith(candidate.REC_SKIPPED) and "RESULT: CANNOT CHECK (bad)" in f["text"]
                            for f in j["findings"]))
        self.assertEqual(self.shared(j), [])

    def test_bad_conflicts_json(self):
        j = self.go(prog=self.fake.write(conflicts={"loadOrder": "no"}))
        self.assertEqual(j["candidate"]["records"]["status"], "failed")
        self.assertTrue(any(f["text"].startswith(candidate.REC_SKIPPED) for f in j["findings"]))

    def test_mo2_hidden_skipped(self):
        mo2 = os.path.join(self.t, "mo2")
        fixtures.mo2(mo2, "Default", [("OtherMod", True, {"Other.esm": {}})])
        data = os.path.join(self.t, "mo2game", "Data")
        fixtures.plugin(os.path.join(data, "Starfield.esm"))
        j = self.go(prog=self.fake.write(conflicts=self.cj), args=["--mo2", mo2, "--data", data])
        self.assertFalse([c for c in self.fake.calls() if c and c[0] == "conflict"])
        rec = j["candidate"]["records"]
        self.assertEqual(rec["status"], "skipped")
        self.assertIn("aren't in", rec["why"])
        self.assertTrue(any("Start sf-load-order from MO2" in (f["fix"] or "") for f in j["findings"]))

    def test_mo2_visible_names_the_mod(self):
        mo2 = os.path.join(self.t, "mo2")
        fixtures.mo2(mo2, "Default", [("OtherMod", True, {"Other.esm": {}}), ("ThirdMod", True, {"Third.esm": {}}),
                                      ("OldNew", True, {"New.esm": {}})])
        data = os.path.join(self.t, "mo2game", "Data")
        for n in ("Starfield.esm", "Other.esm", "Third.esm", "New.esm"):  # as MO2 shows them to a program it starts
            fixtures.plugin(os.path.join(data, n))
        j = self.go(prog=self.fake.write(conflicts=self.cj), args=["--mo2", mo2, "--data", data])
        self.assertEqual(self.fake.plugins_seen(), ["*Other.esm", "*Third.esm", "*New.esm", "*NewPart.esm"])
        fs = self.shared(j)
        self.assertEqual([f["data"]["mod"] for f in fs], ["OtherMod", "ThirdMod"])
        self.assertIn("This build and OtherMod (Other.esm) both include", fs[0]["text"])

    def test_mo2_a_creation_in_documents_is_not_hidden(self):
        # code review round 6: started from MO2, a Creation that is only in Documents skipped the record check
        mo2 = os.path.join(self.t, "mo2")
        fixtures.mo2(mo2, "Default", [("OtherMod", True, {"Other.esm": {}}), ("ThirdMod", True, {"Third.esm": {}})])
        for n, star in (("plugins.txt", "*"), ("loadorder.txt", "")):
            with open(os.path.join(mo2, "profiles", "Default", n), "a", encoding="utf-8") as f:
                f.write(star + "Roomy.esm\n")
        data, prof = os.path.join(self.t, "mo2game", "Data"), os.path.join(self.t, "prof")
        for n in ("Starfield.esm", "Other.esm", "Third.esm"):
            fixtures.plugin(os.path.join(data, n))
        fixtures.plugin(os.path.join(prof, "Documents", "My Games", "Starfield", "Data", "Roomy.esm"))
        with mock.patch("sf_load_order.paths.shell_documents", return_value=os.path.join(prof, "Documents")):
            j = self.go(prog=self.fake.write(conflicts=self.cj), args=["--mo2", mo2, "--data", data])
        self.assertEqual(j["candidate"]["records"]["status"], "done")
        self.assertEqual([f["data"]["mod"] for f in self.shared(j)], ["OtherMod", "ThirdMod"])

    def test_undeployed_profile_skipped(self):
        from types import SimpleNamespace
        found = []
        rep = SimpleNamespace(vortex_profile={"name": "B", "deployed": False}, add=found.append)
        ctx = SimpleNamespace(args=SimpleNamespace(depth=None), load_order=SimpleNamespace(data=self.data),
                              report=rep, work=self.t)
        with mock.patch.object(sfmodcheck, "find") as find, mock.patch.object(sfmodcheck, "run_conflict") as rc:
            out = candidate._records(ctx, {"plugins": [{"name": "New.esm", "copy": "x", "masters": []}]}, [])
        find.assert_not_called()
        rc.assert_not_called()
        self.assertEqual(out["status"], "skipped")
        self.assertIn("another profile", out["why"])
        self.assertTrue(any("Deploy B in Vortex" in (f.fix or "") for f in found))


class DocumentsFolder(unittest.TestCase):
    def test_installed_reads_the_creations_folder(self):
        """0.5.0: a Creation's archives and the loose files in Documents count as installed files."""
        from sf_load_order import model
        with tempfile.TemporaryDirectory() as d:
            data, docs = os.path.join(d, "Data"), os.path.join(d, "Docs", "Data")
            os.makedirs(data)
            path = fixtures.plugin(os.path.join(docs, "Roomy.esm"))
            fixtures.ba2(os.path.join(docs, "Roomy - Main.ba2"), {"scripts\\s.pex": b"1"})
            loose_file = fixtures.on_disk(docs, "textures\\t.dds")
            os.makedirs(os.path.dirname(loose_file))
            with open(loose_file, "wb") as f:
                f.write(b"1")
            lo = model.LoadOrder("plugins.txt", data=data, documents=docs,
                                 plugins=[model.Plugin("Roomy.esm", True, path=path, kind="F", masters=[])])
            got = candidate.installed_files(lo, set())[0]
        self.assertEqual(got["textures\\t.dds"][0][3], loose_file)

    def test_a_plugin_and_its_archive_in_different_game_folders(self):
        """code review round 3: a Creation's plugin copied into Data still loads its archive in Documents."""
        from sf_load_order import model
        with tempfile.TemporaryDirectory() as d:
            data, docs = os.path.join(d, "Data"), os.path.join(d, "Docs", "Data")
            os.makedirs(docs)
            path = fixtures.plugin(os.path.join(data, "Roomy.esm"))
            full = os.path.join(docs, "Roomy - Main.ba2")
            fixtures.ba2(full, {"scripts\\s.pex": b"1"})
            lo = model.LoadOrder("plugins.txt", data=data, documents=docs,
                                 plugins=[model.Plugin("Roomy.esm", True, path=path, kind="F", masters=[])])
            got = candidate.installed_files(lo, set())[0]
        self.assertEqual(got[("archive", full)], ("Roomy.esm", ["Roomy.esm"]))


class Parsers(unittest.TestCase):
    def test_help_exits_0(self):
        self.assertEqual(run_cli("--help")[0], 0)
        code, out, _e = run_cli("candidate", "--help")
        self.assertEqual(code, 0)
        self.assertIn("sf-load-order candidate", out)

    def test_main_parser_mentions_candidate(self):
        self.assertIn("sf-load-order candidate", run_cli("--help")[1])

    def test_member_path(self):
        self.assertEqual(candidate._member_path("Data/Textures/A.DDS"), "textures\\a.dds")
        self.assertEqual(candidate._member_path("./data\\x.esm"), "x.esm")
        self.assertIsNone(candidate._member_path("Data/"))
        self.assertEqual(candidate._member_path("MyMod/Data/Scripts/a.pex", "mymod"), "scripts\\a.pex")

    def test_wrapper_folder(self):
        self.assertEqual(candidate.wrapper_folder(["MyMod/MyMod.esm", "MyMod/Scripts/a.pex"]), "mymod")
        self.assertIsNone(candidate.wrapper_folder(["Scripts/a.pex", "Scripts/b.pex"]))  # a game folder
        self.assertIsNone(candidate.wrapper_folder(["Data/a.esm", "Data/b.esm"]))
        self.assertIsNone(candidate.wrapper_folder(["MyMod/a.esm", "b.esm"]))
        self.assertIsNone(candidate.wrapper_folder(["A/a.esm", "B/b.esm"]))
        # code review round 4: a readme at the top doesn't hide the mod's own folder
        self.assertEqual(candidate.wrapper_folder(["README.txt", "MyMod/MyMod.esm", "MyMod/Scripts/a.pex"]), "mymod")

    def test_wrapper_folder_with_readme_read_as_data(self):
        with tempfile.TemporaryDirectory() as t:
            z = make_zip(os.path.join(t, "MyMod-1.0.zip"), {"README.txt": b"r", "MyMod/MyMod.esm": ("plugin", ()),
                                                             "MyMod/Scripts/foo.pex": b"s"})
            b = candidate.read_zips([z], os.path.join(t, "work"), True)
            self.assertEqual([p["name"] for p in b["plugins"]], ["MyMod.esm"])
            self.assertEqual(list(b["loose"]), ["scripts\\foo.pex"])

    def test_compare_mixed_loose_and_archive(self):
        """Code review round 4: a differing pair of one loose and one archived copy names who always wins."""
        class C:
            def file(self, _full):
                return {"digest": "T"}

            def digest(self, _full, _name):
                return "T"
        loose_inst = {"textures\\x.dds": [("OtherMod", ["OtherMod.esm"], "loose", "x")]}
        arch_inst = {"textures\\x.dds": [("OtherMod", ["OtherMod.esm"], "archive", "x")]}
        bp = {"textures\\x.dds": ["M"]}
        self.assertEqual(list(candidate.compare(bp, loose_inst, set(), C(), "medium", set())),
                         [("problem", "hidden", "OtherMod", "loose")])
        self.assertEqual(list(candidate.compare(bp, arch_inst, set(), C(), "medium", {"textures\\x.dds"})),
                         [("problem", "wins", "OtherMod", "archive")])
        self.assertEqual(list(candidate.compare(bp, loose_inst, set(), C(), "medium", {"textures\\x.dds"})),
                         [("problem", "differ", "OtherMod", "loose")])
        text, _fix = candidate._text("hidden", "OtherMod", "loose", 1, "textures\\x.dds")
        self.assertIn("never shows", text)
        self.assertNotIn("load order decides", text)

    def test_compare_plain_data_loose_master_file(self):
        """Code review round 4: with a plain Plugins.txt, a Data loose file a master's archive also ships is the
        master's, so overriding it is a caution, not a problem."""
        class C:
            def file(self, _full):
                return {"digest": "T"}

            def digest(self, _full, _name):
                return "T"
        inst = {"textures\\x.dds": [(candidate.DATA_OWNER, [], "loose", "a"),
                                    ("Foo.esm", ["Foo.esm"], "archive", "b")]}
        g = candidate.compare({"textures\\x.dds": ["M"]}, inst, {"foo.esm"}, C(), "medium", {"textures\\x.dds"})
        self.assertEqual(sorted(k[:2] for k in g), [("caution", "master-differ"), ("caution", "master-differ")])
        g = candidate.compare({"textures\\x.dds": ["M"]}, inst, set(), C(), "medium", {"textures\\x.dds"})
        self.assertIn(("problem", "differ", candidate.DATA_OWNER, "loose"), g)

    def test_compare_repeated_copies(self):
        """Code review round 2: a path the build ships twice with the same content is still compared."""
        class C:
            def file(self, _full):
                return {"digest": "T"}

            def digest(self, _full, _name):
                return "T"
        inst = {"meshes\\a.nif": [("OtherMod", [], "loose", "x")]}
        g = candidate.compare({"meshes\\a.nif": ["M", "M"]}, inst, set(), C(), "medium")
        self.assertEqual(list(g), [("problem", "differ", "OtherMod", "loose")])
        g = candidate.compare({"meshes\\a.nif": ["T", "T"]}, inst, set(), C(), "medium")
        self.assertEqual(list(g), [("note", "same", "OtherMod", "loose")])
        g = candidate.compare({"meshes\\a.nif": ["T", None]}, inst, set(), C(), "medium")
        self.assertEqual(list(g), [("caution", "unknown", "OtherMod", "loose")])

    def test_mod_stem(self):
        self.assertEqual(candidate.mod_stem("C:\\x\\ShipMod-Loose-8.8.40.zip"), "shipmod-loose")
        self.assertEqual(candidate.mod_stem("ShipMod-Loose-8.8.40-1700000000"), "shipmod-loose")
        self.assertEqual(candidate.mod_stem("ShipMod v2"), "shipmod")
        self.assertEqual(candidate.mod_stem("Mod-2D"), "mod-2d")
        self.assertEqual(candidate.mod_stem(None), "")
        self.assertEqual(candidate.mod_stem("C:\\x\\ShipMod-Loose-9.0.0.7z"), "shipmod-loose")
        self.assertEqual(candidate.mod_stem("ShipMod-Loose-9.0.0.RAR"), "shipmod-loose")

    def test_candidate_fix_never_names_conflicts(self):
        err =("found x 0.7.0 at C:\\t (PATH), but sf-load-order needs sf-mod-check 0.9.0 or later. Fix: download "
               "the newest release, or run the conflict command yourself and pass its conflicts.json with --conflicts.")
        why, fix = candidate._split_fix(err, "Download the newest sf-mod-check.")
        self.assertEqual(fix, "Download the newest sf-mod-check.")
        self.assertTrue(why.startswith("found x 0.7.0"))
        self.assertEqual(candidate._split_fix("a. Fix: Pass --data.", "d"), ("a.", "Pass --data."))


if __name__ == "__main__":
    unittest.main()
