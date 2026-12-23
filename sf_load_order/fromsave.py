"""`sf-load-order from-save` (0.4.0): a plugins.txt and/or a Vortex load order file from a Starfield save.

The save's three plugin lists are mixed into one estimated order (estimate.py, helped by the order files in --orders
and, with --data, the plugins' masters). It writes the files, prints a short report (how sure each place is, the
unsure places, marked sort or guessed) and a "What you need" list: each plugin installed (with --data: found there or
in the Creations folder in Documents), a Creation, in a Vortex mod (--vortex-profile) or not found.

Exit codes: 0 done; 2 couldn't run (bad options, no sf-save-reader, unreadable save, nothing could be written).
"""
import argparse
import json
import os
import sys
import traceback

from . import BYLINE, estimate, inputs, log, orderfiles, paths, plugin_header, savefile, writers
from .model import LoadOrder

SECTION = "from-save"
FORMATS = ("plugins-txt", "vortex", "both")
CREATIONS_HINT = "get it from the Creations menu in the game"
PLUGINS_TXT = "plugins.txt"
VORTEX_FILE = "vortex-loadorder-from-save.json"
REPORT_TXT = "from-save-report.txt"
REPORT_JSON = "from-save.json"
MAX_LISTED = 40
DEFAULT_OUT = "sf-load-order-from-save"


def parser():
    from .cli import _Version
    p = argparse.ArgumentParser(
        prog="sf-load-order from-save",
        description="Make a plugins.txt and/or a Vortex load order file from a Starfield save. The save lists its "
                    "plugins in three lists (full, medium, light); the order of the three lists together is "
                    "estimated, using the order files in --orders as votes. The report says how sure each place is, "
                    "and lists what you need to install. Reads only; writes only to --out. Needs sf-save-reader.",
        allow_abbrev=False)
    p.add_argument("save", metavar="SAVE", help="the .sfs save file")
    p.add_argument("--format", choices=FORMATS, default="both",
                   help="plugins-txt, vortex (a load order file for Vortex's Load Order page Import) or both "
                        "(default)")
    p.add_argument("--orders", metavar="FOLDER", action="append",
                   help="a folder of load order files (plugins.txt copies, Vortex load order files, "
                        "sf-log-collector zips) that vote on the order; may be given more than once")
    p.add_argument("--data", metavar="FOLDER",
                   help="the game's Data folder: finds which plugins are installed (there, or in the Creations "
                        "folder in Documents) and reads their masters")
    p.add_argument("--vortex-profile", metavar="NAME",
                   help="a Vortex profile: names the installed Vortex mod that holds each plugin you need "
                        "(its newest Modlist Backup export set)")
    p.add_argument("--vortex-exports", metavar="FOLDER", action="append",
                   help="where the extension's export sets are (default: the folder in its settings file)")
    p.add_argument("--sf-save-reader", metavar="EXE", help="the sf-save-reader program (default: found on PATH)")
    out = p.add_argument_group("output")
    out.add_argument("--out", metavar="FOLDER", default=DEFAULT_OUT,
                     help=f"where the files go (default: .\\{DEFAULT_OUT}, kept apart from the main run's "
                          "sf-load-order-report so its plugins.txt isn't replaced)")
    out.add_argument("--json", action="store_true", help=f"also write {REPORT_JSON} with the same facts")
    out.add_argument("--quiet", action="store_true", help="print only the RESULT line")
    out.add_argument("--verbose", action="store_true", help="write the troubleshooting log to the screen (stderr)")
    out.add_argument("--log", metavar="FILE", help="write the troubleshooting log to this file")
    out.add_argument("--version", action=_Version, help="show the version, author, license and credits, then stop")
    return p


