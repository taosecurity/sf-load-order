"""`sf-load-order match-saves` (0.4.0): which load order file belongs to which Starfield save.

For each save and each order file in --orders it gives two numbers:
  set %    how much the plugin sets agree (shared plugins / all plugins either has; inputs.placed_by_game ones and the order
           file's disabled plugins left out, since a save holds only the plugins that were loaded)
  order %  of the pairs of shared plugins, how many are in the same order (counted inside each of the save's three
           lists, because the save doesn't say how the lists mix); 100% when there are fewer than 2 shared plugins
The best match has the highest set %, then the highest order %, then the file nearest before the save's time (a file
made after the save is still listed, marked "after the save").

Exit codes: 0 done (even if a save couldn't be read: it is listed with its reason); 2 couldn't run (bad options, no
sf-save-reader, no save found).
"""
import argparse
import csv
import datetime
import io
import json
import os
import re
import sys
import traceback

from . import BYLINE, inputs, log, order, orderfiles, savefile
from .plugin_header import _printable

SECTION = "match-saves"
NAMES_SHOWN = 5  # missing and extra plugins named per match in the text output; --json names every one


def parser():
    from .cli import _Version
    p = argparse.ArgumentParser(
        prog="sf-load-order match-saves",
        description="Rank load order files against Starfield saves: for each save, which order file (a plugins.txt "
                    "copy, a Vortex load order file, a sf-log-collector zip) fits it best, with a set % and an "
                    "order %. Reads only. Needs sf-save-reader.",
        allow_abbrev=False)
    p.add_argument("saves", metavar="SAVE_OR_FOLDER", nargs="+",
                   help="a .sfs save file, or a folder searched for .sfs files (including its subfolders)")
    p.add_argument("--orders", metavar="FOLDER", action="append", required=True,
                   help="a folder of load order files; may be given more than once")
    p.add_argument("--top", metavar="N", type=int, default=3, help="how many files to list per save (default 3)")
    fmt = p.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true", help="print the answer as JSON")
    fmt.add_argument("--csv", action="store_true", help="print the answer as CSV (one row per save and file)")
    p.add_argument("--sf-save-reader", metavar="EXE", help="the sf-save-reader program (default: found on PATH)")
    p.add_argument("--verbose", action="store_true", help="write the troubleshooting log to the screen (stderr)")
    p.add_argument("--log", metavar="FILE", help="write the troubleshooting log to this file")
    p.add_argument("--version", action=_Version, help="show the version, author, license and credits, then stop")
    return p


def find_saves(items):
    """([save paths], [notes]): files as given, folders searched recursively for .sfs files."""
    saves, notes, seen = [], [], set()
    for item in items:
        if os.path.isdir(item):
            found = []
            for root, dirs, names in os.walk(item):
                dirs.sort()
                found += [os.path.join(root, n) for n in sorted(names) if n.lower().endswith(".sfs")]
            if not found:
                notes.append(f"{_printable(item)}: no .sfs files found")
            paths = found
        elif os.path.isfile(item):
            paths = [item]
        else:
            notes.append(f"{_printable(item)}: not a file or folder, skipped")
            continue
        for p in paths:
            a = os.path.abspath(p)
            if a not in seen:
                seen.add(a)
                saves.append(p)
    return saves, notes


def parse_time(text):
    """A naive UTC datetime from sf-save-reader's ISO text, or None."""
    if not isinstance(text, str) or not text:
        return None
    text = text.strip().replace("Z", "+00:00")
    # Python before 3.11 reads only 3 or 6 digits of fractional seconds; .NET writes up to 7
    text = re.sub(r"\.(\d+)", lambda m: "." + (m.group(1) + "000000")[:6], text, count=1)
    try:
        t = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    if t.tzinfo is not None:
        t = t.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return t


