"""0.4.0 step 4: `sf-load-order match-saves` (made-up saves, plugins and a fake sf-save-reader only)."""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

from sf_load_order import cli, matchsaves

DUMP = {"schemaVersion": 1, "save": {
    "PlayerName": "Test Pilot", "PlayerLevel": 12, "SaveTimeUtc": "2026-01-02T03:04:05Z",
    "Plugins": [
        {"Name": "Starfield.esm", "Kind": "full"},
        {"Name": "Alpha.esm", "Kind": "full"},
        {"Name": "Beta.esm", "Kind": "full"},
        {"Name": "Gamma.esm", "Kind": "light"},
        {"Name": "Delta.esm", "Kind": "light"},
    ]}}


def write(path, text, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, encoding=None if "b" in mode else "utf-8", newline="") as f:
        f.write(text)
    return path


class PairTests(unittest.TestCase):
    def test_pairs_in_order(self):
        self.assertEqual(matchsaves._pairs_in_order([]), (0, 0))
        self.assertEqual(matchsaves._pairs_in_order([5]), (0, 0))
        self.assertEqual(matchsaves._pairs_in_order([1, 2, 3]), (3, 3))
        self.assertEqual(matchsaves._pairs_in_order([3, 2, 1]), (3, 0))
        self.assertEqual(matchsaves._pairs_in_order([1, 3, 2]), (3, 2))

    def test_parse_time(self):
        self.assertEqual(matchsaves.parse_time("2026-01-02T03:04:05Z").hour, 3)
        # review round 1: Python 3.9 and 3.10 read only 3 or 6 fraction digits; .NET writes up to 7
        for text in ("2026-01-02T03:04:05.1Z", "2026-01-02T03:04:05.1234567Z", "2026-01-02T03:04:05.123+00:00"):
            t = matchsaves.parse_time(text)
            self.assertIsNotNone(t, text)
            self.assertEqual((t.hour, t.minute, t.second), (3, 4, 5))
        self.assertEqual(matchsaves.parse_time("2026-01-02T03:04:05.1234567Z").microsecond, 123456)
        self.assertIsNone(matchsaves.parse_time("nonsense"))
        self.assertIsNone(matchsaves.parse_time(None))


class MatchSavesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.orders = os.path.join(self.tmp, "orders")
        self.save = write(os.path.join(self.tmp, "saves", "a.sfs"), "x")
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

    def order(self, stamp, *names):
        return write(os.path.join(self.orders, f"plugins-{stamp}.txt"), "\n".join("*" + n for n in names) + "\n")

    def go(self, *extra, target=None):
        argv = ["match-saves", target or self.save, "--sf-save-reader", self.reader, "--orders", self.orders] + list(extra)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(argv)
        return code, buf.getvalue()

    def test_readme_and_changelog_example_matches_a_real_run(self):
        """0.4.2: the match-saves Example in README.md and CHANGELOG.md (a made-up save and three order files) prints
        the player line, each match's set %, order %, counts and names, and the RESULT line a real run prints. File names,
        paths and stamps differ by PC time zone and are left out of the comparison."""
        d = {"schemaVersion": 1, "save": {"PlayerName": "Example Pilot", "PlayerLevel": 12,
             "SaveTimeUtc": "2026-03-03T01:15:00Z", "Plugins": [
                 {"Name": "Starfield.esm", "Kind": "full"}, {"Name": "ExampleBase.esm", "Kind": "full"},
                 {"Name": "ExampleQuests.esm", "Kind": "full"}, {"Name": "ExampleAddon.esm", "Kind": "light"},
                 {"Name": "ExampleLights.esm", "Kind": "light"}]}}
        self.reader = self.fake_reader(json.dumps(d))
        names = ["ExampleBase.esm", "ExampleQuests.esm", "ExampleAddon.esm", "ExampleLights.esm"]
        self.order("20260302-190000", *names)
        self.order("20260301-181500", *names[:3])
        self.order("20260303-090000", names[0], names[3])
        code, out = self.go()
        self.assertEqual(code, 0, out)

        def facts(text):
            keep = []
            for ln in text.splitlines():
                ln = ln.strip()
                if ln.startswith(("Player ", "set ", "in the save only: ", "in the file only: ", "RESULT:")):
                    keep.append(re.sub(r"\((plugins-txt|vortex)[^)]*\)", "", ln).replace("  ", " ").strip())
            return keep
        want = facts(out)
        self.assertEqual(len(want), 7, out)
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ("README.md", "CHANGELOG.md"):
            with open(os.path.join(root, name), encoding="utf-8") as f:
                text = f.read()
            if name == "CHANGELOG.md":
                text = re.split(r"^## ", text, flags=re.M)[1]
            m = re.search(r"> \.\\sf-load-order\.cmd match-saves saves --orders.*?\n\n?(?:.*\n)*?.*RESULT: .*", text)
            if not m and name == "CHANGELOG.md":  # the newest entry may show another command
                continue
            self.assertTrue(m, f"no match-saves Example in {name}")
            self.assertEqual(facts(m.group(0)), want, f"the match-saves Example in {name} is out of date")

    def test_best_match_by_set_then_order(self):
        self.order("20260101-000000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm")          # perfect
        self.order("20260101-010000", "Beta.esm", "Alpha.esm", "Gamma.esm", "Delta.esm")          # one pair wrong
        self.order("20260101-020000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm", "Zeta.esm")  # extra plugin
        code, out = self.go("--json")
        self.assertEqual(code, 0, out)
        m = json.loads(out)["saves"][0]["matches"]
        self.assertTrue(m[0]["path"].endswith("plugins-20260101-000000.txt"))
        self.assertEqual((m[0]["set_pct"], m[0]["order_pct"]), (100.0, 100.0))
        self.assertTrue(m[1]["path"].endswith("plugins-20260101-010000.txt"))
        self.assertEqual(m[1]["set_pct"], 100.0)
        self.assertEqual(m[1]["order_pct"], 50.0)    # one pair in the full list wrong, one in the light list right
        self.assertEqual(m[2]["set_pct"], 80.0)
        self.assertEqual(m[2]["extra"], ["Zeta.esm"])

    def test_order_is_compared_in_load_order(self):
        # review round 3: the game loads master plugins first, and the save's lists are in that order, so a file
        # that lists a .esp above a .esm is still the save's order
        d = json.loads(json.dumps(DUMP))
        d["save"]["Plugins"] = [{"Name": "Starfield.esm", "Kind": "full"}, {"Name": "Beta.esm", "Kind": "full"},
                                {"Name": "Alpha.esp", "Kind": "full"}, {"Name": "Gamma.esp", "Kind": "full"}]
        self.reader = self.fake_reader(json.dumps(d))
        self.order("20260101-000000", "Alpha.esp", "Beta.esm", "Gamma.esp")
        self.order("20260101-010000", "Gamma.esp", "Beta.esm", "Alpha.esp")
        m = json.loads(self.go("--json")[1])["saves"][0]["matches"]
        self.assertTrue(m[0]["path"].endswith("plugins-20260101-000000.txt"))
        self.assertEqual(m[0]["order_pct"], 100.0)
        self.assertLess(m[1]["order_pct"], 100.0)

    def test_reader_warnings_are_shown(self):
        # review round 3: sf-save-reader exit 1 reads the save but its warnings may mean the list is incomplete
        d = json.loads(json.dumps(DUMP))
        d["save"]["Warnings"] = ["plugin list ended at 0x12"]  # round 4: where sf-save-reader --json puts them
        self.reader = self.fake_reader(json.dumps(d), code=1)
        self.order("20260101-000000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm")
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertIn("1 warning(s)", out)
        self.assertIn("plugin list ended at 0x12", out)
        r = json.loads(self.go("--json")[1])["saves"][0]
        self.assertEqual(r["warnings"], ["plugin list ended at 0x12"])

    def test_blueprintships_file_in_the_save_doesnt_lower_set(self):
        # review round 7: a save lists a Creation's BlueprintShips file, which the game loads by itself and never
        # keeps in Plugins.txt, so the Plugins.txt the save was made with must still be set 100%
        d = json.loads(json.dumps(DUMP))
        d["save"]["Plugins"] += [{"Name": "sfta06.esm", "Kind": "full"},
                                 {"Name": "BlueprintShips-SFTA06.esm", "Kind": "full"}]
        self.reader = self.fake_reader(json.dumps(d))
        self.order("20260101-000000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm", "sfta06.esm")
        code, out = self.go("--json")
        self.assertEqual(code, 0, out)
        r = json.loads(out)["saves"][0]
        self.assertEqual(r["plugins"], 5)
        m = r["matches"][0]
        self.assertEqual((m["set_pct"], m["missing"], m["extra"]), (100.0, [], []))

    def test_unreadable_big_save_doesnt_stop_the_run(self):
        # review round 7: a save whose output is too big to hold is listed with its reason; the others still run
        self.order("20260101-000000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm")
        write(os.path.join(self.tmp, "saves", "b.sfs"), "x")
        from sf_load_order import savefile
        old = savefile.parse

        def parse(text, path):
            if path.endswith("b.sfs"):
                raise MemoryError()
            return old(text, path)
        savefile.parse = parse
        try:
            code, out = self.go("--json", target=os.path.join(self.tmp, "saves"))
        finally:
            savefile.parse = old
        self.assertEqual(code, 0, out)
        by = {os.path.basename(r["save"]): r for r in json.loads(out)["saves"]}
        self.assertIn("MemoryError", by["b.sfs"]["error"])
        self.assertEqual(by["a.sfs"]["matches"][0]["set_pct"], 100.0)

    def test_no_mods_save_matches_a_no_mods_order(self):
        # review round 5: the game's Plugins.txt with no mods enabled holds only its comment line
        d = json.loads(json.dumps(DUMP))
        d["save"]["Plugins"] = [{"Name": "Starfield.esm", "Kind": "full"}]
        self.reader = self.fake_reader(json.dumps(d))
        self.order("20260101-000000", "Alpha.esm", "Beta.esm")
        write(os.path.join(self.orders, "plugins-20260101-010000.txt"), "# This file is used by Starfield\r\n")
        code, out = self.go("--json")
        self.assertEqual(code, 0, out)
        r = json.loads(out)
        m = r["saves"][0]["matches"]
        self.assertTrue(m[0]["path"].endswith("plugins-20260101-010000.txt"), m)
        self.assertEqual(m[0]["set_pct"], 100.0)

    def test_disabled_plugins_in_an_order_file_dont_count(self):
        # review round 1: a save holds only loaded plugins, so a disabled line is not "in the file"
        write(os.path.join(self.orders, "plugins-20260101-000000.txt"),
              "*Alpha.esm\n*Beta.esm\n*Gamma.esm\n*Delta.esm\n" + "".join(f"Off{i}.esm\n" for i in range(10)))
        write(os.path.join(self.orders, "plugins-20260101-010000.txt"),
              "*Alpha.esm\nBeta.esm\n*Gamma.esm\n*Delta.esm\n")       # Beta.esm off: not the save's order
        m = json.loads(self.go("--json")[1])["saves"][0]["matches"]
        self.assertTrue(m[0]["path"].endswith("plugins-20260101-000000.txt"))
        self.assertEqual((m[0]["set_pct"], m[0]["extra"]), (100.0, []))
        self.assertEqual(m[1]["set_pct"], 75.0)
        self.assertEqual(m[1]["missing"], ["Beta.esm"])

    def test_a_creations_sfbgs_file_counts(self):
        # 0.4.2: a Creation's SFBGS file (SFBGS009.esm) is a Plugins.txt line like a mod's, so an order file without
        # it misses it; the official SFBGS050.esm still doesn't count
        d = json.loads(json.dumps(DUMP))
        d["save"]["Plugins"] += [{"Name": "SFBGS050.esm", "Kind": "full"}, {"Name": "SFBGS009.esm", "Kind": "full"}]
        self.reader = self.fake_reader(json.dumps(d))
        self.order("20260101-000000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm")
        code, out = self.go("--json")
        self.assertEqual(code, 0, out)
        r = json.loads(out)["saves"][0]
        self.assertEqual(r["plugins"], 5)
        self.assertEqual(r["matches"][0]["missing"], ["SFBGS009.esm"])

    def test_plugin_count_leaves_out_official_plugins(self):
        self.order("20260101-000000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm")
        self.assertEqual(json.loads(self.go("--json")[1])["saves"][0]["plugins"], 4)
        self.assertIn("4 plugins besides the game's own", self.go()[1])

    def test_text_names_missing_and_extra_plugins(self):
        # 0.4.1: the text output names the first few, not only --json
        self.order("20260101-000000", "Alpha.esm", "Beta.esm", "Extra1.esm", "Extra2.esm", "Extra3.esm",
                   "Extra4.esm", "Extra5.esm", "Extra6.esm")
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertIn("in the save only: Delta.esm, Gamma.esm", out)
        self.assertIn("in the file only: Extra1.esm, Extra2.esm, Extra3.esm, Extra4.esm, Extra5.esm, and 1 more", out)

    def test_log_inside_an_orders_folder_is_refused(self):
        # 0.4.1: a --log inside an --orders folder could empty a kept copy the run reads
        kept = self.order("20260101-000000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm")
        for target in (kept, os.path.join(self.orders, "run.json")):
            code, out = self.go("--log", target)
            self.assertEqual(code, 2, target)
            self.assertIn("--orders", out)
        with open(kept, encoding="utf-8") as f:
            self.assertIn("Alpha.esm", f.read())
        self.assertFalse(os.path.exists(os.path.join(self.orders, "run.json")))

    def test_log_refuses_a_save_in_a_saves_folder(self):
        # review round 1: a .sfs found through a folder isn't named on the command line; --log must still refuse it
        code, out = self.go("--log", self.save, target=os.path.join(self.tmp, "saves"))
        self.assertEqual(code, 2)
        self.assertIn(".sfs", out)
        with open(self.save) as f:
            self.assertEqual(f.read(), "x")

    def test_ties_prefer_nearest_before_the_save(self):
        self.order("20251231-000000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm")
        self.order("20260101-000000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm")
        self.order("20260103-000000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm")          # after the save
        code, out = self.go("--json")
        m = json.loads(out)["saves"][0]["matches"]
        self.assertEqual([x["path"][-19:-4] for x in m], ["20260101-000000", "20251231-000000", "20260103-000000"])
        self.assertEqual([x["after_save"] for x in m], [False, False, True])

    def test_text_output_marks_after_the_save(self):
        self.order("20260103-000000", "Alpha.esm", "Beta.esm", "Gamma.esm", "Delta.esm")
        code, out = self.go()
        self.assertEqual(code, 0)
        self.assertIn("best match", out)
        self.assertIn("after the save", out)
        self.assertIn("RESULT: 1 save(s) matched against 1 order file(s)", out)

    def test_fewer_than_two_shared_is_100_percent_order(self):
        self.order("20260101-000000", "Alpha.esm", "Other.esm")
        m = json.loads(self.go("--json")[1])["saves"][0]["matches"][0]
        self.assertEqual(m["order_pct"], 100.0)
        self.assertEqual(m["shared"], 1)

    def test_top_limits_the_list(self):
        for i in range(4):
            self.order(f"2026010{i + 1}-000000", "Alpha.esm", "Beta.esm")
        m = json.loads(self.go("--json", "--top", "2")[1])["saves"][0]["matches"]
        self.assertEqual(len(m), 2)

    def test_csv(self):
        self.order("20260101-000000", "Alpha.esm", "Beta.esm")
        code, out = self.go("--csv")
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("save,rank,file"))
        self.assertEqual(len(lines), 2)

    def test_folder_of_saves_and_an_unreadable_save(self):
        self.order("20260101-000000", "Alpha.esm", "Beta.esm")
        write(os.path.join(self.tmp, "saves", "sub", "b.SFS"), "x")
        write(os.path.join(self.tmp, "saves", "notes.txt"), "x")
        code, out = self.go("--json", target=os.path.join(self.tmp, "saves"))
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["saves"]), 2)
        self.reader = self.fake_reader("", code=1, err="bad save version")
        code, out = self.go("--json", target=os.path.join(self.tmp, "saves"))
        self.assertEqual(code, 0)                     # unreadable saves are listed, they don't stop the run
        d = json.loads(out)
        self.assertEqual(len(d["saves"]), 2)
        self.assertIn("bad save version", d["saves"][0]["error"])
        code, out = self.go(target=os.path.join(self.tmp, "saves"))
        self.assertIn("can't read it", out)
        self.assertIn("2 couldn't be read", out)

    def test_read_error_text_is_printable(self):
        # 0.4.2: the "can't read it" line and the CSV error column printed sf-save-reader's text as it came, so a
        # control or bidi character in it could fake a line or rewrite the terminal
        from sf_load_order import savefile
        self.order("20260101-000000", "Alpha.esm", "Beta.esm")

        def bad(reader, path):
            raise savefile.SaveError("bad save\x1b[2J‮version")
        old, savefile.read = savefile.read, bad
        self.addCleanup(setattr, savefile, "read", old)
        code, out = self.go()
        self.assertEqual(code, 0, out)
        self.assertIn("can't read it:", out)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("‮", out)
        self.assertIn("\\u001b[2J\\u202eversion", out)
        code, out = self.go("--csv")
        self.assertNotIn("\x1b", out)
        self.assertNotIn("‮", out)
        self.assertIn("\\u202eversion", out)

    def test_errors_exit_2(self):
        code, out = self.go(target=os.path.join(self.tmp, "nothing.sfs"))
        self.assertEqual(code, 2)
        self.assertIn("no saves found", out)
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        self.assertEqual(self.go(target=empty)[0], 2)
        self.assertEqual(self.go("--top", "0")[0], 2)
        argv = ["match-saves", self.save, "--sf-save-reader", os.path.join(self.tmp, "nope.exe"), "--orders", self.orders]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cli.main(argv), 2)
        self.assertIn("doesn't exist", buf.getvalue())

    def test_no_order_files_is_listed_not_an_error(self):
        os.makedirs(self.orders)
        code, out = self.go()
        self.assertEqual(code, 0)
        self.assertIn("no order files to compare with", out)


if __name__ == "__main__":
    unittest.main()
