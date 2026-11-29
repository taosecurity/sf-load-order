"""0.4.0 step 2: the order estimate (made-up saves and order files only)."""
import datetime
import os
import shutil
import struct
import tempfile
import unittest

from sf_load_order import estimate, orderfiles, savefile
from tests import fixtures

T0 = datetime.datetime(2026, 1, 1)


def save(full=(), light=(), medium=(), officials=("Starfield.esm",)):
    """A Save with the official plugins first in the full list, then each list's plugins."""
    s = savefile.Save("made-up.sfs")
    for n in officials:
        s.plugins.append(savefile.SavePlugin(n, "full"))
    for kind, names in (("full", full), ("light", light), ("medium", medium)):
        for n in names:
            s.plugins.append(savefile.SavePlugin(n, kind))
    return s


def ofile(*names, enabled=True):
    return orderfiles.OrderFile("made-up.txt", "plugins-txt", [(n, enabled) for n in names], T0)


def mods(est):
    """The estimate's order without the official plugins."""
    return [n for n in est.order if est.label[n.lower()] != "official"]


class EstimateTests(unittest.TestCase):
    def test_one_list_is_exact(self):
        est = estimate.estimate(save(full=["Alpha.esm", "Beta.esm", "Gamma.esm"]), [])
        self.assertEqual(est.order, ["Starfield.esm", "Alpha.esm", "Beta.esm", "Gamma.esm"])
        self.assertEqual(est.counts()["exact"], 3)
        self.assertEqual(est.counts()["official"], 1)
        self.assertEqual(est.guessed(), [])

    def test_three_lists_follow_the_votes(self):
        truth = ["Alpha.esm", "Lima.esm", "Beta.esm", "Mike.esm", "Lumen.esm", "Gamma.esm"]
        s = save(full=["Alpha.esm", "Beta.esm", "Gamma.esm"], light=["Lima.esm", "Lumen.esm"], medium=["Mike.esm"])
        est = estimate.estimate(s, [ofile("Starfield.esm", *truth), ofile(*truth), ofile("Other.esm", *truth)])
        self.assertEqual(mods(est), truth)
        self.assertEqual(est.counts()["votes"], 6)
        self.assertEqual(est.files_used, 3)
        self.assertEqual(est.conflicts["votes_vs_votes"] + est.conflicts["votes_vs_rules"], 0)

    def test_each_list_keeps_the_save_order(self):
        # the order file swaps two full plugins and puts the light one between them: the save's full order stands
        s = save(full=["Alpha.esm", "Beta.esm"], light=["Lima.esm"])
        est = estimate.estimate(s, [ofile("Beta.esm", "Lima.esm", "Alpha.esm")])
        m = mods(est)
        self.assertLess(m.index("Alpha.esm"), m.index("Beta.esm"))
        # the file's two votes (Lima before Alpha, Beta before Lima) can't both stand with the save's order
        self.assertEqual(est.conflicts["votes_vs_votes"], 1)

    def test_vote_tie_is_left_to_the_sort(self):
        s = save(full=["Alpha.esm", "Beta.esm"], light=["Lima.esm"])
        est = estimate.estimate(s, [ofile("Alpha.esm", "Beta.esm", "Lima.esm"),
                                    ofile("Lima.esm", "Alpha.esm", "Beta.esm")])
        self.assertEqual(est.label["lima.esm"], "sort")
        # the sort interleaves by each plugin's share of its own list: Alpha 0.25, Lima 0.5, Beta 0.75
        self.assertEqual(mods(est), ["Alpha.esm", "Lima.esm", "Beta.esm"])
        self.assertEqual(est.guessed(), ["Alpha.esm", "Lima.esm", "Beta.esm"])

    def test_majority_wins(self):
        s = save(full=["Alpha.esm"], light=["Lima.esm"])
        est = estimate.estimate(s, [ofile("Lima.esm", "Alpha.esm")] * 2 + [ofile("Alpha.esm", "Lima.esm")])
        self.assertEqual(mods(est), ["Lima.esm", "Alpha.esm"])
        self.assertEqual(est.label["alpha.esm"], "votes")

    def test_vote_against_a_master_loses(self):
        # two plain plugins (no hoisting puts the master first in the files' game order)
        s = save(full=["Papa.esp"], light=["Quebec.esp"])
        headers = {"papa.esp": ([], False), "quebec.esp": (["Papa.esp"], False)}
        est = estimate.estimate(s, [ofile("Quebec.esp", "Papa.esp")] * 3, headers)
        self.assertEqual(mods(est), ["Papa.esp", "Quebec.esp"])
        self.assertEqual(est.label["quebec.esp"], "masters")
        self.assertEqual(est.conflicts["votes_vs_rules"], 1)
        self.assertTrue(est.with_data)

    def test_files_are_read_in_the_game_order(self):
        # a file listing a master plugin after the plugin that needs it: the game hoists the master, so the vote
        # agrees with the master rule
        s = save(full=["Alpha.esm"], light=["Lima.esm"])
        headers = {"alpha.esm": ([], True), "lima.esm": (["Alpha.esm"], True)}
        est = estimate.estimate(s, [ofile("Lima.esm", "Alpha.esm")] * 3, headers)
        self.assertEqual(mods(est), ["Alpha.esm", "Lima.esm"])
        self.assertEqual(est.conflicts["votes_vs_rules"], 0)

    def test_master_against_the_save_loses(self):
        # Alpha lists Beta as a master, but the save loads Alpha first: the save wins and the master is counted
        s = save(full=["Alpha.esm", "Beta.esm"])
        est = estimate.estimate(s, [], {"alpha.esm": (["Beta.esm"], True), "beta.esm": ([], True)})
        self.assertEqual(mods(est), ["Alpha.esm", "Beta.esm"])
        self.assertEqual(est.conflicts["masters_vs_save"], 1)

    def test_master_plugins_load_first(self):
        s = save(full=["Plain.esp"], light=["Lima.esm"])
        headers = {"plain.esp": ([], False), "lima.esm": ([], True)}
        est = estimate.estimate(s, [ofile("Plain.esp", "Lima.esm")], headers)
        self.assertEqual(mods(est), ["Lima.esm", "Plain.esp"])
        self.assertEqual(est.label["plain.esp"], "masters")
        # the same file's vote agrees once it is put in the game's own order (masters first): no conflict
        self.assertEqual(est.conflicts["votes_vs_rules"], 0)

    def test_type_rule_against_the_save_is_counted(self):
        s = save(full=["Plain.esp", "Alpha.esm"])
        est = estimate.estimate(s, [], {"plain.esp": ([], False), "alpha.esm": ([], True)})
        self.assertEqual(mods(est), ["Plain.esp", "Alpha.esm"])
        self.assertEqual(est.conflicts["type_vs_save"], 1)

    def test_plain_plugin_a_master_needs_loads_with_the_masters(self):
        s = save(full=["Plain.esp"], light=["Lima.esm"])
        headers = {"plain.esp": ([], False), "lima.esm": (["Plain.esp"], True)}
        est = estimate.estimate(s, [], headers)
        self.assertEqual(mods(est), ["Plain.esp", "Lima.esm"])
        self.assertEqual(est.conflicts["type_vs_save"], 0)

    def test_without_data_no_type_rule(self):
        s = save(full=["Plain.esp"], light=["Lima.esm"])
        est = estimate.estimate(s, [])
        self.assertEqual(est.label["plain.esp"], "guessed")
        self.assertFalse(est.with_data)

    def test_plugin_in_no_file_is_guessed(self):
        s = save(full=["Alpha.esm", "Beta.esm"], light=["Lima.esm", "Lonely.esm"])
        est = estimate.estimate(s, [ofile("Alpha.esm", "Lima.esm", "Beta.esm")])
        self.assertEqual(est.label["lonely.esm"], "guessed")
        self.assertEqual(est.label["lima.esm"], "votes")
        # Alpha's place among the plugins with votes is fixed; where Lonely goes is Lonely's guess
        self.assertEqual(est.label["alpha.esm"], "votes")
        self.assertEqual(est.guessed(), ["Lonely.esm"])
        m = mods(est)
        self.assertLess(m.index("Lima.esm"), m.index("Lonely.esm"))
        self.assertLess(m.index("Alpha.esm"), m.index("Lima.esm"))

    def test_file_with_one_list_is_not_used(self):
        s = save(full=["Alpha.esm"], light=["Lima.esm"])
        est = estimate.estimate(s, [ofile("Alpha.esm", "Other.esm")])
        self.assertEqual(est.files_used, 0)
        self.assertEqual(est.label["alpha.esm"], "guessed")

    def test_officials_go_where_the_game_puts_them(self):
        s = save(full=["Alpha.esm"], officials=("Starfield.esm", "SFBGS050.esm", "ShatteredSpace.esm",
                                                 "BlueprintShips-Starfield.esm", "Constellation.esm"))
        est = estimate.estimate(s, [])
        self.assertEqual(est.order, ["Starfield.esm", "Constellation.esm", "ShatteredSpace.esm", "SFBGS050.esm",
                                     "Alpha.esm", "BlueprintShips-Starfield.esm"])
        self.assertEqual(est.label["sfbgs050.esm"], "official")

    def test_every_plugin_once_and_lists_in_order(self):
        full = [f"F{i:02d}.esm" for i in range(12)]
        light = [f"L{i:02d}.esm" for i in range(9)]
        medium = [f"M{i:02d}.esm" for i in range(4)]
        # two order files that disagree a lot (one reversed inside each list)
        a = [x for t in zip(full, light + [None] * 3, medium + [None] * 8) for x in t if x]
        b = list(reversed(a))
        est = estimate.estimate(save(full, light, medium), [ofile(*a), ofile(*b), ofile(*a)])
        m = mods(est)
        self.assertEqual(sorted(m), sorted(full + light + medium))
        for lst in (full, light, medium):
            self.assertEqual([n for n in m if n in lst], lst)
        self.assertEqual(sum(est.counts().values()), len(est.order))

    def test_to_dict(self):
        est = estimate.estimate(save(full=["Alpha.esm"], light=["Lima.esm"]), [ofile("Lima.esm", "Alpha.esm")])
        d = est.to_dict()
        self.assertEqual([e["name"] for e in d["order"]], ["Starfield.esm", "Lima.esm", "Alpha.esm"])
        self.assertEqual(d["order"][1], {"name": "Lima.esm", "kind": "light", "label": "votes"})
        self.assertEqual(set(d["conflicts"]), set(estimate.CONFLICTS))
        self.assertEqual(d["files"], 1)


class ReadHeadersTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_masters_and_flags(self):
        fixtures.plugin(os.path.join(self.tmp, "Alpha.esm"), masters=["Starfield.esm"])
        body = b"HEDR" + struct.pack("<H", 12) + struct.pack("<fII", 0.96, 0, 0x800)
        with open(os.path.join(self.tmp, "Plain.esp"), "wb") as f:  # no master flag
            f.write(b"TES4" + struct.pack("<IIIIHH", len(body), 0, 0, 0, 0, 0) + body)
        with open(os.path.join(self.tmp, "Junk.esm"), "wb") as f:
            f.write(b"not a plugin")
        got = estimate.read_headers(self.tmp, ["alpha.esm", "Plain.esp", "Junk.esm", "Missing.esm"])
        self.assertEqual(got["alpha.esm"], (["Starfield.esm"], True))
        self.assertEqual(got["plain.esp"], ([], False))
        self.assertEqual(got["junk.esm"], ([], None))
        self.assertNotIn("missing.esm", got)


if __name__ == "__main__":
    unittest.main()