def _vortex_mods(args, env=None):
    """({lower plugin name: [(mod name, enabled)]}, note or None) from the profile's newest export set."""
    if not args.vortex_profile:
        return {}, None
    try:
        if args.vortex_exports:
            folders = list(args.vortex_exports)
        else:
            folders, why = paths.default_vortex_exports(env)
            if not folders:
                return {}, f"Vortex mods not looked up: no Vortex export folder was found ({why})."
        stamp, files = inputs.find_vortex_set(args.vortex_profile, folders)
        modlist = inputs.read_vortex_modlist(files["modlist"], "--vortex-profile")
    except inputs.InputError as e:
        return {}, f"Vortex mods not looked up: {e}"
    held = {}
    for m in modlist:
        pl = m.get("plugins")
        for n in pl if isinstance(pl, list) else []:
            if isinstance(n, str):
                mod = plugin_header._printable(str(m.get("name") or m.get("vortexId")))  # printed as is: escape it
                held.setdefault(n.lower(), []).append((mod, m.get("enabled") is True))
    log.info(SECTION, f"vortex profile {args.vortex_profile} {stamp}: {len(modlist)} mods, {len(held)} plugins named")
    return held, None


def what_you_need(save, est, where, documents, held):
    """[{name, status, detail}] for every plugin of the save but the official ones, in the estimated order.
    where: {lower name: full path} of the plugins found (inputs._find_plugins), None without --data; documents: the
    Creations folder in Documents, or None.
    status: installed, creation, vortex, vortex-off, not-found or unknown (no --data and no Vortex answer)."""
    by = {p.name.lower(): p for p in save.plugins}
    rows = []
    for n in est.order:
        low = n.lower()
        if est.label[low] == "official":
            continue
        sp = by[low]
        mods = held.get(low, [])
        row = {"name": n, "status": "unknown", "detail": ""}
        if where and low in where:
            row["status"] = "installed"
            if documents and os.path.dirname(where[low]) == documents:
                row["detail"] = f"in {documents}"
        elif sp.creation_name or sp.creation_id:
            row["status"] = "creation"
            row["detail"] = f"{sp.creation_name or sp.creation_id}: {CREATIONS_HINT}"
        elif mods:
            on = [m for m, e in mods if e]
            row["status"] = "vortex" if on else "vortex-off"
            row["detail"] = ("in the Vortex mod " + (on or [m for m, _ in mods])[0] +
                             ("" if on else " (installed, not enabled in this profile)"))
        elif where is not None:
            row["status"] = "not-found"
            row["detail"] = "not in the Data folder; install the mod that holds it"
        rows.append(row)
    return rows


def plugins_txt_lines(est):
    return writers.HEADER + ["*" + n for n in est.order if est.label[n.lower()] != "official"]


def vortex_json(est):
    out = []
    for n in est.order:
        if est.label[n.lower()] == "official":
            out.append({"enabled": True, "id": n, "name": n, "locked": True})
        else:
            out.append({"enabled": True, "id": n.lower(), "name": n.lower(), "locked": False})
    return out


def report_lines(save, est, need, notes, written):
    c = est.counts()
    lines = [f"from-save: {save.path}",
             f"Player {save.player or '?'}, level {save.level if save.level is not None else '?'}, saved "
             f"{save.time or '?'}", "",
             f"{len(est.order)} plugins in the save ({len(save.full)} full, {len(save.medium)} medium, "
             f"{len(save.light)} light).",
             f"Order files: {est.files} read, {est.files_used} with plugins from two or more of the save's lists. "
             + ("Masters read from --data." if est.with_data else "No --data: masters were not read; .esm and .esl files were taken as "
                                                            "master plugins. The game may move a plugin whose master "
                                                            "loads later, so pass --data for a safer order."), "",
             "How sure each place is:"]
    lines += [f"  {k:9} {c[k]}" for k in estimate.LABELS if c[k]]
    g = est.guessed()
    if g:
        lines += ["", f"Unsure places ({len(g)}, marked sort or guessed; the plugin's place among the other lists "
                      "isn't fixed):"]
        lines += ["  " + n for n in g[:MAX_LISTED]]
        if len(g) > MAX_LISTED:
            lines.append(f"  ... and {len(g) - MAX_LISTED} more (--json lists every plugin)")
    lines += ["", "What you need:"]
    kinds = {"installed": "installed", "creation": "a Creation", "vortex": "in a Vortex mod",
             "vortex-off": "in a Vortex mod that is not enabled", "not-found": "not found", "unknown": "not checked"}
    todo = [r for r in need if r["status"] != "installed"]
    n_docs = sum(1 for r in need if r["status"] == "installed" and r["detail"])
    n_ok = len(need) - len(todo) - n_docs
    if n_ok:
        lines.append(f"  {n_ok} plugin(s) installed in Data.")
    if n_docs:
        lines.append(f"  {n_docs} plugin(s) installed in the Creations folder in Documents.")
    if not need:
        lines.append("  (no mod plugins in this save)")
    for r in todo:
        lines.append(f"  {r['name']}: {kinds[r['status']]}" + (f" ({r['detail']})" if r["detail"] else ""))
    if any(r["status"] == "unknown" for r in need):
        lines.append("  Pass --data <the game's Data folder> to check which plugins are installed.")
    if notes:
        lines += [""] + ["Note: " + n for n in notes]
    lines += [""] + [f"Wrote {p}" for p in written]
    return lines


