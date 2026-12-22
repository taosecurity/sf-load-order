"""Tests for recommend.py. Synthetic only: load orders built in memory, records data built by hand (the shape
records.py documents) or from fixtures.conflicts_json through records.analyse.

Fixtures written here (not in tests\\fixtures.py): make_lo() (a LoadOrder with masters and mods, no files),
pair()/entry() (hand-built ctx.results["records"] pairs and lost entries), field() and lost() (conflicts.json lost
entries as sf-mod-check 0.8.0 writes them)."""
import argparse
import copy
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sf_load_order import model, recommend, records, report  # noqa: E402
from sf_load_order.cli import Context  # noqa: E402
from tests import fixtures  # noqa: E402

OFFICIAL = ("Starfield.esm", "SFBGS003.esm")


def make_lo(names, masters=None, mods=None, source="plugins.txt"):
    """names: mod plugins in load order ('-' prefix = disabled). masters: {name: [masters]}. mods: {mod: [plugins]}."""
    masters = masters or {}
    ps = [model.Plugin(n, True, official=True, masters=[]) for n in OFFICIAL]
    for n in names:
        on = not n.startswith("-")
        n = n.lstrip("-")
        ps.append(model.Plugin(n, on, masters=["Starfield.esm"] + list(masters.get(n, []))))
    ms = [model.Mod(m, True, plugins=list(p)) for m, p in (mods or {}).items()] if mods is not None else None
    return model.LoadOrder(source=source, plugins=ps, mods=ms)


def ctx_for(t, lo, **opts):
    a = argparse.Namespace(out=t, loot_order=None, depth=None)
    for k, v in opts.items():
        setattr(a, k, v)
    return Context(a, lo, model.Report("test"))


def entry(fk, loser, winner, fields, edid=None, rtype="Npc", loser_official=False):
    """A ctx.results["records"]["lost"] entry. fields: [(name, label)]."""
    return {"fk": fk, "type": rtype, "edid": edid or fk, "loser": loser, "winner": winner,
            "loser_official": loser_official, "winner_official": False, "outcome": "merge",
            "fields": [{"field": f, "label": lab, "weight": records.weight(f, lab), "winner_changed_too":
                        lab == "Choice", "loser_value": "a", "winner_value": "b", "differences": []}
                       for f, lab in fields]}


def pair(loser, winner, records_, lost, advice="merge", cost=None, complete=False):
    allf = [f for i in records_ for f in lost[i]["fields"]]
    gain = sum(f["weight"] for f in allf if f["label"] != "No effect")
    known = sum(f["weight"] for f in allf if f["label"] == "Choice") if cost is None else cost
    return {"loser": loser, "winner": winner, "winner_official": False, "advice": advice,
            "label": records.ADVICE_LABEL[advice], "mod": None, "records": list(records_),
            "n": {}, "fields": {}, "gain_if_flipped": gain, "known_cost_if_flipped": known,
            "cost_complete": complete}


def rec_data(lost, pairs, official_undone=()):
    return {"lost": lost, "pairs": pairs, "official_undone": list(official_undone), "differs": None}


def field(name, winner_too=False, minor=False):
    return {"Field": name, "WinnerChangedToo": winner_too, "LoserValue": "a", "WinnerValue": "b",
            "Differences": [{"Text": f"{name} differs", "Minor": minor}], "Original": "o",
            "LoserChanges": [{"Text": "changed", "Minor": minor}], "WinnerChanges": []}


def lost(fk, loser, winner, fields, rtype="Npc", loser_official=False, edid="Rec"):
    return {"formKey": fk, "RecordType": rtype, "EditorID": edid, "Loser": loser, "LoserOfficial": loser_official,
            "Winner": winner, "Fields": fields}


def mods_of(order):
    return [n for n in order if n not in OFFICIAL]


_NEAR = None


def setUpModule():
    # These tests use small scores, which the near-tie rule would treat as "not worth it"; NearTie tests the rule.
    global _NEAR
    _NEAR = (recommend.NEAR_MIN, recommend.NEAR_SHARE)
    recommend.NEAR_MIN, recommend.NEAR_SHARE = 0, 0


def tearDownModule():
    recommend.NEAR_MIN, recommend.NEAR_SHARE = _NEAR


def confirm_estimate(ctx, lo, full):
    """Stand-in for recommend.check_order (the settle rule's sf-mod-check run on the recommended order): sf-mod-check
    finds the moved order exactly as estimated (every pair's cost complete), so moves that rest on estimates stand.
    The tests of how moves are made (masters, mods, picks, archives) use it; Settle tests the rule itself."""
    rec = copy.deepcopy(ctx.results["records"])
    for p in rec.get("pairs") or []:
        p["cost_complete"] = True
    return rec, None, None


