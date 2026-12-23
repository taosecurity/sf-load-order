# Changelog

## 0.5.4 (not dated yet)

Six fixes for things 0.5.3 gets wrong: `candidate` under Mod Organizer 2 or Vortex misses the archives of Creations and those in another mod's folder than their plugin, the advice for some `pick-one` clashes can't be followed, and the three smaller ones below. No command or option is new. See Behavior changes, and "If you used an older version" if you ever gave `--out` a Mod Organizer 2 or Vortex profile's folder.

### Example

A made-up load order where ArmorColors.esm has Armor.esm as a master, and your own clash entry says that only one of them should win:

    > .\sf-load-order.cmd --plugins-txt Plugins.txt --data Data --clashes clashes.json --depth light --no-state
    sf-load-order 0.5.4 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 0 problem(s), 1 caution(s), 1 note(s) (report: sf-load-order-report\report.txt)

From report.txt:

    1. [Caution] Known clash (pick-one): Armor.esm + ArmorColors.esm. Both change one armor.
    Fix: Of these, the game can load only ArmorColors.esm last, because of the plugins' masters and kinds (official,
    master or plain plugin). Load ArmorColors.esm last to have its version. To have the version of Armor.esm, disable
    the ones of these that load after it.

0.5.3 said to load the one you want last, or to keep only one of them enabled.

### Behavior changes

- With Mod Organizer 2 or Vortex, `candidate` also compares the build with the archives of the enabled plugins that no enabled mod ships, such as Creations, and with an archive in one mod's folder that loads with another mod's plugin. So it can report conflicts that 0.5.3 didn't. With Mod Organizer 2, the build is compared with the one copy of each archive that the game gets: the copy of the mod with the highest priority, else the one in the game's folders.
- `candidate` also leaves out, as the build's older copy, a mod that has no plugin and holds an archive that loads with one of the build's plugins. The note that names the mods left out says so.
- The main run and `sort` refuse an `--out` folder that is one of Vortex's Starfield profile folders (a folder `starfield\profiles\<id>` inside Vortex's own folder that holds `plugins.txt` or `loadorder.txt`), with exit 2, and they write nothing there. So does `from-save` when the folder holds a `plugins.txt`, unless `--format vortex`. `candidate` isn't affected.
- In report.txt and report.html, the list "Lost changes only a merged patch can keep" is now "Lost changes a merged patch can keep".

### Fixes

- 0.5.2 and 0.5.3 `candidate`, given `--mo2`, don't compare the build with the archives of Creations in the Data folder or in the Creations folder in Documents, and say nothing about it. 0.4.4, 0.5.0 and 0.5.1 miss the ones in the Data folder too. 0.5.3 does the same with a Vortex load order file or profile, and misses a plugin put into Data by hand too. Loose files in those two folders still aren't compared.
- With Mod Organizer 2 or Vortex, 0.5.3 `candidate` also misses an archive that sits in another mod's folder than the plugin that loads it (a mod with only `ShipPack - Textures.ba2`, say, beside the mod that has ShipPack.esm), and counts that mod as checked. With Mod Organizer 2, it also compares the build with a mod's archive that another mod's copy hides, and misses a Creation's archives in the game's folders when a mod holds only the Creation's plugin (a cleaned copy, say).
- For a `pick-one` clash, 0.5.3 says to load the one you want last, or to keep only one of them enabled, even when the game can't do that, such as when one of them is a master of another. It now names the ones that can load last: "Of these, the game can load only B.esm last, because of the plugins' masters and kinds (official, master or plain plugin). Load B.esm last to have its version. To have the version of A.esm, disable the ones of these that load after it." 0.5.1 and 0.5.2 give the old advice for a master pair too.
- 0.5.3 says "No load order keeps every change" when a change that is left is only lost to an unchanged copy of the game's record, which a different order keeps, and report.txt says "only a merged patch".
- With no Data folder found, 0.5.3 reads a LOOT rule about an official file or a Creation as if that file weren't installed, and can report a missing master that you have. Conditions with `active()`, name patterns, and rules about a Creation's `BlueprintShips-` file are still read as they were.
- 0.5.3's main run and `sort` replace the `plugins.txt` that Vortex keeps in a profile's folder when `--out` names that folder, and a `sort` that finds a loop of masters removes `plugins.txt` and `loadorder.txt`. When the order comes from Mod Organizer 2, they replace `loadorder.txt` too. `from-save` replaces `plugins.txt`. By Vortex's source code, Vortex copies these files back to the game when you switch to that profile.

### If you used an older version

The 0.5.3 entry below names only 0.5.2 for the Mod Organizer 2 profile fault. 0.3.3, 0.4.4, 0.5.0, 0.5.1 and 0.5.2 were run, and all of them replace a profile's `plugins.txt` when `--out` names its folder (main run and `sort`, order from another source). When the order comes from another Mod Organizer 2 instance, they replace its `loadorder.txt` too, in a normal run and not only for a loop of masters. If you ran one of these versions with `--out` set to a Mod Organizer 2 profile's folder, check that profile's `plugins.txt` and `loadorder.txt`.

The same five versions and 0.5.3 do the same to one of Vortex's Starfield profile folders. If you ran one of these six versions with `--out` set to such a folder, check the profile's load order in Vortex.

## 0.5.3 (2026-12-22)

A fix for one thing 0.5.2 gets wrong: the main run and `sort` can replace a Mod Organizer 2 profile's order files. No command or option is new. See Behavior changes.

### Example

A made-up run that names a Mod Organizer 2 profile's folder for `--out`, with the order read from another file:

    > .\sf-load-order.cmd --plugins-txt Plugins.txt --data Data --depth light --no-state --out profile
    RESULT: CANNOT CHECK: can't use profile for --out: that folder is a Mod Organizer 2 profile (its modlist.txt is there), and this run would replace or remove the profile's order files. Fix: give --out a new folder such as sf-load-order-report.

0.5.2 ran, and replaced the profile's `plugins.txt`.

### Behavior changes

- The main run and `sort` refuse an `--out` folder that is a Mod Organizer 2 profile (one that holds `modlist.txt` and `plugins.txt` or `loadorder.txt`), with exit 2, whatever the load order source, and they write nothing there. A report folder from an earlier run still works, and `candidate` isn't affected, since it writes no order files.

### Fixes

- 0.5.2's main run and `sort` replace the `plugins.txt` of a Mod Organizer 2 profile when `--out` names its folder and the order comes from another source (`--plugins-txt`, no source option, a Vortex file or another MO2 instance). A `sort` that finds a loop of masters removes `plugins.txt` and `loadorder.txt` there.

## 0.5.2 (2026-12-22)

Fixes for things 0.5.1 gets wrong: reports about a Creation that is off or a change that isn't lost, advice nobody can follow, a run that replaces a Mod Organizer 2 profile's plugins.txt, and a few wrong words. No command or option is new. See Behavior changes.

### Example

A made-up load order with a mod, a Creation, the Creation's BlueprintShips file and a patch for the mod, plus your own clash entry that names the patch as `fixed_by`:

    > .\sf-load-order.cmd --plugins-txt Plugins.txt --data Data --clashes clashes.json --depth light --no-state
    sf-load-order 0.5.2 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 0 problem(s), 1 caution(s), 1 note(s) (report: sf-load-order-report\report.txt)

From report.txt:

    1. [Caution] Known clash (caution): BlueprintShips-SFBGS901.esm + ShipMod.esm. Both change one ship. The patch
    ShipPatch.esm is enabled but the game doesn't load it after all of them.
    Fix: No load order fixes this: the game loads BlueprintShips-SFBGS901.esm after every mod, so ShipPatch.esm can't
    load after it. Look for a version of the clashing mod made for it, or disable one of the clashing plugins.

0.5.1 ended it with "Make sure ShipPatch.esm loads after BlueprintShips-SFBGS901.esm + ShipMod.esm in the game's load order", which no order can do.

### Behavior changes

- `from-save --out` refuses a Mod Organizer 2 profile's folder (one that holds `plugins.txt` and `modlist.txt`), with exit 2, unless `--format vortex`. 0.5.1 replaced the profile's `plugins.txt`.

### Fixes

Creations in the record report:

- 0.5.1 gives no caution when a Creation was turned on or off since a `--conflicts` file was made. A caution now names the Creations that are on one side only, and moves that rest on an estimated saving are held back.
- 0.5.1 counts a record that a mod only carries unchanged as lost, even when the Creation loads later. The merged-patch note now leaves it out then, unless the mod has another mod or a Creation as a master: the copy can hold that master's change, and the report says when it can be lost. Elsewhere the report says that the mod "carries an unchanged copy". The records summary says "records a mod also has" (was "also changes").
- 0.5.1 can say that a mod and a Creation "both change" a record that the mod only copies, such as the cell it places an object in. The report and `candidate` now say that the mod "includes" a record the Creation changes. For an installed mod, `candidate` says that the build and the mod "both include" the records (was "This build changes ... also changes"). sf-mod-check doesn't tell whether such a copy of a cell, a worldspace, a dialogue topic or a quest that holds dialogue is unchanged, so the record stays in the merged-patch note.

Advice:

- With no Data folder found, 0.5.1 can report official masters as missing and say to install them. It no longer does.
- For a clash with a BlueprintShips file, 0.5.1 asks for an order the game can't give (see the example).
- When a clashing plugin needs the patch through another master, or needs a patch that is off, 0.5.1 asks to load the patch after it. The report now says that no load order fixes it.
- 0.5.1's `from-save` lists a Creation that is in the Creations folder in Documents as not installed, and leaves its masters out of the estimate.

Words and report.json:

- 0.5.1 can rate a Creation "neutral" when a mod has one of its records. It is now "neutral here".
- The archive of a turned-off Creation's BlueprintShips file now names the Creation.
- `candidate` with a plain Plugins.txt names the folder a loose file is in. 0.5.1 said "the Data folder (loose) (loose)", for files in the Creations folder in Documents too. It also no longer says that the mod manager's rules settle a differing file in the Creations folder, since a mod manager doesn't deploy there. In report.json, `data.mod` of such a finding is now "the Data folder" or "the Creations folder in Documents".
- A `settled_if_current` plugin whose name the game drops is no longer called "not enabled".
- Sentences about a count of 1 are grammatical ("1 plugin loads").
- New report.json keys, with none removed or renamed: `carried` on each record of the merged-patch note, `carried_from_game` on each one that is carried, and `records_total` on that note, since `records` holds the first 100.
- PRIVACY.md now also names the other files the tool reads and writes, sf-save-reader, 7-Zip and `taskkill.exe`, and it no longer says that sf-mod-check never runs with `--conflicts`. The README's "Loose files" part is correct about a plain Plugins.txt.

