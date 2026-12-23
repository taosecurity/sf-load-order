# sf-load-order: audits

## Release review of 0.5.4 (2026-12-22)

- Code review (`/code-review high`, Opus) of the release diff, public v0.5.3 to commit cb3b4c4, in six rounds. It also listed the problems it rated as older than this release or as small. The rounds had 10, 12, 9, 11, 11 and 5 findings, with 2, 1, 3, 2, 1 and 0 blocking, 9 in all. Each was fixed before the next round, and each fix in the code has a test that fails without it. Round 6 on cb3b4c4 was clean (0 blocking, 5 findings kept).
- Eight of the nine were about `candidate` and the archives it compares with under Mod Organizer 2 or Vortex, the main fix of this release. Round 1: it read a Creation's archive in the game's folders when a mod's copy takes its place. Round 2: it missed an archive in another mod's folder than its plugin, which 0.5.3 misses too. The other six were in what those fixes added: a hidden copy reported as a conflict, two about the build's older copy, one about another mod's files left out as if they were that older copy, and two sentences that were wrong (one in the README, one in a note of the report).
- The ninth was in the changelog: it promised more about LOOT rules with no Data folder than the fix does. It now says which rules are read as before.
- No blocking finding was in the code of the other four fixes.
- Security review (`/security-review`, Opus) of the same diff, round 1 on cb3b4c4: clean (0 findings). It read the code and ran nothing. It checked that the new refusal of a Vortex profile folder for `--out` only adds to the older refusals and comes before any order file or report is written, that the archive lookup in `candidate` only opens files that a folder listing returned (a plugin's name is never joined to a folder), that the new text is escaped in report.html, and that the programs the tool starts get no new arguments.
- Findings that don't block (edge cases and wording) were kept as ideas for a later version, or are named under Known limits in the README.
- Only docs changed after cb3b4c4: the date in CHANGELOG.md and this section.

## Release review of 0.5.3 (2026-12-22)

- Code review (`/code-review high`, Opus) of the release diff, public v0.5.2 to commit 582c164, in six rounds. It also listed the problems it rated as older than this release or as small. The rounds had 11, 12, 11, 8, 6 and 5 findings, with 6, 6, 2, 1, 1 and 0 blocking, 16 in all. Each was fixed, or its code was taken out, before the next round. Round 6 on 582c164 was clean (0 blocking, 5 findings kept).
- 15 of the 16 were in two groups of other fixes that this release first had too. One was about `candidate`, Creations under Mod Organizer 2, and advice on clashes (9 blocking, taken out after round 2). The other was about what the report says on unchanged copies of a Creation's records (6 blocking, taken out after round 4). Both groups work as in 0.5.2 again and wait for a later version.
- The last one was in the README, and 0.5.2 has it too: the `sort` example showed a report folder that its command doesn't use. It was fixed, and a test now compares each example's report folder with its own command.
- No blocking finding was in the fix that this release is about: the main run and `sort` refuse an `--out` folder that is a Mod Organizer 2 profile. It has four tests: three fail without the fix, and the fourth checks what must keep working.
- Security review (`/security-review`, Opus) of the same diff, round 1 on 582c164: clean (0 findings). It read the code and ran nothing. It checked that the new refusal comes before any file is written or removed in `--out`, that it only adds to the older refusals, that the exception for `candidate` can't be reached by the main run or `sort`, that `from-save` still refuses everything it refused before, and that a `--log` file named in a refused run still goes through the older checks.
- Findings that don't block (edge cases and wording) were kept as ideas for a later version.
- Only docs changed after 582c164: the date in CHANGELOG.md, "nothing is written there" in README.md and AGENTS.md (a `--log` file in another folder is written), and this section.

## Release review of 0.5.2 (2026-12-22)

- Code review (`/code-review high`, Opus) of the release diff, public v0.5.1 to commit 3bf155e, in six rounds. It also listed the problems it rated as older than this release or as small. The rounds had 13, 12, 11, 12, 13 and 9 findings, with 4, 2, 2, 2, 1 and 0 blocking, 11 in all. Each was fixed before the next round, and each fix in the code has a test that fails without it. Round 6 on 3bf155e was clean (0 blocking, 9 findings kept).
- One of the 11 hid a real loss: the merged-patch note left out a record when a mod's unchanged copy came from a Creation that the mod has as a master. The other ten were wrong or missing words. Six were in the report or in `candidate`: "both change" for a record that a mod or a build only copies (two), which change an unchanged copy can lose (three), and a mod manager's rules said to settle a file in the Creations folder (one). One was three sentences that didn't fit a count of 1. Three were in the docs: PRIVACY.md (two) and the README's report.json table (one).
- One more finding was fixed although it doesn't block: the advice for a clash whose patch is a Creation's BlueprintShips file that is off.
- Before the reviews, a run of the documented commands found one README example that no longer matched the tool's output. It was fixed.
- Security review (`/security-review`, Opus) of the same diff, round 1 on 3bf155e: clean (0 findings). It read the code and ran nothing. It checked the escaping of the new text in report.html, the new `from-save --out` refusal (it comes before any order file is written), the plugins that `from-save` now also finds in the Creations folder in Documents (names from the save are only looked up in the folder's listing), the folder names in `candidate`, and the programs the tool starts (their arguments didn't change).
- Findings that don't block (edge cases and wording) were kept as ideas for a later version.
- Only docs changed after 3bf155e: the date in CHANGELOG.md and this section.

## Release review of 0.5.1 (2026-12-22)

- Code review (`/code-review high`, Opus) of the release diff, public v0.5.0 to commit 70abb55, in five rounds. It also listed the problems it rated as older than this release or as small. Rounds 1 to 4 found 1, 2, 1 and 1 blocking problems, 5 in all. Each was fixed before the next round, with a test that fails without the fix. Round 5 on 70abb55 was clean (0 blocking, 9 findings kept).
- All five were in the merged-patch note and its lists, the part this release is about. Round 1: a record that two or more plugins lose was counted once for each of them. Round 2: the note said that quest objects "are dropped" from a location that only a Creation and a mod change, and report.html titled its list "Records", though it holds one line for each plugin that loses. Round 3: the note said that a mod changes a location's quest objects when it may only carry the older ones. Round 4: it said "one mod's" quest objects when the plugin that loses them can be an official file.
- Before the reviews, a run of every documented command found that `--mo2` with a relative folder stopped the run. That was fixed too, with a test.
- Security review (`/security-review`, Opus) of the same diff, round 1 on 70abb55: clean (0 findings). It checked the escaping of the note's new text and the renamed lists in report.html, the new report.json keys, and the `--mo2` change (profile and mod names are still checked before they are joined to a folder, the profile's own files are still refused as output, and sf-mod-check still gets an argument list with no shell).
- Findings that don't block (edge cases and wording) were kept as ideas for a later version.
- Only docs changed after 70abb55: the date in CHANGELOG.md and this section.

