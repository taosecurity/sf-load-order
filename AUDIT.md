# sf-load-order: audits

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