## 0.5.1 (2026-12-22)

Three fixes. 0.5.0 could say that a Bethesda Creation "loses to" a mod when both change a record, even when the Creation loads later and wins. 0.4.4 says it too, for a Creation in the game's Data folder. Only the words were wrong: no plugin was ever moved because of them. The second fix counts a record once when two or more plugins lose it. The third lets `--mo2` take a relative folder.

### Example

A made-up load order with one mod and one Creation that both change one record, with the Creation loading last. The paths are shortened:

    > .\sf-load-order.cmd --plugins-txt Plugins.txt --data Data --sf-mod-check sf-mod-check.exe --no-state
    sf-load-order 0.5.1 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 0 problem(s), 1 caution(s), 2 note(s) (report: sf-load-order-report\report.txt)

From report.txt:

    2. [Note] No load order keeps every change: 1 record(s) still lose changes under the recommended order. A merged
    patch would keep both sides' changes. The most important: Global MadeUpWord (Data: the Creation SFBGS901.esm and
    Other.esm both change it, so see which one loads later).

0.5.0 ended that note with "Global MadeUpWord (Data: SFBGS901.esm loses to Other.esm)", although SFBGS901.esm loads later and wins.

### Fixes

- The merged-patch note ("No load order keeps every change") and the report's two lists of lost changes no longer call either side the loser when a mod and a Creation change one record. They say that both change it, and to see which one loads later. The note also counted a location that only a Creation and a mod change among those whose quest objects and NPCs "are dropped". It now counts such a location apart, because the Creation may load later and keep them. Where they are dropped, the note now says "one plugin's" objects. It said "one mod's", but they are often an official file's.
- The records summary counted such changes as "official change(s) undone". It now counts them apart, as a Creation's changes to records a mod also changes.
- A record that two or more plugins lose counts once. sf-mod-check lists it once for each plugin that loses it, and the merged-patch note, its "location(s)" count and the "Suggested order" part counted those entries as records, so the numbers were too high (on one real order it said 21 records where there are 14). The merged-patch note now names each record once, with every plugin it concerns. In report.json, that note's `count` and `results.recommend.remaining` are the number of records now; the note's `records` list still has one item for each plugin that loses.
- Three lists in the report have new names, because they hold one line for each plugin that loses a change: "Lost changes only a merged patch can keep" (was "Records only a merged patch can fix"), "Lost change entries" (was "Lost records"), and the list under the merged-patch note in report.html, which is now called "Lost change entries" too (was "Records"). The one that was "Lost records" leaves out the navmesh info map, which is never a lost change, so its count matches the summary's.
- New report.json keys, with none removed or renamed: `creation` on each record of the merged-patch note, and `creation_shared` in the records section and its results.
- `--mo2` with a relative folder works, as in the README's `candidate` example. Before, `--mo2 mo2` looked for the profile in `mo2\mo2\profiles` and the run stopped with "CANNOT CHECK: no MO2 profile folder". 0.5.0 has this bug, and so do 0.4.4, 0.4.0 and 0.3.2 (other versions weren't tried). With those, give `--mo2` the full path.
- The README says that two Creations that change the same record are not reported.

## 0.5.0 (2026-12-22)

### What's new

Creations are read properly, and wrong clash and patch answers are fixed. No command or option was removed or renamed, the exit codes are the same, and no report.json key was removed or renamed. See Behavior changes before you compare a report with an older one.

- **The Creations folder in Documents is read.** The game keeps the Creations from its Creations menu in `Documents\My Games\Starfield\Data`. When that folder exists, its plugins, masters, archives and loose files are now read after the game's Data folder, the report names the folder and the plugins read from it, and sf-mod-check gets it too. It isn't read when the game's Data folder isn't found. A plugin in both folders is named with both, since which copy the game loads isn't proven. So is an archive whose two copies differ.
- **A Creation's archives are checked like a mod's.** Every `SFBGSxxx - *.ba2` counted as the game's own, so a Creation's archive with a name the game never loads, or one no enabled plugin loads, was never reported.
- **`sort` and `rules propose` rely only on exact savings** (see Behavior changes).

### Example

A made-up load order with one mod and one Creation that is only in the Documents folder, where both ship the same script. The paths are shortened:

    > .\sf-load-order.cmd --plugins-txt Plugins.txt --data Data --depth light --no-state
    sf-load-order 0.5.0 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 0 problem(s), 1 caution(s), 2 note(s) (report: ...\report.txt)

From report.txt:

    1. [Caution] MyMod.esm and SFBGS021.esm both ship 1 file(s) in their archives (1 scripts; 1 differ). SFBGS021.esm
       loads later, so its copies are used and MyMod.esm's never show up in the game.
    2. [Note] 1 plugin(s) were read from ...\Documents\My Games\Starfield\Data, where the game keeps the Creations you
       get from its Creations menu: SFBGS021.esm.

0.4.4 found nothing to caution about here, and said it doesn't read that folder.

### Fixes

- A known clash whose `fixed_by` patch is one of the clashing plugins can now be settled: the patch has to load after the others, not after itself.
- A known clash's fix text says when no load order can put the patch last, names the master plugins that make the game load it early, and says to rename a patch whose name the game drops from Plugins.txt.
- `sort` and `rules propose` no longer make a patch-after rule for a patch that loads with the master plugins and a plain plugin it could never follow. One note per patch says so (report.json finding kind `patch-never-after`, and `not_proposed` in `rules propose --json`).
- A Vortex profile that isn't deployed: a patch is judged by the plugin headers in the staging folders, not by the file extension.
- A deployed Vortex profile is no longer taken for another one because of a disabled Creation's `BlueprintShips-` file in Data.
- Recommended moves: a move with an exactly known saving no longer flips a pair whose cost is only estimated when no check is possible. A check that finds the moves not worth it keeps the ones with an exactly known saving. The no-check note counts only the moves held back.
- Recommended moves: after a confirmed check, the merged-patch list comes from the check's data. LOOT's order is also scored on that data, and the report says when a score is an estimate (report.json `recommend.vs_loot.estimate`). The moves are now also checked when sf-mod-check's own run left a plugin out; only a `--conflicts` file made for another load order rules the check out.
- Record conflicts: when a mod and a Creation change the same records, the report no longer says that "official files always load first" and that moving the mod won't help. A Creation has its own place in your order, so it gets a finding of its own: sf-mod-check compares every Creation as if it loads before all mods, and the one that loads later in your order wins.
- Record conflicts: a Creation that is turned off is no longer compared as if it loads. sf-mod-check loads every `SFBGS` and `SFTA` file it finds unless it is told that the file is off, and now it is told.
- `rules ... --json` also refuses to write over your default rules file (also before `accept` has made it) and any file named like a load order file: the game's Plugins.txt, an MO2 profile's files, a Vortex export or a copy that `keep` wrote.
- Started from MO2, an enabled Creation that is only in the Creations folder in Documents no longer stops the merged-patch check, the check of the recommended moves, `--depth heavy` and `candidate`'s record check. They said that MO2 hides a mod, and to start sf-load-order from MO2.
- `candidate`: the record check also reads the enabled Creations that are only in the Creations folder in Documents. Without them, sf-mod-check left out every installed mod that needs one, and the report could say that the build shares no records with the installed mods, or ask you to install a Creation you have.
- `candidate`: a build that changes a record of an installed Creation (an `SFBGS` or `SFTA` name) gets a finding for it. 0.4.4 and earlier left out every Creation, and could say that "the build's plugins share no changed records with the installed mods" when they did. The finding names no winner: the one that loads later in your order wins. Creations now count in that note's number of mod plugins, and each entry of report.json `candidate.records.mods` gains `creation`.
- `candidate --depth heavy`: a build's master that is only in the Creations folder in Documents is found. It counted as an error in the build.
- The `--out` check goes on past a file it can't compare, and reads MO2's `profiles_directory`.
- A refused `--out` is recorded in the `--log` file, unless the log is inside the refused folder.
- `from-save --log` removes the folders it made when making `--out` stopped part way.
- For a Vortex profile that looks undeployed, the fix also says that an old export looks the same, and to export again.

### Behavior changes

- `sort`, `rules propose` and `rules explain` make only moves whose saving is known exactly. sf-mod-check's conflict data has had only estimates so far, so in 0.5.0 they make no move for a record conflict. (A Vortex rule can still ask for such a move, as before.) One note counts the moves held back (report.json `sort.estimated_moves`, `estimated_moves` in `rules propose --json`); a run without `sort` checks them.
- When the Documents folder exists, a report can have findings it didn't have before, and a plugin found there counts as a Creation whatever its name, so its `BlueprintShips-` file loads last. report.json gains `load_order.documents`.
- `StarfieldCustom.ini` is looked for only in the Documents folder Windows shows for your account, as the Creations folder is. `%USERPROFILE%\Documents` and `%OneDrive%\Documents` are tried only when Windows names none, because an old copy there isn't the one the game reads.
- The note for a Creation that isn't in the Data folder now says that no Creations folder was found, or that the plugin isn't in it either.
- For a Vortex profile that isn't deployed, `kind` and `masters` in report.json are filled for every plugin whose file is found (they were `null`).
- `from-save --out` refuses the game's Plugins.txt folder when it would write plugins.txt there.
- `--log` inside an `--orders` folder is refused only for `.txt`, `.json` and `.zip` names.

## 0.4.4 (2026-12-18)

### What's new

A one-fix release. No command or option was removed or renamed, the exit codes are the same, and no report.json key was removed or renamed.

- **Bethesda's own plugins are now in the order SFSearch 2.6.3 uses, which matches the game's load slots.** The order is Starfield.esm, Constellation.esm, OldMars.esm, ShatteredSpace.esm, SFBGS00D.esm, SFBGS050.esm, SFBGS003.esm, SFBGS004.esm, SFBGS006.esm, SFBGS007.esm, SFBGS008.esm and SFBGS047.esm (the plugins in your Plugins.txt come after them, and the BlueprintShips files last). Earlier versions put SFBGS00D.esm and SFBGS050.esm after SFBGS003.esm to SFBGS047.esm.

### How it was checked

