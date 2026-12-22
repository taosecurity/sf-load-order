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
  `ModOrganizer.ini`, profile files and mod folders, or a Vortex load order file and Vortex's staging folder.
- With `--vortex-profile` (`from-save` has it too): the settings file of Vortex's Modlist Backup extension
  (`%APPDATA%\Vortex\modlist-backup-auto-export.json`), which names its export folder, and the profile's modlist,
  load order and plugins exports there or in `--vortex-exports`. The main run compares them with the game's
  Plugins.txt. With `--vortex-modlist`: that modlist export.
- The game's Data folder: plugin headers and records, archive (.ba2) indexes and the archived files it compares,
  loose files, and Vortex's deployment record (`vortex.deployment.*.json`) when there is one.
- The Creations folder `Documents\My Games\Starfield\Data`, when it exists: the same kinds of files as in the Data
  folder. `StarfieldCustom.ini` in `Documents\My Games\Starfield` (or the MO2 profile's own copy).
- To find your Documents folder: its location from the Windows registry, or, when it isn't there, the
  `USERPROFILE` and `OneDrive` environment variables.
- To find the Data folder without `--data`: Steam's location from the Windows registry, Steam's
  `libraryfolders.vdf`, and whether `<drive>:\XboxGames\Starfield\Content\Data` and each drive's `.GamingRoot`
  exist.
- LOOT's masterlist and userlist on your PC, and any `--clashes`, `--accept`, `--picks`, `--loot-order`,
  `--conflicts` or `--community-rules` file you give. Your rules file (`sf-load-order-rules.json`), when there is one.
- The `patch-sources.json` files that `sf-mod-check patch` writes: those beside your enabled plugins, in the Data folder
  or in an enabled mod's folder, and what you give with `--patch-sources`.
- With `candidate`: the builds you name (`.zip`, `.7z` or `.rar`).
- With `match-saves` and `from-save`: the saves you name (read by sf-save-reader, below) and the load order files in the
  `--orders` folders: Plugins.txt copies, Vortex load order files, and the Plugins.txt inside sf-log-collector zips.
  `from-save --data` also reads the names and headers of the plugins in the Data folder and in the Creations folder.
- With `keep`: the Plugins.txt and the Vortex load order file it copies, and the newest copies in the `--orders` folder.

## What it runs

- sf-mod-check, only when it is found on PATH or given with `--sf-mod-check`, and not at `--depth light`. With
  `--conflicts` it isn't run to compare the records of your current order, but it can still run to check a recommended
  order, a merged patch or, at `--depth heavy`, each plugin. sf-mod-check is a separate program with its own privacy
  notes; it also works offline. When a plugin was read from the Creations folder, sf-mod-check is given that folder too.
- 7-Zip (`7z.exe`), only when `candidate` is given a `.7z` or `.rar`, and only when it is installed.
- Windows' own `taskkill.exe`, only when needed to stop an sf-mod-check run that takes too long.
- sf-save-reader, only for `match-saves` and `from-save`, when it is found on PATH or given with `--sf-save-reader`. It
  is a separate program too, and gets the path of each save.

## What it writes

- The report folder (`--out`, default `sf-load-order-report`): the reports, the files to apply, and in `work\`
  sf-mod-check's input and output and the copies `candidate` makes of a build's files and of plugins in the Creations
  folder.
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
