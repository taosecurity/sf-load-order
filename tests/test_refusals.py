"""0.5.0: the output refusals and small items left from earlier reviews. Synthetic data only."""
import io
import json
import os
import sys
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sf_load_order import cli, inputs, log  # noqa: E402
from tests import fixtures, test_fromsave, test_roundfour, test_vortex_profile  # noqa: E402


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


def read(path):
    with open(path, "rb") as f:
        return f.read()


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


class RulesJsonDefaults(test_roundfour.Base):
    def test_json_over_the_default_rules_file_or_the_games_plugins_txt_is_refused(self):
        rules = put(os.path.join(self.tmp, "appdata", "sf-load-order", "sf-load-order-rules.json"),
                    json.dumps({"schema": 1, "kind": "user", "rules": []}))
        live = put(os.path.join(self.tmp, "appdata", "Starfield", "Plugins.txt"), "*ExampleA.esm\n")
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": os.path.join(self.tmp, "appdata")}):
            for target in (rules, live):
                before = read(target)
                code, out = run("rules", "list", "--no-loot", "--json", target)
                self.assertEqual(code, 2, out)
                self.assertIn("can't use", out)
                self.assertEqual(read(target), before)
            # an earlier run's own output is no input, so it is written over as before
            old = put(os.path.join(self.tmp, "out.json"), "{}")
            code, out = run("rules", "list", "--no-loot", "--json", old)
            self.assertEqual(code, 0, out)
            # code review round 5: the default rules file is kept when --rules names another one too
            other = put(os.path.join(self.tmp, "other-rules.json"), read(rules).decode())
            before = read(rules)
            code, out = run("rules", "list", "--no-loot", "--rules", other, "--json", rules)
            self.assertEqual(code, 2, out)
            self.assertEqual(read(rules), before)

    def test_json_over_a_rules_file_accept_is_about_to_make_is_refused(self):
        """code review round 6: the rules file isn't there yet on a first run, so --json replaced the rules that
        accept had just written to it."""
        proposed = put(os.path.join(self.tmp, "rules-proposed.json"), json.dumps(
            {"schema": 1, "kind": "user", "rules": [
                {"id": "p-1", "plugin": "ExampleB.esm", "after": ["ExampleA.esm"]}]}))
        state = os.path.join(self.tmp, "state")
        mine = os.path.join(self.tmp, "my-rules.json")
        for target, more in ((os.path.join(state, "sf-load-order-rules.json"), []), (mine, ["--rules", mine])):
            with self.subTest(target):
                code, out = run("rules", "accept", proposed, "--all", "--state", state, *more, "--json", target)
                self.assertEqual(code, 2, out)
                self.assertIn("your rules file", out)
                self.assertFalse(os.path.exists(target))
        code, out = run("rules", "accept", proposed, "--all", "--state", state, "--json",
                        os.path.join(self.tmp, "result.json"))
        self.assertEqual(code, 0, out)

    def test_json_over_a_load_order_file_the_source_finds_is_refused(self):
        """code review round 5: --mo2 and --vortex-profile name a folder or a profile, not the files they read."""
        for name in ("loadorder.txt", "plugins.txt", "vortex-starfield-Default-loadorder-20260101-000000.txt"):
            with self.subTest(name):
                target = put(os.path.join(self.tmp, "mo2", "profiles", "Default", name), "ExampleA.esm\n")
                before = read(target)
                code, out = run("rules", "list", "--no-loot", "--json", target)
                self.assertEqual(code, 2, out)
                self.assertIn("load order file", out)
                self.assertEqual(read(target), before)


class FromSaveOut(test_fromsave.FromSaveTests):
    def test_out_in_the_games_plugins_txt_folder_is_refused(self):
        live = put(os.path.join(self.tmp, "appdata", "Starfield", "Plugins.txt"), "*Live.esm\n")
        self.out = os.path.dirname(live)
        # on a case-sensitive disk (Linux) the run's plugins.txt is another file, so there is nothing to refuse
        same_file = os.path.exists(os.path.join(self.out, "plugins.txt"))
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": os.path.join(self.tmp, "appdata")}):
            code, out = self.go()
            self.assertEqual(read(live), ("*Live.esm" + os.linesep).encode())
            if same_file:
                self.assertEqual(code, 2, out)
                self.assertIn("Plugins.txt", out)
                self.assertIn("Fix:", out)
            else:
                self.assertEqual(code, 0, out)
            self.assertEqual(self.go("--format", "vortex")[0], 0)


