"""Tests for the settle rule (recommend.settle, 0.4.1): a recommendation whose record moves rest on estimated costs
is checked with one more sf-mod-check conflict run on the recommended order, or, when no check is possible, isn't
given at all. So applying a recommendation and checking again says "keep your order".

Fixtures: tests\\settle_case.json, a made-up 150-plugin load order shaped on a real check where no order keeps every
record (companion reactions) and 0.4.0 recommended 4 moves that the next check undid. Its names, FormIDs and
EditorIDs are made up. The fake sf-mod-check is the records tests' one (tests.test_candidate.FakeProgram)."""
import copy
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sf_load_order import model, recommend, records, sfmodcheck, sort  # noqa: E402
from tests.test_candidate import FakeProgram  # noqa: E402
from tests.test_recommend import OFFICIAL, ctx_for, field, lost, make_lo, mods_of  # noqa: E402

CASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settle_case.json")
VERSION = "sf-mod-check 0.29.0 by someone - GPL-3.0"
PICKED = ["Outpost.esm", "Hauler.esm", "Shipyard.esm", "Dock.esm"]  # TwoRounds.picked with only the pick applied


def load_case():
    with open(CASE, encoding="utf-8") as f:
        d = json.load(f)
    lo = d["load_order"]
    return d, model.LoadOrder(source=lo["source"], plugins=[model.Plugin(**p) for p in lo["plugins"]],
                              mods=[model.Mod(**m) for m in lo["mods"]])


def plan_040(lo, rec):
    """plan() as 0.4.0's run called it: the climb on estimates, no settle check."""
    current = lo.enabled()
    fixed = {n.lower() for n in current if recommend._fixed(lo, n)}
    movable = [n for n in current if n.lower() not in fixed]
    edges, _ = recommend._edges(lo, movable)
    pl = recommend.plan(current, movable, fixed, edges, [], rec, rules=recommend.game_rules(lo))
    return pl, movable


class RealNear(unittest.TestCase):
    """The near-tie numbers are the real ones here (other test modules set them to 0 while they run)."""

    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.near = (recommend.NEAR_MIN, recommend.NEAR_SHARE)
        recommend.NEAR_MIN, recommend.NEAR_SHARE = 10, 0.03
        self.addCleanup(setattr, recommend, "NEAR_MIN", self.near[0])
        self.addCleanup(setattr, recommend, "NEAR_SHARE", self.near[1])

    def run_rec(self, lo, rec, fake=None, picks=None, **opts):
        out = os.path.join(self.t, "out")
        if fake:
            opts.update(sf_mod_check=fake, depth="medium")
        ctx = ctx_for(out, lo, **opts)
        ctx.results["records"] = rec
        if picks:
            ctx.results["picks"] = picks
        st = recommend.run(ctx)
        return ctx, st, ctx.results["recommend"]

    def texts(self, ctx, level=None):
        return [f.text for f in ctx.report.findings if f.section == "recommend" and (level in (None, f.level))]


