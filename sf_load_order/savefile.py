"""Reads a Starfield save through sf-save-reader (https://github.com/taosecurity/sf-save-reader/releases).

sf-load-order never parses a save itself: it runs `sf-save-reader dump <save> --json --no-records` and reads the plugin list.

  find(args, path=None)      -> (path or None, error text or None)   --sf-save-reader, else sf-save-reader on PATH
  read(reader, save)         -> Save   (raises SaveError with a plain reason)
"""
import json
import os
import subprocess

from . import inputs, log, plugin_header, progfind, sfmodcheck

SECTION = "save"
NAME = "sf-save-reader"
RELEASES = "https://github.com/taosecurity/sf-save-reader/releases"
TIMEOUT = 300  # seconds; a big save takes a few seconds


class SaveError(Exception):
    """A save can't be read. The text names the save and the reason."""


class SavePlugin:
    def __init__(self, name, kind, creation_name=None, creation_id=None):
        self.name = name
        self.kind = kind                  # "full", "light" or "medium"
        self.creation_name = creation_name
        self.creation_id = creation_id

    def to_dict(self):
        return {"name": self.name, "kind": self.kind, "creation_name": self.creation_name,
                "creation_id": self.creation_id}


class Save:
    def __init__(self, path):
        self.path = path
        self.player = None
        self.level = None
        self.time = None                  # SaveTimeUtc as sf-save-reader wrote it (ISO text), or None
        self.plugins = []                 # [SavePlugin] in the save's order, all kinds
        self.dropped = []                 # names left out because no plugin file can have them (inputs.bad_name)
        self.warnings = []                # sf-save-reader's warnings about the header and plugin list (save.Warnings)

    def of_kind(self, kind):
        return [p for p in self.plugins if p.kind == kind]

    @property
    def full(self):
        return self.of_kind("full")

    @property
    def light(self):
        return self.of_kind("light")

    @property
    def medium(self):
        return self.of_kind("medium")

    def to_dict(self):
        return {"path": self.path, "player": self.player, "level": self.level, "time": self.time,
                "plugins": [p.to_dict() for p in self.plugins], "warnings": self.warnings}


def _text(v):
    """A value from the save made safe to print (plugin_header._printable): a string with its control and bidi
    characters escaped, a number as is, anything else None."""
    if isinstance(v, str):
        return plugin_header._printable(v) or None
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def find(args, path=None):
    """(full path of sf-save-reader, None), or (None, a plain error). --sf-save-reader must exist; otherwise only
    PATH folders are searched (never the current folder). path: a PATH string (tests)."""
    given = getattr(args, "sf_save_reader", None)
    if given:
        hit = progfind.given_path(given) if os.path.dirname(given) else progfind.which(given, path=path)
        if hit:
            log.info(SECTION, f"sf-save-reader from --sf-save-reader {given}: {hit}")
            return hit, None
        what = ("doesn't exist" if os.path.dirname(given) else
                "wasn't found on PATH (a bare name isn't looked for in the current folder)")
        return None, (f"--sf-save-reader {given} {what}. Fix: give the full path of sf-save-reader.exe "
                      f"(download it from {RELEASES}).")
    hit = progfind.which(NAME, path=path)
    if hit:
        log.info(SECTION, f"found {NAME} on PATH: {hit}")
        return hit, None
    return None, (f"sf-save-reader wasn't found on PATH. Fix: download it from {RELEASES} and either put its "
                  "folder on PATH or pass --sf-save-reader <full path of sf-save-reader.exe>.")


def read(reader, save_path, timeout=TIMEOUT):
    """The Save for `save_path`, read by the program `reader`. Raises SaveError, also when the output is too big to
    hold or too deeply nested to parse (review round 7), so match-saves lists the save and goes on."""
    try:
        return _read(reader, save_path, timeout)
    except (MemoryError, RecursionError) as e:
        raise SaveError(f"sf-save-reader's output for {save_path} couldn't be read here ({type(e).__name__}). "
                        "Fix: close other programs and run again on that save alone.")


