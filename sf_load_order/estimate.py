"""The order estimate for `from-save` (0.4.0): one load order from a save's three plugin lists.

A save lists its plugins in three lists (full, medium and light), each in the order the game loaded them, but it
doesn't say how the three lists mix. This module makes one order:

  1. Hard rule: each list keeps the save's order (rank 1 edges, never broken).
  2. With --data (headers given): each master before the plugin that lists it, and the game's rule that master
     plugins load before every plugin that isn't one (order.load_rules, graph.add_type_rule). A rule the save's own
     order contradicts loses and is counted. Without --data (0.4.1): the master-plugins rule alone, from the file
     extensions (.esm and .esl), plus each plugin the save loads before a .esm or .esl in the same list.
  3. Pair votes from the order files: each file is cut down to the save's plugins and put in the order the game
     would load it (order.load_keys); for each plugin and each other list, the place among that list that most files
     agree with gives at most two edges (the nearest plugin before it and the nearest after it). Votes are added
     strongest first; a vote that a hard rule (or a stronger vote) contradicts loses and is counted.
  4. What is left: a stable sort (graph.Graph.order) with each plugin's share of its own list as the key, so the
     lists interleave evenly where nothing else says how.

Plugins the game places itself (inputs.placed_by_game) aren't mixed: the official ones go first in the game's own order
(one missing from inputs.OFFICIAL_ORDER keeps its place in the save's list, 0.4.1), every BlueprintShips file last
(none of them is written to plugins.txt).

Each plugin gets a label: "exact" (its own list alone fixes its place: no other list has plugins), "masters" (the
save's lists and the master rules fix it), "votes" (the votes fix it too), "sort" (not fixed; it is in at least
one order file with a plugin of another list, and the sort broke the rest of the ties) or "guessed" (not fixed and
in no order file with a plugin of another list: placed by the sort alone). Plugins the game places itself are "official".
"Fixed" means the edges order the plugin against every other plugin that has votes (is in an order file with a
plugin of another list); a plugin with no votes must be ordered against every plugin. So a pair with one plugin
that has no votes counts as that plugin's guess, and doesn't make every plugin of the other lists "sort".

  estimate(save, order_files, headers=None) -> Estimate
  read_headers(data_folder, names)          -> {lower name: (masters, is_master)} for the plugins found there
"""
import os

from . import graph, inputs, log, order, plugin_header
from .graph import Edge
from .model import Plugin

SECTION = "estimate"
KINDS = ("full", "medium", "light")
LABELS = ("official", "exact", "masters", "votes", "sort", "guessed")
CONFLICTS = ("masters_vs_save", "type_vs_save", "votes_vs_rules", "votes_vs_votes")
R_SAVE, R_GAME, R_VOTE = 1, 2, 3


class Estimate:
    def __init__(self):
        self.order = []          # every plugin name in load order, official ones included
        self.kind = {}           # lower name -> "full", "medium" or "light"
        self.label = {}          # lower name -> one of LABELS
        self.conflicts = dict.fromkeys(CONFLICTS, 0)
        self.files = 0           # order files given
        self.files_used = 0      # order files with plugins from two or more of the save's lists
        self.with_data = False   # headers were given (--data)

    def counts(self):
        c = dict.fromkeys(LABELS, 0)
        for v in self.label.values():
            c[v] += 1
        return c

    def guessed(self):
        """The plugins whose place the sort chose ("sort" and "guessed"), in load order."""
        return [n for n in self.order if self.label[n.lower()] in ("sort", "guessed")]

    def to_dict(self):
        return {"order": [{"name": n, "kind": self.kind[n.lower()], "label": self.label[n.lower()]}
                          for n in self.order],
                "counts": self.counts(), "conflicts": dict(self.conflicts), "files": self.files,
                "files_used": self.files_used, "with_data": self.with_data}