class Base(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        check = mock.patch.object(recommend, "check_order", side_effect=confirm_estimate)
        self.check = check.start()
        self.addCleanup(check.stop)

    def run_rec(self, lo, rec=None, **kw):
        ctx = ctx_for(self.t, lo, **kw.pop("opts", {}))
        if rec is not None:
            ctx.results["records"] = rec
        for k, v in kw.items():
            ctx.results[k] = v
        st = recommend.run(ctx)
        return ctx, st, ctx.results["recommend"]

    def texts(self, ctx):
        return [f.text for f in ctx.report.findings if f.section == "recommend"]


class DiffersFix(Base):
    """0.3.4 (row 20): the record-conflict caution only says "without --conflicts" when a --conflicts file was given."""

    def caution(self, source):
        lo = make_lo(["A.esm", "B.esm"])
        p = fixtures.conflicts_json(os.path.join(self.t, "conflicts.json"),
                                    [(n, n in OFFICIAL, []) for n in lo.enabled()],
                                    lost=[lost("000100:Starfield.esm", "A.esm", "B.esm", [field("Keywords")],
                                               edid="SomeNpc")])
        rec = records.analyse(records.load(p)[0], lo)
        rec["differs"] = {"missing": ["a.esm"], "extra": [], "order": False}
        rec["source"] = source
        ctx, st, res = self.run_rec(lo, rec)
        return [f for f in ctx.report.findings if f.level == "caution" and "different load order" in f.text]

    def test_file_source_says_leave_out_conflicts(self):
        [f] = self.caution("file")
        self.assertIn("without --conflicts", f.fix)

    def test_run_source_does_not(self):
        [f] = self.caution("run")
        self.assertNotIn("without --conflicts", f.fix)
        self.assertIn("--conflicts", f.fix)  # it offers one made for this order


class Scoring(Base):
    def test_move_that_lowers_the_score(self):
        # via sf-mod-check's file shape: A loses Keywords (functional, Forwardable) to C
        lo = make_lo(["A.esm", "B.esm", "C.esm"])
        p = fixtures.conflicts_json(os.path.join(self.t, "conflicts.json"),
                                    [(n, n in OFFICIAL, []) for n in lo.enabled()],
                                    lost=[lost("000100:Starfield.esm", "A.esm", "C.esm", [field("Keywords")],
                                               edid="SomeNpc")])
        cj, err = records.load(p)
        self.assertIsNone(err)
        ctx, st, r = self.run_rec(lo, records.analyse(cj, lo))
        self.assertEqual(mods_of(r["order"]), ["B.esm", "C.esm", "A.esm"])
        self.assertEqual((r["score_current"], r["score_recommended"]), (3, 0))
        # the cost of the flip is a lower bound, so the settle rule checked the moved order (the stand-in says the
        # estimate was right): the score is exact now
        self.assertEqual(self.check.call_count, 1)
        self.assertEqual((r["verified"], r["score_checked"], r["estimate"]), (True, 0, False))
        self.assertFalse(r["same_as_current"])
        self.assertEqual([m["plugin"] for m in r["moves"]], ["A.esm"])
        self.assertEqual(r["moves"][0]["after"], "C.esm")
        self.assertIn("keywords", r["moves"][0]["reason"])
        self.assertNotIn("estimated", r["moves"][0]["reason"])
        self.assertEqual(ctx.report.recommended, r["order"])
        self.assertTrue(any("was checked: sf-mod-check ran on the recommended order" in t for t in self.texts(ctx)))
        self.assertTrue(any(LABEL in t for t in self.texts(ctx)))
        self.assertEqual(r["remaining"], [])

    def test_move_rejected_because_it_raises_the_score(self):
        # an exact cost (cost_complete True) higher than the gain: flipping would lose more
        lo = make_lo(["A.esm", "B.esm"])
        lost_ = [entry("1", "A.esm", "B.esm", [("Keywords", "Forwardable")])]
        rec = rec_data(lost_, [pair("A.esm", "B.esm", [0], lost_, cost=10, complete=True)])
        ctx, st, r = self.run_rec(lo, rec)
        self.assertTrue(r["same_as_current"])
        self.assertEqual(r["moves"], [])
        self.assertEqual((r["score_current"], r["score_recommended"]), (3, 3))
        self.assertFalse(r["estimate"])
        self.assertEqual(len(r["rejected"]), 1)
        self.assertIn("score 10 vs 3", r["rejected"][0]["why"])
        # what stays lost becomes one merged-patch note
        self.assertTrue(any("merged patch" in t for t in self.texts(ctx)))
        self.assertEqual(r["remaining"][0]["loser"], "A.esm")

    def test_tie_is_not_a_move(self):
        # both changed the field (Choice): flipping only swaps who loses, so the score doesn't drop
        lo = make_lo(["A.esm", "B.esm"])
        lost_ = [entry("1", "A.esm", "B.esm", [("Flags", "Choice")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B.esm", [0], lost_, advice="conflict")]))
        self.assertTrue(r["same_as_current"])
        self.assertEqual(r["score_recommended"], 3)

    def test_official_changes_undone_count(self):
        lo = make_lo(["A.esm"])
        lost_ = [entry("1", "SFBGS003.esm", "A.esm", [("Location", "Forwardable")], loser_official=True)]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [], official_undone=[0]))
        self.assertEqual(r["score_current"], 3)
        self.assertTrue(r["remaining"][0]["official"])

    def test_a_creation_is_not_called_the_loser(self):
        """0.5.1: sf-mod-check compares every Creation as if it loads first, so the merged-patch note and the report's
        lists called a Creation that loads last, and wins, the loser. They name no winner now, wherever the Creation
        loads. An official file does load first, so its line still says who loses."""
        for names in (["A.esm", "SFBGS021.esm"], ["SFBGS021.esm", "A.esm"]):
            lo = make_lo(names)
            p = fixtures.conflicts_json(
                os.path.join(self.t, "conflicts.json"),
                [(n, n in OFFICIAL or n == "SFBGS021.esm", []) for n in lo.enabled()],
                lost=[lost("000400:Starfield.esm", "SFBGS003.esm", "A.esm", [field("Location")], loser_official=True,
                           edid="DlcNpc"),
                      lost("000500:Starfield.esm", "SFBGS021.esm", "A.esm", [field("Keywords")], loser_official=True,
                           edid="CreationNpc")])
            ctx, st, r = self.run_rec(lo, records.analyse(records.load(p)[0], lo))
            [note] = [f for f in ctx.report.findings if "merged patch" in f.text]
            both = "the Creation SFBGS021.esm and A.esm both include it, so see which one loads later"
            self.assertIn(f"Npc CreationNpc (keywords: {both})", note.text)
            self.assertIn("SFBGS003.esm loses to A.esm", note.text)
            self.assertNotIn("SFBGS021.esm loses", note.text)
            self.assertEqual({x["edid"]: x["creation"] for x in note.data["records"]},
                             {"DlcNpc": False, "CreationNpc": True})
            self.assertEqual({x["official"] for x in note.data["records"]}, {True})
            # the folded lists: "Lost changes only a merged patch can keep" and "Lost change entries"
            for items in (r["remaining"], ctx.results["records"]["lost"]):
                got = {x["edid"]: report._item_text(x) for x in items}
                self.assertEqual(got["CreationNpc"], f"Npc CreationNpc: {both} (fields: keywords)")
                self.assertTrue(got["DlcNpc"].startswith("Npc DlcNpc: SFBGS003.esm loses to A.esm (lost: "))
            # words only: both entries still count in the score, and nothing moves
            self.assertEqual((r["score_current"], r["moves"]), (6, []))

    def test_the_cut_list_of_the_merged_patch_note_has_its_full_length(self):
        """0.5.2: "count" is records and "records" holds one item per losing plugin, up to 100: nothing said how many
        items there are."""
        lo = make_lo(["SFBGS021.esm", "SFBGS022.esm", "C.esm"])
        p = fixtures.conflicts_json(
            os.path.join(self.t, "conflicts.json"), [(n, n != "C.esm", []) for n in lo.enabled()],
            lost=[lost(f"{i:06X}:Starfield.esm", loser, "C.esm", [field("Keywords")], loser_official=True, edid=f"Npc{i}")
                  for i in range(1, 61) for loser in ("SFBGS021.esm", "SFBGS022.esm")])
        ctx, _, _ = self.run_rec(lo, records.analyse(records.load(p)[0], lo))
        [note] = [f for f in ctx.report.findings if "merged patch" in f.text]
        self.assertEqual((note.data["count"], len(note.data["records"]), note.data["records_total"]), (60, 100, 120))
        # 0.5.3: report.html's fold says that the list is cut, and from how many
        self.assertIn("<summary>Lost change entries (first 100 of 120)</summary>", report._finding_html(note))
        whole = model.Finding("note", "recommend", "t", data={"records": note.data["records"][:3], "records_total": 3})
        self.assertIn("<summary>Lost change entries (3)</summary>", report._finding_html(whole))

    def test_a_record_two_plugins_lose_counts_once(self):
        """0.5.1: sf-mod-check lists a record once for each plugin that loses it, and the merged-patch note, the
        suggested order, the plugin's rating and report.json counted those entries as records."""
        lo = make_lo(["SFBGS021.esm", "SFBGS022.esm", "A.esm"])
        info = lost("000600:Starfield.esm", "SFBGS021.esm", "A.esm", [field("NavmeshInfo")], "NavigationMeshInfoMap", True)
        p = fixtures.conflicts_json(
            os.path.join(self.t, "conflicts.json"),
            [(n, n in OFFICIAL or n.startswith("SFBGS02"), []) for n in lo.enabled()],
            lost=[lost("000500:Starfield.esm", c, "A.esm", [field("Keywords")], loser_official=True, edid="SharedNpc")
                  for c in ("SFBGS021.esm", "SFBGS022.esm")] + [info])
        ctx, st, r = self.run_rec(lo, records.analyse(records.load(p)[0], lo))
        [note] = [f for f in ctx.report.findings if "merged patch" in f.text]
        self.assertIn("1 record(s) still lose changes", note.text)
        self.assertEqual(note.text.count("SharedNpc"), 1)  # one record, both Creations named with it
        for c in ("SFBGS021.esm", "SFBGS022.esm"):
            self.assertIn(f"keywords: the Creation {c} and A.esm both include it", note.text)
        self.assertEqual((note.data["count"], len(note.data["records"])), (1, 2))
        # the list under the note in report.html holds one item for each losing plugin, so its title isn't "Records"
        self.assertEqual([(t, len(xs)) for t, xs in report._data_lists(note)], [("Lost change entries", 2)])
        paras, _, folds = report._suggested(ctx)
        self.assertTrue(any(x.startswith("1 record still loses changes") for x in paras), paras)
        self.assertEqual({t: len(xs) for t, xs in folds}, {"Lost changes only a merged patch can keep": 2})
        self.assertEqual(report._results_summary(ctx)["recommend"]["remaining"], 1)
        self.assertIn("includes 1 record(s) a Creation changes", ctx.results["records"]["plugins"]["a.esm"]["why"])
        # the list of entries leaves the navmesh info map out, as the summary line's count does
        [entries] = [xs for t, xs in report._detail_lists(ctx, "records") if t == "Lost change entries"]
        self.assertEqual([x["edid"] for x in entries], ["SharedNpc", "SharedNpc"])

    def carried(self, names, masters=None, itm=True, fields=("Keywords",), rtype="Npc", creations=("SFBGS021.esm",),
                more=()):
        """A record that A.esm only carries unchanged (sf-mod-check lists it under itms) and SFBGS021.esm changes.
        more: plugins that sf-mod-check loaded besides the enabled ones."""
        lo = make_lo(names)
        p = fixtures.conflicts_json(
            os.path.join(self.t, "conflicts.json"),
            [(n, n in OFFICIAL or n in creations, (masters or {}).get(n, ["Starfield.esm"]))
             for n in lo.enabled() + list(more)],
            lost=[lost("000500:Starfield.esm", "SFBGS021.esm", "A.esm", [field(f) for f in fields], rtype, True, "Copied")],
            itms=[{"Plugin": "a.esm", "formKey": "000500:Starfield.esm", "RecordType": rtype, "EditorID": "Copied"}]
            if itm else [])
        ctx, st, r = self.run_rec(lo, records.analyse(records.load(p)[0], lo))
        records.add_findings(ctx, ctx.results["records"], "run")
        return ctx, r, [f for f in ctx.report.findings
                        if f.section == "recommend" and ("merged patch" in f.text or "unchanged copy" in f.text)]

    def test_an_unchanged_copy_before_the_creation_loses_nothing(self):
        """0.5.2: the merged-patch note, its list and the suggested order counted a record that a mod only carries
        unchanged, also when the Creation loads later and its change is the one in the game."""
        ctx, r, notes = self.carried(["A.esm", "SFBGS021.esm"])
        self.assertEqual((notes, r["remaining"]), ([], []))
        paras, _, folds = report._suggested(ctx)
        self.assertEqual([x for x in paras if "still lose" in x], [])
        self.assertEqual(folds, [])
        self.assertEqual(r["score_current"], 3)  # the score and the counts wait for sf-mod-check's Creation order
        self.assertEqual(report._results_summary(ctx)["records"]["creation_shared"], 1)
        # a mod that changed something else in the record isn't an unchanged copy
        self.assertEqual(len(self.carried(["A.esm", "SFBGS021.esm"], itm=False)[1]["remaining"]), 1)

    def test_an_unchanged_copy_after_the_creation_undoes_its_change(self):
        ctx, r, [note] = self.carried(["SFBGS021.esm", "A.esm"])
        words = ("the Creation SFBGS021.esm changes it and A.esm only carries an unchanged copy, so the change is lost "
                 "if A.esm loads later")
        self.assertIn(f"Npc Copied (keywords: {words})", note.text)
        self.assertEqual([(x["creation"], x["carried"]) for x in note.data["records"]], [(True, True)])
        # the note's own list too: report.html shows it folded under the note
        for x in (r["remaining"][0], ctx.results["records"]["lost"][0], note.data["records"][0]):
            self.assertEqual(report._item_text(x), f"Npc Copied: {words} (fields: keywords)")
        [f] = [f for f in ctx.report.findings if f.section == "records" and "Creation" in f.text]
        self.assertNotIn("masters", f.text + f.fix)

    def test_only_unchanged_copies_left_is_not_called_unfixable(self):
        """0.5.3: with only unchanged copies of the game's own version left, the note said that no load order keeps
        every change and asked for a merged patch. Cleaning the mod keeps them."""
        ctx, r, [note] = self.carried(["SFBGS021.esm", "A.esm"])
        self.assertNotIn("No load order", note.text)
        self.assertNotIn("merged patch", note.text + note.fix)
        self.assertIn("1 record(s) lose a Creation's change under the recommended order", note.text)
        self.assertIn("Cleaning the mod keeps the change.", note.text)
        # no advice to move the mod: the summary note says that no move makes the order lose less
        self.assertEqual(note.fix, "Clean A.esm with xEdit's QuickAutoClean (Remove \"Identical to Master\" records).")
        paras, _, folds = report._suggested(ctx)
        self.assertEqual([x for x in paras if "merged patch" in x], [])
        self.assertIn("1 record still loses a Creation's change under the suggested order, because a mod carries an "
                      "unchanged copy of it. Cleaning the mod keeps the change.", paras)
        self.assertEqual([title for title, _ in folds], ["Creation changes that an unchanged copy undoes"])

    def test_an_unchanged_copy_under_a_creation_that_isnt_in_the_order_is_left_out(self):
        """0.5.3 code review: sf-mod-check can compare a Creation that this order doesn't have (one in Data that an
        MO2 profile doesn't list, or an old --conflicts file). Nothing can load before it, and nothing is lost."""
        for names in (["A.esm"], ["A.esm", "-SFBGS021.esm"]):
            with self.subTest(names=names):
                _, r, notes = self.carried(names, more=["SFBGS021.esm"])
                self.assertEqual((notes, r["remaining"]), ([], []))

    def test_a_record_whose_creation_or_mod_isnt_in_the_order_is_left_out(self):
        """0.5.3 code review: the merged-patch note asked for a patch with a Creation, or a mod, that doesn't load."""
        for names, more, itm in ((["A.esm"], ["SFBGS021.esm"], False), (["SFBGS021.esm"], ["A.esm"], False),
                                 (["SFBGS021.esm"], ["A.esm"], True)):
            with self.subTest(names=names, itm=itm):
                _, r, notes = self.carried(names, itm=itm, more=more)
                self.assertEqual((notes, r["remaining"]), ([], []))

    def test_unchanged_copies_beside_a_real_conflict_are_told_apart(self):
        """0.5.3 code review: one real conflict in the list, and the report said that only a merged patch keeps the
        unchanged copies' records too."""
        lo = make_lo(["SFBGS021.esm", "A.esm", "B.esm"])
        ids = ("000500:Starfield.esm", "000501:Starfield.esm")
        p = fixtures.conflicts_json(
            os.path.join(self.t, "conflicts.json"),
            [(n, n in OFFICIAL or n == "SFBGS021.esm", ["Starfield.esm"]) for n in lo.enabled()],
            lost=[lost(i, "SFBGS021.esm", "A.esm", [field("Keywords")], "Npc", True, "Copied" + i[5]) for i in ids]
            + [lost("000600:Starfield.esm", "A.esm", "B.esm", [field("Keywords", True)], "Npc", False, "Fought")],
            itms=[{"Plugin": "A.esm", "formKey": i, "RecordType": "Npc", "EditorID": "Copied" + i[5]} for i in ids])
        ctx, st, r = self.run_rec(lo, records.analyse(records.load(p)[0], lo))
        [note] = [f for f in ctx.report.findings if "merged patch" in f.text]
        self.assertIn("No load order keeps every change: 3 record(s) still lose changes under the recommended order. "
                      "2 of them lose a Creation's change only because a mod carries an unchanged copy: cleaning the "
                      "mod keeps it. A merged patch would keep both sides' changes on the other 1 record(s).", note.text)
        self.assertTrue(note.fix.startswith("Clean A.esm with xEdit's QuickAutoClean (Remove \"Identical to Master\" "
                                            "records). Make one merged patch for the other record(s) ("), note.fix)
        paras, _, folds = report._suggested(ctx)
        self.assertIn("2 records still lose a Creation's change under the suggested order, because a mod carries an "
                      "unchanged copy of them. Cleaning the mod keeps the change.", paras)
        self.assertIn("1 record still loses changes under the suggested order; only a merged patch keeps both sides.",
                      paras)
        self.assertEqual([(t, [x["edid"] for x in xs]) for t, xs in folds[-2:]],
                         [("Creation changes that an unchanged copy undoes", ["Copied0", "Copied1"]),
                          ("Lost changes only a merged patch can keep", ["Fought"])])
        self.assertNotIn("merged patch", report.LEFT_OUT["recommend"])  # it describes the count of all three

    def test_a_record_with_a_copy_and_a_real_conflict_needs_the_patch(self):
        """Cleaning the mod doesn't settle a record that two other mods fight over."""
        item = {"fk": "000500:Starfield.esm", "carried_from_game": True}
        other = {"fk": "000500:Starfield.esm"}
        self.assertEqual(recommend.split_copies([item, other]), ([], [item, other]))
        self.assertEqual(recommend.split_copies([item]), ([item], []))

    def test_the_mods_to_clean_are_cut_at_eight(self):
        copies = [{"winner": f"M{i:02}.esm"} for i in range(11)]
        self.assertIn("M07.esm and 3 more with", recommend.clean_fix(copies))
        self.assertIn("M07.esm with", recommend.clean_fix(copies[:8]))

    def test_an_unchanged_copy_before_the_creation_is_no_caution(self):
        """0.5.3: the records finding on an unchanged copy of the game's own version was a caution also when every
        Creation it names loads after the mod, so nothing is lost."""
        ctx, _, _ = self.carried(["A.esm", "SFBGS021.esm"])
        [f] = [f for f in ctx.report.findings if f.section == "records" and "Creation" in f.text]
        self.assertEqual(f.level, "note")
        self.assertIn("Nothing is lost in your order: the Creation loads after A.esm.", f.text)
        self.assertNotIn("changes are lost if", f.text)
        # a `sort` run writes another order, which can put the mod after the Creation: still a caution
        ctx.args.command, ctx.report.findings = "sort", []
        records.add_findings(ctx, ctx.results["records"], "run")
        [f] = [f for f in ctx.report.findings if f.section == "records" and "Creation" in f.text]
        self.assertEqual(f.level, "caution")
        self.assertNotIn("Nothing", f.text + f.fix)
        # the Creation loads first: still a caution
        ctx, _, _ = self.carried(["SFBGS021.esm", "A.esm"])
        [f] = [f for f in ctx.report.findings if f.section == "records" and "Creation" in f.text]
        self.assertEqual(f.level, "caution")
        # a copy that can hold a master's change stays a caution wherever the Creation loads
        ctx, _, _ = self.carried(["M.esm", "A.esm", "SFBGS021.esm"], {"A.esm": ["Starfield.esm", "M.esm"]})
        [f] = [f for f in ctx.report.findings if f.section == "records" and "Creation" in f.text]
        self.assertEqual(f.level, "caution")

    def test_an_unchanged_copy_of_a_mods_change_stays_in_the_note(self):
        """A.esm carries what its master M.esm made of the record, so a Creation that loads later can undo M.esm's
        change, and conflicts.json doesn't say so anywhere else."""
        ctx, r, notes = self.carried(["M.esm", "A.esm", "SFBGS021.esm"], {"A.esm": ["Starfield.esm", "M.esm"]})
        self.assertEqual((len(notes), len(r["remaining"])), (1, 1))
        # the change at risk is then M.esm's: the words named only the Creation's, which is safe when it loads later
        words = ("so the change is lost if A.esm loads later; if SFBGS021.esm loads later, a change that the copy takes "
                 "from one of A.esm's masters can be lost")
        self.assertIn(words, notes[0].text)
        for x in (r["remaining"][0], ctx.results["records"]["lost"][0], notes[0].data["records"][0]):
            self.assertIn(words, report._item_text(x))
        [f] = [f for f in ctx.report.findings if f.section == "records" and "Creation" in f.text]
        self.assertIn("Those changes are lost if A.esm loads later. If such a Creation loads later, a change that the "
                      "copy takes from one of A.esm's masters can be lost.", f.text)
        self.assertIn("a patch that loads after both can keep a change from A.esm's masters", f.fix)

    def test_an_unchanged_copy_of_another_creations_change_stays_in_the_note(self):
        """A.esm carries what its master SFBGS022.esm, another Creation, made of the record. sf-mod-check calls every
        Creation official, but its version isn't the game's own, so SFBGS021.esm loading later undoes a change."""
        ctx, r, notes = self.carried(["SFBGS022.esm", "A.esm", "SFBGS021.esm"],
                                     {"A.esm": ["Starfield.esm", "SFBGS022.esm"]},
                                     creations=("SFBGS021.esm", "SFBGS022.esm"))
        self.assertEqual((len(notes), len(r["remaining"])), (1, 1))

    def test_an_unchanged_copy_and_a_creation_that_is_off(self):
        """An old --conflicts file can name a Creation that is off now: nothing stops, and nothing is lost to it (the
        entry stayed until 0.5.3, and the note then gave advice about a Creation that isn't in the order)."""
        lo = make_lo(["A.esm", "SFBGS021.esm"])
        rec = self.carried(["A.esm", "SFBGS021.esm"])[0].results["records"]
        for p in lo.plugins:
            p.enabled = p.name != "SFBGS021.esm"
        self.assertEqual(self.run_rec(lo, rec)[2]["remaining"], [])

    def test_a_plain_plugin_loads_after_the_creation_whatever_the_list_says(self):
        """The game loads master plugins first, so A.esp listed above the Creation still loads after it."""
        lo = make_lo(["A.esp", "SFBGS021.esm"])
        p = fixtures.conflicts_json(
            os.path.join(self.t, "conflicts.json"), [(n, n != "A.esp", ["Starfield.esm"]) for n in lo.enabled()],
            lost=[lost("000500:Starfield.esm", "SFBGS021.esm", "A.esp", [field("Keywords")], "Npc", True, "Copied")],
            itms=[{"Plugin": "A.esp", "formKey": "000500:Starfield.esm", "RecordType": "Npc", "EditorID": "Copied"}])
        for x in lo.plugins:
            x.master = not x.name.endswith(".esp")
        ctx, st, r = self.run_rec(lo, records.analyse(records.load(p)[0], lo))
        self.assertEqual(len(r["remaining"]), 1)

    def test_the_words_never_say_that_an_unchanged_copy_changes_the_record(self):
        ctx, r, [note] = self.carried(["SFBGS021.esm", "A.esm"], fields=("AddedPersistentReferences",),
                                      rtype="Location")
        self.assertIn("The important part: 1 location(s) lose a Creation's quest objects", note.text)
        self.assertNotIn("see which one loads later", note.text)
        [f] = [f for f in ctx.report.findings if f.section == "records" and "Creation" in f.text]
        self.assertIn("A.esm carries an unchanged copy of 1 record(s) that the Creation(s) SFBGS021.esm change", f.text)
        self.assertIn("If A.esm loads later in your order, clean it", f.fix)
        why = ctx.results["records"]["plugins"]["a.esm"]["why"]
        self.assertIn("carries an unchanged copy of 1 record(s) a Creation changes", why)
        for text in [why] + [f.text for f in ctx.report.findings]:
            self.assertNotIn("both include it", text)
            self.assertNotIn("includes 1 record(s)", text)
            self.assertNotIn("both change", text)

    def test_a_creations_quest_objects_are_not_called_dropped(self):
        """0.5.1: the merged-patch note counted a location that a Creation and a mod both change among those whose
        quest objects "are dropped", also when the Creation loads last and keeps them."""
        lo = make_lo(["A.esm", "SFBGS021.esm"])
        refs = [field("AddedPersistentReferences")]

        def note(*losers):
            p = fixtures.conflicts_json(
                os.path.join(self.t, "conflicts.json"),
                [(n, n in OFFICIAL or n == "SFBGS021.esm", []) for n in lo.enabled()],
                lost=[lost(fk, x, "A.esm", refs, "Location", True, edid) for fk, x, edid in losers])
            ctx, st, r = self.run_rec(lo, records.analyse(records.load(p)[0], lo))
            [f] = [f for f in ctx.report.findings if "merged patch" in f.text]
            return f.text, {(x["loser"], x["edid"]): report._item_text(x) for x in r["remaining"]}

        shared = ("000500:Starfield.esm", "SFBGS021.esm", "SharedPlace")
        dlc = ("000400:Starfield.esm", "SFBGS003.esm", "DlcPlace")
        # A.esm only carries the older objects here (Forwardable), so the note can't say that both change them
        both = ("1 location(s) that a Creation and a mod both include, where the one that loads first can lose its "
                f"{recommend.QUEST}, which can stop a quest or an NPC from appearing there, so see which one loads later")
        gone = f"1 location(s) where one plugin's {recommend.QUEST} are dropped"  # an official file's or a mod's
        text, items = note(shared)
        self.assertIn(f"The important part: {both}. ", text)
        self.assertNotIn(f"both change the {recommend.QUEST}", text)
        self.assertNotIn(gone, text)
        self.assertIn("if one side's are dropped, this can stop a quest", items["SFBGS021.esm", "SharedPlace"])
        # an official file does load first, so its objects are dropped, and each kind has its own count
        text, items = note(shared, dlc)
        self.assertIn(f"The important part: {gone}, which can stop a quest or an NPC from appearing there; and {both}",
                      text)
        self.assertIn("; this can stop a quest", items["SFBGS003.esm", "DlcPlace"])
        # one location with both kinds counts once, as dropped
        text, items = note(shared, (shared[0], "SFBGS003.esm", shared[2]))
        self.assertIn(gone, text)
        self.assertNotIn("a Creation and a mod both", text)

    def test_same_mod_and_built_pairs_never_move(self):
        lo = make_lo(["A.esm", "B.esm"])
        lost_ = [entry("1", "A.esm", "B.esm", [("Keywords", "Forwardable")])]
        for adv in ("samemod", "built", "same"):
            ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B.esm", [0], lost_, advice=adv)]))
            self.assertTrue(r["same_as_current"], adv)


class NearTie(Base):
    def test_small_saving_keeps_the_order(self):
        recommend.NEAR_MIN, recommend.NEAR_SHARE = 10, 0.03  # the real rule: a saving under 10 points keeps it
        try:
            lo = make_lo(["A.esm", "B.esm", "C.esm"])
            p = fixtures.conflicts_json(os.path.join(self.t, "conflicts.json"),
                                        [(n, n in OFFICIAL, []) for n in lo.enabled()],
                                        lost=[lost("000100:Starfield.esm", "A.esm", "C.esm", [field("Keywords")])])
            cj, err = records.load(p)
            ctx, st, r = self.run_rec(lo, records.analyse(cj, lo))
        finally:
            recommend.NEAR_MIN, recommend.NEAR_SHARE = 0, 0
        self.assertTrue(r["same_as_current"])
        self.assertEqual(r["moves"], [])
        self.assertTrue(any("too small" in x["why"] for x in r["rejected"]))


class Constraints(Base):
    def test_master_moves_with_its_plugin(self):
        # C needs A as a master: when A moves below B, C comes along below it
        lo = make_lo(["A.esm", "C.esm", "B.esm"], masters={"C.esm": ["A.esm"]})
        lost_ = [entry("1", "A.esm", "B.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B.esm", [0], lost_)]))
        order = mods_of(r["order"])
        self.assertEqual(order, ["B.esm", "A.esm", "C.esm"])

    def test_move_reason_names_the_master_that_moved(self):
        # C has two masters, X (stays) and A (moves below B3): C's reason names A, not X
        lo = make_lo(["X.esm", "A.esm", "C.esm", "B1.esm", "B2.esm", "B3.esm"], masters={"C.esm": ["X.esm", "A.esm"]})
        lost_ = [entry("1", "A.esm", "B3.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B3.esm", [0], lost_)]))
        self.assertEqual(mods_of(r["order"]), ["X.esm", "B1.esm", "B2.esm", "B3.esm", "A.esm", "C.esm"])
        why = {m["plugin"]: m["reason"] for m in r["moves"]}
        self.assertEqual(why["C.esm"], "it needs A.esm as a master, which moved")

    def test_move_reason_when_no_master_counts_as_moved(self):
        lo = make_lo(["B.esm", "A.esm"], masters={"B.esm": ["A.esm"]})
        ctx, st, r = self.run_rec(lo)
        for m in r["moves"]:
            self.assertNotIn("which moved", m["reason"])  # the one that moved is the plugin itself
            if m["plugin"] == "B.esm":
                self.assertIn("A.esm", m["reason"])

    def test_master_above_dependent_blocks_a_flip(self):
        # B has A as a master, so A can't load after B, whatever the score says
        lo = make_lo(["A.esm", "B.esm"], masters={"B.esm": ["A.esm"]})
        lost_ = [entry("1", "A.esm", "B.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B.esm", [0], lost_)]))
        self.assertTrue(r["same_as_current"])
        self.assertIn("master", r["rejected"][0]["why"])

    def test_master_order_fixed_even_without_records(self):
        lo = make_lo(["B.esm", "A.esm"], masters={"B.esm": ["A.esm"]})
        ctx, st, r = self.run_rec(lo)
        self.assertEqual(mods_of(r["order"]), ["A.esm", "B.esm"])
        self.assertEqual(len(r["moves"]), 1)

    def test_mod_keeps_its_plugin_order(self):
        # A1 and A2 are one mod (A1 first). Moving A1 below B takes A2 along, below A1.
        lo = make_lo(["A1.esm", "A2.esm", "B.esm"], mods={"ModA": ["A1.esm", "A2.esm"], "ModB": ["B.esm"]})
        lost_ = [entry("1", "A1.esm", "B.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A1.esm", "B.esm", [0], lost_)]))
        self.assertEqual(mods_of(r["order"]), ["B.esm", "A1.esm", "A2.esm"])

    def test_mod_order_blocks_a_flip(self):
        # A1 and A2 are one mod: A1 can't load below A2, even for a pair marked as a patch candidate
        lo = make_lo(["A1.esm", "A2.esm"], mods={"ModA": ["A1.esm", "A2.esm"]})
        lost_ = [entry("1", "A1.esm", "A2.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A1.esm", "A2.esm", [0], lost_)]))
        self.assertTrue(r["same_as_current"])

    def test_official_and_blueprint_stay(self):
        lo = make_lo(["A.esm", "B.esm"])
        lo.plugins.append(model.Plugin("BlueprintShips-Starfield.esm", True, official=True, masters=[]))
        lost_ = [entry("1", "A.esm", "B.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B.esm", [0], lost_)]))
        self.assertEqual(r["order"], ["Starfield.esm", "SFBGS003.esm", "B.esm", "A.esm",
                                      "BlueprintShips-Starfield.esm"])