_inside = log.inside


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(text)


def _refused(text):
    """Print a refusal of --out and record it in the --log file."""
    log.info(SECTION, text)
    print(f"RESULT: CANNOT CHECK: {text}")
    return 2


def run(args, env=None):
    """Returns the exit code; prints the report."""
    for folder in args.orders or []:
        if _inside(args.out, folder):
            return _refused(f"--out {args.out} is inside the --orders folder {folder}, so this run's files would "
                            "be read as order files by later runs. Fix: give --out a folder outside every --orders "
                            "folder.")
    live = paths.default_plugins_txt(env)
    target = os.path.join(args.out, PLUGINS_TXT)
    if (args.format != "vortex" and live and os.path.exists(live) and os.path.exists(target)
            and os.path.samefile(live, target)):
        return _refused(f"can't use {args.out} for --out: this run writes {PLUGINS_TXT} there, which would replace "
                        f"the game's own Plugins.txt ({live}). Fix: give --out a new folder such as "
                        "sf-load-order-from-save.")
    if args.format != "vortex" and os.path.exists(target) and log.mo2_profile(args.out):
        return _refused(f"can't use {args.out} for --out: this run writes {PLUGINS_TXT} there, which would replace "
                        f"the {PLUGINS_TXT} of the Mod Organizer 2 profile in that folder (its modlist.txt is there). "
                        "Fix: give --out a new folder such as sf-load-order-from-save.")
    if args.format != "vortex" and os.path.exists(target) and log.vortex_profile(args.out):
        return _refused(f"can't use {args.out} for --out: this run writes {PLUGINS_TXT} there, which would replace "
                        f"the {PLUGINS_TXT} that Vortex keeps for the profile in that folder. Fix: give --out a new "
                        "folder such as sf-load-order-from-save.")
    if args.data and not os.path.isdir(args.data):
        print(f"RESULT: CANNOT CHECK: --data {args.data} is not a folder. Fix: give --data the game's Data "
              "folder (the one that holds Starfield.esm).")
        return 2
    reader, err = savefile.find(args)
    if reader is None:
        print(f"RESULT: CANNOT CHECK: {err}")
        return 2
    try:
        save = savefile.read(reader, args.save)
    except savefile.SaveError as e:
        print(f"RESULT: CANNOT CHECK: {e}")
        return 2
    files, notes = orderfiles.scan(args.orders or [])
    if save.dropped:
        notes.append(f"the save lists {len(save.dropped)} name(s) that can't be plugin file names or would change "
                     "meaning in a plugins.txt (a line break or other control character, a / or \\, a first * or #), so they were left out: "
                     + ", ".join(repr(n) for n in save.dropped[:5]) + (" and more" if len(save.dropped) > 5 else ""))
    if save.warnings:
        notes.append(f"sf-save-reader read the save with {len(save.warnings)} warning(s), so its plugin list may "
                     f"be incomplete or wrong: {save.warnings[0]}. Check: run sf-save-reader dump on the save and "
                     "read its warnings before you use this order.")
    headers = where = None
    found = LoadOrder("plugins.txt", data=args.data)
    if args.data:
        _present, where, _docs = inputs._find_plugins(found, env)  # as the main run finds them
        names = [p.name for p in save.plugins if not inputs.placed_by_game(p.name)]
        headers = estimate.read_headers(where, names)
    est = estimate.estimate(save, files, headers)
    held, vnote = _vortex_mods(args, env)
    if vnote:
        notes.append(vnote)
    need = what_you_need(save, est, where, found.documents, held)
    try:
        os.makedirs(args.out, exist_ok=True)
    except (OSError, ValueError) as e:
        print(f"RESULT: CANNOT CHECK: can't create the output folder {args.out}: "
              f"{getattr(e, 'strerror', None) or e}. Fix: give --out a folder you can write to.")
        return 2
    written, errors = [], []
    jobs = []
    if args.format in ("plugins-txt", "both"):
        jobs.append((PLUGINS_TXT, "\n".join(plugins_txt_lines(est)) + "\n"))
    if args.format in ("vortex", "both"):
        jobs.append((VORTEX_FILE, json.dumps(vortex_json(est), indent=2) + "\n"))
    if args.json:
        d = est.to_dict()
        d.update({"save": save.to_dict(), "what_you_need": need, "notes": notes})
        jobs.append((REPORT_JSON, json.dumps(d, indent=2) + "\n"))
    for name, text in jobs:
        path = os.path.join(args.out, name)
        try:
            _write(path, text)
            written.append(path)
        except OSError as e:
            errors.append(f"{path}: {e.strerror or e}")
    lines = report_lines(save, est, need, notes, written)
    try:
        _write(os.path.join(args.out, REPORT_TXT), "\n".join(lines) + "\n")
        written.append(os.path.join(args.out, REPORT_TXT))
        lines.append(f"Wrote {written[-1]}")
    except OSError as e:
        errors.append(f"{REPORT_TXT}: {e.strerror or e}")
    if not args.quiet:
        print("\n".join(lines))
    else:  # a mistyped --orders folder changes the whole estimate: say so on screen with --quiet too
        for folder in args.orders or []:
            if not os.path.isdir(folder):
                print("Note: " + orderfiles.missing_folder_note(folder))
    if errors or not written:
        print(f"RESULT: CANNOT CHECK: couldn't write {'; '.join(errors) or 'any file'}. Fix: give --out a folder "
              "you can write to, with room on its drive.")
        return 2
    print(f"RESULT: {len(est.order)} plugins ordered, {len(est.guessed())} unsure (out: {args.out})")
    return 0


