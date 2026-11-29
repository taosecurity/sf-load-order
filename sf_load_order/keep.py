"""`sf-load-order keep` (0.4.0): save a dated copy of the live Plugins.txt (and a Vortex load order file) into a
folder, so `match-saves` and `from-save` have an order history later. Run it before each play session.

Copies are named plugins-YYYYMMDD-HHMMSS.txt and vortex-loadorder-YYYYMMDD-HHMMSS.json. A copy whose content equals
the newest copy of the same kind already in the folder is skipped; nothing is ever overwritten or deleted.

Exit codes: 0 done (copied or skipped as unchanged); 2 couldn't run (bad options, nothing to copy, unreadable file).
"""
import argparse
import datetime
import glob
import os
import sys
import traceback

from . import BYLINE, log, paths

SECTION = "keep"
MAX_BYTES = 20 * 1024 * 1024  # same cap as orderfiles: a load order file is a few KB


def parser():
    from .cli import _Version
    p = argparse.ArgumentParser(
        prog="sf-load-order keep",
        description="Save a dated copy of the live Plugins.txt (and, if given, a Vortex load order file) into a "
                    "folder, so match-saves and from-save can use it later. Run it before each play session. "
                    "Skips a file that equals the newest copy already there; never overwrites or deletes.",
        allow_abbrev=False)
    p.add_argument("--orders", metavar="FOLDER", required=True,
                   help="the folder that keeps the copies (made if missing)")
    p.add_argument("--plugins-txt", metavar="FILE",
                   help="the Plugins.txt to copy (default: %%LOCALAPPDATA%%\\Starfield\\Plugins.txt)")
    p.add_argument("--vortex-loadorder", metavar="FILE",
                   help="a Vortex load order file (JSON, for example the -loadorder-backup- file of Vortex's "
                        "Modlist Backup extension) to copy as well")
    p.add_argument("--verbose", action="store_true", help="write the troubleshooting log to the screen (stderr)")
    p.add_argument("--log", metavar="FILE", help="write the troubleshooting log to this file")
    p.add_argument("--version", action=_Version, help="show the version, author, license and credits, then stop")
    return p


def _read(path):
    if os.path.getsize(path) > MAX_BYTES:
        raise OSError(0, "too big to be a load order file")
    with open(path, "rb") as f:
        return f.read()


def _newest(folder, prefix, ext):
    names = sorted(glob.glob(os.path.join(glob.escape(folder), f"{prefix}-????????-??????{ext}")))
    return names[-1] if names else None


def keep_one(folder, src, prefix, ext, now):
    """(status, path, text): status is "copied" or "unchanged"; raises OSError when src can't be read."""
    data = _read(src)
    last = _newest(folder, prefix, ext)
    if last:
        try:
            if _read(last) == data:
                return "unchanged", last, f"{src}: same as the newest copy, {os.path.basename(last)}; nothing copied"
        except OSError:
            pass
    stamp = now
    while True:
        dest = os.path.join(folder, f"{prefix}-{stamp:%Y%m%d-%H%M%S}{ext}")
        try:
            with open(dest, "xb") as f:  # "x": never overwrite
                f.write(data)
            return "copied", dest, f"{src}: copied to {dest}"
        except FileExistsError:
            stamp += datetime.timedelta(seconds=1)


def run(args):
    folder = args.orders
    if os.path.isfile(folder):
        print(f"RESULT: CANNOT CHECK: --orders {folder} is a file. Fix: give a folder.")
        return 2
    plugins = args.plugins_txt or paths.default_plugins_txt()
    if not plugins:
        print("RESULT: CANNOT CHECK: no Plugins.txt to copy (LOCALAPPDATA isn't set). Fix: give --plugins-txt <file>.")
        return 2
    jobs = [(plugins, "plugins", ".txt")]
    if args.vortex_loadorder:
        jobs.append((args.vortex_loadorder, "vortex-loadorder", ".json"))
    for src, _, _ in jobs:  # check every source first, so a bad one doesn't leave half a run
        if not os.path.isfile(src):
            print(f"RESULT: CANNOT CHECK: {src} isn't a file. Fix: check the path.")
            return 2
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as e:
        print(f"RESULT: CANNOT CHECK: can't create {folder}: {e.strerror}. Fix: give --orders a folder you can write to.")
        return 2
    now = datetime.datetime.now().replace(microsecond=0)
    copied = 0
    for src, prefix, ext in jobs:
        try:
            status, _, text = keep_one(folder, src, prefix, ext, now)
        except OSError as e:
            print(f"RESULT: CANNOT CHECK: can't copy {src}: {e.strerror}. Fix: check you may read it and write to {folder}.")
            return 2
        log.info(SECTION, text)
        print(text)
        copied += status == "copied"
    print(f"RESULT: DONE: {copied} file(s) copied, {len(jobs) - copied} unchanged.")
    return 0


def main(argv):
    args = parser().parse_args(argv)
    err = log.setup(args.verbose, args.log, args)
    if err:
        print(f"RESULT: CANNOT CHECK: {err}")
        return 2
    try:
        print(BYLINE, file=sys.stderr)
        log.info("start", f"{BYLINE}; args {vars(args)}")
        try:
            return run(args)
        except Exception as e:
            log.info(SECTION, "failed:\n" + traceback.format_exc())
            print(f"RESULT: CANNOT CHECK: an internal error stopped keep ({type(e).__name__}: {e}). Fix: run again "
                  "with --log <file> and report the log.")
            return 2
    finally:
        log.close()