## Release review of 0.5.0 (2026-12-22)

- Code review (`/code-review high`, Opus) of the release diff, public v0.4.4 to commit 9e18175, in ten rounds. Rounds 1 to 7 found 4, 1, 2, 1, 2, 3 and 2 blocking problems, 15 in all. Each was fixed before the next round. One more finding was written down as a known limit in the README (what isn't checked about a Creation's BlueprintShips file). Round 8 on 3066091 was clean (0 blocking).
- After round 8, a test that failed on Linux was fixed (a test-only change, 2b3e1c1). Round 9 on 2b3e1c1 found 1 blocking problem: `candidate` could say that a build shares no changed records with the installed mods when it changes a record of an installed Creation. 0.4.4 has it too. It was fixed in 9e18175, with tests, which makes 16 blocking problems in all. Round 10 on 9e18175 was clean (0 blocking, 9 findings kept).
- Most of the blocking problems were in how Creations are read. A Creation that is off was compared as if it loads. An old Documents folder could be read, and so could the Creations folder when no Data folder was found, which gave false missing-master problems. Two different copies of an archive were read without a word. Started from MO2, a Creation that is only in Documents stopped four checks. `candidate` missed such a Creation's archives, called it missing, counted it as an error in the build, and left out the installed mods that need it.
- The others: `rules --json` could write over a load order file or the player's rules file, and `sort`'s note counted a move that a Vortex rule had made.
- From round 6 on, the review also listed the problems it rated as older than this release. Round 5 had left those out of its result, so they were read from its full record.
- Security review (`/security-review`, Opus) of the same diff, round 1 on 3066091: clean (0 findings). It checked the names used in paths (a plugin copied for `candidate`'s record check is always a file listed in the Creations folder), the new `--extra-data` and `--masters-dir` arguments (an argument list with no shell), the new `--out`, `--log` and `--json` refusals, the removal of folders that `from-save` made, and the escaping of new text in the report.
- Security review, round 2 on v0.4.4 to 9e18175: clean (0 findings).
- Findings that don't block (edge cases and wording) were kept as ideas for a later version.
- Only docs changed after 9e18175: this section.

## Release review of 0.4.4 (2026-12-18)

- `/code-review high` and `/security-review` ran as headless Opus sessions on the public range `v0.4.3..a33ec82`, three rounds each (receipts kept with the release job).
- Round 1: code review 1 important finding (wording): the 2026-11-18 game log shows each kind's slots, not how the kinds mix, so the changelog and code comment no longer say the log proves the order across kinds. Security review none.
- Round 2: code review 1 important finding (wording): record winners among official plugins still come from sf-mod-check's own order, so the changelog now says so. Security review none.
- Round 3: both clean (code review no findings, security review none), on the exact commit that ships.

## Release review of 0.4.3 (2026-12-10)

- `/code-review high` and `/security-review` ran as headless sessions on the public range `v0.4.2..221c784`, five rounds each (receipts in the Overnight-2026-12-11 review folder).
- Rounds 1 to 3 found important wording defects in the new `fixed_by` text and edge cases of the same change (an entry listing its own patch, a master-type patch against plain plugins); most sat in code the earlier rounds had added, so round 3 removed the own-patch special case and the trial logic and kept one plain sentence. Also fixed: stale 3.9 code (`parse_time`), a missing `python -m sf_load_order` version guard, the release job's Python version, AGENTS.md naming sf-save-reader 0.2.0, one set of timing figures.
- Round 5: code review 3 findings, none blocking (one pre-existing own-patch case, two wording nits on hoisted and dropped patches); security review none. Both clean. Those findings stay as next steps.
- Not changed: a Vortex profile that isn't deployed leaves mod headers unread, so the game-order verdict then goes by file extension.

## Release review of 0.4.2 (2026-12-10)

- Code review (`/code-review high`, Opus) of the release diff, public v0.4.1 to commit 239374f, in three rounds. Round 1 found 1 blocking problem on 9b8f9ed (a Creation's BlueprintShips file was left out of the order), fixed in 4520c80 with a test. Round 2 found 1 blocking problem on 4520c80 (Creations kept in `My Games\Starfield\Data` were reported as missing), fixed in 239374f with a test. Round 3 on 239374f was clean (0 blocking). One CHANGELOG-only commit (fd7beea) then made the `--out` and `rules --json` refusal wording exact.
- Security review (`/security-review`, Opus) of the same diff, round 1 on fd7beea: clean (0 findings).
- Findings that don't block (edge cases and wording) were kept as next steps for a later version (private NOTES.md "0.4.2", Steps 7 to 10).

## Release review of 0.4.1 (2026-12-04)

- Code review (`/code-review high`) of the release diff, v0.4.0 to commit 7d819bb, in four rounds. Rounds 1 to 3 found 2, 2 and 1 blocking problems, five in all, and each was fixed with a test or a docs correction before the next round. Round 4 on 7d819bb was clean (0 blocking).
- The blocking fixes: the note that says the order was kept now names the order with its picks; a failed check's note points at its caution; record data made for another load order counts as "no check possible"; shown scores are the data's own; report.json keeps `cost_complete` and adds `checked`; with no check possible, a pair held back by its estimate says so; the README no longer says `--conflicts` runs nothing, and its Known limits say where `--log` is refused.
- Security review (`/security-review`) of the same diff, round 1 on 7d819bb: clean (0 findings). It checked the new `sf-mod-check conflict` run (an argument list with no shell; plugin names go only into the plugins file it reads), the paths of the new work files (fixed names in the run's own work folder), the new `--log` refusals, the escaping of new output that shows plugin names and paths, and the JSON loading of the check's data.
- Findings that don't block (edge cases and wording) were kept as next steps for a later version.
