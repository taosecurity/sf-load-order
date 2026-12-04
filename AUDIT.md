# sf-load-order: audits

## Release review of 0.4.1 (2026-12-04)

- Code review (`/code-review high`) of the release diff, v0.4.0 to commit 7d819bb, in four rounds. Rounds 1 to 3 found 2, 2 and 1 blocking problems, five in all, and each was fixed with a test or a docs correction before the next round. Round 4 on 7d819bb was clean (0 blocking).
- The blocking fixes: the note that says the order was kept now names the order with its picks; a failed check's note points at its caution; record data made for another load order counts as "no check possible"; shown scores are the data's own; report.json keeps `cost_complete` and adds `checked`; with no check possible, a pair held back by its estimate says so; the README no longer says `--conflicts` runs nothing, and its Known limits say where `--log` is refused.
- Security review (`/security-review`) of the same diff, round 1 on 7d819bb: clean (0 findings). It checked the new `sf-mod-check conflict` run (an argument list with no shell; plugin names go only into the plugins file it reads), the paths of the new work files (fixed names in the run's own work folder), the new `--log` refusals, the escaping of new output that shows plugin names and paths, and the JSON loading of the check's data.
- Findings that don't block (edge cases and wording) were kept as next steps for a later version.