class RealDataRegression(RealNear):
    """The 2026-12-03 flip-flop on a real 150-plugin order: 0.4.0 recommended 4 moves on an estimate (score 189
    -> 156), and the check after applying them recommended moving back."""

    def setUp(self):
        super().setUp()
        self.case, self.lo = load_case()
        self.cj = self.case["conflicts"]
        self.rec = records.analyse(self.cj, self.lo)
        self.expect = self.case["expect_040"]

    def flipped_entries(self):
        """Indexes into conflicts.json's lost list of the pairs 0.4.0's climb flipped on an estimate."""
        pl, _ = plan_040(self.lo, self.rec)
        return sorted(i for k in pl["climb_estimated"] for i in self.rec["pairs"][k]["records"])

    def fake(self, conflicts, **cfg):
        self.lo.data = os.path.join(self.t, "Data")
        os.makedirs(self.lo.data, exist_ok=True)
        self.prog = FakeProgram(self.t)
        return self.prog.write(conflicts=conflicts, version=VERSION, **cfg)

    def test_040_climb_recommends_the_four_moves(self):
        pl, movable = plan_040(self.lo, self.rec)
        self.assertEqual(recommend.moved(pl["order"], movable), self.expect["moves"])
        self.assertEqual((pl["score_current"], pl["score_recommended"]),
                         (self.expect["score_current"], self.expect["score_recommended"]))
        self.assertTrue(pl["estimate"])
        self.assertTrue(pl["climb_estimated"])

    def test_sort_makes_none_of_the_four_moves(self):
        # 0.4.4's sort still climbed on estimates: it made these moves and proposed each choice as a rule
        ctx = ctx_for(os.path.join(self.t, "out"), self.lo, no_loot=True)
        ctx.results["records"] = self.rec
        sort.run(ctx)
        s = ctx.results["sort"]
        self.assertEqual(s["order"], self.lo.enabled())
        self.assertEqual((s["moves"], s["proposed"], s["estimated_moves"]), ([], 0, 4))
        self.assertEqual(s["score_sorted"], self.expect["score_current"])

    def test_no_check_possible_keeps_the_order(self):
        # no Data folder, so sf-mod-check can't check the moved order: an estimated saving never moves a plugin
        self.assertIsNone(self.lo.data)
        ctx, st, r = self.run_rec(self.lo, self.rec)
        self.assertTrue(r["same_as_current"])
        self.assertEqual(r["moves"], [])
        self.assertEqual(ctx.report.recommended, self.lo.enabled())
        self.assertIsNone(r["verified"])
        self.assertEqual(r["score_recommended"], self.expect["score_current"])
        [note] = [f for f in ctx.report.findings if f.data.get("estimated_moves")]
        self.assertEqual(note.data["estimated_moves"], 4)
        self.assertIn("4 possible move(s) rest on estimated costs", note.text)
        self.assertIn("no Data folder", note.text)

    def test_no_check_kept_pairs_say_the_estimate_held_them_back(self):
        # 0.4.1 code-review round 2: with no check possible, a pair whose estimated saving was held back said "the
        # whole order would lose as much or more", with the climb's guarded scores instead of the data's own
        pl, _ = plan_040(self.lo, self.rec)
        held = {(self.rec["pairs"][k]["loser"], self.rec["pairs"][k]["winner"]) for k in pl["climb_estimated"]}
        ctx, st, r = self.run_rec(self.lo, self.rec)
        why = {(x["loser"], x["winner"]): x["why"] for x in r["rejected"]}
        for pair in held:
            self.assertEqual(why[pair], recommend.HELD_BACK_WHY)
        own = self.expect["score_current"]
        for w in why.values():
            if w.startswith("the whole order would lose"):
                self.assertIn(f"vs {own})", w)  # the data's own score of the order the climb stood on

    def test_check_that_misses_the_threshold_keeps_the_order(self):
        # sf-mod-check on the moved order: the plugins moved below now lose the same changes the other way round
        moved_cj = copy.deepcopy(self.cj)
        for i in self.flipped_entries():
            e = moved_cj["lost"][i]
            e["Loser"], e["Winner"] = e["Winner"], e["Loser"]
        fake = self.fake(moved_cj)
        ctx, st, r = self.run_rec(self.lo, self.rec, fake)
        conflict_calls = [c for c in self.prog.calls() if c and c[0] == "conflict"]
        self.assertEqual(len(conflict_calls), 1)
        self.assertIn("--no-assets", conflict_calls[0])
        self.assertTrue(conflict_calls[0][conflict_calls[0].index("--out") + 1].endswith("conflict-recommended"))
        seen = [x[1:] for x in self.prog.plugins_seen() if x.startswith("*")]
        self.assertEqual(recommend.moved(seen, mods_of_case(self.lo)), self.expect["moves"])  # the moved order
        self.assertTrue(r["same_as_current"])
        self.assertEqual(ctx.report.recommended, self.lo.enabled())
        self.assertEqual((r["verified"], r["score_checked"]), (False, self.expect["score_current"]))
        [t] = [x for x in self.texts(ctx) if x.startswith("Keep ")]
        self.assertIn("checked with sf-mod-check on the recommended order: they would save nothing", t)
        self.assertIn(f"loss score {self.expect['score_current']} now, {self.expect['score_current']} after", t)
        self.assertTrue(any("checked with sf-mod-check" in x["why"] for x in r["rejected"]))

    def test_check_names_only_the_pairs_it_checked(self):
        # 0.4.1 bug hunt: a pair the climb had already kept for its own reason was reported as "checked with
        # sf-mod-check" too, though the check judged only the pairs the climb flipped
        pl, _ = plan_040(self.lo, self.rec)
        first = {(x["loser"], x["winner"]): x["why"] for x in pl["rejected"]}
        self.assertTrue(first)
        moved_cj = copy.deepcopy(self.cj)
        for i in self.flipped_entries():
            e = moved_cj["lost"][i]
            e["Loser"], e["Winner"] = e["Winner"], e["Loser"]
        ctx, st, r = self.run_rec(self.lo, self.rec, self.fake(moved_cj))
        self.assertFalse(r["verified"])
        mine = [x for x in r["rejected"] if (x["loser"], x["winner"]) in first]
        checked = [x for x in r["rejected"] if (x["loser"], x["winner"]) not in first]
        self.assertTrue(mine and checked)
        for x in mine:
            self.assertEqual(x["why"], first[(x["loser"], x["winner"])])
            self.assertNotIn("checked with sf-mod-check", x["why"])
        for x in checked:
            self.assertIn("checked with sf-mod-check", x["why"])

    def test_check_that_clears_the_threshold_recommends(self):
        # sf-mod-check on the moved order: the flipped pairs' losses are gone (the moved plugins lose nothing there)
        gone = set(self.flipped_entries())
        moved_cj = copy.deepcopy(self.cj)
        moved_cj["lost"] = [e for i, e in enumerate(moved_cj["lost"]) if i not in gone]
        exact = recommend.scorer(records.analyse(moved_cj, self.lo))(self.lo.enabled())[0]  # no pair flipped
        self.assertLessEqual(exact, self.expect["score_current"] - recommend.threshold(self.expect["score_current"]))
        fake = self.fake(moved_cj)
        ctx, st, r = self.run_rec(self.lo, self.rec, fake)
        self.assertFalse(r["same_as_current"])
        self.assertEqual([m["plugin"] for m in r["moves"]], self.expect["moves"])
        self.assertEqual((r["verified"], r["score_checked"], r["score_recommended"], r["estimate"]),
                         (True, exact, exact, False))
        self.assertTrue(any("was checked: sf-mod-check ran on the recommended order" in x for x in self.texts(ctx)))
        self.assertFalse(any("(estimated)" in m["reason"] for m in r["moves"]))
        # 0.4.1 code-review round 1: the flipped pairs' costs are still the data's partial ones, so report.json
        # keeps cost_complete as the data gives it and says "checked" instead
        self.assertTrue(r["flipped"])
        self.assertTrue(all(x["checked"] and not x["cost_complete"] for x in r["flipped"]))

    def test_failed_check_run_cautions_and_keeps_the_order(self):
        fake = self.fake(None, exit=2, result="RESULT: CANNOT CHECK, a made-up reason")
        ctx, st, r = self.run_rec(self.lo, self.rec, fake)
        self.assertTrue(r["same_as_current"])
        self.assertIsNone(r["verified"])
        [c] = self.texts(ctx, "caution")
        self.assertIn("couldn't be checked: sf-mod-check conflict ended with exit code 2", c)
        [note] = [f for f in ctx.report.findings if f.data.get("estimated_moves")]
        self.assertIn("4 possible move(s) rest on estimated costs", note.text)
        # 0.4.1 code-review round 1: the fix pointed at --depth medium and sf-mod-check 0.8.0, which the run had
        self.assertIn("See the caution about the check run", note.fix)
        self.assertNotIn("--depth medium", note.fix)

    def cautions(self, ctx):
        return [f for f in ctx.report.findings if f.section == "recommend" and f.level == "caution"]

    def test_check_run_at_the_memory_limit_says_max_memory(self):
        # 0.4.2: a check run stopped at --max-memory (exit 3) got the generic "Run again", though the records run
        # with the same limit had just passed
        fake = self.fake(None, exit=3, result="RESULT: STOPPED at the memory limit")
        ctx, st, r = self.run_rec(self.lo, self.rec, fake, max_memory=4)
        self.assertTrue(r["same_as_current"])
        self.assertIsNone(r["verified"])
        [c] = self.cautions(ctx)
        self.assertIn("couldn't be checked: sf-mod-check conflict stopped at the memory limit", c.text)
        self.assertIn("--max-memory", c.fix)
        self.assertNotIn("Run again;", c.fix)

    def test_check_files_that_cant_be_written_are_a_failed_run(self):
        # 0.4.2: an OSError while writing the check run's files (a full disk, a locked file) crashed the section
        fake = self.fake(None)

        def full(*a, **k):
            raise OSError(28, "No space left on device")
        with mock.patch.object(sfmodcheck, "write_plugins_txt", side_effect=full):
            ctx, st, r = self.run_rec(self.lo, self.rec, fake)
        self.assertTrue(r["same_as_current"])
        self.assertIsNone(r["verified"])
        [c] = self.cautions(ctx)
        self.assertIn("its files couldn't be written", c.text)
        self.assertIn("No space left on device", c.text)
        self.assertIn("--out", c.fix)
        [note] = [f for f in ctx.report.findings if f.data.get("estimated_moves")]
        self.assertIn("See the caution about the check run", note.fix)

    def test_refused_wrapper_gives_the_exe_fix(self):
        # 0.4.2: a refused .cmd wrapper call was "couldn't be started" with "Run again", where the records run on
        # the current order says to give the .exe itself
        fake = self.fake(None)
        run = sfmodcheck.Run(["sf-mod-check.cmd"])
        run.refused = True
        run.start_error = "sf-mod-check.cmd is a .cmd/.bat wrapper, and an argument holds &"
        with mock.patch.object(sfmodcheck, "run_conflict", return_value=run):
            ctx, st, r = self.run_rec(self.lo, self.rec, fake)
        self.assertTrue(r["same_as_current"])
        [c] = self.cautions(ctx)
        self.assertIn("couldn't be checked: sf-mod-check wasn't run: sf-mod-check.cmd is a .cmd/.bat wrapper", c.text)
        self.assertIn("sf-mod-check.exe itself", c.fix)

    def test_kept_pairs_mark_estimated_scores(self):
        # 0.4.2: a pair the climb kept showed the climb's scores ("score 156 vs 156"), which rest on estimated
        # costs, beside the report's exact headline score
        pl, _ = plan_040(self.lo, self.rec)
        whys = [x["why"] for x in pl["rejected"] if x["why"].startswith("the whole order would lose")]
        self.assertTrue(whys)
        for w in whys:
            self.assertIn("(estimated score ", w)

    def test_report_json_carries_the_check(self):
        from sf_load_order import report
        ctx, st, r = self.run_rec(self.lo, self.rec)
        ctx.report.sections["recommend"] = st
        d = report._results_summary(ctx)["recommend"]
        self.assertEqual((d["verified"], d["score_checked"]), (None, None))