# only the new tests here: the base class's tests run in test_fromsave
for _name in dir(test_fromsave.FromSaveTests):
    if _name.startswith("test_"):
        setattr(FromSaveOut, _name, None)


class OutPastAnError(test_roundfour.Base):
    def test_one_file_that_cant_be_compared_doesnt_end_the_check(self):
        out_dir = os.path.join(self.tmp, "appdata", "Starfield")
        put(os.path.join(out_dir, "plugins.txt"), "*ExampleA.esm\n")
        put(os.path.join(self.tmp, "appdata", "Starfield", "Plugins.txt"), "*ExampleA.esm\n")
        args = type("A", (), {})()
        args.out, args.plugins_txt = out_dir, self.ptxt
        real = os.path.samefile

        def samefile(a, b):
            if b == self.ptxt:
                raise OSError("can't stat")
            return real(a, b)

        put(os.path.join(out_dir, "plugins.txt"), "*ExampleA.esm\n")
        with mock.patch("os.path.samefile", samefile):
            why = log.out_refusal(args, {"LOCALAPPDATA": os.path.join(self.tmp, "appdata")})
        if why is None and os.name != "nt":
            self.skipTest("case-sensitive disk: the game's Plugins.txt is another file")
        self.assertIn("writes plugins.txt there", why or "")


class OutInMo2ProfilesDirectory(test_roundfour.Base):
    def test_the_inis_profiles_directory_is_honored(self):
        mo2 = os.path.join(self.tmp, "mo2")
        put(os.path.join(mo2, "ModOrganizer.ini"), "[Settings]\nprofiles_directory=%BASE_DIR%/elsewhere\n")
        ptxt = put(os.path.join(mo2, "elsewhere", "Main", "plugins.txt"), "*ExampleA.esm\n")
        before = read(ptxt)
        code, out = run("--mo2", mo2, "--profile", "Main", "--data", self.data, "--no-state", "--depth", "light",
                        "--out", os.path.dirname(ptxt))
        self.assertEqual(code, 2, out)
        self.assertIn("can't use", out)
        self.assertEqual(read(ptxt), before)


class OutInAnMo2ProfileTheRunDoesntRead(test_roundfour.Base):
    """0.5.2 replaced the profile's plugins.txt when the order came from another source, and a sort with a master loop
    removed plugins.txt and loadorder.txt."""
    def setUp(self):
        super().setUp()
        inst = fixtures.mo2(os.path.join(self.tmp, "MO2"), "Default", [("M", True, {"ExampleC.esm": {}})])
        self.prof = os.path.join(inst, "profiles", "Default")
        self.before = self.files()
        self.assertEqual(sorted(self.before), ["loadorder.txt", "modlist.txt", "plugins.txt"])

    def files(self):
        return {e.name: read(e.path) for e in os.scandir(self.prof) if e.is_file()}

    def refused(self, *argv):
        code, out = run(*argv, "--no-state", "--depth", "light", "--out", self.prof)
        self.assertEqual(self.files(), self.before)  # first: this is what must never happen
        self.assertEqual(code, 2, out)
        self.assertIn(f"can't use {self.prof} for --out", out)
        self.assertIn("Mod Organizer 2 profile", out)
        self.assertIn("Fix: give --out a new folder", out)

    def test_the_main_run_and_sort_refuse_it_with_every_other_source(self):
        fixtures.plugins_txt(os.path.join(self.tmp, "appdata", "Starfield", "Plugins.txt"), [("ExampleA.esm", True)])
        vortex = os.path.join(self.tmp, "order.json")
        fixtures.vortex_loadorder(vortex, [("Starfield.esm", True), ("ExampleA.esm", True, "a")])
        other = fixtures.mo2(os.path.join(self.tmp, "Other"), "Default", [("M", True, {"ExampleC.esm": {}})])
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": os.path.join(self.tmp, "appdata")}):
            for command in ([], ["sort"]):
                for source in (["--plugins-txt", self.ptxt], [], ["--vortex-loadorder", vortex], ["--mo2", other]):
                    with self.subTest(command=command, source=source):
                        self.refused(*command, *source, "--data", self.data)

    def test_a_master_loop_removes_nothing(self):
        data, ptxt = fixtures.game(os.path.join(self.tmp, "loop"), {
            "ModA.esm": {"masters": ["Starfield.esm", "ModB.esm"]},
            "ModB.esm": {"masters": ["Starfield.esm", "ModA.esm"]}})
        for command in ([], ["sort"]):
            with self.subTest(command=command):
                self.refused(*command, "--plugins-txt", ptxt, "--data", data)

    def test_a_profile_with_only_one_of_the_two_order_files_is_refused_too(self):
        for name in ("plugins.txt", "loadorder.txt"):
            with self.subTest(missing=name):
                os.remove(os.path.join(self.prof, name))
                self.before = self.files()
                self.refused(*self.src)
                put(os.path.join(self.prof, name), "ExampleC.esm\n")

    def test_an_earlier_runs_folder_and_candidate_still_work(self):
        out_dir = os.path.join(self.tmp, "report")
        for command in ([], ["sort"]):
            put(os.path.join(out_dir, "loadorder.txt"), "ExampleC.esm\n")  # as an earlier run with --mo2 leaves it
            for _ in range(2):
                code, out = run(*command, *self.src, "--no-state", "--depth", "light", "--out", out_dir)
                self.assertEqual(code, 0, out)
        # candidate writes no order file, so it may use any folder
        build = os.path.join(self.tmp, "Build-1.0.zip")
        with zipfile.ZipFile(build, "w") as z:
            z.write(os.path.join(self.data, "ExampleA.esm"), "ExampleA.esm")
        code, out = run("candidate", build, *self.src, "--no-state", "--depth", "light", "--out", self.prof)
        self.assertEqual(code, 0, out)
        self.assertEqual({n: b for n, b in self.files().items() if n in self.before}, self.before)