def read_headers(data_folder, names):
    """{lower name: (masters, is_master)} for each of names whose file is in data_folder (plugin_header.read). A
    plugin whose file isn't there is left out; one whose header can't be read gets ([], None)."""
    present = inputs.listing(data_folder)
    out = {}
    for n in names:
        real = present.get(n.lower())
        if not real:
            continue
        kind, masters, flags = plugin_header.read(os.path.join(data_folder, real))
        if kind in (None, "?"):
            out[n.lower()] = ([], None)
        else:
            out[n.lower()] = (list(masters or []), plugin_header.is_master(real, flags or 0))
    log.info(SECTION, f"headers read for {len(out)} of {len(names)} plugins from {data_folder}")
    return out


def _master_by_save(lists):
    """Lower names of the plugins without a master extension that the save loads before a .esm or .esl in the same
    list: the game loads those with the master plugins (a master flag, or a master plugin needs them)."""
    out = set()
    for k in KINDS:
        lst = lists[k]
        last = max((i for i, n in enumerate(lst) if n.lower().endswith(plugin_header.MASTER_EXTENSIONS)), default=0)
        out.update(n.lower() for n in lst[:last] if not n.lower().endswith(plugin_header.MASTER_EXTENSIONS))
    return out


def _official_head(officials, kind):
    """The official plugins other than BlueprintShips files, in load order. The ones on inputs.OFFICIAL_ORDER go in
    that order. One that isn't on it (a newer official plugin) keeps its place in the save's own list: just after
    the official plugin the save loads before it in the same list, else just before the one the save loads after it,
    else after the listed ones."""
    plain = [n for n in officials if not inputs.BLUEPRINT_RE.match(n)]
    head = [n for low in inputs.OFFICIAL_ORDER for n in plain if n.lower() == low]
    for n in plain:
        if n.lower() in inputs.OFFICIAL_ORDER:
            continue
        same = [m for m in plain if kind.get(m.lower()) == kind.get(n.lower())]
        at = same.index(n)
        prev = next((m for m in reversed(same[:at]) if m in head), None)
        nxt = next((m for m in same[at + 1:] if m in head), None)
        if prev is not None:
            head.insert(head.index(prev) + 1, n)
        elif nxt is not None:
            head.insert(head.index(nxt), n)
        else:
            head.append(n)
    return head


