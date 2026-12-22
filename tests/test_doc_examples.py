"""The `candidate` Example in README.md and in CHANGELOG.md's newest release must print the RESULT line a real run
prints (older CHANGELOG entries show what their release printed: 0.2.3's record check added a caution). The `sort`
Example (README.md and the newest CHANGELOG entry) must match a real run too: its RESULT line, its moves and its
unmet rule. The example rules file must read clean and pass `rules check`.

It rebuilds the made-up files the Example describes (ShipMod 0.3.0 built on the installed CoreTools, an older
ShipMod installed as a mod of its own), runs `candidate`, and compares the RESULT line (without the report path)
with the one in each document. This catches an Example that went stale when a later change added a finding.
"""
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from tests import fixtures  # noqa: E402
from tests.test_candidate import make_zip, run_cli  # noqa: E402

RESULT_RE = re.compile(r"^\s*(RESULT: \d+ problem\(s\), \d+ caution\(s\), \d+ note\(s\)) \(report: ", re.M)


def doc_results(name):
    """Every candidate Example RESULT line in a document (the Example is the block that runs `candidate ShipMod`)."""
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        text = f.read()
    if name == "CHANGELOG.md":  # only the newest release: an older entry shows what that release printed
        parts = re.split(r"^## ", text, flags=re.M)
        text = parts[1] if len(parts) > 1 else text
    found = []
    for m in re.finditer(r"candidate ShipMod-0\.3\.0\.zip.*\n.*\n(.*)\n", text):
        r = RESULT_RE.match(m.group(1))
        if not r:
            raise AssertionError(f"a candidate Example in {name} has no RESULT line two lines below the command")
        found.append(r.group(1))
    return found


