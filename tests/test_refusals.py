"""0.5.0: the output refusals and small items left from earlier reviews. Synthetic data only."""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sf_load_order import cli, log  # noqa: E402
from tests import test_fromsave, test_roundfour  # noqa: E402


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
