# Far Far West Save Editor

Save editor for [Far Far West](https://store.steampowered.com/app/3124540/_Far_Far_West/), based on the original editor from [Nexus Mods](https://www.nexusmods.com/farfarwest/mods/5).

This project adds zh_HK support, and a standalone Windows build.

## Features

- Open, edit, and save Far Far West `.save` files.
- Drag and drop support on Windows.
- Built-in presets for common edits such as money, item levels, upgrades, unlocks, and challenges.
- Manual editing of parsed save fields in the GUI.
- CLI tools for decrypting, parsing, packing, and round-tripping saves.
- Standalone `.exe` build available, so Python is not required for end users.

## Getting Started

### Run the GUI from source

```bash
python save_editor_gui.py
```

### Open a save file

You can open a save with the Open button or drop a `.save` file anywhere on the window.

Default save folder:

```text
C:\Users\[Username]\AppData\Local\FarFarWest\Saved\SaveGames
```

The editor derives the AES key from the save filename. The filename must begin with the SteamID prefix used by the game.

### Save changes

- Use Save to overwrite the current file.
- Use Save As to write a copy.
- When overwriting, the GUI writes a timestamped `.backup_gui_*.save` backup next to the original file.

## Changes in 0.2.0

### Support for the Nov/Dec 2026 save format

The game update changed the save container, so older builds fail with `bad save size`.

- Files now end with a 4-byte `FK` tail after the AES ciphertext.
- The decrypted data has a 16-byte `FFWT` footer: version, tag, GVAS length and CRC32 of the GVAS. It is followed by PKCS7 padding instead of zero padding.
- The AES key derivation is unchanged.

`crypto.py` detects the old and new formats and writes each save back in the format it was loaded from. Re-encrypting an unedited save reproduces the game's file byte-for-byte.

The update also added a `BoolProperty` (`acceptedEULA`) whose value is stored in the UE 5.4+ property-tag flags byte. `gvas.py` now reads and writes tag flags: bool-in-flags, array index and property GUID.

### Frost/Cactus magic levels

Frost and Cactus levels are now shown and edited through their XP records (`itemIce` / `itemCactus` in `runtimeInventory`). The `*Lvl` challenge counters can be stale. The editor never creates new inventory entries.

### Preset fixes

- **Max Money** sets every `money*` currency, including fishcoins, blueprints, quest tokens and event currencies. It skips the `*Cauldron` event-deposit counters.
- **Max Item Upgrades** respects the upgrade point budget: purchased slots plus up to 2 prestige slots per prestige. The game discards points above that budget. Per-upgrade caps are Damage 8 and Lifesteal 5.
- **Equip Legend Title** equips the owned title. The game's ID is `titleLegendOfTheFearFearWest`.
- **Stack Items & Ammo** is renamed **Max All Item XP**. `item*` inventory amounts are XP records at 1,000 XP per level, not item stacks.
- **Complete All Challenges** is removed from the preset list. The save holds no real challenge IDs, so the preset could only mark quest challenges as reward-claimed, which blocks their rewards.

### Other

- The GUI opens the newest save in `%LOCALAPPDATA%\FarFarWest\Saved\SaveGames` by default.
- The CLI `roundtrip` command checks that re-encryption reproduces the original file exactly.