def _reach(g, bit):
    """{lower name: bit mask} for each plugin in bit ({lower name: 1 << i}): the plugins it is ordered against
    through g's edges (before or after it), itself included."""
    nodes = list(g.succ)
    indeg = {n: len(g.pred[n]) for n in nodes}
    topo, stack = [], [n for n in nodes if indeg[n] == 0]
    while stack:
        n = stack.pop()
        topo.append(n)
        for m in g.succ[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                stack.append(m)
    desc, anc = {}, {}
    for n in reversed(topo):
        d = 0
        for m in g.succ[n]:
            d |= desc[m] | bit.get(m, 0)
        desc[n] = d
    for n in topo:
        a = 0
        for m in g.pred[n]:
            a |= anc[m] | bit.get(m, 0)
        anc[n] = a
    return {n: desc[n] | anc[n] | b for n, b in bit.items()}


def _tally(lists, order_files, rules):
    """Pair votes. Returns (votes, seen, used): votes {(x, y): (before, together)} for each unordered pair of kinds
    x < y (KINDS order), before[i][j] = files where lists[y][j] loads before lists[x][i], together[i][j] = files
    holding both; seen: lower names that are in a file with a plugin of another list; used: those files."""
    where = {}
    for k in KINDS:
        for i, n in enumerate(lists[k]):
            where.setdefault(n.lower(), (k, i))
    groups = {}  # identical cut-down files count once, with a weight
    for of in order_files:
        names, got = [], set()
        for n in of.names:
            low = n.lower()
            if low in where and low not in got:
                got.add(low)
                names.append(low)
        keys = order.load_keys(names, rules)
        proj = tuple(sorted(names, key=keys.get))
        if len({where[n][0] for n in proj}) >= 2:
            groups[proj] = groups.get(proj, 0) + 1
    votes = {}
    for xi, x in enumerate(KINDS):
        for y in KINDS[xi + 1:]:
            if lists[x] and lists[y]:
                votes[(x, y)] = ([[0] * len(lists[y]) for _ in lists[x]], [[0] * len(lists[y]) for _ in lists[x]])
    seen, used = set(), 0
    for proj, w in groups.items():
        used += w
        seen.update(proj)
        pos = {n: i for i, n in enumerate(proj)}
        by = {k: [(where[n][1], pos[n]) for n in proj if where[n][0] == k] for k in KINDS}
        for (x, y), (before, together) in votes.items():
            for i, pi in by[x]:
                bi, ti = before[i], together[i]
                for j, pj in by[y]:
                    ti[j] += w
                    if pj < pi:
                        bi[j] += w
    return votes, seen, used


def _cut_edges(a, others, before, together):
    """At most two vote edges for plugin a against the list `others`: before[j] = files with others[j] before a,
    together[j] = files with both. The cut c (others[:c] before a) that the most votes agree with; with a range of
    best cuts, its ends. Returns [(edge, for, against)]."""
    n = len(others)
    if not any(together):
        return []
    score = [sum(together[j] - before[j] for j in range(n))]  # c = 0: every one after a
    for j in range(n):
        score.append(score[-1] + before[j] - (together[j] - before[j]))
    best = max(score)
    cmin = score.index(best)
    cmax = n - score[::-1].index(best)
    out = []
    if cmin > 0:  # others[cmin-1] before a: its votes say so (else cmin-1 would score as well)
        b = others[cmin - 1]
        f, t = before[cmin - 1], together[cmin - 1]
        out.append((Edge(b, a, "votes", R_VOTE, f"{f} of {t} order files load {b} before {a}",
                         data={"for": f, "against": t - f}), f, t - f))
    if cmax < n:
        b = others[cmax]
        f, t = together[cmax] - before[cmax], together[cmax]
        out.append((Edge(a, b, "votes", R_VOTE, f"{f} of {t} order files load {a} before {b}",
                         data={"for": f, "against": t - f}), f, t - f))
    return out


def estimate(save, order_files, headers=None):
    """The Estimate for a savefile.Save. order_files: [orderfiles.OrderFile]. headers: read_headers()'s dict (with
    --data), or None."""
    est = Estimate()
    est.files = len(order_files)
    est.with_data = headers is not None
    officials, lists, seen_low = [], {k: [] for k in KINDS}, set()
    for p in save.plugins:
        low = p.name.lower()
        if low in seen_low:
            continue
        seen_low.add(low)
        est.kind[low] = p.kind
        if inputs.placed_by_game(p.name):
            officials.append(p.name)
            est.label[low] = "official"
        else:
            lists[p.kind if p.kind in KINDS else "full"].append(p.name)
    mods = [n for k in KINDS for n in lists[k]]

    g = graph.Graph(mods)
    for ki, k in enumerate(KINDS):
        lst = lists[k]
        for i, n in enumerate(lst):
            g.key[n.lower()] = (0, (i + 0.5) / len(lst), ki, i)
        for a, b in zip(lst, lst[1:]):
            g.add(Edge(a, b, "save", R_SAVE, f"the save loads {a} before {b} (both {k})"))
    bit = {n.lower(): 1 << i for i, n in enumerate(mods)}
    reach_save = _reach(g, bit)

    # the game's rules, from the headers (--data), else from the file extensions and the save's own lists
    objs = []
    if headers is not None:
        for n in mods:
            h = headers.get(n.lower())
            objs.append(Plugin(n, True, masters=list(h[0]) if h else [], master=h[1] if h else None))
    else:
        loads_early = _master_by_save(lists)
        objs = [Plugin(n, True, masters=[], master=True if n.lower() in loads_early else None) for n in mods]
    rules = order.load_rules(objs)
    if headers is not None:
        for p in objs:
            for m in p.masters:
                if g.has(m) and m.lower() != p.name.lower():
                    if g.add(Edge(m, p.name, "masters", R_GAME, f"{p.name} has {m} as a master")) == "rejected":
                        est.conflicts["masters_vs_save"] += 1
        known = {p.name: order.is_master_plugin(p) for p in objs if p.master is not None or
                 p.name.lower().endswith(plugin_header.MASTER_EXTENSIONS)}
        hoisted = order.plain_hoisted(rules)
        names = {p.name.lower(): p.name for p in objs}
        hoisted_by = {names[n]: names.get(m, m) for n, m in hoisted.items() if n in names}
        for n in hoisted_by:
            if n in known:
                known[n] = True
    else:
        # Without --data, a .esm or .esl file is a master plugin (its extension says so), and so is a plugin the save
        # loads before one of them in the same list (a master flag, or a master plugin needs it). Every other plugin
        # is taken as plain: a master-flagged .esp that the save loads after its list's last .esm or .esl can't be
        # told apart without its header.
        known = {p.name: order.is_master_plugin(p) for p in objs}
        hoisted_by = {}
    before = len(g.rejected)
    g.add_type_rule(known, hoisted_by)
    est.conflicts["type_vs_save"] = sum(1 for r in g.rejected[before:] if r["edge"].source == "type")
    reach_game = _reach(g, bit)

    # pair votes from the order files
    votes, seen, est.files_used = _tally(lists, order_files, rules)
    cands = {}
    for (x, y), (before, together) in votes.items():
        for i, a in enumerate(lists[x]):
            for e, f, ag in _cut_edges(a, lists[y], before[i], together[i]):
                cands.setdefault((e.before.lower(), e.after.lower()), (e, f, ag))
        for j, b in enumerate(lists[y]):  # the same counts seen from b's side: b after lists[x][i] = before
            bb = [together[i][j] - before[i][j] for i in range(len(lists[x]))]
            tt = [together[i][j] for i in range(len(lists[x]))]
            for e, f, ag in _cut_edges(b, lists[x], bb, tt):
                cands.setdefault((e.before.lower(), e.after.lower()), (e, f, ag))
    for e, f, ag in sorted(cands.values(), key=lambda c: (-(c[1] - c[2]), -c[1], c[0].before.lower(),
                                                          c[0].after.lower())):
        n = len(g.rejected)
        if g.add(e) == "rejected":
            path = g.rejected[n]["path"]
            est.conflicts["votes_vs_votes" if any(s.source == "votes" for s in path) else "votes_vs_rules"] += 1
    reach_votes = _reach(g, bit)

    # A plugin with votes needs to be ordered against every other plugin with votes; a pair with a plugin in no
    # order file is that plugin's guess, so a plugin in no file needs to be ordered against every plugin.
    every = (1 << len(mods)) - 1
    with_votes = sum(b for n, b in bit.items() if n in seen)
    for n in mods:
        low = n.lower()
        need = with_votes if low in seen else every
        est.label[low] = ("exact" if reach_save[low] == every else
                          "masters" if reach_game[low] & need == need else
                          "votes" if reach_votes[low] & need == need else
                          "sort" if low in seen else "guessed")
    mid = g.order()
    if mid is None:  # can't happen: no edge is forced, so nothing closes a cycle
        mid = mods
    head = _official_head(officials, est.kind)
    tail = [n for n in officials if inputs.BLUEPRINT_RE.match(n)]
    est.order = head + mid + tail
    c = est.counts()
    log.info(SECTION, f"{len(est.order)} plugins: " + ", ".join(f"{c[k]} {k}" for k in LABELS) +
             f"; {est.files_used} of {est.files} order files used; conflicts " +
             ", ".join(f"{k} {v}" for k, v in est.conflicts.items()))
    return est