- The order is the list SFSearch 2.6.3 uses. A game log written by an SFSE plugin in the running game on 2026-11-18 matches it kind by kind: full plugins 00 Starfield, 01 ShatteredSpace, 02 SFBGS00D, 03 SFBGS050; medium plugins FD00 SFBGS003, FD01 SFBGS006; light plugins FE000 SFBGS004, FE001 SFBGS007, FE002 SFBGS008, FE003 SFBGS047. The order inside each kind was already right in 0.4.3, so no slot changes. The log shows the slots of each kind, not how the three kinds mix, so the order across kinds is not shown by the log alone.
- What changes is the order across kinds: the order that `report.json` and `report.html` list the official plugins in, and the place an official plugin gets in `from-save`'s estimate and in the rules graph. The plugins.txt and HOW-TO-APPLY.txt the tool writes don't change, because they leave out the official plugins. Which official file wins a record that two of them change comes from sf-mod-check's conflict report, not from this list, so those winners keep following sf-mod-check until it uses the same order (sf-mod-check 0.35.0 and older do not).
- Not proven: that the game picks the winner of a record by this one list, or the order of the kinds against each other (SFBGS00D and SFBGS050 before SFBGS003 and the rest). The slots follow the list, so it is the likely rule, but no record test has confirmed it.
- A rerun on a real Plugins.txt (169 plugins, `--depth medium`, sf-mod-check 0.35.0) for both `check` and `sort`: the only difference is the order of the official plugins in report.json and report.html. Every finding, count, move and the written plugins.txt are the same.

### Example

The official plugins of that load order, from `report.json` (`load_order.plugins`), before and after:

    0.4.3: Starfield, ShatteredSpace, SFBGS003, SFBGS004, SFBGS006, SFBGS007, SFBGS008, SFBGS00D, SFBGS047, SFBGS050
    0.4.4: Starfield, ShatteredSpace, SFBGS00D, SFBGS050, SFBGS003, SFBGS004, SFBGS006, SFBGS007, SFBGS008, SFBGS047

## 0.4.3 (2026-12-10)

### What's new

A small release. No command or option was removed or renamed, the exit codes are the same, and no report.json key was removed or renamed.

- **`from-save` and `match-saves` are much faster and lighter on big saves.** They now ask sf-save-reader for the header and plugin list only (`dump --json --no-records`, sf-save-reader 0.2.0 or newer) instead of every change record. The plugin list they read is the same. On a 46 MB late-game save, reading it took 15.4 seconds and 4.1 GB (the reader) plus 2.2 GB (this tool) before, and 0.3 seconds and 0.2 GB after. An older sf-save-reader still works, but reads everything as before.
- **Python 3.11 or newer is needed.** Python 3.9 and 3.10 are past end of life. The README, AGENTS.md and the launchers say so, and the tests now run on 3.11 and 3.14.

### Fixes

- A known clash's `fixed_by` patch is judged by where the game loads it, not by its place in the list, so a master-type patch listed after two plain plugins (which the game loads before them) is no longer called settled. The finding then says the game doesn't load the patch after them, and its fix adds that no list order helps when the patch is a master plugin and a clashing plugin is a plain one.
- Running `python -m sf_load_order` on Python older than 3.11 now stops with the same clear message as the launchers.
- `--vortex-loadorder`'s help and the README now say it also reads Vortex's own Load Order Export file (the one with `entries`).
- The patches module text no longer says a plugin seen for the first time is judged against the previous snapshot.

### Example

The version line, from a copy that runs on Python 3.11 or newer:

    > .\sf-load-order.cmd --version
    sf-load-order 0.4.3 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order

## 0.4.2 (2026-12-10)

### What's new

A fix-up release for 0.4.1. No command or option was removed or renamed, the exit codes are the same, and no report.json key was removed or renamed.

- **Bethesda Creations are no longer left out of `from-save`'s plugins.txt.** Only the 12 files in the game's own Data folder (the base game and the DLC) count as official now; every other `SFBGS` file is a Creation that the game lists in `Plugins.txt` like a mod. A real save lost 11 of them from the written plugins.txt before. An enabled Creation's `BlueprintShips-` file still loads last, with the official ones. The main check keeps a Creation that isn't in the game's Data folder in its place and gives one note: the game keeps the Creations from its Creations menu in `Documents\My Games\Starfield\Data`, which this tool doesn't read, so their files aren't checked. A game update that adds an official master needs a new release of this tool (see Known limits).
- **Vortex's own Load Order Export is read.** The file that Vortex's Load Order page writes (a JSON object with `version`, `loadOrderId` and `entries`) is accepted by `--vortex-loadorder` and in an `--orders` folder, and `vortex-loadorder-recommended.json` keeps that shape. The README explains the Load Order page's **Load Order...** menu: Import sets the order and which plugins are on, and skips a plugin that isn't installed without a message.

### Fixes

