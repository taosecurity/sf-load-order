"""0.4.0 step 3: `sf-load-order from-save` (made-up saves, plugins and a fake sf-save-reader only)."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from sf_load_order import cli, fromsave
from tests import fixtures

DUMP = {"schemaVersion": 1, "save": {
    "PlayerName": "Test Pilot", "PlayerLevel": 12, "SaveTimeUtc": "2026-01-02T03:04:05Z",
    "Plugins": [
        {"Name": "Starfield.esm", "Kind": "full"},
        {"Name": "Alpha.esm", "Kind": "full"},
        {"Name": "Beta.esm", "Kind": "full"},
        {"Name": "Gamma.esm", "Kind": "light", "CreationName": "Gamma Pack", "CreationId": "TM_9"},
        {"Name": "Delta.esm", "Kind": "light"},
    ]}}


def write(path, text, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, encoding=None if "b" in mode else "utf-8", newline="") as f:
        f.write(text)
    return path


class FromSaveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.out = os.path.join(self.tmp, "out")
        self.save = write(os.path.join(self.tmp, "a.sfs"), "x")
        self.reader = self.fake_reader(json.dumps(DUMP))

    def fake_reader(self, body, code=0, err=""):
        js = write(os.path.join(self.tmp, "bin", "reader.py"),
                   "import sys\nsys.stdout.write(%r)\nsys.stderr.write(%r)\nsys.exit(%d)\n" % (body, err, code))
        if os.name == "nt":
            shim = write(os.path.join(self.tmp, "bin", "r.cmd"), '@"%s" "%s" %%*\r\n' % (sys.executable, js))
        else:
            shim = write(os.path.join(self.tmp, "bin", "r.sh"), '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, js))
            os.chmod(shim, 0o755)
        return shim

    def go(self, *extra):
        argv = ["from-save", self.save, "--sf-save-reader", self.reader, "--out", self.out, "--quiet"] + list(extra)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch("sf_load_order.paths.shell_documents",
                                                         return_value=os.path.join(self.tmp, "Documents")):
            code = cli.main(argv)
        return code, buf.getvalue()

    def read(self, name):
        with open(os.path.join(self.out, name), "rb") as f:
            return f.read()

    def order_file(self, *names):
        return write(os.path.join(self.tmp, "orders", "plugins-20260101-000000.txt"),
                     "\n".join("*" + n for n in names) + "\n")

    def test_both_formats_and_report(self):
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertIn("RESULT: 5 plugins ordered", out)
        raw = self.read("plugins.txt")
        self.assertIn(b"\r\n", raw)
        names = [l.lstrip("*") for l in raw.decode().splitlines() if l and not l.startswith("#")]
        self.assertNotIn("Starfield.esm", names)           # official plugins are left out, as the game's file does
        self.assertTrue(all(l.startswith("*") for l in raw.decode().splitlines() if l and not l.startswith("#")))
        self.assertLess(names.index("Alpha.esm"), names.index("Beta.esm"))   # each list keeps the save's order
        self.assertLess(names.index("Gamma.esm"), names.index("Delta.esm"))
        v = json.loads(self.read("vortex-loadorder-from-save.json"))
        self.assertEqual(v[0], {"enabled": True, "id": "Starfield.esm", "name": "Starfield.esm", "locked": True})
        self.assertEqual(v[1]["id"], "alpha.esm")
        self.assertFalse(v[1]["locked"])
        self.assertIn("How sure each place is", self.read("from-save-report.txt").decode())

    def test_bad_names_in_the_save_never_reach_plugins_txt(self):
        # review round 1: a crafted save name must not add lines to the plugins.txt written from it
        d = json.loads(json.dumps(DUMP))
        d["save"]["Plugins"].append({"Name": "Mod.esm\r\n*Evil.esp", "Kind": "full"})
        self.reader = self.fake_reader(json.dumps(d))
        code, out = self.go()
        self.assertEqual(code, 0, out)
        lines = self.read("plugins.txt").decode().splitlines()
        self.assertNotIn("*Evil.esp", lines)
        self.assertFalse(any("Mod.esm" in l for l in lines))
        self.assertIn("left out", self.read("from-save-report.txt").decode())

    def test_blueprintships_files_go_last_and_stay_out_of_plugins_txt(self):
        # review round 7: the game places every BlueprintShips- file itself, after every other plugin, and removes
        # its Plugins.txt line; a Creation's one (BlueprintShips-SFTA06.esm) is in the save all the same
        d = json.loads(json.dumps(DUMP))
        d["save"]["Plugins"][2:2] = [{"Name": "sfta06.esm", "Kind": "full"},
                                     {"Name": "BlueprintShips-SFTA06.esm", "Kind": "full"}]
        self.reader = self.fake_reader(json.dumps(d))
        code, out = self.go()
        self.assertEqual(code, 0, out)
        lines = self.read("plugins.txt").decode().splitlines()
        self.assertIn("*sfta06.esm", lines)
        self.assertFalse(any("blueprintships" in l.lower() for l in lines), lines)
        v = json.loads(self.read("vortex-loadorder-from-save.json"))
        self.assertEqual(v[-1], {"enabled": True, "id": "BlueprintShips-SFTA06.esm",
                                 "name": "BlueprintShips-SFTA06.esm", "locked": True})
        self.assertNotIn("BlueprintShips-SFTA06.esm", self.read("from-save-report.txt").decode().split(
            "What you need")[-1])

    def test_a_creations_sfbgs_file_is_in_plugins_txt(self):
        # 0.4.2: the game's own Plugins.txt lists a Creation's SFBGS file (SFBGS009.esm) among the mods, so the one
        # from-save writes must too; only the official list (SFBGS050.esm) and BlueprintShips files stay out
        d = json.loads(json.dumps(DUMP))
        d["save"]["Plugins"][2:2] = [{"Name": "SFBGS050.esm", "Kind": "full"}, {"Name": "SFBGS009.esm", "Kind": "full"},
                                     {"Name": "BlueprintShips-SFBGS009.esm", "Kind": "full"}]
        self.reader = self.fake_reader(json.dumps(d))
        code, out = self.go()
        self.assertEqual(code, 0, out)
        lines = self.read("plugins.txt").decode().splitlines()
        self.assertIn("*SFBGS009.esm", lines)
        self.assertNotIn("*SFBGS050.esm", lines)
        self.assertFalse(any("blueprintships" in l.lower() for l in lines), lines)
        v = {e["name"]: e["locked"] for e in json.loads(self.read("vortex-loadorder-from-save.json"))}
        self.assertEqual((v["sfbgs009.esm"], v["SFBGS050.esm"]), (False, True))  # mods go in lower case
        self.assertIn("SFBGS009.esm", self.read("from-save-report.txt").decode().split("What you need")[-1])

    def test_default_out_is_not_the_main_report_folder(self):
        self.assertEqual(fromsave.parser().parse_args(["a.sfs"]).out, "sf-load-order-from-save")

    def test_single_format(self):
        self.assertEqual(self.go("--format", "plugins-txt")[0], 0)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "plugins.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.out, "vortex-loadorder-from-save.json")))
        shutil.rmtree(self.out)
        self.assertEqual(self.go("--format", "vortex")[0], 0)
        self.assertFalse(os.path.exists(os.path.join(self.out, "plugins.txt")))
        self.assertTrue(os.path.isfile(os.path.join(self.out, "vortex-loadorder-from-save.json")))

    def test_order_file_votes_move_a_plugin(self):
        self.order_file("Alpha.esm", "Gamma.esm", "Delta.esm", "Beta.esm")
        code, _ = self.go("--format", "plugins-txt", "--orders", os.path.join(self.tmp, "orders"))
        self.assertEqual(code, 0)
        lines = [l for l in self.read("plugins.txt").decode().splitlines() if l.startswith("*")]
        self.assertEqual(lines, ["*Alpha.esm", "*Gamma.esm", "*Delta.esm", "*Beta.esm"])

    def test_what_you_need(self):
        data = os.path.join(self.tmp, "Data")
        write(os.path.join(data, "Starfield.esm"), "")
        write(os.path.join(data, "Alpha.esm"), "")
        code, _ = self.go("--data", data, "--json")
        self.assertEqual(code, 0)
        need = {r["name"]: r for r in json.loads(self.read("from-save.json"))["what_you_need"]}
        self.assertEqual(need["Alpha.esm"]["status"], "installed")
        self.assertEqual(need["Gamma.esm"]["status"], "creation")
        self.assertIn("Gamma Pack", need["Gamma.esm"]["detail"])
        self.assertIn("Creations menu", need["Gamma.esm"]["detail"])
        self.assertEqual(need["Beta.esm"]["status"], "not-found")
        self.assertNotIn("Starfield.esm", need)
        txt = self.read("from-save-report.txt").decode()
        self.assertIn("What you need:", txt)
        self.assertIn("Beta.esm: not found", txt)

    def test_a_creation_in_documents_is_installed(self):
        # 0.5.1 looked only in --data, and said to get such a Creation from the Creations menu
        data = os.path.join(self.tmp, "Data")
        docs = os.path.join(self.tmp, "Documents", "My Games", "Starfield", "Data")
        fixtures.plugin(os.path.join(data, "Starfield.esm"))
        fixtures.plugin(os.path.join(data, "Alpha.esm"))
        fixtures.plugin(os.path.join(docs, "Gamma.esm"), masters=["Starfield.esm", "Beta.esm"], kind="L")
        code, _ = self.go("--data", data, "--json")
        self.assertEqual(code, 0)
        d = json.loads(self.read("from-save.json"))
        need = {r["name"]: r for r in d["what_you_need"]}
        self.assertEqual((need["Gamma.esm"]["status"], need["Gamma.esm"]["detail"]), ("installed", "in " + docs))
        self.assertEqual((need["Alpha.esm"]["status"], need["Alpha.esm"]["detail"]), ("installed", ""))
        txt = self.read("from-save-report.txt").decode()
        self.assertIn("  1 plugin(s) installed in Data.\r\n  1 plugin(s) installed in the Creations folder in "
                      "Documents.\r\n", txt)
        self.assertNotIn("Creations menu", txt)
        order = [e["name"] for e in d["order"]]  # its masters are read there too
        self.assertLess(order.index("Beta.esm"), order.index("Gamma.esm"))
        self.go("--json")  # without --data nothing is looked up, as before
        need = {r["name"]: r for r in json.loads(self.read("from-save.json"))["what_you_need"]}
        self.assertEqual(need["Gamma.esm"]["status"], "creation")

    def test_no_data_says_not_checked(self):
        self.go()
        self.assertIn("Pass --data", self.read("from-save-report.txt").decode())

    def test_vortex_profile_names_the_mod(self):
        ex = os.path.join(self.tmp, "ex")
        write(os.path.join(ex, "vortex-starfield-P1-modlist-20260101-000000.json"),
              json.dumps([{"name": "Beta Mod", "vortexId": "beta-1", "enabled": False, "plugins": ["beta.esm"]},
                          {"name": "Delta\x1b[2J Mod", "vortexId": "delta-1", "enabled": True,
                           "plugins": ["Delta.esm"]}]))
        write(os.path.join(ex, "vortex-starfield-P1-loadorder-20260101-000000.json"), "[]")
        data = os.path.join(self.tmp, "Data")
        write(os.path.join(data, "Alpha.esm"), "")
        self.go("--data", data, "--vortex-profile", "P1", "--vortex-exports", ex, "--json")
        need = {r["name"]: r for r in json.loads(self.read("from-save.json"))["what_you_need"]}
        self.assertEqual(need["Beta.esm"]["status"], "vortex-off")
        self.assertIn("Beta Mod", need["Beta.esm"]["detail"])
        self.assertEqual(need["Delta.esm"]["status"], "vortex")
        self.assertIn("Delta\\u001b[2J Mod", need["Delta.esm"]["detail"])  # round 4: mod names are escaped

    def test_vortex_profile_without_export_is_a_note(self):
        code, _ = self.go("--vortex-profile", "Nope", "--vortex-exports", self.tmp)
        self.assertEqual(code, 0)
        self.assertIn("Vortex mods not looked up", self.read("from-save-report.txt").decode())

    def test_json_has_the_same_facts(self):
        self.go("--json")
        d = json.loads(self.read("from-save.json"))
        self.assertEqual([e["name"] for e in d["order"]][0], "Starfield.esm")
        self.assertEqual(d["counts"]["official"], 1)
        self.assertEqual(d["save"]["player"], "Test Pilot")

    def test_errors_exit_2(self):
        for args, why in ((["--sf-save-reader", os.path.join(self.tmp, "nope.exe")], "doesn't exist"),
                          (["--data", os.path.join(self.tmp, "nodata")], "is not a folder")):
            code, out = self.go(*args)
            self.assertEqual(code, 2)
            self.assertIn(why, out)
        self.reader = self.fake_reader("", code=1, err="bad save version")
        code, out = self.go()
        self.assertEqual(code, 2)
        self.assertIn("bad save version", out)
        self.save = os.path.join(self.tmp, "missing.sfs")
        self.assertEqual(self.go()[0], 2)

    def test_out_inside_an_orders_folder_is_refused(self):
        self.order_file("ModA.esm")
        orders = os.path.join(self.tmp, "orders")
        self.out = os.path.join(orders, "est")
        code, out = self.go("--orders", orders)
        self.assertEqual(code, 2)
        self.assertIn("inside the --orders folder", out)
        self.assertFalse(os.path.exists(self.out))
        self.out = os.path.join(self.tmp, "orders-out")  # a name that only starts like the folder is fine
        self.assertEqual(self.go("--orders", orders)[0], 0)
        # review round 3: also when the --orders folder doesn't exist yet
        later = os.path.join(self.tmp, "later")
        self.out = os.path.join(later, "est")
        code, out = self.go("--orders", later)
        self.assertEqual(code, 2)
        self.assertIn("inside the --orders folder", out)
        self.assertFalse(os.path.exists(later))

    def test_out_in_an_mo2_profile_folder_is_refused(self):
        # 0.5.1 replaced the profile's plugins.txt
        inst = fixtures.mo2(os.path.join(self.tmp, "MO2"), "Default", [("M", True, {"Alpha.esm": {}})])
        self.out = os.path.join(inst, "profiles", "Default")
        before = {n: self.read(n) for n in os.listdir(self.out)}
        code, out = self.go()
        self.assertEqual(code, 2, out)
        self.assertIn("would replace the plugins.txt of the Mod Organizer 2 profile in that folder", out)
        self.assertEqual({n: self.read(n) for n in os.listdir(self.out)}, before)
        self.assertEqual(self.go("--format", "vortex")[0], 0)  # writes no plugins.txt
        self.assertEqual(self.read("plugins.txt"), before["plugins.txt"])
        os.remove(os.path.join(self.out, "modlist.txt"))  # an earlier run's own folder: written again
        self.assertEqual(self.go()[0], 0)

    def test_out_in_a_vortex_profile_folder_is_refused(self):
        # 0.5.3 replaced the plugins.txt that Vortex keeps for the profile
        self.out = os.path.join(self.tmp, "Vortex", "starfield", "profiles", "AbC123")
        write(os.path.join(self.out, "plugins.txt"), "*Mine.esm\n")
        code, out = self.go()
        self.assertEqual(code, 2, out)
        self.assertIn("would replace the plugins.txt that Vortex keeps for the profile", out)
        self.assertEqual(os.listdir(self.out), ["plugins.txt"])
        self.assertEqual(self.read("plugins.txt"), b"*Mine.esm\n")
        self.assertEqual(self.go("--format", "vortex")[0], 0)  # writes no plugins.txt
        self.assertEqual(self.read("plugins.txt"), b"*Mine.esm\n")

    def test_reader_warnings_are_a_note(self):
        # review round 3: exit 1 is a read save, but the report says the list may be wrong; round 4: the
        # warnings are in the JSON's save.Warnings, as sf-save-reader writes them
        d = json.loads(json.dumps(DUMP))
        d["save"]["Warnings"] = ["plugin list ended at 0x12"]
        self.reader = self.fake_reader(json.dumps(d), code=1)
        code, out = self.go("--json")
        self.assertEqual(code, 0, out)
        report = self.read("from-save-report.txt").decode("utf-8")
        self.assertIn("1 warning(s)", report)
        self.assertIn("plugin list ended at 0x12", report)
        d = json.loads(self.read("from-save.json"))
        self.assertEqual(d["save"]["warnings"], ["plugin list ended at 0x12"])
        self.assertTrue(any("warning(s)" in n for n in d["notes"]))

    def test_quiet_shows_a_mistyped_orders_folder(self):
        # 0.4.1: the note was only in the report file
        code, out = self.go("--orders", os.path.join(self.tmp, "ordres"))
        self.assertEqual(code, 0, out)
        self.assertIn("Note: " + os.path.join(self.tmp, "ordres") + ": not a folder, skipped", out)
        self.assertEqual(out.count("RESULT:"), 1)

    def test_unsure_is_one_word_in_heading_and_result(self):
        # 0.4.1: the heading said "guessed" for sort and guessed places, the RESULT line too
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"RESULT: 5 plugins ordered, \d+ unsure \(out: ")
        report = self.read("from-save-report.txt").decode()
        self.assertIn("Unsure places (", report)
        self.assertNotIn("Places that were guessed", report)

    def test_log_inside_a_new_out_folder(self):
        # 0.4.1: --out is made before --log is opened, so the first run can log into it
        log_path = os.path.join(self.out, "run.log")
        code, out = self.go("--log", log_path)
        self.assertEqual(code, 0, out)
        self.assertGreater(os.path.getsize(log_path), 0)

    def test_refused_log_leaves_no_new_out_folder(self):
        # 0.4.2: --out was made for a --log inside it before --log was checked, so a refused run left empty folders
        self.out = os.path.join(self.tmp, "new", "out")
        code, out = self.go("--log", os.path.join(self.out, "plugins.txt"))
        self.assertEqual(code, 2)
        self.assertIn("for --log: it names a load order file", out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "new")))
        # a folder that was already there stays
        os.makedirs(self.out)
        code, out = self.go("--log", os.path.join(self.out, "plugins.txt"))
        self.assertEqual(code, 2)
        self.assertTrue(os.path.isdir(self.out))

    def test_log_inside_an_orders_folder_is_refused(self):
        # 0.4.1
        kept = self.order_file("Alpha.esm", "Beta.esm")
        notes = write(os.path.join(os.path.dirname(kept), "my-notes.txt"), "*Alpha.esm\n")
        code, out = self.go("--orders", os.path.dirname(kept), "--log", notes)
        self.assertEqual(code, 2)
        self.assertIn("inside the --orders folder", out)
        with open(notes, encoding="utf-8") as f:
            self.assertIn("Alpha.esm", f.read())

    def test_unwritable_out_exits_2(self):
        blocker = write(os.path.join(self.tmp, "file"), "x")
        self.out = os.path.join(blocker, "sub")
        code, out = self.go()
        self.assertEqual(code, 2)
        self.assertIn("RESULT: CANNOT CHECK", out)


if __name__ == "__main__":
    unittest.main()