def _pairs_in_order(ranks):
    """(pairs, in-order pairs) of a sequence of ranks: a pair is in order when the earlier item has the lower rank.
    Counts inversions with a Fenwick tree (n log n)."""
    n = len(ranks)
    if n < 2:
        return 0, 0
    order = {r: i + 1 for i, r in enumerate(sorted(ranks))}
    tree = [0] * (n + 1)
    inverted = 0
    for seen, r in enumerate(ranks):
        i = order[r]
        smaller_or_equal = 0
        j = i
        while j > 0:
            smaller_or_equal += tree[j]
            j -= j & -j
        inverted += seen - smaller_or_equal       # earlier items with a higher rank
        j = i
        while j <= n:
            tree[j] += 1
            j += j & -j
    total = n * (n - 1) // 2
    return total, total - inverted


def compare(save, of):
    """The match of one save against one order file (a dict)."""
    names, shown = [], {}
    for n in of.enabled_names:
        if n.lower() not in shown:
            names.append(n.lower())
            shown[n.lower()] = n
    # the order the game would load the file in (master plugins first, by extension: no headers here), because the
    # save's lists are in load order (estimate._tally does the same)
    pos = order.load_keys(names, {})
    for p in save.plugins:
        shown[p.name.lower()] = p.name
    mine = {p.name.lower() for p in save.plugins if not inputs.placed_by_game(p.name)}
    theirs = set(pos)
    both = mine & theirs
    union = mine | theirs
    set_pct = 100.0 * len(both) / len(union) if union else 100.0
    pairs = ok = 0
    for kind in ("full", "medium", "light"):
        seen, ranks = set(), []
        for p in save.of_kind(kind):
            low = p.name.lower()
            if low in both and low not in seen:
                seen.add(low)
                ranks.append(pos[low])
        a, b = _pairs_in_order(ranks)
        pairs += a
        ok += b
    order_pct = 100.0 * ok / pairs if pairs else 100.0
    return {"path": of.path, "kind": of.kind, "time": of.time.isoformat() + "Z", "set_pct": round(set_pct, 1),
            "order_pct": round(order_pct, 1), "shared": len(both),
            "missing": sorted(shown[n] for n in mine - theirs), "extra": sorted(shown[n] for n in theirs - mine),
            "after_save": False, "_time": of.time, "_set": set_pct, "_order": order_pct}


def rank(save, files):
    """Matches best first. Ties: the file nearest before the save, then the file nearest after, then the path."""
    st = parse_time(save.time)
    rows = [compare(save, f) for f in files]
    for r in rows:
        if st is not None and r["_time"] > st:
            r["after_save"] = True

    def key(r):
        if st is None:
            gap = (0, 0.0)
        elif r["after_save"]:
            gap = (1, (r["_time"] - st).total_seconds())
        else:
            gap = (0, (st - r["_time"]).total_seconds())
        return (-r["_set"], -r["_order"], gap, r["path"])
    rows.sort(key=key)
    for r in rows:
        for k in ("_time", "_set", "_order"):
            del r[k]
    return rows


def text_lines(results, top, notes):
    lines = []
    for r in results:
        s = r["save"]
        lines.append(f"Save {_printable(s)}")
        if r.get("error"):
            lines += [f"  can't read it: {_printable(r['error'])}", ""]
            continue
        lines.append(f"  Player {_printable(str(r['player'] or '?'))}, level {r['level'] if r['level'] is not None else '?'}, "
                     f"saved {r['time'] or '?'}; {r['plugins']} plugins besides the game's own")
        if r.get("warnings"):
            lines.append(f"  sf-save-reader gave {len(r['warnings'])} warning(s), so the plugin list may be "
                         f"incomplete: {_printable(r['warnings'][0])}")
        if not r["matches"]:
            lines += ["  no order files to compare with", ""]
            continue
        for i, m in enumerate(r["matches"][:top]):
            tag = "best match" if i == 0 else f"#{i + 1}"
            after = ", after the save" if m["after_save"] else ""
            lines.append(f"  {tag}: {_printable(m['path'])}")
            lines.append(f"      set {m['set_pct']}%, order {m['order_pct']}% ({m['kind']}, {m['time']}{after}); "
                         f"{m['shared']} shared, {len(m['missing'])} in the save only, {len(m['extra'])} in the "
                         "file only")
            for label, names in (("in the save only", m["missing"]), ("in the file only", m["extra"])):
                if names:
                    more = f", and {len(names) - NAMES_SHOWN} more" if len(names) > NAMES_SHOWN else ""
                    lines.append(f"      {label}: " + ", ".join(_printable(n) for n in names[:NAMES_SHOWN]) + more)
        lines.append("")
    lines += ["Note: " + n for n in notes]
    return lines