def _read(reader, save_path, timeout):
    if not os.path.isfile(save_path):
        raise SaveError(f"no save at {save_path}. Fix: pass the path of a .sfs save file.")
    # --no-records (sf-save-reader 0.2.0 and newer) leaves out the change records, which this tool never reads:
    # the same `save` key, in well under a second instead of a minute and about 0.2 GB instead of 4 GB
    cmd = [reader, "dump", save_path, "--json", "--no-records"]
    # a .cmd/.bat reader runs through cmd.exe, which would read & | ^ % and the like in a save's name as commands
    # (review round 6): refuse those names, and quote every part for the rest (sfmodcheck's wrapper rules)
    refused = sfmodcheck.wrapper_refusal(cmd)
    if refused:
        raise SaveError(f"not run: {refused}. Fix: rename the save, or pass --sf-save-reader <full path of "
                        "sf-save-reader.exe> instead of a .cmd/.bat wrapper.")
    line = sfmodcheck.wrapper_command_line(cmd) if os.name == "nt" and sfmodcheck.is_wrapper(reader) else cmd
    log.info(SECTION, "running: " + " ".join(cmd))
    try:
        p = subprocess.run(line, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise SaveError(f"sf-save-reader took longer than {timeout} seconds on {save_path}.")
    except OSError as e:
        raise SaveError(f"couldn't start sf-save-reader ({reader}): {e.strerror or e}.")
    out = p.stdout.decode("utf-8", errors="replace")
    lines = [w.strip() for w in p.stderr.decode("utf-8", errors="replace").splitlines() if w.strip()]
    for w in lines:
        log.info(SECTION, f"sf-save-reader: {plugin_header._printable(w[:300])}")
    # sf-save-reader's exit codes: 0 done, 1 done with warnings (the JSON is complete and holds the warnings),
    # 2 usage error, 3 error. On an error it prints "error: <save>: <reason>", then "fix: <what to do>".
    if p.returncode == 0 or p.returncode == 1:
        try:
            return parse(out, save_path)
        except SaveError:
            if p.returncode == 0 or not lines:
                raise
    why = next((w for w in lines if w.startswith("error:")), None)
    fix = next((w for w in lines if w.startswith("fix:")), None)
    why = " ".join(w for w in (why, fix) if w) if why else (lines[-1] if lines else f"exit code {p.returncode}")
    raise SaveError(f"sf-save-reader couldn't read {save_path}: {plugin_header._printable(why[:300])}")


def parse(text, save_path):
    """The Save from the text `dump --json` wrote. Raises SaveError for anything that isn't that."""
    try:
        d = json.loads(text)
    except ValueError:
        raise SaveError(f"sf-save-reader's output for {save_path} isn't JSON.")
    s = d.get("save") if isinstance(d, dict) else None
    plugins = s.get("Plugins") if isinstance(s, dict) else None
    if not isinstance(plugins, list):
        raise SaveError(f"sf-save-reader's output for {save_path} has no plugin list "
                        "(is sf-save-reader newer than this tool expects?).")
    save = Save(save_path)
    save.player = _text(s.get("PlayerName"))
    save.level = _text(s.get("PlayerLevel"))
    save.time = _text(s.get("SaveTimeUtc"))
    # Only the header's warnings (save.Warnings: the container, the header, the plugin list) bear on the plugin
    # list; the change-record ones (body.warnings) go to the log.
    hw = s.get("Warnings")
    save.warnings = [_text(w[:300]) or "?" for w in (hw if isinstance(hw, list) else []) if isinstance(w, str)]
    body = d.get("body")
    bw = body.get("warnings") if isinstance(body, dict) else None
    for w in (bw if isinstance(bw, list) else [])[:20]:
        if isinstance(w, str):
            log.info(SECTION, f"sf-save-reader (change records): {_text(w[:300])}")
    for e in plugins:
        name = e.get("Name") if isinstance(e, dict) else None
        if not isinstance(name, str) or not name:
            raise SaveError(f"sf-save-reader's plugin list for {save_path} has an entry with no name.")
        # a name that would add or change lines in a plugins.txt written from it, or rewrite the terminal
        if inputs.bad_name(name) or plugin_header._printable(name) != name:
            save.dropped.append(name)  # raw; shown only through repr()
            continue
        kind = e.get("Kind") if e.get("Kind") in ("full", "light", "medium") else "full"
        save.plugins.append(SavePlugin(name, kind, _text(e.get("CreationName")), _text(e.get("CreationId"))))
    log.info(SECTION, f"{save_path}: {len(save.plugins)} plugins ({len(save.full)} full, {len(save.light)} light, "
                      f"{len(save.medium)} medium)"
                      + (f"; left out {len(save.dropped)} name(s) no plugin file can have" if save.dropped else ""))
    return save
