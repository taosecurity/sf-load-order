# AGENTS.md: sf-load-order for AI assistants

Plain steps for an AI assistant helping someone check a Starfield load order with sf-load-order. The README has the
background and the file formats; this file has what to run. Every command below is run by `tests\run_agents.py`
before each release.

## 1. What it is for

1. sf-load-order reads a Starfield load order (the game's Plugins.txt, a Mod Organizer 2 profile, or a load order
   file from Vortex's Modlist Backup extension) and writes a report: missing or late masters, plugin limits, patches built for an
   older version of a master, known clashes (LOOT's masterlist and the person's own files), archive (.ba2) and
   loose-file overlap, Vortex mod rules, merged patches that are out of date, and record conflicts through
   sf-mod-check. `sf-load-order candidate <zip>` checks a new mod build before it is installed.
2. It rates the order, suggests a better one when the data supports it, and writes files to apply it, with steps.
3. Use it when someone asks whether their load order is right, why a mod's changes don't show up in game, whether a
   patch still fits after an update, or which mod's textures or files win.
4. `sf-load-order sort` builds a whole, valid load order from the enabled plugins without LOOT: game facts (masters,
   master plugins first), the person's picks and rules file, an optional community rules file and, when found, LOOT's
   masterlist. It keeps the current order wherever it can, explains every move, and never applies anything.
   `sf-load-order rules` lists, explains, checks, accepts and proposes the ordering rules.
5. Don't use it to edit records or build patches (use xEdit), or for games other than Starfield.

## 2. Prerequisites (exact versions)

1. Python 3.11 or newer (`python --version`). Standard library only. On Windows,
   the python.org installer with "Add python.exe to PATH" ticked.
2. Optional: the `lz4` package (any current version, for example 4.4.5), to compare the contents of LZ4-packed
   archives. Without it those contents are reported as "can't compare".
3. Optional: sf-mod-check 0.8.0 or newer (https://github.com/taosecurity/sf-mod-check/releases), for record
   conflicts. Older versions (from when its old name was sfmodcheck) are refused with a note. Without it, the record section is skipped
   and everything else runs (the same as `--depth light`).
4. Optional: LOOT, run once for Starfield, so its masterlist is on the PC
   (`%LOCALAPPDATA%\LOOT\games\Starfield\masterlist.yaml`).
5. Optional, for `from-save` and `match-saves`: sf-save-reader 0.2.0 or newer (an older one works but is far slower
   on a big save).

## 3. Install

1. Download `sf-load-order-<version>.zip` from https://github.com/taosecurity/sf-load-order/releases.
2. Unzip it anywhere. Work in the unzipped folder `sf-load-order-<version>` (the one holding `sf-load-order.cmd`).
3. Optional extras:

   ```
   python -m pip install lz4
   ```

   For sf-mod-check, unzip its release and put its folder on PATH, or pass `--sf-mod-check` (see 5). Programs are never searched for in the current folder (0.3.3).

## 4. Prove the install works

Run in the unzipped folder:

```
.\sf-load-order.cmd --version
```

Expect exit code 0 and these four lines (the byline, then three credit lines):

```
sf-load-order 0.5.4 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
Reads LOOT's Starfield masterlist (CC0 1.0) from your own LOOT install when it's there.
Record conflicts come from sf-mod-check (https://github.com/taosecurity/sf-mod-check), when installed.
This is free software: you may share and change it under the GPL-3.0. It comes with no warranty.
```

If it says Python wasn't found, install Python (step 2.1) and open a new window. On Linux, or without the launcher
(on Linux the command may be `python3`):

```
python -I sf-load-order.py --version
```

To see whether the optional `lz4` package is installed (step 2.2), run:

```
python -I -c "import lz4; print(lz4.__version__)"
```

With it, this prints its version (for example `4.4.5`) and exits 0. Without it, it ends with
`ModuleNotFoundError: No module named 'lz4'` and exits 1; that is fine unless the person wants LZ4-packed archive
contents compared (then install it as in step 3.3).

## 5. Common tasks

Run these in the unzipped folder. `.\sf-load-order.cmd` works in both Command Prompt and PowerShell. Replace each
`<...>` with the person's real path, in double quotes. Every run starts with the byline on stderr (left out with
`--quiet`) and ends with one `RESULT:` line on stdout naming the report, for example:

```
RESULT: 1 problem(s), 2 caution(s), 1 note(s) (report: sf-load-order-report\report.txt)
```

The exit code is 0 whenever the report was written, even when it lists problems. Only with `--strict` is it 1 when
the report lists at least one problem (see 8).

In a sandbox, a test folder or any run that shouldn't touch the person's profile, add `--state "<folder>"` (or
`--no-state`). Without it, every run reads and writes the snapshot and cache in the default state folder, which is
in the user profile (`%LOCALAPPDATA%\sf-load-order`, on Linux `~/.local/state/sf-load-order`), so an earlier run
there changes what "changed since the last run" reports.

- Check the order the game reads (its own Plugins.txt, Data folder found on Steam or Game Pass):
  `.\sf-load-order.cmd`
- A quick check without record conflicts: `.\sf-load-order.cmd --depth light`
- The game is somewhere the tool doesn't find, or there are several copies: `.\sf-load-order.cmd --data "<Data folder>"`
- Check another Plugins.txt: `.\sf-load-order.cmd --plugins-txt "<Plugins.txt>" --data "<Data folder>"`
- Mod Organizer 2, its selected profile: `.\sf-load-order.cmd --mo2 "<MO2 instance folder>"`
- Mod Organizer 2, a named profile: `.\sf-load-order.cmd --mo2 "<MO2 instance folder>" --profile "<profile name>"`
- Vortex, plain route: have the person deploy in Vortex (it then writes the game's Plugins.txt) and run the plain
  command above, or `--plugins-txt` with that file.
- Vortex with a load order file (the Modlist Backup extension writes one per profile):
  `.\sf-load-order.cmd --vortex-loadorder "<load order file>"`
- Vortex with a staging folder that isn't the default (Vortex: Settings, Mods, Mod Staging Folder):
  `.\sf-load-order.cmd --vortex-loadorder "<load order file>" --vortex-staging "<staging folder>"`
- Vortex with the Modlist Backup extension: name the profile and the tool reads its newest export set (modlist and
  load order) and checks that Data holds this profile. `--vortex-exports` names the folder the exports are in when it
  isn't the extension's own folder (shown in `%APPDATA%\Vortex\modlist-backup-auto-export.json`); `--vortex-stamp
  YYYYMMDD-HHMMSS` picks an older set:
  `.\sf-load-order.cmd --vortex-profile "Example-Profile" --vortex-exports "<exports folder>" --vortex-staging "<staging folder>"`
  If the profile isn't the deployed one, the report has one caution saying so, and every check that reads the
  profile's files is skipped (order, patches, archives, loose files, rules, records and the suggested order); only the
  dropped-name and known-clash checks run. The fix is to deploy the profile in Vortex, or to pass `--data` with a
  folder that holds its files. In report.json, `vortex_profile` holds the check, the skipped sections say why, and
  a mod plugin's `kind` and `masters` are `null` when its file wasn't found.
- Merged patches built by `sf-mod-check patch`: a `patch-sources.json` beside the patch is found by itself; one
  somewhere else is given with `--patch-sources`. This needs sf-mod-check 0.15.0 or newer (the section says why when it
  can't run). An old `patch_sources.py` manifest isn't checked: a note names it and says to rebuild the patch with
  sf-mod-check 0.15.0 or later:
  `.\sf-load-order.cmd --sf-mod-check "<path to sf-mod-check.exe>" --patch-sources "<patch-sources.json>"`
- Check a new mod's zip before it is installed (the zips are the parts of one build, one plugin each; the load order
  options are the same as above, and nothing is installed or unpacked into the game):
  `.\sf-load-order.cmd candidate "<build zip>" --mo2 "<MO2 instance folder>"`
  With MO2 or Vortex, the build is compared with the enabled mods' folders and with the archives of enabled plugins
  that no enabled mod ships, such as Creations (0.5.4), but not with loose files in Data or in the Creations folder.
  An archive in a mod's folder counts when an enabled plugin loads it, also when another mod holds that plugin
  (0.5.4), but not one that takes the place of the game's own (such as `Starfield - Textures01.ba2`). With MO2, only
  the copy of an archive that MO2 gives the game is compared (0.5.4).
  The report has the inputs and one section, "The new build against the installed mods". A shared script (`.pex`)
  or a file with different content is a problem; a build part clashing with another part of the same build is a
  problem for scripts and a caution for other files; one archive name in two zips is a problem. At the default
  depth it also runs `sf-mod-check conflict` with the build's plugins where its installed copy sat (else last) and reports, per installed mod, the
  records the build also includes (kind `shared-records`: a caution when any is Forwardable or Choice, else a note;
  report.json `candidate.records`). A Creation's finding names no winner (`creation` is true in its data): tell the
  person to see which one loads later. Without sf-mod-check, or under MO2 run from outside MO2, one caution says the
  record check was skipped. `--depth heavy` adds
  `sf-mod-check check` on the build's plugins (a plugin whose master is another part of the build is skipped with a
  caution). A note names the installed mods left out as the build's older copy. With a plain Plugins.txt and that
  older copy installed, Data's loose files aren't compared, and one caution (kind `data-unsorted`) says so.
  A `.7z` or `.rar` is read through 7-Zip's `7z.exe` (on PATH, never the current folder, or in Program Files\7-Zip), and each `candidate.zips[]` entry has `format` (`zip`, `7z` or `rar`). Exit 2 for a missing file, a `.7z` or `.rar` with no 7-Zip, an unsafe member path, or a file that isn't an archive. In report.json the key
  `candidate` has the counts; the findings are in `findings` with section `candidate`.
- The options `candidate` takes: `.\sf-load-order.cmd candidate --help`
- Record conflicts with an sf-mod-check that isn't on PATH:
  `.\sf-load-order.cmd --sf-mod-check "<path to sf-mod-check.exe>"`
- The same, with a memory limit for sf-mod-check (in GB):
  `.\sf-load-order.cmd --sf-mod-check "<path to sf-mod-check.exe>" --max-memory 8`
- Everything, including ITM and deleted-reference checks per plugin (slow):
  `.\sf-load-order.cmd --depth heavy --sf-mod-check "<path to sf-mod-check.exe>"`
- Reuse a conflicts.json from an earlier `sf-mod-check conflict` run (needed for MO2 when the tool isn't started from
  MO2): `.\sf-load-order.cmd --conflicts "<conflicts.json>"`
  If the report cautions that the file doesn't hold the same Creations as the load order (0.5.2), leave out
  `--conflicts` and run again.
- LOOT's files in another place:
  `.\sf-load-order.cmd --loot-masterlist "<masterlist.yaml>" --loot-userlist "<userlist.yaml>"`
- The person's own clashes, acceptances and picks (formats in the README; samples in `examples\`):
  `.\sf-load-order.cmd --clashes examples\clashes.example.json --accept examples\accept.example.json --picks examples\picks.example.json`
- Compare with an order LOOT sorted: `.\sf-load-order.cmd --loot-order "<LOOT-sorted Plugins.txt>"`
- Keep the snapshot somewhere else: `.\sf-load-order.cmd --state "<folder>"`
- Don't read or write the snapshot and cache: `.\sf-load-order.cmd --no-state`
- Put the report somewhere else: `.\sf-load-order.cmd --out "<report folder>"`
- For scripts: exit 1 when there is any problem, print only the RESULT line: `.\sf-load-order.cmd --strict --quiet`
- Troubleshoot: `.\sf-load-order.cmd --verbose --log sf-load-order-log.txt`
- All options: `.\sf-load-order.cmd --help`
- Linux (a copy of a load order; give every path, since the Windows defaults don't apply there):
  `python -I sf-load-order.py --plugins-txt "<Plugins.txt>" --data "<Data folder>"`

- Sort a load order (`sort` runs every check of a normal run, then builds the order; it reads the same load order
  options and writes plugins.txt, `loadorder.txt` for MO2, the Vortex import file, HOW-TO-APPLY.txt,
  `rules-proposed.json` and the report; nothing is applied):
  `.\sf-load-order.cmd sort`
  `report.txt` names the number of plugins moved (the RESULT line has the usual counts); the "Sorted order" part lists each move with its
  reason, the rules that weren't used and why, and the requires and incompatible checks. In report.json the key
  `sort` has `moves`, `rejected`, `proposed` and `files`. A master loop (plugins that each need the other) is a
  problem: no order files are written, and an earlier run's order files in `--out` are removed. Use `--tie-break name` for an order by file name that is the same on any PC
  (it moves many plugins), `--no-loot` to leave LOOT out, `--loot-groups` to also use LOOT's groups, and
  `--depth light` for a quick run.
- Sort with the person's own rules file (format in the README, a sample in `examples\`; a missing file given here is
  exit 2): `.\sf-load-order.cmd sort --rules "<rules file>"`
- Sort with a community rules file (a local file; nothing is downloaded):
  `.\sf-load-order.cmd sort --community-rules "<community rules file>"`
- Say why a plugin is where it is in the sorted order (writes nothing but the log; give it the same `--picks`,
  `--clashes`, `--patch-sources` and `--conflicts` you gave `sort`):
  `.\sf-load-order.cmd rules explain ExampleAddon.esm --data "<Data folder>"`
- List every rule and whether it is active in this load order, with the reason when `sort` leaves an active rule
  out (`--derived` adds the game's own rules):
  `.\sf-load-order.cmd rules list --derived --data "<Data folder>"`
- Check a rules file, and against the load order when a source is given (exit 0 clean, 1 something to fix, 2 a file
  couldn't be read): `.\sf-load-order.cmd rules check --rules "<rules file>" --data "<Data folder>"`
- Keep proposals from a `sort` run. Show the person `rules-proposed.json` first and ask. `rules accept` is the only
  command that writes outside `--out`: it writes the rules file (default `sf-load-order-rules.json` in the state
  folder) and its `.bak`, nothing else:
  `.\sf-load-order.cmd rules accept "<rules-proposed.json>" --all --state "<folder>"`
- Write only the proposals, without the order files:
  `.\sf-load-order.cmd rules propose --conflicts "<conflicts.json>" --out "<report folder>"`. `propose` doesn't run
  sf-mod-check, so without `--conflicts` (a `sf-mod-check conflict` file) it writes no record-conflict choices.
- `sort` and `rules propose` make and propose no move that rests on an estimated saving (0.5.0). A note counts them
  (`sort.estimated_moves` in report.json). To have them checked, run sf-load-order without `sort` at `--depth medium`.
  If it recommends moves, the person applies that order, and the next sort starts from it.
- Work from a save (when the person has a save but no matching load order; these three commands need sf-save-reader,
  https://github.com/taosecurity/sf-save-reader/releases, on PATH or given with `--sf-save-reader`; they only read, and
  write to the folders named). Order files are the person's saved load orders in one folder (`Plugins.txt` copies,
  Vortex load order `.json` files, sf-log-collector zips). Save a dated copy of the live Plugins.txt into that folder
  (tell the person to run it before each play session; it never overwrites or deletes):
  `.\sf-load-order.cmd keep --orders "<orders folder>"`
- Rank the order files against the saves (set % and order %, the best match first; a saves folder is searched for
  `.sfs` files; add `--json` or `--csv` for scripts):
  `.\sf-load-order.cmd match-saves "<saves folder>" --orders "<orders folder>" --sf-save-reader "<path to sf-save-reader.exe>"`
- Make a plugins.txt and a Vortex load order file from one save, with a report that ends in "What you need" (installed,
  a Creation, or not found; `--format plugins-txt|vortex|both`, `--vortex-profile` to name the Vortex mod that holds a
  plugin, `--json` for `from-save.json`):
  `.\sf-load-order.cmd from-save "<save.sfs>" --orders "<orders folder>" --data "<Data folder>" --sf-save-reader "<path to sf-save-reader.exe>"`.
  With `--data`, a Creation in `Documents\My Games\Starfield\Data` counts as installed (0.5.2). `--out` can't be a
  Mod Organizer 2 profile's folder unless `--format vortex`, since its `plugins.txt` would be replaced: exit 2 (0.5.2).
  The same goes for one of Vortex's Starfield profile folders (0.5.4).
  Show the person `from-save-report.txt` first: places marked `sort` or `guessed` are estimates, and without `--data` the game may move a plugin whose master loads later. Saves are in `Documents\My Games\Starfield\Saves`. Never copy the files
  into place without the person agreeing (Plugins.txt by hand after a backup, or the Load Order page's Import button in
  Vortex, which orders only installed plugins).
- The options of these three: `.\sf-load-order.cmd from-save --help`, `.\sf-load-order.cmd match-saves --help` and
  `.\sf-load-order.cmd keep --help`

After a run, read `sf-load-order-report\report.txt` (or `report.json`) and explain the top 10 to the person. To
apply a suggested order, follow `sf-load-order-report\HOW-TO-APPLY.txt` with them; it starts with a backup. Never
copy the files into place without the person agreeing. For MO2 the steps are: close MO2, back up the profile's
`plugins.txt` and `loadorder.txt` (in `profiles\<profile>\`), then copy both files from the report folder into that
folder. MO2 takes the order from `loadorder.txt` and the on/off marks from `plugins.txt`, so copying only one of them
doesn't work. When MO2 starts, it reads the order from `loadorder.txt` whenever that file exists, so a `plugins.txt`
copied in alone leaves the old order in place. The two files the tool writes list the mods in the same order.

## 6. Inputs

- One load order source: the game's `%LOCALAPPDATA%\Starfield\Plugins.txt` (default), `--plugins-txt`, `--mo2`
  (with `--profile`), `--vortex-loadorder` (with `--vortex-staging`, default `%APPDATA%\Vortex\starfield\mods`, and
  optionally `--vortex-modlist`), or `--vortex-profile` (with `--vortex-exports`, `--vortex-stamp`, `--vortex-staging`).
- For `candidate`: one or more build `.zip` files, and the same source and `--data` options.
- Read without an option: `StarfieldCustom.ini` in `Documents\My Games\Starfield` (Windows's own Documents
  folder, even when it's moved to another drive; `%USERPROFILE%\Documents`, then `%OneDrive%\Documents`, only when
  Windows names none), or the MO2 profile's own copy when the profile uses local INI files. When it has
  `sTestFile` lines, the game loads those files instead of Plugins.txt, and the report gives one caution (kind
  `stestfile`).
- Read without an option: the Creations folder `Documents\My Games\Starfield\Data` (in the same Documents
  folder), after the Data folder, when both exist: its plugins, archives and loose files.
- The game's Data folder: `--data`, else MO2's gamePath, else Steam (registry and `libraryfolders.vdf`), else Game
  Pass (`<drive>:\XboxGames\Starfield\Content\Data` and each drive's `.GamingRoot`).
- Optional: `--conflicts`, `--loot-masterlist`, `--loot-userlist`, `--clashes`, `--accept`, `--picks`,
  `--loot-order`, `--patch-sources`. The JSON formats are in the README ("Known clashes"; a `--clashes` entry may
  carry `settled_if_current`, a plugin and a SHA-256, to count as settled only while that build is installed).
- On Linux the Windows defaults (the `%LOCALAPPDATA%` Plugins.txt and LOOT folder, the `%APPDATA%` Vortex staging
  folder, the Steam and Game Pass search) don't apply. Give the source and `--data` (and `--vortex-staging`,
  `--loot-masterlist`, `--sf-mod-check` when wanted). With no source option it exits 2 and says so. File names are
  matched in any letter case.

## 7. Outputs

All in `--out` (default `sf-load-order-report` in the current folder):

- `report.txt`, `report.html` and `report.json` (schema 1; keys in the README, "report.json"). report.txt and
  report.html carry the byline; report.json has `author`, `license` and `url`. In report.json, `outputs` lists each
  file written by role (`txt`, `html`, `json`, `plugins_txt`, `loadorder_txt` for MO2, `vortex_json` for Vortex,
  `how_to`), and `sections.patches.built_for_old` counts plugins still built for an older kind of a master. A normal
  run has nine sections (inputs, order, patches, clashes, archives, loose, rules, records, recommend); `rules` is the
  Vortex mod rules check (skipped with a reason for MO2 and plain Plugins.txt runs). New keys in 0.2.0: `vortex_profile`,
  `patches` (a list of merged patches with `state` up to date, rebuild, not enabled or cannot check; `[]` without a
  manifest; `{"not_checked": why}` when it couldn't run), `rules` and `candidate` (see the README, "report.json").
  The missing-file findings count scripts, models, materials, textures and sounds separately. `load_order.documents`
  (0.5.0) is the Creations folder in Documents that was read; the key is only there when it was.
  In the merged-patch note's `data.records` (0.5.1), `creation` true means a mod and a Creation both include the
  record, and `loser` and `winner` don't say which one wins: tell the user to see which one loads later. When
  `carried` is also true (0.5.2), only the Creation changes it and the mod carries an unchanged copy, so the
  Creation's change is lost only if the mod loads later. When its `carried_from_game` is false, the copy can hold a
  change of the mod's own masters, which is lost if the Creation loads later. An unchanged copy of a cell, a
  worldspace, a dialogue topic or a quest that holds dialogue has `carried` false, because sf-mod-check doesn't list
  it. `data.records_total` (0.5.2) counts the whole list; `data.records` holds the first 100.
- A `candidate` run writes `report.txt`, `report.html` and `report.json` only (no plugins.txt, no HOW-TO-APPLY.txt),
  and puts the copies it makes in `work\candidate`.
- `plugins.txt` (the suggested order in the game's format) and `HOW-TO-APPLY.txt`. So `--out` of the main run and
  `sort` can't be a Mod Organizer 2 profile's folder (one that holds `modlist.txt` and `plugins.txt` or
  `loadorder.txt`), whatever the source: exit 2, and nothing is written there (0.5.3). Nor can it be one of Vortex's
  Starfield profile folders (`starfield\profiles\<id>` in Vortex's folder, with either of those files) (0.5.4).
- A `sort` run writes the same files from the sorted order, plus `rules-proposed.json` (rules the person can keep with
  `rules accept`; `"rules": []` when there are none). Its report has the `sort` key and the "Sorted order" part in
  place of the suggested order.
- `loadorder.txt`, only for an MO2 source (MO2's order file; it goes into the profile folder with `plugins.txt`).
- `vortex-loadorder-recommended.json`, only for a Vortex source (for the Load Order page's Import button).
- A `from-save` run writes `plugins.txt`, `vortex-loadorder-from-save.json` (by `--format`), `from-save-report.txt` and,
  with `--json`, `from-save.json` to `--out` (default `sf-load-order-from-save`), and prints one `RESULT:` line. `match-saves` prints its answer (text, JSON
  or CSV) and writes no file. `keep` writes `plugins-YYYYMMDD-HHMMSS.txt` (and `vortex-loadorder-YYYYMMDD-HHMMSS.json`)
  into `--orders`. All three exit 0 when done and 2 when they couldn't run (no sf-save-reader, a folder that can't be
  written, and for `from-save` an unreadable save). `match-saves` lists a save it can't read with its reason and
  still exits 0.
- `work\`: sf-mod-check's input Plugins.txt and its `conflict\conflicts.json`, when it was run.

Outside `--out`: the snapshot and cache in `--state` (default `%LOCALAPPDATA%\sf-load-order`, on Linux
`~/.local/state/sf-load-order`; nothing with `--no-state`), and the log file when `--log` is given. One `RESULT:`
line goes to stdout; the byline goes to stderr unless `--quiet` is given. `--version` prints the byline and the
credits and writes nothing. Screen output keeps the console's character set and escapes characters it can't show
(`\u0141`), so take exact paths from `report.json` (`outputs`, UTF-8), not from the RESULT line.

## 8. Exit codes

- 0: the report was written, whatever it found, or `--help` or `--version` printed what it shows (writing nothing).
- 1: the report was written, `--strict` was given, and it lists at least one problem.
- 2: it couldn't run (for `candidate`: a zip that is missing, a `.7z` or `.rar` with no 7-Zip, or not an archive; otherwise a bad or shortened option, no Python found by the launcher, no load order found, an output or
  log folder it can't write, an `--out` folder that holds a load order (the game's own, one the run reads, or a Mod
  Organizer 2 or Vortex profile's), or none of the three report files could be written). The `RESULT: CANNOT CHECK:` line
  says why and what to do.

## 9. The log

- `--verbose`: log lines (`HH:MM:SS [section] message`) on stderr.
- `--log <file>`: the same lines in that file, replaced on each run.
- A check that fails with an unexpected error is marked "failed" in the report, the other checks still run, and the
  log has the full error.
- The log holds the person's folder paths; tell them to read it before posting it anywhere.

## 10. Limits

- It never changes the game, Plugins.txt, Vortex or MO2. It writes only `--out`, the `--state` folder and the
  `--log` file. Applying a suggestion is the person's own step (HOW-TO-APPLY.txt).
- It never uploads anything and makes no network connections. It runs sf-mod-check only when one is found or given.
- It never ships or copies LOOT's masterlist; it reads the person's own copy.
- `sort` and `rules` never apply an order and never download a rules file. A plugin counts as a master when it has the
  master flag or an `.esm` or `.esl` name (esplugin 6.1.4, which libloot uses); light and medium never change a
  plugin's place. Vortex mod rules are only a tie-break. A rule that breaks the game's own rules is left out and the report
  says why: a caution for your own rules and picks, a note for community, LOOT and default-group rules, and a
  problem when the game's own rules can't all be met. A plain plugin that a master plugin needs counts as a master
  plugin: the game loads it just before that master plugin, and a master plugin listed below a master plugin that
  needs it loads just before that one too (libloadorder's hoisting, one level, which LOOT and Vortex use). The order
  check and the archives section judge the order the game loads, not the list's order. LOOT's regular-expression names are checked before use: a pattern over 256 characters, a
  back-reference, a `(?` form other than `(?:` and `(?i)`, a group followed by `*`, `+` or `{..}`, more than six
  choices in all (`*`, `+`, `?`, `{..}` and `|`) more than two open-ended repeats, or repeats whose choices multiply past a budget (each `?` and `|` weighs 2, `{n,m}` m-n+1, an open-ended repeat 260; product at most 1,000,000) is refused and its entry skipped (the log and `unsafe_patterns` count them; a repeat count over 260 is refused too, and regex entries past the limit are counted as `regex_entries_over_limit`).
- Our own rules files take exact plugin file names only: no regex, no wildcard (`( ) [ ] +` are plain name characters).
- Merged-patch checks need sf-mod-check 0.15.0 or newer. `candidate`'s record check needs sf-mod-check 0.8.0 or newer
  and, under MO2, sf-load-order started from MO2. Modlist Backup exports before 0.6.2 hold no mod rules, so the Vortex rules section only
  names who won; it says so. Install extension 0.6.2 or later for the rules.
- Record conflicts need sf-mod-check 0.8.0 or newer. Under MO2, sf-load-order passes `--mo2` and `--profile` to sf-mod-check 0.16.0
  or newer, which reads the MO2 folders itself; with an older one it sees the mods only when started from MO2, otherwise use `--conflicts`.
- `from-save` estimates the order of a save's three plugin lists together; a save holds no disabled plugins and no mod
  names, so "What you need" can name a plugin without naming its mod. It can't read a save version that sf-save-reader
  can't read.
- A suggested order with "estimate" in its score is based on partial data: the moved mods should be checked in game. Since 0.4.1 a move that rests on estimated costs is recommended only after one more `sf-mod-check conflict` run on the recommended order confirms it (`results.recommend.verified`, `score_checked`); with no check possible, or when the check finds the moves not worth it, only exactly known savings move a plugin, and a note says how many moves were left out.
- When the suggested order saves less than 10 points or 3% (whichever is more), the current order is kept.
- Don't use it while the game or the mod manager is changing the load order; run it after deploying.
- Off Windows, a Vortex mod id ending in a dot (`Mod9.`) doesn't match a staging folder copied from Windows (`Mod9`).
  Run it on Windows for such a folder.
