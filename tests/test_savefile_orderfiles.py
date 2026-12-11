"""0.4.0 step 1: the save reader wrapper and the order file reader (made-up data only)."""
import datetime
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
import zipfile

from sf_load_order import orderfiles, savefile

DUMP = {"schemaVersion": 1, "save": {
    "PlayerName": "Test Pilot", "PlayerLevel": 12, "SaveTimeUtc": "2026-01-02T03:04:05.1Z",
    "Plugins": [
        {"Name": "Starfield.esm", "Kind": "full", "CreationName": None, "CreationId": None},
        {"Name": "Alpha.esm", "Kind": "full", "CreationName": "Alpha Mod", "CreationId": "TM_1"},
        {"Name": "Beta.esm", "Kind": "light", "CreationName": None, "CreationId": None},
        {"Name": "Gamma.esm", "Kind": "medium", "CreationName": "", "CreationId": ""},
        {"Name": "Delta.esm", "Kind": "full"},
    ]}}


# The stamp 20260102-030405 in a file name is this PC's local time; OrderFile.time is UTC.
LOCAL_STAMP = datetime.datetime(2026, 1, 2, 3, 4, 5).astimezone(datetime.timezone.utc).replace(tzinfo=None)


def write(path, text, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, encoding=None if "b" in mode else "utf-8", newline="") as f:
        f.write(text)
    return path


class SaveFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def fake_reader(self, body, code=0, err=""):
        """A reader that is a Python script run through a .cmd/.sh shim; returns its full path."""
        js = write(os.path.join(self.tmp, "bin", "reader.py"),
                   "import sys\nsys.stdout.write(%r)\nsys.stderr.write(%r)\nsys.exit(%d)\n" % (body, err, code))
        if os.name == "nt":
            shim = write(os.path.join(self.tmp, "bin", "sf-save-reader.cmd"), '@"%s" "%s" %%*\r\n' % (sys.executable, js))
        else:
            shim = write(os.path.join(self.tmp, "bin", "sf-save-reader"), '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, js))
            os.chmod(shim, 0o755)
        return shim

    def save_file(self):
        return write(os.path.join(self.tmp, "a.sfs"), "x")

    def test_parse_three_lists_in_order(self):
        s = savefile.parse(json.dumps(DUMP), "a.sfs")
        self.assertEqual([p.name for p in s.full], ["Starfield.esm", "Alpha.esm", "Delta.esm"])
        self.assertEqual([p.name for p in s.light], ["Beta.esm"])
        self.assertEqual([p.name for p in s.medium], ["Gamma.esm"])
        self.assertEqual((s.player, s.level, s.time), ("Test Pilot", 12, "2026-01-02T03:04:05.1Z"))
        alpha = s.plugins[1]
        self.assertEqual((alpha.creation_name, alpha.creation_id), ("Alpha Mod", "TM_1"))
        self.assertIsNone(s.plugins[3].creation_name)  # empty text is no Creation

    def test_parse_leaves_out_names_no_plugin_can_have(self):
        d = json.loads(json.dumps(DUMP))
        d["save"]["Plugins"].append({"Name": "Mod.esm\r\n*Evil.esp", "Kind": "full"})
        d["save"]["Plugins"].append({"Name": "#Note.esm", "Kind": "light"})
        s = savefile.parse(json.dumps(d), "a.sfs")
        self.assertEqual(s.dropped, ["Mod.esm\r\n*Evil.esp", "#Note.esm"])
        self.assertNotIn("#Note.esm", [p.name for p in s.plugins])
        self.assertEqual(len(s.plugins), len(DUMP["save"]["Plugins"]))

    def test_parse_escapes_terminal_controls_from_the_save(self):
        # review round 3: a shared save's text can't rewrite the terminal or fake a line in the report
        d = json.loads(json.dumps(DUMP))
        d["save"]["PlayerName"] = "Pilot\x1b[2J\nRESULT: fake"
        d["save"]["SaveTimeUtc"] = "2026‮"
        d["save"]["Plugins"][1]["CreationName"] = "Alpha\x9b31m"
        d["save"]["Plugins"].append({"Name": "Sneaky‮.esm", "Kind": "full"})
        s = savefile.parse(json.dumps(d), "a.sfs")
        self.assertEqual(s.player, "Pilot\\u001b[2J\\u000aRESULT: fake")
        self.assertEqual(s.time, "2026\\u202e")
        self.assertEqual(s.plugins[1].creation_name, "Alpha\\u009b31m")
        self.assertEqual(s.dropped, ["Sneaky‮.esm"])
        self.assertEqual(repr(s.dropped[0]), "'Sneaky\\u202e.esm'")  # how from-save shows it
        self.assertEqual(len(s.plugins), len(DUMP["save"]["Plugins"]))

    def test_parse_bad_output(self):
        for text in ("not json", "[]", json.dumps({"save": {}}), json.dumps({"save": {"Plugins": [{"Kind": "full"}]}})):
            with self.assertRaises(savefile.SaveError):
                savefile.parse(text, "a.sfs")

    def test_find_missing_names_releases(self):
        got, err = savefile.find(types.SimpleNamespace(sf_save_reader=None), path=self.tmp)
        self.assertIsNone(got)
        self.assertIn("https://github.com/taosecurity/sf-save-reader/releases", err)

    def test_find_given_and_missing_given(self):
        shim = self.fake_reader("{}")
        got, err = savefile.find(types.SimpleNamespace(sf_save_reader=shim))
        self.assertEqual((os.path.normcase(got), err), (os.path.normcase(shim), None))
        got, err = savefile.find(types.SimpleNamespace(sf_save_reader=os.path.join(self.tmp, "nope", "x.exe")))
        self.assertIsNone(got)
        self.assertIn("doesn't exist", err)

    def test_find_bare_name_says_path(self):
        # review round 7: a bare name is looked for on PATH only, so "doesn't exist" would be wrong
        got, err = savefile.find(types.SimpleNamespace(sf_save_reader="sf-save-reader.exe"), path=self.tmp)
        self.assertIsNone(got)
        self.assertIn("wasn't found on PATH", err)
        self.assertNotIn("doesn't exist", err)

    def test_read_too_big_output_is_a_save_error(self):
        # review round 7: output too big to hold (or too deep to parse) is an unreadable save, not a crash
        shim = self.fake_reader(json.dumps(DUMP))
        for exc in (MemoryError, RecursionError):
            def boom(text, save_path, exc=exc):
                raise exc()
            old = savefile.parse
            savefile.parse = boom
            try:
                with self.assertRaises(savefile.SaveError) as c:
                    savefile.read(shim, self.save_file())
            finally:
                savefile.parse = old
            self.assertIn(exc.__name__, str(c.exception))

    def test_find_on_path_not_current_folder(self):
        shim = self.fake_reader("{}")
        got, _ = savefile.find(types.SimpleNamespace(sf_save_reader=None), path=os.path.dirname(shim))
        self.assertIsNotNone(got)
        old = os.getcwd()
        os.chdir(os.path.dirname(shim))
        try:
            got, _ = savefile.find(types.SimpleNamespace(sf_save_reader=None), path="." + os.pathsep + "")
        finally:
            os.chdir(old)
        self.assertIsNone(got)

    def test_read_runs_reader(self):
        shim = self.fake_reader(json.dumps(DUMP))
        s = savefile.read(shim, self.save_file())
        self.assertEqual(len(s.plugins), 5)

    def test_read_asks_for_no_records(self):
        # the reader fails unless it is run as `dump <save> --json --no-records` (the light dump)
        body = json.dumps(DUMP)
        js = write(os.path.join(self.tmp, "bin", "strict.py"),
                   "import sys\nif '--no-records' not in sys.argv or '--json' not in sys.argv or sys.argv[1] != 'dump':\n"
                   "    sys.stderr.write('error: wrong arguments\\n'); sys.exit(2)\n"
                   "sys.stdout.write(%r)\n" % body)
        if os.name == "nt":
            shim = write(os.path.join(self.tmp, "bin", "strict.cmd"), '@"%s" "%s" %%*\r\n' % (sys.executable, js))
        else:
            shim = write(os.path.join(self.tmp, "bin", "strict.sh"), '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, js))
            os.chmod(shim, 0o755)
        self.assertEqual(len(savefile.read(shim, self.save_file()).plugins), 5)

    def test_read_reader_error_and_bad_json(self):
        with self.assertRaises(savefile.SaveError) as c:
            savefile.read(self.fake_reader("", code=3, err="unsupported save version 99\n"), self.save_file())
        self.assertIn("unsupported save version 99", str(c.exception))
        with self.assertRaises(savefile.SaveError):
            savefile.read(self.fake_reader("garbage"), self.save_file())
        with self.assertRaises(savefile.SaveError):
            savefile.read(self.fake_reader("{}"), os.path.join(self.tmp, "missing.sfs"))

    def test_read_exit_1_with_json_is_a_save(self):
        # sf-save-reader exits 1 when it read the save with warnings; with --json they are in the JSON, not on
        # stderr (review round 4): save.Warnings (header, plugin list) and body.warnings (change records).
        d = json.loads(json.dumps(DUMP))
        d["save"]["Warnings"] = ["plugin list ended at 0x12, expected 0x20 from PluginInfoSize"]
        d["body"] = {"warnings": ["change records end at 0x99, slot [5] is 0x9A"], "records": []}
        s = savefile.read(self.fake_reader(json.dumps(d), code=1), self.save_file())
        self.assertEqual(len(s.plugins), 5)
        self.assertEqual(s.warnings, ["plugin list ended at 0x12, expected 0x20 from PluginInfoSize"])
        # change-record warnings alone don't make the plugin list doubtful
        d["save"]["Warnings"] = []
        self.assertEqual(savefile.read(self.fake_reader(json.dumps(d), code=1), self.save_file()).warnings, [])
        self.assertEqual(savefile.read(self.fake_reader(json.dumps(DUMP)), self.save_file()).warnings, [])
        with self.assertRaises(savefile.SaveError) as c:
            savefile.read(self.fake_reader("", code=1, err="warning: cut short\n"), self.save_file())
        self.assertIn("cut short", str(c.exception))
        with self.assertRaises(savefile.SaveError):
            savefile.read(self.fake_reader(json.dumps(DUMP), code=2, err="usage\n"), self.save_file())

    def test_read_error_shows_the_reason_and_the_fix(self):
        # review round 4: sf-save-reader prints "error: <save>: <reason>" and then "fix: ..."; the reason is kept
        err = "error: a.sfs: unexpected end of data\nfix: run again with --verbose to see what was read\n"
        with self.assertRaises(savefile.SaveError) as c:
            savefile.read(self.fake_reader("", code=3, err=err), self.save_file())
        self.assertIn("error: a.sfs: unexpected end of data fix: run again", str(c.exception))
        usage = "error: no command\n\nusage: sf-save-reader dump <save>\n  more usage\n"
        with self.assertRaises(savefile.SaveError) as c:
            savefile.read(self.fake_reader("", code=2, err=usage), self.save_file())
        self.assertIn("error: no command", str(c.exception))
        self.assertNotIn("more usage", str(c.exception))

    @unittest.skipUnless(os.name == "nt", "a .cmd reader runs through cmd.exe only on Windows")
    def test_read_through_cmd_wrapper_refuses_cmd_characters(self):
        # review round 6: with a .cmd/.bat reader, "&" in a save's name would start a second command in cmd.exe
        shim = self.fake_reader(json.dumps(DUMP))
        bad = write(os.path.join(self.tmp, "a&echo x&.sfs"), "x")
        with self.assertRaises(savefile.SaveError) as c:
            savefile.read(shim, bad)
        self.assertIn(".cmd/.bat wrapper", str(c.exception))
        self.assertIn("--sf-save-reader", str(c.exception))
        # a folder with spaces and ( ) still works: every part is quoted
        ok = write(os.path.join(self.tmp, "My Saves (old)", "b.sfs"), "x")
        self.assertEqual(len(savefile.read(shim, ok).plugins), 5)

    def test_read_cannot_start(self):
        with self.assertRaises(savefile.SaveError):
            savefile.read(os.path.join(self.tmp, "no-such-reader.exe"), self.save_file())


class OrderFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_three_kinds_and_stamp(self):
        lo = [{"enabled": True, "id": n, "name": n, "locked": n == "Starfield.esm"} for n in ("Starfield.esm", "A.esm", "B.esp")]
        write(os.path.join(self.tmp, "x", "vortex-starfield-P-loadorder-backup-20260102-030405.json"), json.dumps(lo))
        write(os.path.join(self.tmp, "x", "vortex-starfield-P-loadorder-classic-backup-20260102-030406.json"), json.dumps(lo))
        write(os.path.join(self.tmp, "plugins.txt"), "# c\r\nStarfield.esm\r\n*A.esm\r\n*B.esp\r\nC.esl\r\n")
        files, notes = orderfiles.scan([self.tmp])
        by = {os.path.basename(f.path): f for f in files}
        self.assertEqual(notes, [])
        v = by["vortex-starfield-P-loadorder-backup-20260102-030405.json"]
        self.assertEqual((v.kind, v.time, v.time_from), ("vortex", LOCAL_STAMP, "name"))
        self.assertEqual(by["vortex-starfield-P-loadorder-classic-backup-20260102-030406.json"].kind, "vortex-classic")
        p = by["plugins.txt"]
        self.assertEqual((p.kind, p.time_from), ("plugins-txt", "modified"))
        self.assertEqual(p.entries[-1], ("C.esl", False))
        self.assertEqual(p.names, ["A.esm", "B.esp", "C.esl"])  # Starfield.esm is official: left out

    def test_blueprintships_files_are_left_out(self):
        # review round 7: the game places every BlueprintShips- file itself (a Creation's too), so none is a mod
        # place in an order file
        lo = [{"enabled": True, "id": n, "name": n, "locked": False}
              for n in ("sfta06.esm", "BlueprintShips-SFTA06.esm", "A.esm", "BlueprintShips-ShipMod.esm")]
        write(os.path.join(self.tmp, "vortex-starfield-P-loadorder-backup-20260102-030405.json"), json.dumps(lo))
        f = orderfiles.scan([self.tmp])[0][0]
        self.assertEqual(f.names, ["sfta06.esm", "A.esm"])
        self.assertEqual(f.enabled_names, ["sfta06.esm", "A.esm"])

    def test_modlist_refused_with_reason_and_others_skipped(self):
        write(os.path.join(self.tmp, "vortex-starfield-P-modlist-backup-20260102-030405.json"),
              json.dumps([{"name": "Mod", "game": "starfield", "modId": 1, "vortexId": "Mod 1", "enabled": True}]))
        write(os.path.join(self.tmp, "notes.txt"), "just some words\n")
        write(os.path.join(self.tmp, "bad.json"), "{nope")
        write(os.path.join(self.tmp, "empty.txt"), "")
        write(os.path.join(self.tmp, "readme.md"), "ignored")
        files, notes = orderfiles.scan([self.tmp, os.path.join(self.tmp, "missing")])
        self.assertEqual(files, [])
        text = "\n".join(notes)
        self.assertIn("Vortex modlist", text)
        self.assertIn("notes.txt", text)
        self.assertIn("bad.json", text)
        self.assertIn("empty.txt", text)
        self.assertIn("not a folder", text)
        self.assertNotIn("readme.md", text)

    def test_extension_load_order_with_mod_ids_is_read(self):
        # The Modlist Backup extension's load order entries also name the mod that holds each plugin ("modId",
        # "data"); that is a load order, not a modlist.
        lo = [{"enabled": True, "id": "Starfield.esm", "name": "Starfield.esm", "locked": True, "modId": None,
               "data": None},
              {"enabled": True, "id": "alpha.esm", "name": "alpha.esm", "locked": False,
               "modId": "Alpha Mod-1-1-0-1700000000", "data": None},
              {"enabled": False, "id": "beta.esp", "name": "beta.esp", "locked": False, "modId": None, "data": None}]
        write(os.path.join(self.tmp, "vortex-starfield-P-loadorder-backup-20260102-030405.json"), json.dumps(lo))
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual(notes, [])
        self.assertEqual((files[0].kind, files[0].entries), ("vortex", [("Starfield.esm", True), ("alpha.esm", True),
                                                                         ("beta.esp", False)]))

    def test_vortex_own_export_wrapper_is_an_order_file(self):
        # 0.4.2: Vortex's own Load Order Export ({"version", "loadOrderId", "entries"}) is a vote in --orders; 0.4.1
        # skipped it as "not a list of entries"
        lo = [{"enabled": n != "beta.esp", "id": n, "name": n, "locked": n == "Starfield.esm"}
              for n in ("Starfield.esm", "alpha.esm", "beta.esp")]
        write(os.path.join(self.tmp, "vortex-own-export-20260102-030405.json"),
              json.dumps({"version": 1, "loadOrderId": "default", "entries": lo}))
        write(os.path.join(self.tmp, "other.json"), json.dumps({"version": 1, "items": lo}))
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual([(f.kind, f.entries, f.time_from) for f in files],
                         [("vortex", [("Starfield.esm", True), ("alpha.esm", True), ("beta.esp", False)], "name")])
        self.assertEqual(len(notes), 1)
        self.assertIn("other.json", notes[0])

    def test_list_with_only_comments_is_an_empty_order(self):
        # review round 5: Plugins.txt (or a Vortex plugins export) with no mods enabled is a real, empty order
        write(os.path.join(self.tmp, "plugins-20260102-030405.txt"), "# Automatically generated by Vortex\r\n\r\n")
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual(notes, [])
        self.assertEqual((files[0].kind, files[0].entries), ("plugins-txt", []))

    def test_blank_text_file_says_no_plugins(self):
        write(os.path.join(self.tmp, "notes.txt"), "\r\n\r\n")
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual(files, [])
        self.assertIn("no plugins in it", notes[0])

    def test_deeply_nested_json_is_a_note(self):
        # review round 3: json.load raises RecursionError, which must not stop the run
        write(os.path.join(self.tmp, "loadorder.json"), "[" * 100000)
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual(files, [])
        self.assertTrue(any("not valid JSON" in n for n in notes), notes)

    def test_skipped_files_are_one_note_per_reason(self):
        # 0.4.1: a Vortex export folder skips one modlist per export set (144 notes on a real folder)
        ml = json.dumps([{"name": "Mod", "game": "starfield", "modId": 1, "vortexId": "Mod 1", "enabled": True}])
        for i in range(6):
            write(os.path.join(self.tmp, f"vortex-starfield-P-modlist-backup-2026010{i}-030405.json"), ml)
        write(os.path.join(self.tmp, "notes.txt"), "just some words\n")
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual(files, [])
        self.assertEqual(len(notes), 2, notes)
        grouped = [n for n in notes if "Vortex modlist" in n][0]
        self.assertTrue(grouped.startswith("6 files skipped, a Vortex modlist"), grouped)
        self.assertIn("and 3 more (--log names each)", grouped)
        self.assertIn("modlist-backup-20260100-030405.json", grouped)
        self.assertTrue([n for n in notes if "notes.txt: skipped," in n], notes)

    def test_paths_in_notes_are_escaped(self):
        # 0.4.1: a bidi override in a file or folder name can't rewrite the terminal line
        try:
            write(os.path.join(self.tmp, "evil‮txt.json"), "{nope")
        except OSError:
            self.skipTest("this file system refuses the name")
        _, notes = orderfiles.scan([self.tmp, os.path.join(self.tmp, "gone‮")])
        text = "\n".join(notes)
        self.assertNotIn("‮", text)
        self.assertIn("evil\\u202etxt.json", text)
        self.assertIn("gone\\u202e: not a folder", text)

    def test_same_file_read_once_across_folders(self):
        write(os.path.join(self.tmp, "plugins.txt"), "*A.esm\n")
        files, _ = orderfiles.scan([self.tmp, self.tmp])
        self.assertEqual(len(files), 1)


class LogCollectorZipTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def make(self, name, members):
        path = os.path.join(self.tmp, name)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for m, data in members.items():
                z.writestr(m, data)
        return path

    def test_reads_plugins_txt_member(self):
        self.make("StarfieldLogs-20260102-030405.zip",
                  {r"appdata\Plugins.txt": "# c\r\n*A.esm\r\nB.esp\r\n", "logs/other.log": "x"})
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual(notes, [])
        self.assertEqual(len(files), 1)
        f = files[0]
        self.assertEqual((f.kind, f.time, f.time_from), ("log-collector", LOCAL_STAMP, "name"))
        self.assertEqual(f.entries, [("A.esm", True), ("B.esp", False)])
        self.assertEqual(f.to_dict()["kind"], "log-collector")

    def test_stamp_before_the_title_in_the_zip_name(self):
        # sf-log-collector puts the player's title after the stamp: StarfieldLogs-<stamp>-<title>.zip
        self.make("StarfieldLogs-20260102-030405-Missing-mod-warning.zip", {"appdata/Plugins.txt": "*A.esm\n"})
        files, _ = orderfiles.scan([self.tmp])
        self.assertEqual((files[0].time, files[0].time_from), (LOCAL_STAMP, "name"))

    def test_forward_slash_member_and_modified_time(self):
        self.make("logs.zip", {"AppData/plugins.txt": "*A.esm\n"})
        files, _ = orderfiles.scan([self.tmp])
        self.assertEqual((files[0].kind, files[0].time_from), ("log-collector", "modified"))

    def test_member_with_only_comments_is_an_empty_order(self):
        # review round 5: a log zip taken while no mods were enabled
        self.make("StarfieldLogs-20260102-030405.zip", {"appdata/Plugins.txt": "# This file is used by Starfield\r\n"})
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual(notes, [])
        self.assertEqual((files[0].kind, files[0].entries), ("log-collector", []))

    def test_member_outside_appdata_is_skipped(self):
        self.make("a.zip", {"other/Plugins.txt": "*A.esm\n", "Plugins.txt": "*A.esm\n"})
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual(files, [])
        self.assertEqual(len(notes), 1)
        self.assertIn("no appdata/Plugins.txt", notes[0])

    def test_too_big_member_is_skipped_and_not_extracted(self):
        big = "*A.esm\n" + ("#" * 80 + "\n") * (orderfiles.ZIP_MAX_BYTES // 81 + 10)
        self.make("big.zip", {"appdata/Plugins.txt": big})
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual(files, [])
        self.assertIn("too big", notes[0])
        self.assertEqual(sorted(os.listdir(self.tmp)), ["big.zip"])

    def test_broken_zip_and_non_plugin_member(self):
        write(os.path.join(self.tmp, "broken.zip"), "not a zip")
        self.make("text.zip", {"appdata/Plugins.txt": "hello world\n"})
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual(files, [])
        self.assertEqual(len(notes), 2)
        self.assertTrue(any("not a readable zip" in n for n in notes))
        self.assertTrue(any("isn't a plugins list" in n for n in notes))

    def test_corrupt_deflate_data_is_a_note(self):
        # review round 1: zipfile raises zlib.error (not BadZipFile) for a bad deflate stream; one bad zip is a note
        path = self.make("StarfieldLogs-20260102-030405.zip", {"appdata/Plugins.txt": "*A.esm\n" * 50})
        with open(path, "r+b") as f:
            f.seek(30 + len("appdata/Plugins.txt"))   # the first byte of the member's deflate data
            f.write(b"\xff")                           # block type 3 is reserved: zlib refuses it
        files, notes = orderfiles.scan([self.tmp])
        self.assertEqual(files, [])
        self.assertIn("not a readable zip", notes[0])

    def test_enabled_names(self):
        f = orderfiles.OrderFile("x", "plugins-txt", [("Starfield.esm", True), ("A.esm", True), ("B.esm", False)],
                                 LOCAL_STAMP)
        self.assertEqual(f.names, ["A.esm", "B.esm"])
        self.assertEqual(f.enabled_names, ["A.esm"])

if __name__ == "__main__":
    unittest.main()
