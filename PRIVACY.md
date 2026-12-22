# Privacy

sf-load-order runs on your own computer, offline. It collects no data and sends nothing anywhere.

## What it does not do

- It makes no network connections.
- It has no telemetry, analytics, crash reporting or update checks.
- It uploads nothing. The report (report.html) holds three links: the project page
  (https://github.com/taosecurity/sf-load-order), its issues page
  (https://github.com/taosecurity/sf-load-order/issues) and sf-mod-check's page
  (https://github.com/taosecurity/sf-mod-check). The tool never fetches any of them; they open only if you click
  one.
- It never changes the game, Plugins.txt, Vortex or Mod Organizer 2. Applying a suggested order is your own step.

## What it reads

- The load order you point it at: the game's `%LOCALAPPDATA%\Starfield\Plugins.txt`, an MO2 instance's
  `ModOrganizer.ini` and profile files, or a Vortex Load Order export and Vortex's staging folder.
- The game's Data folder: plugin headers and records, archive (.ba2) indexes and the archived files it compares,
  loose files, and Vortex's deployment record (`vortex.deployment.*.json`) when there is one.
- The Creations folder `Documents\My Games\Starfield\Data`, when it exists: the same kinds of files as in the Data
  folder. `StarfieldCustom.ini` in `Documents\My Games\Starfield` (or the MO2 profile's own copy).
- To find your Documents folder: its location from the Windows registry, or, when it isn't there, the
  `USERPROFILE` and `OneDrive` environment variables.
- To find the Data folder without `--data`: Steam's location from the Windows registry, Steam's
  `libraryfolders.vdf`, and whether `<drive>:\XboxGames\Starfield\Content\Data` and each drive's `.GamingRoot`
  exist.
- LOOT's masterlist and userlist on your PC, and any `--clashes`, `--accept`, `--picks`, `--loot-order` or
  `--conflicts` file you give. Your rules file (`sf-load-order-rules.json`), when there is one.
- With `candidate`: the build zips you name.
- With `match-saves` and `from-save`: the saves you name (read by sf-save-reader, below) and the load order files in the
  `--orders` folders: Plugins.txt copies, Vortex load order files, and the Plugins.txt inside sf-log-collector zips.
  `from-save --data` also reads the names and headers of the plugins in the Data folder and in the Creations folder.
- With `keep`: the Plugins.txt and the Vortex load order file it copies, and the newest copies in the `--orders` folder.

## What it runs

- sf-mod-check, only when it is found on PATH or given with `--sf-mod-check`, and not when you pass `--conflicts`
  or `--depth light`. sf-mod-check is a separate program with its own privacy notes; it also works offline. When a
  plugin was read from the Creations folder, sf-mod-check is given that folder too.
- sf-save-reader, only for `match-saves` and `from-save`, when it is found on PATH or given with `--sf-save-reader`. It
  is a separate program too, and gets the path of each save.

## What it writes

- The report folder (`--out`, default `sf-load-order-report`): the reports, the files to apply, and sf-mod-check's
  input and output in `work\`.
- The snapshot and cache in the state folder (`--state`, default `%LOCALAPPDATA%\sf-load-order`). `--no-state`
  writes nothing there.
- With `from-save`: its files in its own `--out` folder (default `sf-load-order-from-save`). With `keep`: the dated
  copies in the `--orders` folder.
- Your rules file and a backup of it, only when you run `rules accept`.
- The log file, only when you give `--log`, and the JSON file you name with `rules ... --json`.

Nothing else.

## What the output contains

The reports and the log show your plugin and mod names and the paths of the folders read, which include your
Windows user name, your Steam library and your mod manager folders. The snapshot holds plugin names, kinds, sizes and
dates. Read a report or log before you post it.

## Downloading it

Downloading sf-load-order from GitHub is covered by GitHub's own
[privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement). Its
author receives only the public download counts GitHub shows.

## Questions

Open an issue at https://github.com/taosecurity/sf-load-order/issues.
