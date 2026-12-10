"""Reads load order files from folders, each run (no cache, no index): the game's plugins.txt, a Vortex load order
export (`*-loadorder-backup-*.json`, or Vortex's own Load Order Export with its {"loadOrderId", "entries"} wrapper)
and a Vortex "classic" load order export (`*-loadorder-classic-*.json`).

  scan(folders)  -> (files, notes)   files: [OrderFile]; notes: [text] for each file or folder that was skipped
"""
import datetime
import json
import lzma
import os
import re
import zipfile
import zlib

from . import inputs, log
from .plugin_header import _printable

SECTION = "orderfiles"
# A YYYYMMDD-HHMMSS stamp anywhere in the name (the last one wins): plugins-20260302-190000.txt,
# vortex-starfield-P-loadorder-backup-20260302-190000.json, StarfieldLogs-20260302-190000-Some-title.zip.
STAMP_RE = re.compile(r"(?<!\d)(\d{8})-(\d{6})(?!\d)")
# Keys only a Vortex modlist entry has. A load order entry of the Modlist Backup extension also carries "modId" and
# "data" (the mod that holds the plugin), so "modId" doesn't mark a modlist.
MODLIST_KEYS = ("vortexId", "fileId", "game", "source")
PLUGIN_EXT = (".esm", ".esp", ".esl")
MAX_BYTES = 20 * 1024 * 1024  # a load order file is a few KB; anything bigger is not one


class OrderFile:
    def __init__(self, path, kind, entries, time):
        self.path = path
        self.kind = kind          # "plugins-txt", "vortex", "vortex-classic" or "log-collector"
        self.entries = entries    # [(name, enabled)] in file order
        self.time = time          # naive UTC datetime: the name's YYYYMMDD-HHMMSS stamp (local time), else modified
        self.time_from = "name"   # "name" or "modified"

    @property
    def names(self):
        """Plugin names in file order, game-placed ones left out (inputs.placed_by_game)."""
        return [n for n, _ in self.entries if not inputs.placed_by_game(n)]

    @property
    def enabled_names(self):
        """The enabled plugin names in file order, game-placed ones left out (inputs.placed_by_game)."""
        return [n for n, on in self.entries if on and not inputs.placed_by_game(n)]

    def to_dict(self):
        return {"path": self.path, "kind": self.kind, "plugins": len(self.entries),
                "time": self.time.isoformat() + "Z", "time_from": self.time_from}


def local_to_utc(t):
    """A naive local time as a naive UTC time (this PC's time zone, daylight saving included)."""
    try:
        return t.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    except (OverflowError, OSError, ValueError):  # a date the platform's clock can't convert: keep it as it is
        return t


def _stamp(path):
    """The time in the file's name as naive UTC, or None. Vortex, sf-log-collector and `keep` write the stamp in the
    PC's local time, so it is converted; the save's own time is UTC."""
    for m in reversed(STAMP_RE.findall(os.path.basename(path))):
        try:
            return local_to_utc(datetime.datetime.strptime(m[0] + m[1], "%Y%m%d%H%M%S"))
        except ValueError:
            continue
    return None


def _sniff_json(path):
    """(kind, [(name, enabled)]) for a Vortex load order JSON, else (None, reason)."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            d = json.load(f)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None, "not valid JSON"
    d = inputs.vortex_list(d)  # a bare list, or Vortex's own {"loadOrderId", "entries"} wrapper
    if not d or not all(isinstance(e, dict) for e in d):
        return None, "not a list of entries"
    if any(k in e for e in d for k in MODLIST_KEYS):
        return None, "a Vortex modlist (mods, not plugins); use the load order file with the same stamp instead"
    names = [str(e.get("name") or e.get("id") or "") for e in d]
    if not all(n.lower().endswith(PLUGIN_EXT) for n in names):
        return None, "not a load order (entries aren't plugin names)"
    kind = "vortex-classic" if "classic" in os.path.basename(path).lower() else "vortex"
    return kind, [(n, bool(e.get("enabled"))) for n, e in zip(names, d)]


def _comments_only(text):
    """True for a plugins list with comment lines and no plugin lines: the game's Plugins.txt (or a Vortex plugins
    export) when no mods are enabled, which is a real, empty order."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return bool(lines) and all(ln.startswith("#") for ln in lines)


def _sniff_text(path):
    entries = inputs.read_plugins_list(path)
    if not entries:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            if _comments_only(f.read()):
                return "plugins-txt", []
        return None, "no plugins in it"
    if not all(n.lower().endswith(PLUGIN_EXT) for n, _ in entries):
        return None, "not a plugins list (lines aren't plugin names)"
    return "plugins-txt", entries


ZIP_MEMBER = "appdata/plugins.txt"
ZIP_MAX_BYTES = 1024 * 1024  # the member in a sf-log-collector zip is a few KB; a bigger one is skipped