def csv_text(results):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["save", "rank", "file", "kind", "file_time", "after_save", "set_pct", "order_pct", "shared",
                "in_save_only", "in_file_only", "error"])
    for r in results:
        if r.get("error") or not r["matches"]:
            w.writerow([_printable(r["save"]), "", "", "", "", "", "", "", "", "", "", _printable(r.get("error") or "no order files")])
        for i, m in enumerate(r["matches"], 1):
            w.writerow([_printable(r["save"]), i, _printable(m["path"]), m["kind"], m["time"], m["after_save"], m["set_pct"],
                        m["order_pct"], m["shared"], len(m["missing"]), len(m["extra"]), ""])
    return buf.getvalue()


def run(args):
    """Returns the exit code; prints the answer."""
    if args.top < 1:
        print("RESULT: CANNOT CHECK: --top must be 1 or more.")
        return 2
    reader, err = savefile.find(args)
    if reader is None:
        print(f"RESULT: CANNOT CHECK: {err}")
        return 2
    saves, notes = find_saves(args.saves)
    if not saves:
        print("RESULT: CANNOT CHECK: no saves found. Fix: pass a .sfs file or a folder that holds .sfs files."
              + "".join(" " + n + "." for n in notes))
        return 2
    files, onotes = orderfiles.scan(args.orders)
    notes += onotes
    results = []
    for path in saves:
        try:
            save = savefile.read(reader, path)
        except savefile.SaveError as e:
            results.append({"save": path, "error": str(e), "matches": []})
            continue
        results.append({"save": path, "player": save.player, "level": save.level, "time": save.time,
                        "plugins": sum(1 for p in save.plugins if not inputs.placed_by_game(p.name)), "error": None,
                        "warnings": save.warnings, "matches": rank(save, files)})
    bad = sum(1 for r in results if r["error"])
    if args.json:
        top = [dict(r, matches=r["matches"][:args.top]) for r in results]
        print(json.dumps({"order_files": len(files), "saves": top, "notes": notes}, indent=2))
    elif args.csv:
        print(csv_text([dict(r, matches=r["matches"][:args.top]) for r in results]), end="")
    else:
        print("\n".join(text_lines(results, args.top, notes)))
        print(f"RESULT: {len(results) - bad} save(s) matched against {len(files)} order file(s)"
              + (f", {bad} couldn't be read" if bad else ""))
    return 0


def main(argv):
    args = parser().parse_args(argv)
    err = log.setup(args.verbose, args.log, args)
    if err:
        print(f"RESULT: CANNOT CHECK: {err}")
        return 2
    try:
        if not (args.json or args.csv):
            print(BYLINE, file=sys.stderr)
        log.info("start", f"{BYLINE}; args {vars(args)}")
        try:
            return run(args)
        except Exception as e:  # a bug: say so plainly, keep the traceback in the log
            log.info(SECTION, "failed:\n" + traceback.format_exc())
            print(f"RESULT: CANNOT CHECK: an internal error stopped match-saves ({type(e).__name__}: {e}). Fix: run "
                  "again with --log <file> and report the log.")
            return 2
    finally:
        log.close()
