"""Round 4 leftovers (0.4.2): --out may not be a folder that holds a load order file the run reads, `rules --json`
may not overwrite an input, and a bad YAML anchor or alias is a YamlError, not a traceback. Synthetic data only."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sf_load_order import cli, clashes  # noqa: E402
from tests import fixtures  # noqa: E402


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.data, self.ptxt = fixtures.game(self.tmp, {
            "ExampleA.esm": {}, "ExampleB.esm": {}, "ExampleC.esm": {}})
        self.src = ["--plugins-txt", self.ptxt, "--data", self.data]

    def tearDown(self):
        self._tmp.cleanup()


class OutRefusal(Base):
    def setUp(self):
        super().setUp()
        # the run writes plugins.txt (lower case): on a case-sensitive disk (Linux) Plugins.txt is another file
        low = os.path.join(os.path.dirname(self.ptxt), "plugins.txt")
        os.replace(self.ptxt, low)
        self.ptxt = low
        self.src = ["--plugins-txt", self.ptxt, "--data", self.data]

    def read(self):
        with open(self.ptxt, "rb") as f:
            return f.read()

    def test_out_holding_the_input_plugins_txt_is_refused(self):
        before = self.read()
        code, out = run(*self.src, "--no-state", "--depth", "light", "--out", os.path.dirname(self.ptxt))
        self.assertEqual(code, 2)
        self.assertIn("can't use", out)
        self.assertIn("--out", out)
        self.assertIn("Fix:", out)
        self.assertEqual(self.read(), before)
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.ptxt), "report.txt")))

    def test_a_new_out_folder_still_works(self):
        code, out = run(*self.src, "--no-state", "--depth", "light", "--out", os.path.join(self.tmp, "fresh"))
        self.assertEqual(code, 0, out)

    def test_sort_refuses_it_too(self):
        code, out = run("sort", *self.src, "--no-state", "--out", os.path.dirname(self.ptxt))
        self.assertEqual(code, 2)
        self.assertIn("can't use", out)


class RulesJson(Base):
    def test_json_over_the_rules_file_is_refused(self):
        r = os.path.join(self.tmp, "my-rules.json")
        text = json.dumps({"schema": 1, "kind": "user", "rules": [
            {"id": "u-0001", "plugin": "ExampleA.esm", "after": ["ExampleB.esm"]}]})
        with open(r, "w", encoding="utf-8") as f:
            f.write(text)
        code, out = run("rules", "list", "--rules", r, "--no-loot", "--json", r, *self.src)
        self.assertEqual(code, 2)
        self.assertIn("same file as the input", out)
        with open(r, encoding="utf-8") as f:
            self.assertEqual(f.read(), text)


class YamlAnchor(Base):
    def test_bad_anchor_and_alias_are_yaml_errors(self):
        for text in ("after: [& x]\n", "after: [*, a]\n"):
            with self.assertRaises(clashes.YamlError, msg=text):
                clashes.read_yaml(text)

    def test_rules_list_shows_a_message_not_a_traceback(self):
        ml = os.path.join(self.tmp, "masterlist.yaml")
        with open(ml, "w", encoding="utf-8") as f:
            f.write("plugins:\n  - name: ExampleA.esm\n    after: [& x]\n")
        code, out = run("rules", "list", "--loot-masterlist", ml, *self.src)
        self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main()