def mods_of_case(lo):
    return [p.name for p in lo.plugins if p.enabled and not p.official and not p.dropped]


class TwoRounds(RealNear):
    """Check A recommends B (sf-mod-check checks B exactly); checking B on B's own data keeps B. Made-up plugins."""

    def lo(self, order):
        lo = make_lo(order)
        lo.data = os.path.join(self.t, "Data")
        os.makedirs(lo.data, exist_ok=True)
        return lo

    def cj(self, lo, entries):
        return {"generated": "x", "loadOrder": [{"FileName": n, "Official": n in OFFICIAL, "Masters": []}
                                                for n in lo.enabled()], "lost": entries}

    def test_applied_recommendation_is_kept_on_the_next_check(self):
        four = [field(f) for f in ("Keywords", "Race", "Class", "Voice")]  # 4 functional fields: 12 points
        a = self.lo(["Outpost.esm", "Hauler.esm", "Shipyard.esm"])
        # order A: Outpost.esm loses 4 fields of one record to Hauler.esm, which didn't change them itself
        cj_a = self.cj(a, [lost("000801:Starfield.esm", "Outpost.esm", "Hauler.esm", four, edid="RecA")])
        b_order = ["Hauler.esm", "Outpost.esm", "Shipyard.esm"]  # Outpost.esm moves just below Hauler.esm
        b = self.lo(b_order)
        # order B (what sf-mod-check finds there): Hauler.esm loses only a name (1 point) to Outpost.esm
        cj_b = self.cj(b, [lost("000801:Starfield.esm", "Hauler.esm", "Outpost.esm", [field("Name")],
                                edid="RecA")])
        prog = FakeProgram(self.t)
        fake = prog.write(conflicts=cj_b, version=VERSION)
        ctx, st, r = self.run_rec(a, records.analyse(cj_a, a), fake)
        self.assertEqual(mods_of(r["order"]), b_order)
        self.assertEqual((r["verified"], r["score_current"], r["score_recommended"]), (True, 12, 1))

        # round 2: the applied order B, checked on its own data: keep it, and no extra run is needed
        fake = prog.write(conflicts=cj_a, version=VERSION)
        calls = len(prog.calls())
        ctx, st, r = self.run_rec(b, records.analyse(cj_b, b), fake)
        self.assertTrue(r["same_as_current"])
        self.assertEqual(r["score_current"], 1)
        self.assertEqual([c for c in prog.calls()[calls:] if c[0] == "conflict"], [])

    def test_estimate_that_would_flip_back_is_checked_and_kept(self):
        # 0.4.0's flip-flop: on order A the estimate says moving Outpost.esm below saves all 12 points, but on the
        # moved order sf-mod-check finds Hauler.esm losing as much the other way round
        four = [field(f) for f in ("Keywords", "Race", "Class", "Voice")]
        a = self.lo(["Outpost.esm", "Hauler.esm"])
        cj_a = self.cj(a, [lost("000801:Starfield.esm", "Outpost.esm", "Hauler.esm", four, edid="RecA")])
        cj_b = self.cj(a, [lost("000801:Starfield.esm", "Hauler.esm", "Outpost.esm", four, edid="RecA")])
        prog = FakeProgram(self.t)
        fake = prog.write(conflicts=cj_b, version=VERSION)
        ctx, st, r = self.run_rec(a, records.analyse(cj_a, a), fake)
        self.assertTrue(r["same_as_current"])
        self.assertEqual((r["verified"], r["score_checked"]), (False, 12))

    def picked(self, lo_maker):
        """Order Outpost, Hauler, Dock, Shipyard. Dock.esm loses 4 fields to Shipyard.esm and the user's pick puts
        it after Shipyard.esm (an estimated flip: known cost 0, gain 12); Outpost.esm loses 4 fields to Hauler.esm,
        which the climb would flip on an estimate."""
        four = [field(f) for f in ("Keywords", "Race", "Class", "Voice")]
        a = lo_maker(["Outpost.esm", "Hauler.esm", "Dock.esm", "Shipyard.esm"])
        cj_a = self.cj(a, [lost("000801:Starfield.esm", "Outpost.esm", "Hauler.esm", four, edid="RecA"),
                           lost("000802:Starfield.esm", "Dock.esm", "Shipyard.esm", four, edid="RecB")])
        return a, cj_a, four, [{"entry": 1, "plugin": "Dock.esm", "after": "Shipyard.esm", "why": None,
                                "date": None, "active": True}]

    def test_kept_note_names_the_order_with_picks(self):
        # 0.4.1 code-review round 1: the kept note said "loss score X now", but X is the order with the picks and
        # master fixes applied, not the current order the line above it scores
        a, cj_a, four, picks = self.picked(self.lo)
        cj_b = self.cj(a, [lost("000801:Starfield.esm", "Hauler.esm", "Outpost.esm", four, edid="RecA")])
        prog = FakeProgram(self.t)
        ctx, st, r = self.run_rec(a, records.analyse(cj_a, a), prog.write(conflicts=cj_b, version=VERSION),
                                  picks=picks)
        self.assertEqual((r["verified"], r["score_current"], r["score_checked"]), (False, 24, 12))
        self.assertEqual(mods_of(r["order"]), PICKED)  # the pick only
        [t] = [x for x in self.texts(ctx) if "left out" in x]
        # 0.5.0: the pick flips a pair whose cost is only partly known, so the 12 before the moves is an estimate
        self.assertIn("(estimated loss score 12 with your picks and master fixes alone, 12 after the moves", t)
        self.assertNotIn("12 now", t)

    def test_no_check_scores_are_the_datas_own(self):
        # 0.4.1 code-review round 1: with no check possible, the recommended score counted the pick's estimated
        # flip at max(known cost, gain) (24), the climb's guard, instead of the data's own estimate (12)
        a, cj_a, four, picks = self.picked(make_lo)
        self.assertIsNone(a.data)
        ctx, st, r = self.run_rec(a, records.analyse(cj_a, a), picks=picks)
        self.assertEqual(mods_of(r["order"]), PICKED)
        self.assertIsNone(r["verified"])
        self.assertEqual((r["score_current"], r["score_recommended"]), (24, 12))
        self.assertTrue(r["estimate"])

    def exact_and_estimated(self, lo):
        """Outpost.esm loses 4 fields to Hauler.esm (its flip's cost is known in full) and Dock.esm loses 4 fields to
        Shipyard.esm (its flip's cost is an estimate). No sf-mod-check writes full costs yet, so the test sets one."""
        four = [field(f) for f in ("Keywords", "Race", "Class", "Voice")]
        rec = records.analyse(self.cj(lo, [lost("000801:Starfield.esm", "Outpost.esm", "Hauler.esm", four),
                                           lost("000802:Starfield.esm", "Dock.esm", "Shipyard.esm", four)]), lo)
        rec["pairs"][0]["cost_complete"] = True
        return rec

    def test_exact_move_that_flips_an_estimated_pair_is_blocked(self):
        # 0.5.0: with no check possible, Outpost.esm moved below Hauler.esm for its exact saving, and passed Dock.esm
        # on the way: that flip's cost is only partly known, so the move could lose more than it saves
        a = make_lo(["Outpost.esm", "Dock.esm", "Hauler.esm"])
        four = [field(f) for f in ("Keywords", "Race", "Class", "Voice")]
        rec = records.analyse(self.cj(a, [lost("000801:Starfield.esm", "Outpost.esm", "Hauler.esm", four),
                                          lost("000802:Starfield.esm", "Outpost.esm", "Dock.esm", four[:1])]), a)
        rec["pairs"][0]["cost_complete"] = True
        ctx, st, r = self.run_rec(a, rec)
        self.assertTrue(r["same_as_current"])
        self.assertEqual({x["why"] for x in r["rejected"]}, {recommend.HELD_BACK_WHY})

    def test_no_check_near_tie_reason_gives_the_datas_own_scores(self):
        # 0.5.0: with no check possible, the near-tie reason counted the pick's estimated flip at its guard ("score
        # 12 vs 15"), where the report's own scores say 0 and 3
        a = make_lo(["Outpost.esm", "Hauler.esm", "Dock.esm", "Shipyard.esm"])
        rec = self.exact_and_estimated(a)
        rec["pairs"][0]["gain_if_flipped"] = 3  # under the near-tie threshold of 10
        rec["pairs"].append(dict(rec["pairs"][0], loser="Hauler.esm", winner="Dock.esm", cost_complete=False,
                                 gain_if_flipped=20, records=[]))  # an estimate, so there is something to check
        ctx, st, r = self.run_rec(a, rec, picks=[{"entry": 1, "plugin": "Dock.esm", "after": "Shipyard.esm",
                                                  "why": None, "date": None, "active": True}])
        why = {x["loser"]: x["why"] for x in r["rejected"]}
        self.assertIn("too small to be worth re-importing (estimated score 20 vs 23)", why["Outpost.esm"])
        self.assertEqual(r["score_recommended"], 23)

    def test_check_that_misses_the_threshold_keeps_the_exact_moves(self):
        # 0.5.0: when the check run found the moves together not worth it, a move whose saving is known exactly was
        # left out with the estimated ones
        a = self.lo(["Outpost.esm", "Hauler.esm", "Dock.esm", "Shipyard.esm"])
        rec = self.exact_and_estimated(a)
        five = [field(f) for f in ("Keywords", "Race", "Class", "Voice", "Factions")]
        cj_b = self.cj(a, [lost("000802:Starfield.esm", "Shipyard.esm", "Dock.esm", five * 2)])
        ctx, st, r = self.run_rec(a, rec, FakeProgram(self.t).write(conflicts=cj_b, version=VERSION))
        self.assertEqual(mods_of(r["order"]), ["Hauler.esm", "Outpost.esm", "Dock.esm", "Shipyard.esm"])
        self.assertEqual((r["verified"], r["score_current"], r["score_recommended"], r["estimate"]),
                         (False, 24, 12, False))
        [why] = [x["why"] for x in r["rejected"]]
        self.assertIn("checked with sf-mod-check on the recommended order: they would lose 6 more", why)
        [t] = [x for x in self.texts(ctx) if "left out" in x]
        self.assertTrue(t.startswith("The record moves that rest on an estimate were left out: the suggested moves, "
                                     "taken together, were checked with sf-mod-check"), t)

    def test_no_check_note_counts_only_the_moves_held_back(self):
        # 0.5.0: the note counted Outpost.esm too, whose saving is known exactly and which the run recommends
        a = make_lo(["Outpost.esm", "Hauler.esm", "Dock.esm", "Shipyard.esm"])
        ctx, st, r = self.run_rec(a, self.exact_and_estimated(a))
        self.assertEqual(mods_of(r["order"]), ["Hauler.esm", "Outpost.esm", "Dock.esm", "Shipyard.esm"])
        [note] = [f for f in ctx.report.findings if f.data.get("estimated_moves")]
        self.assertEqual(note.data["estimated_moves"], 1)
        self.assertIn("1 possible move(s) rest on estimated costs", note.text)

    def checked_move(self, **opts):
        """Outpost.esm moves below Hauler.esm for an estimated saving of 15, and the check run on the moved order
        finds Hauler.esm losing one field worth 3 there."""
        a = self.lo(["Outpost.esm", "Hauler.esm"])
        five = [field(f) for f in ("Keywords", "Race", "Class", "Voice", "Factions")]
        rec = records.analyse(self.cj(a, [lost("000801:Starfield.esm", "Outpost.esm", "Hauler.esm", five)]), a)
        cj_b = self.cj(a, [lost("000801:Starfield.esm", "Hauler.esm", "Outpost.esm", five[:1], edid="RecB")])
        rec.update(opts.pop("rec", {}))
        return self.run_rec(a, rec, FakeProgram(self.t).write(conflicts=cj_b, version=VERSION), **opts)[2]

    def test_merged_patch_list_comes_from_the_check(self):
        # 0.5.0: after a check confirmed the moves, the merged-patch list still came from the old order's data,
        # which doesn't know what the plugins passed on the way lose now
        r = self.checked_move()
        self.assertEqual((r["verified"], r["score_recommended"]), (True, 3))
        self.assertEqual([(x["edid"], x["loser"], x["winner"], x["weight"]) for x in r["remaining"]],
                         [("RecB", "Hauler.esm", "Outpost.esm", 3)])

    def test_loot_score_uses_the_check(self):
        # 0.5.0: LOOT's order was scored on the old order's data only, so an order equal to the recommended one got
        # another score (0) than the checked one (3)
        from tests import fixtures
        loot = fixtures.plugins_txt(os.path.join(self.t, "loot.txt"), [("Hauler.esm", True), ("Outpost.esm", True)])
        v = self.checked_move(loot_order=loot)["vs_loot"]
        self.assertEqual((v["score"], v["estimate"]), (3, False))
        loot = fixtures.plugins_txt(os.path.join(self.t, "loot.txt"), [("Outpost.esm", True), ("Hauler.esm", True)])
        v = self.checked_move(loot_order=loot)["vs_loot"]
        self.assertEqual((v["score"], v["estimate"]), (15, False))  # the order the first data was made on

    def test_loot_score_without_a_check_is_an_estimate(self):
        from sf_load_order import report
        from tests import fixtures
        a = make_lo(["Outpost.esm", "Hauler.esm"])
        rec = records.analyse(self.cj(a, [lost("000801:Starfield.esm", "Outpost.esm", "Hauler.esm",
                                               [field("Keywords")])]), a)
        loot = fixtures.plugins_txt(os.path.join(self.t, "loot.txt"), [("Hauler.esm", True), ("Outpost.esm", True)])
        ctx, st, r = self.run_rec(a, rec, loot_order=loot)
        self.assertEqual((r["vs_loot"]["score"], r["vs_loot"]["estimate"]), (0, True))
        ctx.report.sections["recommend"] = st
        self.assertTrue(report._results_summary(ctx)["recommend"]["vs_loot"]["estimate"])
        self.assertIn("LOOT's order has an estimated loss score of 0", " ".join(report._suggested(ctx)[0]))

    def test_own_run_that_differs_is_still_checked(self):
        # 0.5.0: when sf-mod-check's own run left a plugin out of its list, its data counted as made for another load
        # order, like an old --conflicts file, and the moves weren't checked
        differs = {"missing": ["gone.esm"], "extra": [], "order": False}
        self.assertTrue(self.checked_move(rec={"source": "run", "differs": differs})["verified"])
        self.assertIsNone(self.checked_move(rec={"source": "file", "differs": differs})["verified"])

    def test_conflicts_with_other_creations_is_no_check(self):
        # 0.5.2: a Creation's changes count in the score, so data that holds other Creations can't be compared either
        differs = {"off": ["SFBGS901.esm"], "not_in_file": []}
        self.assertTrue(self.checked_move(rec={"source": "run", "creations_differ": differs})["verified"])
        self.assertIsNone(self.checked_move(rec={"source": "file", "creations_differ": differs})["verified"])

    def test_conflicts_for_another_order_is_no_check(self):
        # 0.4.1 code-review round 1: data made for another load order was compared with a new run's exact score
        a = self.lo(["Outpost.esm", "Hauler.esm"])
        four = [field(f) for f in ("Keywords", "Race", "Class", "Voice")]
        rec = records.analyse(self.cj(a, [lost("000801:Starfield.esm", "Outpost.esm", "Hauler.esm", four)]), a)
        rec["source"], rec["differs"] = "file", {"missing": [], "extra": [], "order": True}
        prog = FakeProgram(self.t)
        ctx, st, r = self.run_rec(a, rec, prog.write(conflicts=None, version=VERSION))
        self.assertEqual([c for c in prog.calls() if c and c[0] == "conflict"], [])
        self.assertTrue(r["same_as_current"])
        [note] = [f for f in ctx.report.findings if f.data.get("estimated_moves")]
        self.assertIn("made for a different load order", note.text)
        self.assertIn("without --conflicts", note.fix)

    def test_exact_saving_needs_no_check(self):
        a = self.lo(["Outpost.esm", "Hauler.esm"])
        rec = records.analyse(self.cj(a, [lost("000801:Starfield.esm", "Outpost.esm", "Hauler.esm",
                                                [field(f) for f in ("Keywords", "Race", "Class", "Voice")])]), a)
        for p in rec["pairs"]:
            p["cost_complete"] = True  # a cost known in full (no sf-mod-check writes this yet)
        prog = FakeProgram(self.t)
        fake = prog.write(conflicts=None, version=VERSION)
        ctx, st, r = self.run_rec(a, rec, fake)
        self.assertEqual(mods_of(r["order"]), ["Hauler.esm", "Outpost.esm"])
        self.assertIsNone(r["verified"])
        self.assertFalse(r["estimate"])
        self.assertEqual(prog.calls(), [])


class Light(RealNear):
    def test_light_depth_is_no_check(self):
        lo = make_lo(["A.esm"])
        lo.data = self.t
        ctx = ctx_for(self.t, lo, depth="light")
        self.assertEqual(recommend.check_order(ctx, lo, lo.enabled())[:2], (None, "--depth light reads no records"))

    def test_mo2_mods_outside_data_is_no_check(self):
        lo = make_lo(["A.esm"], source="mo2")
        lo.data = self.t  # A.esm isn't in it
        ctx = ctx_for(self.t, lo, depth="medium")
        rec, why, failed = recommend.check_order(ctx, lo, lo.enabled())
        self.assertIsNone(rec)
        self.assertIn("--mo2", why)
        self.assertIsNone(failed)


if __name__ == "__main__":
    unittest.main()
