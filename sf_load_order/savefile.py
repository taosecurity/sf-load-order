"""Reads a Starfield save through sf-save-reader (https://github.com/taosecurity/sf-save-reader/releases).

sf-load-order never parses a save itself: it runs `sf-save-reader dump <save> --json` and reads the plugin list.

  find(args, path=None)      -> (path or None, error text or None)   --sf-save-reader, else sf-save-reader on PATH
  read(reader, save)         -> Save   (raises SaveError with a plain reason)
"""
import json
import os
import subprocess

from . import inputs, log, progfind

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
                "plugins": [p.to_dict() for p in self.plugins]}


def find(args, path=None):
    """(full path of sf-save-reader, None), or (None, a plain error). --sf-save-reader must exist; otherwise only
    PATH folders are searched (never the current folder). path: a PATH string (tests)."""
    given = getattr(args, "sf_save_reader", None)
    if given:
        hit = progfind.given_path(given) if os.path.dirname(given) else progfind.which(given, path=path)
        if hit:
            log.info(SECTION, f"sf-save-reader from --sf-save-reader {given}: {hit}")
            return hit, None
        return None, (f"--sf-save-reader {given} doesn't exist. Fix: give the full path of sf-save-reader.exe "
                      f"(download it from {RELEASES}).")
    hit = progfind.which(NAME, path=path)
    if hit:
        log.info(SECTION, f"found {NAME} on PATH: {hit}")
        return hit, None
    return None, (f"sf-save-reader wasn't found on PATH. Fix: download it from {RELEASES} and either put its "
                  "folder on PATH or pass --sf-save-reader <full path of sf-save-reader.exe>.")


def read(reader, save_path, timeout=TIMEOUT):
    """The Save for `save_path`, read by the program `reader`. Raises SaveError."""
    if not os.path.isfile(save_path):
        raise SaveError(f"no save at {save_path}. Fix: pass the path of a .sfs save file.")
    cmd = [reader, "dump", save_path, "--json"]
    log.info(SECTION, "running: " + " ".join(cmd))
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise SaveError(f"sf-save-reader took longer than {timeout} seconds on {save_path}.")
    except OSError as e:
        raise SaveError(f"couldn't start sf-save-reader ({reader}): {e.strerror or e}.")
    out = p.stdout.decode("utf-8", errors="replace")
    lines = p.stderr.decode("utf-8", errors="replace").strip().splitlines()
    why = lines[-1] if lines else f"exit code {p.returncode}"
    # sf-save-reader's exit codes: 0 done, 1 done with warnings (the JSON is complete), 2 usage error, 3 error.
    if p.returncode not in (0, 1):
        raise SaveError(f"sf-save-reader couldn't read {save_path}: {why[:300]}")
    if p.returncode == 1:
        for w in lines:
            log.info(SECTION, f"sf-save-reader: {w[:300]}")
        try:
            return parse(out, save_path)
        except SaveError:
            raise SaveError(f"sf-save-reader couldn't read {save_path}: {why[:300]}")
    return parse(out, save_path)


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
    save.player = s.get("PlayerName")
    save.level = s.get("PlayerLevel")
    save.time = s.get("SaveTimeUtc")
    for e in plugins:
        name = e.get("Name") if isinstance(e, dict) else None
        if not isinstance(name, str) or not name:
            raise SaveError(f"sf-save-reader's plugin list for {save_path} has an entry with no name.")
        if inputs.bad_name(name):  # a name that would add or change lines in a plugins.txt written from it
            save.dropped.append(name)
            continue
        kind = e.get("Kind") if e.get("Kind") in ("full", "light", "medium") else "full"
        save.plugins.append(SavePlugin(name, kind, e.get("CreationName") or None, e.get("CreationId") or None))
    log.info(SECTION, f"{save_path}: {len(save.plugins)} plugins ({len(save.full)} full, {len(save.light)} light, "
                      f"{len(save.medium)} medium)"
                      + (f"; left out {len(save.dropped)} name(s) no plugin file can have" if save.dropped else ""))
    return save