def main(argv):
    args = parser().parse_args(argv)
    made = []  # the folders made here for --log, removed again when --log is refused
    if args.log and _inside(args.log, args.out) and not any(_inside(args.out, f) for f in args.orders or []):
        try:  # first, so a --log file inside a new --out folder can be opened; run() reports a failure
            p = os.path.abspath(args.out)
            while not os.path.exists(p) and os.path.dirname(p) != p:
                made.append(p)
                p = os.path.dirname(p)
            os.makedirs(args.out, exist_ok=True)
        except (OSError, ValueError):
            pass
    err = log.setup(args.verbose, args.log, args)
    if err:
        for d in made:  # innermost first; os.rmdir leaves a folder that isn't empty
            if not os.path.isdir(d):  # never made: os.makedirs stopped above it
                continue
            try:
                os.rmdir(d)
            except OSError:
                break
        print(f"RESULT: CANNOT CHECK: {err}")
        return 2
    try:
        if not args.quiet:
            print(BYLINE, file=sys.stderr)
        log.info("start", f"{BYLINE}; args {vars(args)}")
        try:
            return run(args)
        except Exception as e:  # a bug: say so plainly, keep the traceback in the log
            log.info(SECTION, "failed:\n" + traceback.format_exc())
            print(f"RESULT: CANNOT CHECK: an internal error stopped from-save ({type(e).__name__}: {e}). Fix: run "
                  "again with --log <file> and report the log.")
            return 2
    finally:
        log.close()