class RefusedOutIsLogged(test_roundfour.Base):
    def test_the_log_says_why_out_was_refused(self):
        folder = os.path.join(self.tmp, "live")
        ptxt = put(os.path.join(folder, "plugins.txt"), "*ExampleA.esm\n")
        logfile = os.path.join(self.tmp, "run.log")
        code, out = run("--plugins-txt", ptxt, "--data", self.data, "--no-state", "--depth", "light",
                        "--out", folder, "--log", logfile)
        self.assertEqual(code, 2, out)
        self.assertIn("for --out", read(logfile).decode("utf-8"))


class FromSaveLogCleanup(test_fromsave.FromSaveTests):
    def test_a_half_made_out_folder_is_removed_again(self):
        top = os.path.join(self.tmp, "new")
        self.out = os.path.join(top, "sub", "out")

        def half(path, exist_ok=False):
            os.mkdir(top)
            raise OSError("no room")

        with mock.patch("os.makedirs", half):
            code, out = self.go("--log", os.path.join(self.out, "run.log"))
        self.assertEqual(code, 2, out)
        self.assertFalse(os.path.exists(top))


for _name in dir(test_fromsave.FromSaveTests):
    if _name.startswith("test_"):
        setattr(FromSaveLogCleanup, _name, None)


class LogInAnOrdersFolder(unittest.TestCase):
    def test_only_files_the_orders_scan_reads_are_refused(self):
        folder = os.path.abspath("orders-folder-that-need-not-exist")
        args = type("A", (), {})()
        args.orders = [folder]
        self.assertIsNone(log.refusal(os.path.join(folder, "run.log"), args))
        for name in ("notes.txt", "a.JSON"):
            self.assertIn("--orders", log.refusal(os.path.join(folder, name), args) or "", name)
        # a .zip is refused anywhere, as a mod file
        self.assertIn(".zip", log.refusal(os.path.join(folder, "logs.zip"), args) or "")


class StaleExport(test_vortex_profile.Deployed):
    def test_the_fix_also_names_an_old_export(self):
        self.deployed_set()
        put(os.path.join(self.data, "Newer.esm"), "x")
        lo = self.ok("--vortex-profile", test_vortex_profile.PROFILE, *self.common())
        fix = [f.fix for f in inputs.findings(lo) if "another profile" in f.text]
        self.assertIn("export it again", fix[0])


for _name in dir(test_vortex_profile.Deployed):
    if _name.startswith("test_") and _name != "test_the_fix_also_names_an_old_export":
        setattr(StaleExport, _name, None)