def _parse_text(data):
    """[(name, enabled)] from the bytes of a plugins.txt (same rules as inputs.read_plugins_list)."""
    out = []
    for line in data.decode("utf-8-sig", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        out.append((line[1:].strip(), True) if line.startswith("*") else (line, False))
    return out


def read_zip(path):
    """(OrderFile, None) or (None, the reason) for a sf-log-collector zip: only the member appdata/Plugins.txt is
    read, in memory, with a size cap; nothing is extracted to disk."""
    try:
        with zipfile.ZipFile(path) as z:
            info = None
            for i in z.infolist():
                if i.filename.replace("\\", "/").lower() == ZIP_MEMBER and not i.is_dir():
                    info = i
                    break
            if info is None:
                return None, "a zip with no appdata/Plugins.txt (not a sf-log-collector zip)"
            if info.file_size > ZIP_MAX_BYTES:
                return None, "its appdata/Plugins.txt is too big to be a plugins list"
            with z.open(info) as f:
                data = f.read(ZIP_MAX_BYTES + 1)  # the declared size can lie: cap the real read too
            if len(data) > ZIP_MAX_BYTES:
                return None, "its appdata/Plugins.txt is too big to be a plugins list"
        entries = _parse_text(data)
        if not entries and _comments_only(data.decode("utf-8-sig", errors="replace")):
            pass   # no mods enabled: an empty order
        elif not entries or not all(n.lower().endswith(PLUGIN_EXT) for n, _ in entries):
            return None, "its appdata/Plugins.txt isn't a plugins list (lines aren't plugin names)"
        t = _stamp(path)
        src = "name"
        if t is None:
            t = datetime.datetime.fromtimestamp(os.path.getmtime(path), datetime.timezone.utc).replace(tzinfo=None)
            src = "modified"
        of = OrderFile(path, "log-collector", entries, t)
        of.time_from = src
        return of, None
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, ValueError, zlib.error,
            lzma.LZMAError) as e:
        return None, f"not a readable zip ({type(e).__name__})"
    except OSError as e:
        return None, f"can't read it: {getattr(e, 'strerror', None) or e}"


def read_file(path):
    """(OrderFile, None) or (None, the reason it was skipped)."""
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None, "too big to be a load order file"
        with open(path, "rb") as f:
            head = f.read(4096).lstrip(b"\xef\xbb\xbf").lstrip()
        if head[:1] in (b"[", b"{"):
            kind, got = _sniff_json(path)
        else:
            kind, got = _sniff_text(path)
        if kind is None:
            return None, got
        t = _stamp(path)
        src = "name"
        if t is None:
            t = datetime.datetime.fromtimestamp(os.path.getmtime(path), datetime.timezone.utc).replace(tzinfo=None)
            src = "modified"
        of = OrderFile(path, kind, got, t)
        of.time_from = src
        return of, None
    except (OSError, inputs.InputError) as e:
        return None, f"can't read it: {getattr(e, 'strerror', None) or e}"


SKIPPED_SHOWN = 3  # paths named in a grouped note; --log names every skipped file


def missing_folder_note(folder):
    return f"{_printable(folder)}: not a folder, skipped"


def _skipped_notes(skipped):
    """One note per reason (in the order the reasons were first met): a Vortex export folder skips one modlist per
    export set, so a note per file would flood the report."""
    by = {}
    for p, why in skipped:
        by.setdefault(why, []).append(_printable(p))
    notes = []
    for why, ps in by.items():
        if len(ps) == 1:
            notes.append(f"{ps[0]}: skipped, {why}")
            continue
        more = f", and {len(ps) - SKIPPED_SHOWN} more (--log names each)" if len(ps) > SKIPPED_SHOWN else ""
        notes.append(f"{len(ps)} files skipped, {why}: " + ", ".join(ps[:SKIPPED_SHOWN]) + more)
    return notes


def scan(folders):
    """Every order file under the folders (recursive; only .txt, .json and .zip files are looked at). A file that isn't an
    order file, or a folder that doesn't exist, is a note, not an error. Skipped files give one note per reason."""
    files, notes, seen, skipped = [], [], set(), []
    for folder in folders:
        if not os.path.isdir(folder):
            notes.append(missing_folder_note(folder))
            continue
        for root, dirs, names in os.walk(folder):
            dirs.sort()
            for n in sorted(names):
                if not n.lower().endswith((".txt", ".json", ".zip")):
                    continue
                p = os.path.abspath(os.path.join(root, n))
                if p in seen or os.path.islink(p):
                    continue
                seen.add(p)
                of, why = read_zip(p) if n.lower().endswith(".zip") else read_file(p)
                if of:
                    files.append(of)
                else:
                    skipped.append((p, why))
                    log.info(SECTION, f"{_printable(p)}: skipped, {why}")
    log.info(SECTION, f"{len(files)} order file(s), {len(skipped)} skipped")
    return files, notes + _skipped_notes(skipped)