- `from-save` tells you that without `--data` the game may move a plugin whose master loads later, and the README says where saves are kept. The main `--help` now lists `from-save`, `match-saves` and `keep`.
- The "No check possible" text names a fix for each reason a check couldn't run; a check run that fails with an OS error is reported as a failed run; a flipped pair whose cost is only estimated is marked "estimated score"; `from-save --log` can't write into an `--orders` folder; `match-saves` prints file names safely.
- The main check's `--out` refuses a folder where it would overwrite a load order file it reads (the game's `Plugins.txt`, an MO2 profile's files in `<MO2>\profiles` or a file named on the command line), and `rules --json` refuses a file named on the command line as an input; a YAML file with a bad anchor gives a YamlError message instead of a traceback.
- Known limits now name three cases left as they are: LOOT conditions with `..\` paths, memory use on a damaged `.ba2`, and the size of a `candidate` zip.

### Example

A made-up save that holds the Creation `SFBGS021.esm` (not one of the game's own files) and two mods. 0.4.1 left `SFBGS021.esm` out of plugins.txt; 0.4.2 keeps it, and the report adds the warning about `--data`:

    > .\sf-load-order.cmd from-save saves\Quicksave0.sfs --orders "C:\Example\orders" --out out
    4 plugins in the save (4 full, 0 medium, 0 light).
    How sure each place is:
      official  1
      exact     3
    What you need:
      SFBGS021.esm: not checked
      ExampleBase.esm: not checked
      ExampleQuests.esm: not checked
    RESULT: 4 plugins ordered, 0 unsure (out: out)

The plugins.txt then lists `*SFBGS021.esm`, `*ExampleBase.esm` and `*ExampleQuests.esm`.

## 0.4.1 (2026-12-04)

### What's new

A fix-up release for 0.4.0. No command or option was removed or renamed, the exit codes are the same, and no report.json key was removed or renamed. report.json gains `recommend.verified` and `recommend.score_checked` in the results summary.

- **The recommended order no longer flips back and forth.** When no order keeps every record, each check used to recommend moves that the next check undid, because a flipped pair's cost was known only in part. Now a recommendation that rests on such estimated costs is checked first: sf-load-order runs `sf-mod-check conflict` once on the recommended order (about 2 more minutes on a 150-plugin order), and the moves stand only when the exact score is lower by at least the near-tie threshold. Otherwise your order is kept, and a note gives both exact scores. When no check is possible (for example with a `--conflicts` file made for another load order), only exactly known savings move a plugin, a note says how many possible moves were left out, and a failed check run adds a caution with its reason. A re-check of an applied recommendation no longer leads back to the order you had. `sort` is unchanged.
- **`--log` can't empty your saved copies.** It is refused anywhere inside an `--orders` folder and for any file named like a copy that `keep` wrote.
- **Shorter, clearer reports.** Skipped order files are grouped by reason (a Vortex export folder gave 165 notes, now 3); `match-saves` names the first 5 plugins in the save only and in the file only; `from-save` calls places marked `sort` or `guessed` "unsure" (report.json keys are unchanged); `--quiet` still prints the note for an `--orders` folder that doesn't exist.
- **`from-save` without `--data`** now takes `.esm` and `.esl` files (and plugins the save loads before one) as master plugins, and keeps an official plugin that isn't in the tool's own list in the save's order.
- **A merged patch that sf-mod-check reports as inactive** (exit 2, `patch-off`) is shown as not enabled.

### Example

A made-up load order where `ExampleCrew.esm` and `ExampleCompanion.esm` change the same companion records, so no order keeps every change. On this order, 0.4.0 recommended loading `ExampleCompanion.esm` after `ExampleCrew.esm` on an estimated saving, and the check after that recommended moving it back. 0.4.1 runs sf-mod-check on the moved order first. The move would save only 3 points, under the near-tie threshold of 10, so the "Suggested order" part of report.txt keeps your order:

    Loss score (lower is better): your current order (LOOT's if you just sorted) 60, recommended 60.
    The moves an estimate suggested were checked with sf-mod-check on the moved order (loss score 57) and weren't
    worth it, so they were left out.
    The suggested order is the same as your current order, so there is nothing to change.
      * Pairs kept in their current order: 1.
          - ExampleCompanion.esm loses to ExampleCrew.esm (checked with sf-mod-check on the recommended order: they
            would save 3, under the near-tie threshold of 10 (loss score 60 now, 57 after the moves; lower is better))

When the checked move does clear the threshold, the report says "The recommended score was checked: sf-mod-check ran on the recommended order.", and a check after you apply it keeps the new order.

## 0.4.0 (2026-11-29)

### What's new

Three new commands, for a player who has a save but has lost the load order that went with it. No existing option was removed or renamed, the exit codes of the existing commands are the same, and no report.json key was added, removed or renamed. The new commands need [sf-save-reader](https://github.com/taosecurity/sf-save-reader/releases), which reads the save for them. They only read: they write to the folders you name.

- **`match-saves`** ranks your saved order files against your saves. For each save it lists the best matches with a set % (the share of plugins in common, the game's own and `BlueprintShips-` files left out; the text gives the counts in the save only and in the file only, and `--json` names them) and an order % (the share of shared plugin pairs in the same order, counted inside each of the save's three lists). It takes a `.sfs` file or a folder searched with its subfolders, `--top N`, `--json` and `--csv`. A save it can't read is listed with the reason and doesn't stop the run.
- **`from-save`** makes a `plugins.txt` and/or a Vortex load order file (`--format plugins-txt|vortex|both`) from one save, in `sf-load-order-from-save` unless `--out` says otherwise. The save keeps its three lists (full, medium, light) in order, but not how they mix; that is estimated, with each order file in `--orders` casting a vote and the plugins' masters from `--data` as rules. The report marks how sure each place is and ends with **What you need**: each plugin installed, a Creation (with its name, to get from the game's Creations menu) or not found; with `--vortex-profile` it names the Vortex mod that holds each plugin not found in Data, and says when that mod isn't enabled in the profile. `--json` writes the same facts to `from-save.json`.
- **`keep`** saves a dated copy of the live `Plugins.txt` (and, with `--vortex-loadorder`, a Vortex load order file) into a folder, as `plugins-YYYYMMDD-HHMMSS.txt` and `vortex-loadorder-YYYYMMDD-HHMMSS.json`. Run it before each play session and the other two commands have your own history to work from. It skips a copy that equals the newest one, never overwrites or deletes, and makes the folder if it is missing.
- **Order files are read from folders each run**: `Plugins.txt` copies, Vortex load order `.json` files, and sf-log-collector zips (only `appdata\Plugins.txt` inside is read, with a size limit, and nothing is unpacked to disk). There is no database or cache.
- **A walk-through for a player with only these tools** is in the README ("Working from a save"), and new lines in "Known limits" say what a save can't tell.

### Example

`match-saves` over one made-up save and three made-up order files kept on three days, on a PC set to UTC-5 (the stamp in a file's name is local time; the output shows UTC):

    > .\sf-load-order.cmd match-saves saves --orders "C:\Example\orders"
    Save saves\Quicksave0.sfs
      Player Example Pilot, level 12, saved 2026-03-03T01:15:00Z; 4 plugins besides the game's own
      best match: C:\Example\orders\plugins-20260302-190000.txt
          set 100.0%, order 100.0% (plugins-txt, 2026-03-03T00:00:00Z); 4 shared, 0 in the save only, 0 in the file only
      #2: C:\Example\orders\plugins-20260301-181500.txt
          set 75.0%, order 100.0% (plugins-txt, 2026-03-01T23:15:00Z); 3 shared, 1 in the save only, 0 in the file only
      #3: C:\Example\orders\plugins-20260303-090000.txt
          set 50.0%, order 100.0% (plugins-txt, 2026-03-03T14:00:00Z, after the save); 2 shared, 2 in the save only, 0 in the file only

    RESULT: 1 save(s) matched against 3 order file(s)

The file made on 2026-03-02 at 19:00 local time holds the plugins the save has, so it is the best match. The file of 2026-03-03 is later than the save, so it is marked "after the save".

## 0.3.4 (2026-11-27)

### What's new

A fix-up release for 0.3.3. No option was removed or renamed, the exit codes are the same, and no report.json key was removed or renamed. report.json gains one key: `hoisted_by` in the data of a "loads before its master" problem (the master plugin that makes the game load the plugin early).

- **A master plugin that another master plugin needs is no longer reported when it is listed below it.** The game loads it just before the first master plugin in the list that needs it (the rule LOOT and Vortex use), so a list such as `ExampleQuestsPatch.esm`, `ExampleQuests.esm`, with the patch needing `ExampleQuests.esm`, is fine in game. 0.3.3 called it a problem with a move that changed nothing.
- **Every "loads before its master" fix is checked before it is given.** The tool tries the move it suggests against the game's rules. When moving the plugin down doesn't help, it suggests moving the master up above the master plugin that makes the game load the plugin early, or, when the master is itself loaded early for another master plugin, moving that master plugin up. When no order helps (a plain plugin that a master plugin needs, whose own master is a plain plugin no master plugin needs), the problem says so and names the master plugin to disable or the author to ask.
- **The archives section picks each file's winner in the order the game loads the plugins.** A plain plugin listed above a master plugin loads after it, so its archived files win. 0.3.3 used the list's order there and could name the wrong winner. When the loser loads with the master plugins and the winner doesn't, the fix says the list's order can't change it.
- **Clearer reasons.** A plain plugin that the game loads with the master plugins is no longer called "a master plugin" in `sort`, `rules explain` and the recommended order; the reason names the master plugin that needs it. A recommended move for a master the game already loads first gives the "lists it where the game loads it" reason instead of "it must load after its master".
- **`--depth heavy` shows its progress.** The cleaning check runs sf-mod-check once per plugin and can take many minutes. It now prints one line per plugin on stderr (`[records] sf-mod-check check 3/40: ExampleQuests.esm`), so a long run doesn't look hung. Stdout still holds only the RESULT line, and `--quiet` turns the lines off.
- **Clearer cautions.** The caution about record data made for another load order tells you to leave out `--conflicts` only when you gave that file; after a run where sf-mod-check ran in this run, it says what to do instead. The caution about plugins sf-mod-check loaded from an MO2 profile names only the ones the game drops. The skip text for an sf-mod-check older than 0.16.0 under MO2 now also offers `--conflicts`.
- **report.html lists the game's load order.** The folded list "The order the game loads" now shows the order the game really uses (master plugins first), not the order of your list.
- **`--log` refuses the wrong file.** A `--log` path that is an input file named on the command line, a load order file name (`Plugins.txt`, `loadorder.txt`, `modlist.txt` or a Vortex export), a plugin or archive name, a stream name or a link now stops with exit 2 and a message that names `--log`, instead of writing over the file.
- **Master names in a plugin's header are escaped when printed**, so a damaged or hostile header can't put control characters, line breaks or text-reversing (bidi) characters in the report or terminal. Joiners, soft hyphens and direction marks, which real names use, are kept, so such a master still matches its plugin.
- **The Vortex route in the README starts with the Plugins.txt that Vortex writes when it deploys.** The Modlist Backup extension stays the option for `--vortex-loadorder` and `--vortex-profile`. The old text told you to click an Export button on Vortex's Load Order page, which could not be confirmed, so the claim is gone from the README, AGENTS.md, `--help` and the error messages.
- **A "Known limits" section in the README** lists what is known and left as it is.
- **Five shared test sets** now run in the tests (output paths, damaged input files, damaged plugins, terminal text, paths and programs). The cases that are left as known limits are in `tests/shared/ADOPTION.json`.

### Example

The `sort` run of the README on its made-up load order. `ExampleQuestsPatch.esm` is listed above its master `ExampleQuests.esm`; 0.3.3 counted that as a problem, but the game loads `ExampleQuests.esm` first, so the run now has no problem. The sort still lists the master first.

    > .\sf-load-order.cmd sort --plugins-txt Plugins.txt --data Data --depth light --no-state --no-loot --rules my-rules.json
    sf-load-order 0.3.4 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 0 problem(s), 1 caution(s), 1 note(s) (report: out\report.txt)

The "Sorted order" part of the report:

    Sorting moves 2 plugins; the order wasn't rated (no record-conflict data).
    Moves (2):
       1. Load ExampleArmor.esm after ExampleLights.esm. Why: Your rule (my-rules.json, entry 1) says
          ExampleArmorRetexture.esm loads after ExampleArmor.esm.
       2. Load ExampleQuests.esm after ExampleArmorRetexture.esm. Why: ExampleQuestsPatch.esm has ExampleQuests.esm as a
          master.
    Rules not met (1):
       1. Your rule (my-rules.json, entry 2) says ExampleQuests.esm loads after ExampleQuestsPatch.esm, but
          ExampleQuestsPatch.esm has ExampleQuests.esm as a master. The rule wasn't used.

## 0.3.3 (2026-11-27)

### What's new

A fix-up release for 0.3.2. No option was removed or renamed, the exit codes are the same, and report.json has no new keys.

- **A mod's own plugin order no longer overrides the game's master rules.** When a mod lists a patch above its master, the recommended order now puts the master first and still applies your picks. The mod's other plugins keep their order wherever the game's rules allow. Before, that mod got no recommendation and its picks were judged against an order the game never uses.
- **The recommended order never puts a master plugin (an .esm, .esl or a plugin with the master flag) below a plain one.** The game loads master plugins first whatever the list says, so such a move never changed anything. A move made only for that rule says the game loads the plugin there anyway.
- **The order check judges the order the game really loads.** A plain plugin listed above its master plugin is no longer reported as "loads before its master". A plain plugin that a master plugin needs counts as loading just before that master plugin, as the game loads it (the rule LOOT and Vortex use), so it is never reported either, and `sort` no longer calls it a game rule it can't keep. The recommended order, its loss scores and its caution about archived files whose winner changes use the same game order.
- **Programs are found only on PATH, or at a path you give.** `sf-mod-check`, `7z` and `taskkill` were looked up in a way that could find a file of that name in the folder you started the tool from. Now the tool walks PATH itself, skips empty, `.` and relative entries, and never looks in the current folder. A path given with `--sf-mod-check` or a full path still works as before. `taskkill` runs from `%SystemRoot%\System32`, and so does `cmd.exe` (used for a `.cmd` wrapper) when the `ComSpec` setting is missing. With `--verbose` the log says which program path was used.

### Example

The same made-up `sort` run as 0.3.2's; only the version in the byline differs.

    > .\sf-load-order.cmd sort --plugins-txt Plugins.txt --data Data --depth light --no-state --no-loot --rules my-rules.json
    sf-load-order 0.3.3 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 1 problem(s), 1 caution(s), 1 note(s) (report: out\report.txt)

The "Sorted order" part of the report:

    Sorting moves 2 plugins; the order wasn't rated (no record-conflict data).
    Moves (2):
       1. Load ExampleArmor.esm after ExampleLights.esm. Why: Your rule (my-rules.json, entry 1) says
          ExampleArmorRetexture.esm loads after ExampleArmor.esm.
       2. Load ExampleQuests.esm after ExampleArmorRetexture.esm. Why: ExampleQuestsPatch.esm has ExampleQuests.esm as a
          master.
    Rules not met (1):
       1. Your rule (my-rules.json, entry 2) says ExampleQuests.esm loads after ExampleQuestsPatch.esm, but
          ExampleQuestsPatch.esm has ExampleQuests.esm as a master. The rule wasn't used.

### Second example: the order check

A made-up Data folder holds `ExampleBase.esm` (a master plugin) and `ExamplePatch.esp` (a plain plugin that has `ExampleBase.esm` as a master). Plugins.txt lists the patch first:

    ExamplePatch.esp
    ExampleBase.esm

Run on it:

    > .\sf-load-order.cmd --plugins-txt Plugins.txt --data Data --depth light --no-state

0.3.2 ended with `RESULT: 1 problem(s), 0 caution(s), 1 note(s)` and the top finding

    1. [Problem] ExamplePatch.esp loads before its master ExampleBase.esm.
       Fix: Move ExamplePatch.esp below ExampleBase.esm in the load order.

0.3.3 ends with `RESULT: 0 problem(s), 0 caution(s), 1 note(s)`: the game loads the master plugin first anyway, so the order is fine.

### How it works

The recommend step ranks its ordering rules the way `sort` does: master edges first, then master plugins before plain ones, then each mod's own plugin order (an edge that contradicts those is dropped). The order check reads the list in the game's real order. Program lookup is one small PATH walk shared by the sf-mod-check and 7-Zip lookups.

## 0.3.2 (2026-11-25)

### What's new

A small release. No option was removed or renamed, the exit codes are the same, and report.json has one new key, `load_order.mo2_instance` (the MO2 instance folder, or `null` when sf-mod-check can't be given it on this system).

- **MO2 record check without `--conflicts`.** With `--mo2`, mods outside the Data folder and sf-mod-check 0.16.0 or newer, the record check runs `sf-mod-check conflict --mo2 <instance folder> --profile <profile> --data <Data>`, so sf-mod-check reads MO2's mod folders itself. Before, plugins kept in MO2's mod folders made the check skip unless you started sf-load-order from MO2 or passed `--conflicts` by hand. Started from MO2 (every plugin in Data), the check works as in 0.3.1. With an older sf-mod-check the check still skips, and the message says why and to update it. sf-mod-check builds the load order from the profile itself, so it may load a plugin that doesn't load in the game (a name the game drops); then the record check skips with a caution naming those plugins. `--depth heavy`'s per-plugin `sf-mod-check check` and the merged-patch check still need sf-load-order started from MO2, and `candidate` is unchanged (still start it from MO2).
- **A `ModOrganizer.ini` copied from Windows works on Linux.** Folder settings such as `mod_directory=..\\MO2\\mods` are split at the backslashes on Linux, where 0.3.1 read them as one odd folder name. sf-mod-check doesn't do that, so on Linux such an instance isn't handed to it with `--mo2`, and the record check works as in 0.3.1.

### Example

The same made-up `sort` run as 0.3.1's; only the version in the byline differs. (The MO2 change shows in the log: with `--verbose`, a run under MO2 logs the `sf-mod-check conflict --mo2 <instance folder> --profile <profile>` command line it starts.)

    > .\sf-load-order.cmd sort --plugins-txt Plugins.txt --data Data --depth light --no-state --no-loot --rules my-rules.json
    sf-load-order 0.3.2 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 1 problem(s), 1 caution(s), 1 note(s) (report: out\report.txt)

The "Sorted order" part of the report:

    Sorting moves 2 plugins; the order wasn't rated (no record-conflict data).
    Moves (2):
       1. Load ExampleArmor.esm after ExampleLights.esm. Why: Your rule (my-rules.json, entry 1) says
          ExampleArmorRetexture.esm loads after ExampleArmor.esm.
       2. Load ExampleQuests.esm after ExampleArmorRetexture.esm. Why: ExampleQuestsPatch.esm has ExampleQuests.esm as a
          master.
    Rules not met (1):
       1. Your rule (my-rules.json, entry 2) says ExampleQuests.esm loads after ExampleQuestsPatch.esm, but
          ExampleQuestsPatch.esm has ExampleQuests.esm as a master. The rule wasn't used.

### How it works

Nothing changed in the design: under MO2 the record check hands the instance folder and profile to sf-mod-check instead of a written Plugins.txt, and a folder value from an ini is read with backslashes as separators on every system.

## 0.3.1 (2026-11-25)

### What's new

A fix-up release for 0.3.0. No option was removed or renamed, the exit codes are the same, and report.json only gained keys. A normal run (no `sort`, no `rules`) writes the same order files and report as 0.3.0.

- **`sort` keeps what the climb found.** The restarts of the record-conflict climb start from the best order so far, and Vortex's tie-break trials start from the climbed order, so a sort moves only the plugins a rule needs moved.
- **Clearer reasons in "Sorted order".** A move says "your pick" only when the plugin lands right after the plugin you picked; a user rule's move is no longer credited to "master plugins first"; a crashed sort section says "No order was sorted" and its status. A pick that names a plugin that isn't enabled gets a caution.
- **"Rules used, by source" counts rules, not edges**: one per written entry (picks, rules files, LOOT) and one per pair for the game, mods and patch targets. On a real load order the LOOT masterlist's 15 became 5.
- **`rules`**: `list`, `explain` and `propose` print the cautions for a bad `--picks` or `--clashes` entry (JSON key `cautions`). `rules accept` can't reuse an id that a skipped entry holds, and a rules file is hashed once per run.
- **LOOT**: a regex repeat count over 260 (`a{99999999999}`) is refused instead of raising an error; an unsafe "after" item is counted once per entry; entries past the regex limit are counted apart (report.json clashes `loot` part, `regex_entries_over_limit`, only when above 0, and a `rules list` line); entry names starting with `<` are dropped. Default-group placements that cross the master plugins are dropped with one log line.
- **MO2**: a missing `mod_directory`, `profiles_directory` or `overwrite_directory` in `ModOrganizer.ini` means `mods`, `profiles` and `overwrite` under `base_directory` (or under the instance folder when there is none), as MO2 does. 0.3.0 looked in the instance folder only.
- **Smaller**: JSON nested too deep in a merged-patch manifest is treated as a file that can't be read; each plugin's header is read once.

### Example

The same made-up `sort` run as 0.3.0's; only the version in the byline differs.

    > .\sf-load-order.cmd sort --plugins-txt Plugins.txt --data Data --depth light --no-state --no-loot --rules my-rules.json
    sf-load-order 0.3.1 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 1 problem(s), 1 caution(s), 1 note(s) (report: out\report.txt)

The "Sorted order" part of the report:

    Sorting moves 2 plugins; the order wasn't rated (no record-conflict data).
    Moves (2):
       1. Load ExampleArmor.esm after ExampleLights.esm. Why: Your rule (my-rules.json, entry 1) says
          ExampleArmorRetexture.esm loads after ExampleArmor.esm.
       2. Load ExampleQuests.esm after ExampleArmorRetexture.esm. Why: ExampleQuestsPatch.esm has ExampleQuests.esm as a
          master.
    Rules not met (1):
       1. Your rule (my-rules.json, entry 2) says ExampleQuests.esm loads after ExampleQuestsPatch.esm, but
          ExampleQuestsPatch.esm has ExampleQuests.esm as a master. The rule wasn't used.

### How it works

Nothing changed in the design: rules become edges in one graph, strongest first, and the order is the topological order closest to yours. The climb's restarts and the Vortex trials now start from the best order found so far, instead of from the order the graph first gave.

### Options

No option was added, removed or renamed. `rules list`, `explain` and `propose` print more cautions, and `--json` has them under `cautions`.

### Not yet

- Everything listed under 0.3.0's "Not yet" still holds: no community rules file, LOOT `req` and `inc` entries stay in the known-clashes section, and `sort` doesn't apply the order.
- `--mo2` isn't passed on to sf-mod-check yet.

## 0.3.0 (2026-11-25)

### What's new

`sf-load-order sort` builds a whole, valid load order from your enabled plugins without LOOT, and `sf-load-order rules` manages the ordering rules it uses. No option, section or report.json key was renamed or removed; keys were added. A normal run (no `sort`, no `rules`) writes the same files as 0.2.3.

- **`sort`**: reads the same load order options as a normal run, runs every check of a normal run, and builds the order from the game's own rules (masters, master plugins first, a mod's own plugin order), your picks, your rules file, the patches' targets, an optional community rules file and, when found, LOOT's userlist and masterlist (`after` rules; groups only with `--loot-groups`). It starts from your current order and moves as few plugins as it can, and every move names the rule behind it. It writes `plugins.txt`, `loadorder.txt` (MO2), the Vortex import file, `HOW-TO-APPLY.txt` (which now opens with the number of plugins moved and "back up your current order first"), `rules-proposed.json` and the report, and never applies an order.
- **A rule that can't be met is never dropped silently.** Each rule left out (it contradicts the game's rules, or a stronger rule) is listed under "Rules not met" with the rule that beat it. A plugin's `requires` and `incompatible` entries are checked and reported. A loop among the plugins' own masters is a problem, and then no order files are written (an earlier run's order files in the output folder are removed).
- **`rules`**: `list` (every rule, active or not, with `--derived` for the game's own rules), `explain PLUGIN` (why a plugin is where it is), `check` (the rules files; exit 0, 1 or 2), `propose` (`rules-proposed.json` without the order files; its record-conflict choices need `--conflicts`; `--kind patch` proposes each patch's targets from `--clashes`) and `accept` (copies proposals into your rules file, with a `.bak` copy of the old file; the only command that writes outside `--out`).
- **The rules file** `sf-load-order-rules.json` (schema 1): exact plugin names only (no regex, no wildcard; `( ) [ ] +` are plain name characters), `after`, `before`, `requires`, `incompatible`, `group`, a `note` and `evidence` with the plugins' hashes. It lives in the state folder or is given with `--rules`. A rule whose pinned hashes no longer match is still applied, with one caution that lists the stale rules. `examples\sf-load-order-rules.example.json` is a sample.
- **Which plugins are masters** (it settles an open question): a plugin is a master when it has the master flag or its name ends in `.esm` or `.esl` (source: esplugin 6.1.4, which libloot uses); the light and medium flags never change a plugin's place.
- **A safety check on LOOT's regular-expression names and conditions**: a pattern over 256 characters, a back-reference, a `(?` form other than `(?:` and `(?i)` (look-behinds, inline flags, named groups), a group followed by `*`, `+` or `{..}` (`(a+)+`, `(ab)+`), more than six choices in all (`*`, `+`, `?`, `{..}` and `|` together) or more than two open-ended repeats (`.*.*.*\.esm`; `{n,m}` with m over 10 counts as one), or repeats whose choices multiply past a budget (`[a-z]*[a-z]*` followed by four `[a-z]{0,10}`), is refused and its entry skipped (the log says how many, and the clashes `loot` part counts them as `unsafe_patterns` only when above 0), and a masterlist over 20 MB isn't read. This covers the 0.2.x LOOT code too. The three regex names in the Starfield masterlist of 2026-11-24 pass.
- report.json: a top-level `sort` key on a `sort` run only, and `load_order.plugins[].master`. report.txt and report.html get a "Sorted order" part on a `sort` run, in place of "Suggested order".
- Tested with sf-mod-check 0.17.0: its `conflicts.json` has every key this tool reads, and a `sort` run at `--depth medium` on a 161-plugin load order rated the order. The minimum versions stay 0.8.0 (record data) and 0.15.0 (patch manifests).

### Example

A real `sort` run on a made-up load order (five mod plugins and the official ones; `ExampleQuestsPatch.esm` is listed before its master, and the rules file puts `ExampleArmorRetexture.esm` after `ExampleArmor.esm`). Its second rule, that `ExampleQuests.esm` loads after its own patch, can't be met:

    > .\sf-load-order.cmd sort --plugins-txt Plugins.txt --data Data --depth light --no-state --no-loot --rules my-rules.json
    sf-load-order 0.3.0 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 1 problem(s), 1 caution(s), 1 note(s) (report: out\report.txt)

The "Sorted order" part of the report:

    Sorting moves 2 plugins; the order wasn't rated (no record-conflict data).
    Moves (2):
       1. Load ExampleArmor.esm after ExampleLights.esm. Why: Your rule (my-rules.json, entry 1) says
          ExampleArmorRetexture.esm loads after ExampleArmor.esm.
       2. Load ExampleQuests.esm after ExampleArmorRetexture.esm. Why: ExampleQuestsPatch.esm has ExampleQuests.esm as a
          master.
    Rules not met (1):
       1. Your rule (my-rules.json, entry 2) says ExampleQuests.esm loads after ExampleQuestsPatch.esm, but
          ExampleQuestsPatch.esm has ExampleQuests.esm as a master. The rule wasn't used.

### How it works

The game's rules, your picks and rules, the patches' targets, the community file and LOOT's `after` rules become edges in one graph of the plugins, added strongest first. An edge that would close a loop with stronger ones is rejected and reported. The order is the graph's topological order that is closest to your current one (a plugin moves only when an edge forces it), then the record-conflict climb of the main run chooses between the plugins the graph leaves open, and Vortex's mod rules break the last ties. `sort` and the main run share the climb, so the main run's suggested order is unchanged. A test sorts 1,000 plugins with thousands of rules in a few seconds.

### Options

- `sort` takes every load order, check and output option of the main run, plus `--rules FILE`, `--no-rules`, `--community-rules FILE`, `--tie-break {current,name}`, `--no-loot` and `--loot-groups`.
- Every `rules` command takes `--rules`, `--no-rules`, `--community-rules`, `--state`, `--json FILE`, `--verbose` and `--log`. `list`, `explain` and `propose` also take the LOOT options, the load order options and sort's `--picks`, `--tie-break`, `--conflicts`, `--clashes` and `--patch-sources`; `list` takes `--derived`; `propose` takes `--kind {choice,patch,all}` and `--out`. `check` takes the load order options but not the LOOT options. `accept PROPOSED.json` takes `--id` or `--all` and no load order options.
- A missing default rules file is fine; a missing file given with `--rules` or `--community-rules` is exit 2.

### Not yet

- There is no community rules file yet, and the tool never downloads one: it reads only a local `--community-rules` file.
- LOOT userlist `req` and `inc` entries stay in the known-clashes section; they aren't part of `sort`'s own requires and incompatible checks.
- `sort` doesn't apply the order, and it doesn't use LOOT's metadata beyond `after` rules and (with `--loot-groups`) groups.

### Docs

- README sections "Sorting a load order (`sort`)" and "Your own ordering rules", the new options, the report.json keys and a Traps entry on the regex check; AGENTS.md commands for `sort` and `rules`, run by `tests\run_agents.py`. `tests\test_doc_examples.py` checks the `sort` Example against a real run.

## 0.2.3 (2026-11-24)

### What's new

`candidate` now checks the records a new build shares with the installed mods, not only its files. No option or report.json key was renamed or removed; new keys were added.

- At `--depth medium` (the default) and `heavy`, `candidate` runs `sf-mod-check conflict` with the installed copy of the build left out and the build's plugins in its place, so installed patches built on it still load after it, or loading last, where a new mod lands, when no copy is installed (each part after the build's plugins it masters). A build plugin that sf-mod-check couldn't load, such as one whose master isn't installed, gets a caution naming that master instead of a "no shared records" note. The build's plugins are read from a copy in `<out>\work\candidate\extra` (`--extra-data`), and the run checks records only (`--no-assets`), since the file comparison already covers the build's files.
- For each installed mod whose records the build also changes, one finding says how many records, and how many of them have fields a conflict patch can forward (Forwardable) or fields both mods changed (Choice), and which side wins them (the build, or an installed mod that still loads after it, such as a plain .esp after the build's .esm). That is a caution; a mod whose shared records differ in nothing that matters (No effect) gets a note. Up to five records are named as examples. Bethesda's records that the build overrides, and the navmesh info map, aren't reported.
- When the check can't run, one caution says why and names the fix: sf-mod-check not found or older than 0.8.0, no Data folder, a Vortex profile that isn't deployed, or an MO2 source run from outside MO2 (sf-mod-check then can't see MO2's mods). A run that fails is one caution with sf-mod-check's RESULT line. At `--depth light` a note says the record check didn't run.
- `candidate` takes `--max-memory <GB>`, passed to `sf-mod-check conflict`.
- report.json: `candidate.records` (null at `--depth light`) with `status` (`done`, `skipped` or `failed`), `why`, `program`, `exit`, `result_line`, `file`, `shared_records` and `mods` (each with `mod`, `plugin`, `records`, `forwardable`, `choice`, `no_effect`, `build_wins`, `build_loses` and `examples`) and `not_loaded` (the build plugins sf-mod-check didn't load). The findings have kind `shared-records`.
- `candidate` reads `.7z` and `.rar` builds through 7-Zip's `7z.exe` (found on PATH or in Program Files\7-Zip). Python stays standard library only; without 7-Zip the run stops with exit 2 and names the fix. A member path that is absolute or holds `..` stops the run. report.json: each `candidate.zips[]` entry has `format` (`zip`, `7z` or `rar`).
- A load order whose `StarfieldCustom.ini` has `sTestFile` lines gets one caution: the game (and MO2) load those files and skip Plugins.txt, so the reported order may not be what the game loads. The INI is found in Windows's own Documents folder, even when that folder is moved to another drive. For an MO2 profile that uses local INIs, the profile's own copy is read.
- HOW-TO-APPLY.txt for a plain Plugins.txt now has a part for players who use only the game's Creations menu, and the README explains it.
- For an MO2 source with official plugins MO2 2.5.2 doesn't pin (Shattered Space, Terran Armada and so on), one caution and one HOW-TO-APPLY step say to check they are still ticked in MO2's Plugins tab.
- When every merged-patch manifest found is from the old patch_sources.py, the `patches` list in report.json has one `cannot check` entry per manifest instead of being empty.
- A failed `--clashes` file now reads "couldn't be used" in the report, not "was failed".
- README: the line about who writes Plugins.txt is exact for MO2, and a Traps entry says MO2's view also holds the real `Documents\My Games\Starfield\Data` folder, which this tool doesn't read.

### Behavior change

- At `--depth medium` a `candidate` run now takes as long as one `sf-mod-check conflict` run (about 2 minutes on a 150-plugin load order), not seconds. `--depth light` keeps the old speed and compares file names only.
- A `candidate` run without sf-mod-check, or under MO2 started from outside MO2, now has one more caution, saying the record check didn't run.

### Example

The `candidate` Example from the README, rebuilt from its made-up files. Its second caution says the record check didn't run, because sf-mod-check can't see MO2's mods unless sf-load-order is started from MO2:

    > .\sf-load-order.cmd candidate ShipMod-0.3.0.zip --mo2 mo2 --data game\Data --no-state --out out
    sf-load-order 0.2.3 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 0 problem(s), 2 caution(s), 1 note(s) (report: out\report.txt)

### Docs

- `tests\test_doc_examples.py` checks the `candidate` Example in the README and in the newest CHANGELOG entry only; older entries show what their release printed.

## 0.2.2 (2026-11-23)

### What's new

This release makes the check of a Vortex profile that isn't deployed, and `candidate` over an older copy of the build, simpler and clearer, and gives a note for old patch manifests. No option or report.json key was renamed or removed.

### Behavior change

- When `--vortex-profile` names a profile that Data doesn't hold (Vortex has another profile deployed), every check that reads the profile's plugin, archive or loose files is skipped: load order and masters, patches, archives, loose files, Vortex mod rules, record conflicts and the suggested order. Before, some of these read the profile's staging copies and others gave weaker findings; now only the dropped-name and known-clash checks run.
- One caution says so and names the fix: deploy the profile in Vortex and run again, or pass `--data` with a folder that holds this profile's files.
- In report.json the skipped sections are `{"status": "skipped", "why": ...}`, so their `results` entries and `outputs.vortex_json` are absent, and the top-level `rules` and `recommended` are `null`. The mod plugins' `kind` and `masters` are `null`, since their headers aren't read. `patches` stays `{"not_checked": why}`.
- `candidate` with a plain Plugins.txt and the build's older copy installed no longer compares Data's loose files, which can't be told apart from that copy's. One caution (kind `data-unsorted`, with `replaced`) says so and names the fix: use `--mo2` or `--vortex-profile`, or remove the older copy. Before, each such file was a caution of kind `data-old`; that kind is gone. Archives are still compared plugin by plugin.

### Example

A made-up profile `Example-Profile` while Data holds another one (here a Data folder with `ModA.esm` and `ModB.esp`, and an export of `Example-Profile` with `ModA.esm` and `ModC.esm`):

    > python sf-load-order.py --vortex-profile Example-Profile --vortex-exports exports --data game\Data --vortex-staging staging --no-state --out out
    sf-load-order 0.2.2 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 0 problem(s), 1 caution(s), 0 note(s) (report: out\report.txt)

In `out\report.json`, the `order` section reads:

    "order": {"status": "skipped", "why": "Data holds another profile, not Example-Profile (deploy Example-Profile in Vortex and run again)"}

The caution's fix reads: "Deploy the profile Example-Profile in Vortex and run again, or pass --data with a folder that holds this profile's files."

### Fixes

- A manifest from the old `patch_sources.py` passed with `--patch-sources` was skipped with no finding. Now one note in the Patches section names each such file, with the fix "rebuild the patch with sf-mod-check 0.15.0 or later", and report.json's finding has `data.old_manifests`. An old file named directly, or an old `patch-sources.json` found by itself beside a patch, gets this note in place of the caution "it isn't a patch-sources.json".
- For a Vortex profile that isn't deployed, the note "N mod(s) Vortex deployed aren't in the load order export ..., so they were added from Vortex's deployment record" named the deployed profile's mods as if they were this profile's. That note is no longer given for such a profile; the caution already counts those mods as ones the profile doesn't enable.
- A `--patch-sources` file that doesn't exist was counted as a manifest found in the note that sf-mod-check wasn't found. Now it gets its own caution, "the file wasn't found", whether or not sf-mod-check is installed, and it is no longer listed in report.json's `patches`.
- The exit-code tables in the README and AGENTS.md now say that `--help` and `--version` exit 0.

## 0.2.1 (2026-11-23)

This release fixes the docs. It changes no behavior, option or report.json key.

### Example

The `candidate` Example below is the one from 0.2.0 with its RESULT line corrected: it ends in "1 note(s)", because the note that names the older copy left out is counted. The same run, rebuilt from the made-up files:

    > .\sf-load-order.cmd candidate ShipMod-0.3.0.zip --mo2 mo2 --data game\Data --no-state --out out
    sf-load-order 0.2.1 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 0 problem(s), 1 caution(s), 1 note(s) (report: out\report.txt)

### Fixes

- The `candidate` Example's RESULT line said "0 note(s)" in the README and the CHANGELOG; the release prints "1 note(s)".
- The README's `.pex` row for "Checking a new mod build" pointed at "the row below", which is no longer the row it meant. It now names the row.
- The README's Install section named 0.1.3; it now names 0.2.1.

### Docs

- A test, `tests\test_doc_examples.py`, runs the `candidate` Example and fails when the RESULT line in the README or the CHANGELOG differs from what the run prints.

## 0.2.0 (2026-11-23)

This release adds the checks that used to need a private page builder: Vortex profiles by name with a check that the profile is the deployed one, a Vortex mod rules check, merged patches checked with `sf-mod-check patch check`, `settled_if_current` in the clashes file, per-kind counts of missing files, and `sf-load-order candidate <zip>` for a new mod build. No option or report.json key was renamed or removed; new keys were added. A normal report now has nine sections (the new one is "Vortex mod rules", after "Loose files").

### Example

This is a real run on a small made-up load order: ShipMod.esm 0.3.0 is a new build, built on the installed CoreTools, and ships a script and a mesh that CoreTools ships too, with other content. The older ShipMod is installed as a mod of its own and is left out of the comparison. (Corrected in 0.2.1: this RESULT line first said "0 note(s)".)

    > .\sf-load-order.cmd candidate ShipMod-0.3.0.zip --mo2 mo2 --data game\Data --no-state --out out
    sf-load-order 0.2.0 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 0 problem(s), 1 caution(s), 1 note(s) (report: out\report.txt)

The note names the older ShipMod that was left out: "1 installed mod(s) or plugin(s) were left out as this build's own older copy ...: OldShipMod." The caution reads: "This build overrides 2 file(s) of CoreTools, which it is built on, with different content (loose): meshes\crate.nif, scripts\shared.pex." It is a caution, not a problem, because overriding the mod it is built on is usual. A script or a file shared with a mod the build isn't built on would be a problem.

### What's new

- `--vortex-profile NAME` reads the newest export set of a Vortex profile (modlist and load order) from the Modlist Backup extension's folder, with `--vortex-exports`, `--vortex-stamp` and `--vortex-modlist`. It checks that Data holds that profile; if not, one caution replaces the per-plugin "file wasn't found" problems, and the record and merged-patch checks are skipped. The other checks still describe the profile: its mods come from its modlist and its plugins from their staging folders. New report.json key `vortex_profile`.
- A "Vortex mod rules" section (`rules` in report.json): for each pair of mods that ship different copies of a loose file, who won; with the rules in the export (Modlist Backup 0.6.2 or later), a caution for a real clash with no rule, and notes for rules that order nothing.
- Merged patches: the Patches section runs `sf-mod-check patch check` (sf-mod-check 0.15.0 or newer, depth medium or heavy) on each `patch-sources.json` found in Data, beside the enabled plugins or in Vortex staging, or named with the new `--patch-sources`. New report.json key `patches`.
- `--clashes` entries may carry `settled_if_current` (a plugin and its SHA-256): the clash is settled while that build is installed, unless the entry's `fixed_by` patch loads too early.
- The "files its records use aren't installed" findings count scripts, models, materials, textures and sounds separately, from the `kind` in sf-mod-check's `missingFiles`.
- `sf-load-order candidate <zip> [<zip> ...]` checks a new mod build against the enabled mods before it is installed: shared scripts and files with different content, the build's own parts (one archive name in two zips is a problem), and at `--depth heavy` `sf-mod-check check` on the build's plugins (a plugin whose master is another part of the build is skipped with a caution). The installed older copy of the build (the same plugin name, or the zip's name with another version) is left out, with a note naming it, and a zip packed inside one folder of its own (a readme beside it is fine) is read as if that folder were Data. A file that is loose on one side and archived on the other is reported with the loose copy as the one that always wins. Files in a fomod installer's option folders aren't compared, and a caution says how many. With a plain Plugins.txt and the build's older copy installed, Data's loose files the build also ships are a caution, since they may be that copy's. New report.json key `candidate`. Records shared with other mods aren't checked yet.

### Docs

- The README, AGENTS.md and `--help` list the new options, sections and report.json keys. `tests\run_agents.py` runs the new commands from AGENTS.md.

## 0.1.3 - 2026-11-22

This release is a fix pass. It removes a false caution for `--conflicts` runs that include sfta01.esm to sfta06.esm, makes the recommender use the same "acts on" rule as the ratings, and corrects a wrong line in the 0.1.2 notes. No option or output file was added or removed, but some report text and counts changed, as the Fixes list below says.

### Example

This is a real run on a small made-up load order: ShipMod.esm plus sfta01.esm and sfta02.esm enabled, and a conflicts.json (as sf-mod-check 0.12.0 writes it) that lists the two sfta files as official and leaves them out of its mod list:

    > .\sf-load-order.cmd --plugins-txt Plugins.txt --data Data --conflicts conflicts.json --state state --out report
    sf-load-order 0.1.3 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 0 problem(s), 0 caution(s), 1 note(s) (report: report\report.txt)

On the same files, 0.1.2 gave 2 cautions: "The --conflicts file was made for another load order (2 enabled plugin(s) aren't in it)" and "The record-conflict data was made for a different load order than this one, so the scores may be off". Both were false.

### Fixes

- The recommender's move candidates now use the same "acts on" rule as the ratings and the merged-patch note (`records.acts_on`), not a second copy of it.
- A pair without an `advice` key is simply not acted on, instead of raising an error.
- With `--conflicts`, sfta01.esm to sfta06.esm (and any file sf-mod-check counts official, such as BlueprintShips-sfta03.esm) no longer give the false "made for another load order" caution. sf-mod-check leaves them out of its mod list, so they are not compared. A mod that is really missing, an extra mod or a changed order still gives the caution, and a mod named like `sfta01Fixes.esm` still counts. A plugin that conflicts.json flags Official is left out of both lists, and the name rule matches sf-mod-check 0.12.0 exactly (SFBGS names are hex only). A file this tool counts official but sf-mod-check lists as a mod (such as BlueprintShips-ShatteredSpace.esm) is not called "extra" either. `--verbose` logs the plugins left out of the comparison.
- A record type change now counts in the rating of both plugins it names (its `Plugin` and its `First`), not only the first one, so a plugin a type-change finding names is no longer rated "neutral" in the same report. The rating says "named in N record type change(s)", because these counts don't add up to the summary's total.
- A `--conflicts` file that isn't in the shape sf-mod-check writes is now refused with one caution that names the file and the fix (rerun sf-mod-check conflict), instead of being half read: for example a list that isn't a list, a `lost` item without Loser and Winner names, a `loadOrder` item without a FileName, `Masters` that aren't a list of names, or a form key, record type, field name or type change's `First` that isn't text. The caution also says the file may come from a newer sf-mod-check than this sf-load-order knows. The section is then skipped, as for a file that isn't JSON. Files that sf-mod-check writes are read as before.
- The caution for a `--conflicts` file without a loadOrder list and a lost list now says what the file needs ("it needs a loadOrder list and a lost list"). The old wording read as if the keys were missing, even when they were there but weren't lists.

### Docs

- The 0.1.2 line about conflicts.json's official flag was wrong and is fixed in place. The flag does more than change the wording: it makes the pair a BlueprintShips pair, which also keeps it out of "order matters" and the move candidates. The ratings and the official changes a mod undoes still use the load order's own flags.

## 0.1.2 - 2026-11-22

### What's new

This release changes how record conflicts are worded in two cases, to match sf-mod-check 0.12.0, and adds a few notes to AGENTS.md. No option or output file changes. In `report.json`, `results.records.lost` no longer counts navmesh info map entries (they are in the new `results.records.navi`), and a pair can have the new advice value "blueprint". Because the navmesh info map no longer counts as a lost change, a plugin whose only overlap is the navmesh info map is now rated "neutral" instead of "neutral here".

### Example

This is a real run on a small made-up load order. An official `BlueprintShips-SFBGS050.esm` file wins over ShipMod.esm on a ship, and over OutpostMod.esm on the navmesh info map:

    > .\sf-load-order.cmd --plugins-txt Plugins.txt --data Data --conflicts conflicts.json --state state --out report
    sf-load-order 0.1.2 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 0 problem(s), 1 caution(s), 2 note(s) (report: report\report.txt)

The Top 10 in `report.txt` now says:

     1. [Caution] BlueprintShips-SFBGS050.esm wins over ShipMod.esm on 1 record(s) (fields: record flags (Flags)).
        BlueprintShips-SFBGS050.esm loads after every mod, so no load order or patch brings this change back; the edit
        ShipMod.esm makes to this ship doesn't reach the game.
        Fix: Nothing to change in the load order. If you need ShipMod.esm's version, ask its author for an update made for
        BlueprintShips-SFBGS050.esm.
     2. [Note] BlueprintShips-SFBGS050.esm and OutpostMod.esm both change the navmesh info map (1 record(s)).
        BlueprintShips-SFBGS050.esm loads after every mod, so its copy of the navmesh info map loads last. Each plugin's
        copy lists only its own navmeshes, so this isn't a record one plugin wins whole: it isn't patched, and don't copy
        it by hand either (the Creation Kit rebuilds it when a navmesh is finalized).
     3. [Note] Keep your current order (LOOT's if you just sorted): no move the data supports makes it lose less (loss
        score 3, lower is better). The files written equal the current order.

On the same files, 0.1.1 gave 2 cautions: it called the navmesh info map a "patch candidate" and the ship "pick a winner", said "a patch that loads after it can" fix both, and added a note asking for a merged patch of both records.

### Record conflicts

- **BlueprintShips winner:** when an official `BlueprintShips-*.esm` file wins a record conflict, the report says what sf-mod-check 0.12.0 says. That file loads after every mod, so no load order or patch brings the change back, and the mod's edit doesn't reach the game.
- Such a pair is no longer called a "patch candidate" or "pick a winner". Its advice is "no action: BlueprintShips file wins" in the report and in `report.json`. It isn't counted as one to act on, doesn't make a plugin "order matters", and is left out of the merged-patch note. `--verbose` logs the reason.
- A `BlueprintShips-` file counts as official when sf-mod-check's conflicts.json marks it so (in its load order or on a lost entry), even if sf-load-order's own list of official names doesn't have it. That makes the pair a BlueprintShips pair: its wording changes, and it stays out of "order matters" and the move candidates. The ratings and the official changes a mod undoes keep the load order's own official flags.
- **Navmesh info map:** the navmesh info map (NAVI) gets a note of its own under any winner, as in sf-mod-check. Each plugin's copy lists only its own navmeshes, so it isn't patched, isn't a real loss and shouldn't be copied by hand.
- The navmesh info map is no longer called a "patch candidate". It is left out of a pair's record count, the "to act on" count, the order's score, the merged-patch note and the official changes a mod undoes.
- The records summary counts navmesh info map entries apart from the lost change entries (`report.json` `results.records.navi`), and a pair's line shows them as navmesh info map records.
- A pair with only the navmesh info map no longer makes a plugin "neutral here".
- A pair with other records too keeps its advice for those records. `--verbose` logs the reason.

### Docs

- AGENTS.md and the README say that the exit code is 0 even when the report lists problems, unless `--strict` is given.
- AGENTS.md quotes the exact lines `--version` prints, and `tests/run_agents.py` checks that the quoted block matches them, in order.
- AGENTS.md and the README give a command that shows whether the optional `lz4` package is installed.
- AGENTS.md and the README say that a sandbox or fresh-folder test should use `--state "<folder>"` or `--no-state`, because the default state folder is in the user profile.
- The README's Traps list says that a mod's change to a ship can't win over a BlueprintShips file.

## 0.1.1 - 2026-11-20

### What's new

This is a small fix release. It finds Vortex mod folders whose names start with a space, accepts more real Windows 11 folder names, and names every cause when the report can't be written. The README and AGENTS.md now also explain why MO2 needs both `plugins.txt` and `loadorder.txt`.

### Example

This is a real run on a small made-up Vortex setup, where one mod's staging folder is named ` Spaced Mod-2` (with a leading space, as Vortex allows):

    > .\sf-load-order.cmd --vortex-loadorder loadorder.json --vortex-staging Staging --data Game\Data --depth light --no-state
    sf-load-order 0.1.1 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 1 problem(s), 0 caution(s), 1 note(s) (report: sf-load-order-report\report.txt)

The Loose files part of `report.txt` now counts both mods:

    2 mods ship loose files; 0 pairs of mods ship the same paths.

On the same files, 0.1.0 printed `1 mod ship loose files`, because it never found the folder with the leading space.

### Fixes

- **Vortex mod folders:** the mod id from the Vortex export is used as it is to find the mod's staging folder. Before, it was trimmed, so a folder whose name starts with a space (or, on Linux, ends with one) wasn't found, and that mod's loose files weren't checked. When no folder has the exact name, the trimmed name is tried, as before (Windows drops a trailing space from folder names). The mod's id in the report is still the trimmed id, so ids that differ only by surrounding spaces count as one mod, and a mod keeps the same id from run to run. A blank mod id still counts as no mod.
- **Windows 11 folder names:** `COM¹`, `COM²`, `COM³`, `LPT¹`, `LPT²` and `LPT³` (written with superscript digits) are ordinary folder names on Windows 11, so mods and profiles with those names are now read there. They are still refused on Windows 10 and older, where they are devices. The real device names (`CON`, `NUL`, `COM1` and so on) stay refused on every Windows.
- **RESULT line:** when one report file fails with an internal error and the other two can't be written to disk, the RESULT line now names both causes (the error, and each file the disk refused with the reason), and the fix says to check the `--out` folder as well as to report the log. An error while a report file is being made always counts as an internal error, even when it is a file error.
- **Wording:** the Loose files part now says "1 mod ships loose files" (it said "1 mod ship").

### Docs

- **MO2:** the README and AGENTS.md explain that MO2 reads the order from `loadorder.txt` when it starts, so a `plugins.txt` copied in alone doesn't change the order. sf-load-order already writes both files with the same order; nothing changes in how they are written.

## 0.1.0 - 2026-11-19

### What's new

This is the first public release. sf-load-order checks your Starfield load order and tells you, in plain words, what is wrong with it and how to fix it. It reads the load order you already have (the game's own Plugins.txt, a Mod Organizer 2 profile, or a file exported from Vortex's Load Order page), writes a report with the ten findings that matter most at the top, and suggests a better order when the data supports it. It never changes your game, Vortex or MO2.

### Example

This is a real run on a small made-up load order (three mod plugins and the official ones):

    > .\sf-load-order.cmd --plugins-txt Plugins.txt --data Data --depth light --no-state
    sf-load-order 0.1.0 by Richard Bejtlich - GPL-3.0 - https://github.com/taosecurity/sf-load-order
    RESULT: 1 problem(s), 2 caution(s), 1 note(s) (report: sf-load-order-report\report.txt)

This is the top of `sf-load-order-report\report.txt`:

    Top 10
    ------
     1. [Problem] NewModA.esm needs NewModC.esm, which isn't installed or isn't enabled.
        Fix: Install and enable NewModC.esm, or disable NewModA.esm.
        (Section: Load order and masters.)
     2. [Caution] NewModB - Meshes.ba2 starts with NewModB.esm's name but the game won't load it: it loads only NewModB -
        Main.ba2, NewModB - Main01.ba2 and on, NewModB - Textures.ba2 and on, and NewModB - Voices_en.ba2.
        Fix: Ask the mod's author: the archive needs one of those names, or its files never reach the game.
        (Section: Archives (.ba2 files).)
     3. [Caution] MyMod.esm and NewModA.esm both ship 1 file(s) in their archives (1 textures; 1 can't be compared).
        NewModA.esm loads later, so its copies are used and MyMod.esm's never show up in the game.
    ...

### What it checks

- **Load order sources:** it reads the game's Plugins.txt, a Mod Organizer 2 profile (`--mo2`, `--profile`) or a file exported from Vortex's Load Order page (`--vortex-loadorder`, `--vortex-staging`, plus Vortex's deployment record for mods with no plugin). It finds the Data folder on Steam (every library) and Game Pass (`XboxGames` and `.GamingRoot`), or takes `--data`.
- **Order and masters:** it reports missing, turned-off, dropped and late masters, unreadable plugins, and plugin counts per kind (full, medium, light) with a caution near each limit. BlueprintShips files are placed last, as the game does.
- **Patches built for an older master:** it uses a scan of record headers, and a snapshot (`--state`, `--no-state`) that catches a master changing kind since the last run. Records that a plugin numbers past its master list are counted as its own (as the game reads them), not as a problem.
- **Known clashes:** it reads LOOT's masterlist and userlist from your own LOOT install (requirements, incompatibilities, warnings, cleaning), plus your own `--clashes`, `--accept` (pinned to SHA-256) and `--picks` files.
- **Archives:** it checks the game's exact archive names, archives that never load, shared paths with advice, and content comparison (stored, zlib, texture pixel data, and LZ4 with the optional `lz4` package).
- **Loose files:** it finds mods shipping the same file (MO2 priority; Vortex's deployed copy), loose files hiding archived ones, and stray files in Data.
- **Record conflicts:** it checks them through sf-mod-check 0.8.0 or newer (`--depth medium`, the default; `--depth heavy` adds a check of each plugin), or reads them from a `--conflicts` file. It reports lost changes, a rating for each plugin and advice for each pair.
- **Suggested order:** it is scored by the changes an order throws away, with the near-tie rule (a saving under 10 points or 3% keeps your order), estimates marked as such, and a comparison with a LOOT-sorted order (`--loot-order`). It writes `plugins.txt`, `vortex-loadorder-recommended.json` (Vortex) and `HOW-TO-APPLY.txt`. For MO2, the files to apply are `plugins.txt` and `loadorder.txt`, because MO2 takes the order from `loadorder.txt`.
- **Report:** it comes as text, HTML (self-contained, light and dark) and JSON (schema 1).

### Safety and troubleshooting

- `--verbose` and `--log <file>` write a troubleshooting log. `--strict` exits 1 when the report lists a problem.
- A run that couldn't write any of the three report files says so (`RESULT: CANNOT CHECK`) and exits 2.
- The Windows launcher runs Python to check it, so the Microsoft Store's placeholder `python.exe` counts as "Python wasn't found" (exit 2) instead of failing silently.
- Plugin names that hold a line break, a NUL or another control character, a `/` or `\`, start with `*` or `#`, or start or end with a space are left out with a caution naming the file, so they can't add or change lines in the files the tool writes. Vortex mod ids and MO2 mod names that aren't a single folder name are never used to find a mod's folder.
- Every run prints a byline on stderr (left out with `--quiet`), and `--version` shows the byline and credits. The reports carry the byline, and the HTML report has a footer with the license, source and issues links.
- It runs on Linux with Python 3.10 or newer, for checking a copy of a load order (paths given with options). Folder and file lookups ignore letter case, and the snapshot folder falls back to `~/.local/state/sf-load-order`.

### Download

Download `sf-load-order-0.1.0.zip` and its `.sha256` file below, unzip it anywhere and follow the Install steps in the README. It needs Python 3.9 or newer and nothing else; sf-mod-check, LOOT and the `lz4` package are optional.