class GameRulesWin(Base):
    """0.3.3 (Round 3 C1, C2): the game's rules (masters, master plugins first) rank above a mod's own plugin order,
    as in sortgraph."""

    def pick(self, plugin, after):
        return {"entry": 1, "plugin": plugin, "after": after, "why": None, "date": None, "active": True}

    def test_mod_listing_a_patch_above_its_master_gets_fixed(self):
        # C1: one mod ships Patch.esm and Base.esm, Patch masters Base and is listed first. Before 0.3.3 the mod's
        # own order contradicted the master edge (a "master loop"): no change and every pick refused.
        lo = make_lo(["Patch.esm", "Base.esm", "Other.esm", "Z.esm"], masters={"Patch.esm": ["Base.esm"]},
                     mods={"ModA": ["Patch.esm", "Base.esm"], "ModO": ["Other.esm"], "ModZ": ["Z.esm"]})
        ctx, st, r = self.run_rec(lo, picks=[self.pick("Other.esm", "Z.esm")])
        self.assertEqual(mods_of(r["order"]), ["Base.esm", "Patch.esm", "Z.esm", "Other.esm"])
        self.assertFalse(r["same_as_current"])
        self.assertEqual(r["picks"]["not_applied"], [])
        self.assertEqual(len(r["picks"]["applied"]), 1)

    def test_mod_order_still_kept_where_the_masters_allow(self):
        # the mod's own order still holds between plugins the masters don't decide
        lo = make_lo(["A1.esm", "P.esm", "A2.esm", "B.esm"], masters={"P.esm": ["A2.esm"]},
                     mods={"ModA": ["A1.esm", "P.esm", "A2.esm"], "ModB": ["B.esm"]})
        lost_ = [entry("1", "A1.esm", "B.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A1.esm", "B.esm", [0], lost_)]))
        order = mods_of(r["order"])
        self.assertLess(order.index("A2.esm"), order.index("P.esm"))   # master wins over the mod's order
        self.assertLess(order.index("A1.esm"), order.index("P.esm"))   # the mod's order kept where it can be
        self.assertLess(order.index("B.esm"), order.index("A1.esm"))   # and the flip still happens

    def test_mod_order_kept_across_a_dropped_pair(self):
        # 0.3.3 code-review round 4: a mod lists A.esp, B.esm, C.esp and A.esp loses a record to C.esp. The pair
        # A.esp-B.esm is dropped (the game loads B.esm first), but A.esp before C.esp is still the mod's order.
        lo = make_lo(["A.esp", "B.esm", "C.esp"], mods={"ModA": ["A.esp", "B.esm", "C.esp"]})
        lost_ = [entry("1", "A.esp", "C.esp", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esp", "C.esp", [0], lost_)]))
        order = mods_of(r["order"])
        self.assertLess(order.index("A.esp"), order.index("C.esp"))
        self.assertLess(order.index("B.esm"), order.index("A.esp"))

    def test_mod_order_kept_across_a_dropped_master_pair(self):
        # the same with a master edge: Patch.esm masters Base.esm and is listed above it, Patch.esm loses to Extra.esm
        lo = make_lo(["Patch.esm", "Base.esm", "Extra.esm"], masters={"Patch.esm": ["Base.esm"]},
                     mods={"ModA": ["Patch.esm", "Base.esm", "Extra.esm"]})
        lost_ = [entry("1", "Patch.esm", "Extra.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("Patch.esm", "Extra.esm", [0], lost_)]))
        order = mods_of(r["order"])
        self.assertLess(order.index("Base.esm"), order.index("Patch.esm"))
        self.assertLess(order.index("Patch.esm"), order.index("Extra.esm"))

    def test_master_plugin_never_moved_below_a_plain_plugin(self):
        # C2 (2a): A.esm loses to B.esp. The game loads A.esm first whatever the list says, so letting A.esm load
        # after B.esp changes nothing in game: the flip is rejected, not recommended with a better score.
        lo = make_lo(["A.esm", "B.esp"])
        lost_ = [entry("1", "A.esm", "B.esp", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B.esp", [0], lost_)]))
        self.assertEqual(mods_of(r["order"]), ["A.esm", "B.esp"])
        self.assertTrue(r["same_as_current"])
        self.assertEqual((r["score_current"], r["score_recommended"]), (3, 3))
        self.assertEqual(len(r["rejected"]), 1)
        self.assertIn("master plugin", r["rejected"][0]["why"])

    def test_plain_plugin_listed_above_a_master_plugin_is_listed_where_the_game_loads_it(self):
        lo = make_lo(["B.esp", "A.esm"])
        ctx, st, r = self.run_rec(lo)
        self.assertEqual(mods_of(r["order"]), ["A.esm", "B.esp"])
        self.assertEqual(len(r["moves"]), 1)
        self.assertIn("the game loads master plugins", r["moves"][0]["reason"])

    def test_master_edge_the_game_already_meets_gets_the_type_reason(self):
        # 0.3.4 (PMTW6 row 22): B.esp needs A.esm and is listed above it and D.esm. The game loads both master
        # plugins first anyway, so the move only lists B.esp where it loads; 0.3.3 said "it must load after its
        # master A.esm"
        lo = make_lo(["B.esp", "A.esm", "D.esm"], masters={"B.esp": ["A.esm"]})
        ctx, st, r = self.run_rec(lo)
        self.assertEqual(mods_of(r["order"]), ["A.esm", "D.esm", "B.esp"])
        self.assertEqual([m["plugin"] for m in r["moves"]], ["B.esp"])
        self.assertIn("the game loads master plugins", r["moves"][0]["reason"])
        self.assertNotIn("must load after", r["moves"][0]["reason"])

    def test_hoisted_plain_plugin_reason_names_the_master_plugin_that_needs_it(self):
        # 0.3.4 (row 22): Y.esp isn't a master plugin; the game loads it with them because X.esm needs it. Its move
        # reason says so instead of calling it a master plugin
        lo = make_lo(["Q.esp", "R.esp", "S.esp", "Y.esp", "X.esm"], masters={"X.esm": ["Y.esp"]})
        ctx, st, r = self.run_rec(lo)
        self.assertEqual(mods_of(r["order"]), ["Y.esp", "X.esm", "Q.esp", "R.esp", "S.esp"])
        m = {x["plugin"]: x["reason"] for x in r["moves"]}
        self.assertIn("Y.esp", m, r["moves"])
        self.assertIn("isn't a master plugin, but the master plugin X.esm needs it", m["Y.esp"])

    def test_master_order_fix_is_not_called_a_type_only_move(self):
        # 0.3.3 code-review round 1: B.esm needs A.esm, listed below it with a plain X.esp between. A.esm's move is
        # a real master fix (both are master plugins, so the game keeps the list's B-before-A order), not a move
        # that "only lists it where the game loads it".
        lo = make_lo(["B.esm", "X.esp", "A.esm"], masters={"B.esm": ["A.esm"]})
        ctx, st, r = self.run_rec(lo)
        self.assertEqual(mods_of(r["order"]), ["A.esm", "B.esm", "X.esp"])
        for m in r["moves"]:
            self.assertNotIn("the game loads master plugins", m["reason"], m)

    def test_master_flag_counts_not_just_the_extension(self):
        # a .esp with the master flag loads with the master plugins; a .esm never loads below a plain .esp
        lo = make_lo(["C.esp", "F.esp", "A.esm"])
        for p in lo.plugins:
            if p.name == "F.esp":
                p.master = True
        ctx, st, r = self.run_rec(lo)
        self.assertEqual(mods_of(r["order"]), ["F.esp", "A.esm", "C.esp"])

    def test_pick_putting_a_master_plugin_below_a_plain_one_is_refused(self):
        lo = make_lo(["A.esm", "B.esp"])
        ctx, st, r = self.run_rec(lo, picks=[self.pick("A.esm", "B.esp")])
        self.assertTrue(r["same_as_current"])
        self.assertEqual(len(r["picks"]["not_applied"]), 1)
        self.assertIn("master plugin", r["picks"]["not_applied"][0]["why"])

    def test_current_order_is_scored_as_the_game_loads_it(self):
        # 0.3.3 code-review round 2: B.esp is listed above A.esm, but the game loads A.esm first, so A.esm loses to
        # B.esp now (score 3), and listing A.esm first changes nothing (3); before, the current order scored 0
        lo = make_lo(["B.esp", "A.esm"])
        lost_ = [entry("1", "A.esm", "B.esp", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B.esp", [0], lost_)]))
        self.assertEqual(mods_of(r["order"]), ["A.esm", "B.esp"])
        self.assertEqual((r["score_current"], r["score_recommended"]), (3, 3))

    def test_plain_master_of_a_master_plugin_counts_as_a_master_plugin(self):
        # 0.3.3 code-review round 2: X.esm needs the plain Y.esp, which the game loads just before X.esm. Y.esp keeps
        # its place among the master plugins whatever the list order, and Z.esm can't be moved below it for a
        # conflict (the game would still load Z.esm first: a flip that changes nothing)
        for names in (["X.esm", "Y.esp", "Z.esm"], ["Y.esp", "Z.esm", "X.esm"]):
            lo = make_lo(names, masters={"X.esm": ["Y.esp"]})
            lost_ = [entry("1", "Z.esm", "Y.esp", [("Keywords", "Forwardable")])]
            ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("Z.esm", "Y.esp", [0], lost_)]))
            order = mods_of(r["order"])
            self.assertLess(order.index("Y.esp"), order.index("X.esm"), names)
            self.assertEqual(r["flipped"], [], names)
            for m in r["moves"]:
                self.assertNotIn("the game loads master plugins", m["reason"], (names, m))

    def test_type_only_reason_needs_the_games_direction(self):
        is_mp = {"x.esm": True}
        # a plain plugin moving up past a master plugin isn't where the game loads it
        self.assertFalse(recommend._type_only("y.esp", ["X.esm", "Y.esp"], ["Y.esp", "X.esm"], is_mp))
        self.assertTrue(recommend._type_only("y.esp", ["Y.esp", "X.esm"], ["X.esm", "Y.esp"], is_mp))
        self.assertTrue(recommend._type_only("x.esm", ["Y.esp", "X.esm"], ["X.esm", "Y.esp"], is_mp))
        self.assertFalse(recommend._type_only("x.esm", ["X.esm", "Y.esp"], ["Y.esp", "X.esm"], is_mp))

    def test_master_loop_still_leaves_the_order_alone(self):
        lo = make_lo(["A.esm", "B.esm", "C.esp"], masters={"A.esm": ["B.esm"], "B.esm": ["A.esm"]})
        ctx, st, r = self.run_rec(lo)
        self.assertTrue(r["same_as_current"])


class Topo(unittest.TestCase):
    def test_virtual_node_orders_its_two_sides(self):
        edges = [("A.esm", "<masters-end>"), ("<masters-end>", "B.esp"), ("C.esm", "<masters-end>")]
        self.assertEqual(recommend.topo(["B.esp", "A.esm", "C.esm"], edges), ["A.esm", "C.esm", "B.esp"])
        self.assertTrue(recommend._ok(["A.esm", "C.esm", "B.esp"], edges))
        self.assertFalse(recommend._ok(["A.esm", "B.esp", "C.esm"], edges))

    def test_ok_matches_a_stable_sort_check(self):
        # 0.3.3 code-review round 1: _ok is a position check again (it was a full sort per pick); it must agree with
        # "a stable sort gives the order back unchanged" on every order of a small made-up list
        import itertools
        names = ["A.esm", "B.esm", "C.esp", "D.esp"]
        edges = [("A.esm", "<masters-end>"), ("B.esm", "<masters-end>"), ("<masters-end>", "C.esp"),
                 ("<masters-end>", "D.esp"), ("A.esm", "B.esm"), ("D.esp", "C.esp")]
        for order in itertools.permutations(names):
            self.assertEqual(recommend._ok(list(order), edges), recommend.topo(list(order), edges) == list(order),
                             order)

    def test_cycle_through_a_virtual_node_is_none(self):
        edges = [("A.esm", "<masters-end>"), ("<masters-end>", "B.esp"), ("B.esp", "A.esm")]
        self.assertIsNone(recommend.topo(["A.esm", "B.esp"], edges))


class Picks(Base):
    def pick(self, plugin, after, why=None):
        return {"entry": 1, "plugin": plugin, "after": after, "why": why, "date": None, "active": True}

    def test_pick_right_after(self):
        lo = make_lo(["A.esm", "B.esm", "C.esm", "D.esm"])
        ctx, st, r = self.run_rec(lo, picks=[self.pick("D.esm", "A.esm", "looks better")])
        self.assertEqual(mods_of(r["order"]), ["A.esm", "D.esm", "B.esm", "C.esm"])
        self.assertEqual(r["moves"][0]["plugin"], "D.esm")
        self.assertIn("your pick", r["moves"][0]["reason"])
        self.assertIn("looks better", r["moves"][0]["reason"])

    def test_pick_takes_dependents_along(self):
        lo = make_lo(["X.esm", "Z.esm", "Y.esm"], masters={"Z.esm": ["X.esm"]})
        ctx, st, r = self.run_rec(lo, picks=[self.pick("X.esm", "Y.esm")])
        self.assertEqual(mods_of(r["order"]), ["Y.esm", "X.esm", "Z.esm"])

    def test_pick_wins_over_the_score(self):
        # the pick puts A after B, so B now loses its Keywords change to A; letting B win again would undo the
        # pick, so the climb can't, even though the score goes up
        lo = make_lo(["A.esm", "B.esm"])
        lost_ = [entry("1", "B.esm", "A.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("B.esm", "A.esm", [0], lost_)]),
                                  picks=[self.pick("A.esm", "B.esm")])
        self.assertEqual(mods_of(r["order"]), ["B.esm", "A.esm"])
        self.assertGreater(r["score_recommended"], r["score_current"])
        self.assertIn("undo one of your picks", r["rejected"][0]["why"])

    def test_bad_picks(self):
        lo = make_lo(["A.esm", "B.esm"], masters={"B.esm": ["A.esm"]})
        ctx, st, r = self.run_rec(lo, picks=[self.pick("A.esm", "B.esm"), self.pick("Q.esm", "A.esm")])
        self.assertTrue(r["same_as_current"])
        self.assertEqual(len(r["picks"]["not_applied"]), 2)
        cautions = [f for f in ctx.report.findings if f.level == "caution"]
        self.assertEqual(len(cautions), 2)


class ArchivesAndLoot(Base):
    def test_archive_flip_warned(self):
        lo = make_lo(["A.esm", "B.esm"])
        lost_ = [entry("1", "A.esm", "B.esm", [("Keywords", "Forwardable")])]
        arc = {"paths": {"textures/x.dds": ["A.esm", "B.esm"], "textures/same.dds": ["A.esm", "B.esm"]},
               "digests": {"textures/same.dds": {"A.esm": "d1", "B.esm": "d1"}}}
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B.esm", [0], lost_)]), archives=arc)
        self.assertEqual(r["archive_flips"], [{"path": "textures/x.dds", "before": "B.esm", "after": "A.esm"}])
        f = [f for f in ctx.report.findings if f.level == "caution" and "archived file" in f.text]
        self.assertEqual(len(f), 1)

    def test_type_only_move_changes_no_archive_winner(self):
        # X.esp is listed above A.esm, but the game loads A.esm first, so X.esp's texture wins both before and
        # after the recommended order lists A.esm first: no "changes which mod's archived file" caution
        lo = make_lo(["X.esp", "A.esm"])
        arc = {"paths": {"textures/x.dds": ["X.esp", "A.esm"]}, "digests": {}}
        ctx, st, r = self.run_rec(lo, archives=arc)
        self.assertEqual(mods_of(r["order"]), ["A.esm", "X.esp"])
        self.assertEqual(r["archive_flips"], [])
        self.assertFalse([f for f in ctx.report.findings if "archived file" in f.text])

    def test_light_depth_no_records(self):
        lo = make_lo(["A.esm", "B.esm"])
        ctx, st, r = self.run_rec(lo)
        self.assertFalse(r["rated"])
        self.assertTrue(r["same_as_current"])
        self.assertIsNone(r["score_current"])
        self.assertEqual(r["moves"], [])
        self.assertTrue(any("can't be rated beyond masters and archives" in t for t in self.texts(ctx)))
        self.assertIn("plugins_txt", ctx.report.outputs)

    def test_loot_comparison(self):
        lo = make_lo(["A.esm", "B.esm", "C.esm"])
        lp = fixtures.plugins_txt(os.path.join(self.t, "loot.txt"),
                                  [("A.esm", True), ("C.esm", True), ("B.esm", True), ("Old.esm", False)])
        lost_ = [entry("1", "A.esm", "B.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B.esm", [0], lost_)]),
                                  opts={"loot_order": lp})
        self.assertEqual(mods_of(r["order"]), ["B.esm", "A.esm", "C.esm"])
        v = r["vs_loot"]
        self.assertEqual(v["moved_count"], 1)
        self.assertEqual(v["moved"], ["B.esm"])
        self.assertEqual(v["score"], 3)  # LOOT's order has A above B: A's change is lost
        self.assertEqual(v["missing"], [])

    def test_loot_duplicate_lines_first_wins(self):
        # a second A.esm line in another case, and C.esm twice: only the first line of each counts
        lo = make_lo(["A.esm", "B.esm", "C.esm"])
        lp = fixtures.plugins_txt(os.path.join(self.t, "loot.txt"),
                                  [("A.esm", True), ("C.esm", True), ("B.esm", True), ("a.esm", True),
                                   ("C.esm", True)])
        lost_ = [entry("1", "A.esm", "B.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B.esm", [0], lost_)]),
                                  opts={"loot_order": lp})
        v = r["vs_loot"]
        self.assertEqual(v["moved"], ["B.esm"])
        self.assertEqual(v["moved_count"], 1)
        self.assertEqual(v["score"], 3)
        self.assertEqual(v["extra"], [])
        self.assertEqual(v["missing"], [])

    def test_loot_file_missing(self):
        lo = make_lo(["A.esm"])
        ctx, st, r = self.run_rec(lo, opts={"loot_order": os.path.join(self.t, "nope.txt")})
        self.assertIn("error", r["vs_loot"])


class Helpers(unittest.TestCase):
    def test_moved_longest_run(self):
        self.assertEqual(recommend.moved(["B", "C", "A"], ["A", "B", "C"]), ["A"])
        self.assertEqual(recommend.moved(["A", "B"], ["A", "B"]), [])

    def test_plain(self):
        self.assertEqual(recommend.plain(["AddedReferences", "Music", "Timestamp", "Keywords", "Music"]),
                         [recommend.QUEST, "music and ambient sound", "keywords"])


LABEL = recommend.LABEL_CURRENT


class BlueprintWinner(Base):
    """0.1.2: a pair an official BlueprintShips file wins is never moved, counted or put in the merged-patch note
    (the game loads that file after every plugin, so neither an order nor a patch can load after it)."""
    BP = "BlueprintShips-SFBGS003.esm"

    def test_not_moved_and_not_in_merged_patch_note(self):
        lo = make_lo(["A.esm", "B.esm"])
        lo.plugins.append(model.Plugin(self.BP, True, official=True, masters=["Starfield.esm"]))
        lost_ = [entry("1", "A.esm", self.BP, [("Keywords", "Forwardable")], rtype="GenericBaseForm"),
                 entry("2", "B.esm", self.BP, [("Flags", "Choice")], rtype="GenericBaseForm")]
        lost_[0]["winner_official"] = lost_[1]["winner_official"] = True
        ps = [pair("A.esm", self.BP, [0], lost_), pair("B.esm", self.BP, [1], lost_, advice="conflict")]
        for p in ps:
            p["winner_official"] = True
        ctx, st, r = self.run_rec(lo, rec_data(lost_, ps))
        self.assertTrue(r["same_as_current"])
        self.assertEqual(r["moves"], [])
        self.assertEqual(r["order"][-1], self.BP)
        self.assertEqual(r["remaining"], [])
        self.assertFalse(any("merged patch" in t for t in self.texts(ctx)))

    def test_blueprint_key_alone_keeps_it_out_of_merged_patch_note(self):
        """code review 0.1.2, round 3: a pair with "blueprint": True (a BlueprintShips file sf-mod-check marks
        official but this tool doesn't know) stays out of the merged-patch note even without winner_official."""
        W = "W.esm"  # 0.1.3: an ordinary name, so only the key keeps the pair out (no second rule)
        lo = make_lo(["A.esm", W])
        lost_ = [entry("1", "A.esm", W, [("Keywords", "Forwardable")], rtype="GenericBaseForm")]
        p = pair("A.esm", W, [0], lost_)
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [p]))
        self.assertTrue(r["moves"] or r["remaining"])  # without the key the pair is acted on (moved or listed)
        p = pair("A.esm", W, [0], lost_)
        p["blueprint"] = True
        self.assertFalse(records.acts_on(p))
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [p]))
        self.assertEqual(r["moves"], [])
        self.assertEqual(r["remaining"], [])
        self.assertFalse(any("merged patch" in t for t in self.texts(ctx)))

    def test_blueprint_key_alone_is_never_moved(self):
        """code review 0.1.2, round 4, reworked in 0.1.3: a pair with "blueprint": True isn't a flip candidate. The
        winner W.esm is an ordinary movable mod and not official, so only the key keeps the pair out (the same pair
        without the key is moved, which the first half proves), so the second half fails if acts_on stops reading
        the key."""
        lo = make_lo(["A.esm", "W.esm"])
        # enough lost records that the saving is worth a move
        lost_ = [entry(str(i), "A.esm", "W.esm", [("Keywords", "Forwardable")], rtype="GenericBaseForm")
                 for i in range(40)]
        p = pair("A.esm", "W.esm", list(range(40)), lost_)
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [p]))
        self.assertEqual(len(r["moves"]), 1)  # without the key the pair is a move candidate
        p = pair("A.esm", "W.esm", list(range(40)), lost_)
        p["blueprint"] = True
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [p]))
        self.assertEqual(r["moves"], [])
        self.assertTrue(r["same_as_current"])

    def test_pair_without_advice_is_not_acted_on(self):
        """0.1.3: records.acts_on reads advice with get, so a pair without the key is not acted on (it raised before)."""
        self.assertFalse(records.acts_on({"loser": "A.esm", "winner": "B.esm"}))

    def test_move_candidates_use_the_shared_acts_on_rule(self):
        """0.1.3: the recommender's move candidates come from records.acts_on, not a second copy of the rule.
        With acts_on forced to False a pair that would be moved stays put (fails on the 0.1.2 code, which ignored it)."""
        from unittest import mock
        lo = make_lo(["A.esm", "B.esm", "C.esm"])
        p = fixtures.conflicts_json(os.path.join(self.t, "conflicts.json"),
                                    [(n, n in OFFICIAL, []) for n in lo.enabled()],
                                    lost=[lost("000100:Starfield.esm", "A.esm", "C.esm", [field("Keywords")],
                                               edid="SomeNpc")])
        cj, err = records.load(p)
        self.assertIsNone(err)
        rec = records.analyse(cj, lo)
        ctx, st, r = self.run_rec(lo, rec)
        self.assertEqual([m["plugin"] for m in r["moves"]], ["A.esm"], "control: a move candidate without the patch")
        with mock.patch.object(records, "acts_on", return_value=False):
            ctx, st, r = self.run_rec(lo, rec)
        self.assertEqual(r["moves"], [])

    def test_navi_under_a_mod_is_not_moved_or_scored(self):
        """The navmesh info map is never a lost change (each plugin's copy lists only its own navmeshes), so a pair
        with only NAVI scores nothing and moves nothing (before 0.1.2 A.esm moved below C.esm for it)."""
        lo = make_lo(["A.esm", "B.esm", "C.esm"])
        p = fixtures.conflicts_json(os.path.join(self.t, "conflicts.json"),
                                    [(n, n in OFFICIAL, []) for n in lo.enabled()],
                                    lost=[lost("000100:Starfield.esm", "A.esm", "C.esm", [field("MapInfos")],
                                               rtype="NavigationMeshInfoMap")])
        cj, err = records.load(p)
        self.assertIsNone(err)
        ctx, st, r = self.run_rec(lo, records.analyse(cj, lo))
        self.assertEqual((r["score_current"], r["score_recommended"]), (0, 0))
        self.assertEqual(r["moves"], [])
        self.assertEqual(r["remaining"], [])

    def test_navi_left_out_of_merged_patch_note(self):
        """A pair with NAVI and a real record that can't be fixed by moving: the merged-patch note lists the real
        record only."""
        lo = make_lo(["A.esm", "B.esm", "C.esm"])
        p = fixtures.conflicts_json(os.path.join(self.t, "conflicts.json"),
                                    [(n, n in OFFICIAL, []) for n in lo.enabled()],
                                    lost=[lost("000100:Starfield.esm", "A.esm", "C.esm", [field("MapInfos")],
                                               rtype="NavigationMeshInfoMap", edid="NaviMap"),
                                          lost("000200:Starfield.esm", "A.esm", "C.esm", [field("Keywords")],
                                               edid="SomeNpc")])
        cj, err = records.load(p)
        self.assertIsNone(err)
        # the user's pick keeps C.esm after A.esm, so no move keeps A's changes
        ctx, st, r = self.run_rec(lo, records.analyse(cj, lo), picks=[{"plugin": "C.esm", "after": "A.esm"}])
        self.assertEqual([m["plugin"] for m in r["moves"]], ["C.esm"])  # the pick only; A.esm stays above C.esm
        self.assertEqual([x["edid"] for x in r["remaining"]], ["SomeNpc"])
        note = next(t for t in self.texts(ctx) if "merged patch" in t)
        self.assertNotIn("NaviMap", note)
        self.assertNotIn("NavigationMeshInfoMap", note)

    def test_ordinary_mod_winner_still_in_merged_patch_note(self):
        lo = make_lo(["A.esm", "B.esm"])
        lost_ = [entry("1", "A.esm", "B.esm", [("Keywords", "Forwardable")])]
        ctx, st, r = self.run_rec(lo, rec_data(lost_, [pair("A.esm", "B.esm", [0], lost_, cost=10, complete=True)]))
        self.assertEqual([x["loser"] for x in r["remaining"]], ["A.esm"])


if __name__ == "__main__":
    unittest.main()