class VersionStrings(unittest.TestCase):
    """The example bylines in README.md and AGENTS.md, and the README's download line, name the version in use."""

    def test_bylines_match_version(self):
        import sf_load_order
        for name in ("README.md", "AGENTS.md"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                text = f.read()
            for m in re.finditer(r"^sf-load-order (\d+\.\d+\.\d+) by ", text, re.M):
                self.assertEqual(m.group(1), sf_load_order.__version__, name)
            self.assertIn(f"sf-load-order {sf_load_order.__version__} by", text, name)
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            self.assertIn(f"sf-load-order-{sf_load_order.__version__}.zip", f.read())


class DocExamples(unittest.TestCase):
    def test_candidate_example_result_matches_docs(self):
        with tempfile.TemporaryDirectory() as t:
            data = os.path.join(t, "game", "Data")
            fixtures.plugin(os.path.join(data, "Starfield.esm"))
            mo2 = os.path.join(t, "mo2")
            fixtures.mo2(mo2, "Default", [
                ("CoreTools", True, {"CoreTools.esm": {}, "scripts\\shared.pex": b"x", "meshes\\crate.nif": b"theirs"}),
                ("OldShipMod", True, {"ShipMod.esm": {"masters": ("CoreTools.esm",)}}),
            ])
            z = make_zip(os.path.join(t, "ShipMod-0.3.0.zip"), {
                "Data/ShipMod.esm": ("plugin", ("CoreTools.esm",)),
                "Data/scripts/shared.pex": b"x2", "Data/meshes/crate.nif": b"mine", "Data/readme.txt": b"r"})
            # as the README shows it: in that folder, with relative paths (up to 0.5.0 "--mo2 mo2" was read as mo2\\mo2)
            back = os.getcwd()
            os.chdir(t)
            try:
                code, out, err = run_cli("candidate", os.path.basename(z), "--mo2", "mo2", "--data",
                                         os.path.join("game", "Data"), "--no-state", "--out", "out")
            finally:
                os.chdir(back)
        self.assertEqual(code, 0, err)
        m = RESULT_RE.search(out)
        self.assertTrue(m, out)
        for doc in ("README.md", "CHANGELOG.md"):
            lines = doc_results(doc)
            if doc == "README.md":
                self.assertTrue(lines, f"no candidate Example found in {doc}")
            for line in lines:  # the newest CHANGELOG entry may have no candidate Example (0.3.0 shows `sort`)
                self.assertEqual(line, m.group(1), f"the Example in {doc} is out of date")


def newest_changelog():
    with open(os.path.join(ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
        return re.split(r"^## ", f.read(), flags=re.M)[1]


class ReportPath(unittest.TestCase):
    def test_each_example_names_the_report_folder_of_its_own_command(self):
        """The RESULT line names the report in the command's --out folder, or in the default folder without --out."""
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            docs = {"README.md": f.read(), "CHANGELOG.md": newest_changelog()}
        found = 0
        for doc, text in docs.items():
            for m in re.finditer(r"^ *> \.\\sf-load-order\.cmd(.*)\n.*\n *RESULT: .* \(report: (.*)\\report\.txt\)$",
                                 text, re.M):
                found += 1
                out = re.search(r" --out (\S+)", m.group(1))
                self.assertEqual(m.group(2), out.group(1) if out else "sf-load-order-report", f"{doc}: {m.group(0)}")
        self.assertGreaterEqual(found, 4)  # the README's main run (twice), candidate and sort


class SortExample(unittest.TestCase):
    def make(self, t):
        """The made-up load order of the `sort` Example (ExampleQuestsPatch.esm listed before its master)."""
        plugins = {
            "ExampleLights.esm": {}, "ExampleArmorRetexture.esm": {}, "ExampleArmor.esm": {},
            "ExampleQuestsPatch.esm": {"masters": ("ExampleQuests.esm",)}, "ExampleQuests.esm": {}}
        data, pt = fixtures.game(t, plugins)
        rules = os.path.join(t, "my-rules.json")
        with open(rules, "w", encoding="utf-8") as f:
            json.dump({"schema": 1, "kind": "user", "rules": [
                {"plugin": "ExampleArmorRetexture.esm", "after": ["ExampleArmor.esm"]},
                {"plugin": "ExampleQuests.esm", "after": ["ExampleQuestsPatch.esm"]}]}, f)
        return data, pt, rules

    def test_sort_example_matches_docs(self):
        with tempfile.TemporaryDirectory() as t:
            data, pt, rules = self.make(t)
            out_dir = os.path.join(t, "out")
            code, out, err = run_cli("sort", "--plugins-txt", pt, "--data", data, "--depth", "light", "--no-state",
                                     "--no-loot", "--rules", rules, "--out", out_dir)
            self.assertEqual(code, 0, err)
            with open(os.path.join(out_dir, "report.txt"), encoding="utf-8") as f:
                report = f.read()
        m = RESULT_RE.search(out)
        self.assertTrue(m, out)
        part = report.split("Sorted order\n------------\n", 1)[1].split("Rules checks", 1)[0]
        lines = [ln.strip() for ln in part.splitlines() if ln.strip()]
        self.assertGreaterEqual(len(lines), 6, part)
        docs = [("README.md", open(os.path.join(ROOT, "README.md"), encoding="utf-8").read())]
        if "sf-load-order.cmd sort" in newest_changelog():  # 0.4.0's Example shows match-saves, not sort
            docs.append(("CHANGELOG.md", newest_changelog()))
        for doc, text in docs:
            self.assertIn(m.group(1), text, f"the sort Example in {doc} has an old RESULT line")
            flat = " ".join(text.split())
            for ln in lines:
                self.assertIn(" ".join(ln.split()), flat, f"the sort Example in {doc} is out of date: {ln}")

    def test_example_rules_file_is_clean(self):
        from sf_load_order import rulesfile
        path = os.path.join(ROOT, "examples", "sf-load-order-rules.example.json")
        rf = rulesfile.read(path, "user")
        self.assertEqual(rf.problems, [])
        self.assertEqual(len(rf.rules), 3)
        code, out, err = run_cli("rules", "check", "--rules", path)
        self.assertEqual(code, 0, out + err)


if __name__ == "__main__":
    unittest.main()
