# Tuxemon — Mega Drive / Genesis

[Português](README.pt-BR.md)

Unofficial port of [Tuxemon](https://github.com/Tuxemon/Tuxemon), the free monster-catching RPG written in Python.
It has the whole "Spyder" campaign. ROM: `tuxemon.bin` (4 MB, with battery save). To play: `./play.sh`.

Tested on a real Mega Drive with a flash cartridge:

<img src="docs/screenshots/real-console.gif" width="400">

<p>
<img src="docs/screenshots/title.png" width="320">
<img src="docs/screenshots/town.png" width="320">
<img src="docs/screenshots/battle.png" width="320">
<img src="docs/screenshots/route.png" width="320">
<img src="docs/screenshots/shammer.png" width="320">
<img src="docs/screenshots/greenhouse.png" width="320">
</p>

## Controls
| Button | Action |
|---|---|
| Arrows | walk |
| A or C | talk, examine, confirm |
| B | run; go back in the menus |
| Start | menu (Tuxemon, bag, Tuxepedia, card, save) |

## What is in it
- 98 maps, 161 characters and all the events of the campaign, converted from the original maps.
- The monsters, techniques, statuses, items, shops, evolutions, trades, storage PC and daycare, with the original rules.
- English and Brazilian Portuguese: chosen the first time the game starts, changed in the title menu.
- Day and night, 17 songs, sound effects and monster cries.

## Differences from the original
- Colours reduced to the console's 4 palettes, without dithering.
- The title screen plays the animation of the original opening (all 120 frames); only the cells that change are sent to the
  video memory, a few at a time (`title_anim` in `tools/generate_pictures.py` and `src/menu.c`).
- Tall grass: each clump gets brighter yellow-green tips, softer sides, rounded corners and a soft shadow, so it no longer
  reads as a dark block on the ground (`grass_variant` in `tools/convert_maps.py`).
- The battle backgrounds were recomposed to fill the screen without stretching; the desert uses another background of the game and the
  indoor one was drawn for this port.
- The clock is the game's own (the console has none).
- The four battles of two against two are fought one against one.
- Three endless conversations of the original were corrected (`FIXES` and `map_events` in `tools/common.py`).
- Some songs of the original exist only as recordings. Another song by the same composer, from the same collection, plays instead:

| Where the original plays | This port plays |
|---|---|
| All of Us (home) | Inn |
| Peasant Kingdom (routes) | Fields |
| back34 (city park) | Shop |
| Taking Poison (dojo) | Temple |
| Town | Tavern |
| Jester Theme | Boss battle |
| The Empire | Machine room |
| Lunar Joyride | Labyrinth |
| Nighttide Waltz | Princess |

## Building
`python3 build.py` (SGDK 2.11, marsdev GCC 13, Furnace, fluidsynth, ffmpeg). It needs a clone of Tuxemon in `original/`
(commit `30b0514c9d451343e23980ba5baef4fd4d7545e9`). `--data` converts texts, events, monsters and pictures again;
`--data --maps` the maps too; `--sound` the music and the effects.

- `src/`: the game, in C. `events.c` runs the events that `tools/compile_events.py` turns into bytecode.
- `art/scenes/*.png`: the battle backgrounds (320x168, at most 15 Mega Drive colours). Edit them in any pixel art program and run
  `build.py --data`. `tools/draw_scenes.py --force NAME` draws one again from the original art.
- `translation/pt_BR/*.txt`: the Portuguese texts, one per line (`key = text`). Edit, check with `python3 tools/translation.py` and run
  `build.py --data`. What has no translation appears in English.
- `art/music/*.dmf`: the songs, editable in DefleMask or Furnace. The game always uses these files; after editing, run
  `build.py --sound`. To redo one from the MIDI, delete the `.dmf`. The battle song was arranged by hand: `tools/arrange_battle.py`
  writes it again (it needs the song library of the author's DefleMask folder).
- `tools/test_*.py`: tests that play the ROM in an emulator. `test_events.py` forces every event of every map, `test_techs.py`
  uses every technique, `test_menus.py` covers saving, shops, capture and evolution, `test_walk.py` explores the world on foot,
  `test_maps.py` and `test_music.py` check the maps and the songs, `test_reach.py` checks on paper that every door can be reached,
  `test_story.py` is a robot that plays by itself and `test_finish.py` plays the last part of the story in order, to the end. Run one at a time.
  They use the Genesis Plus GX libretro core (`../work/gpgx/genesis_plus_gx_libretro.so`, or the path in `MDCORE`).
- `tools/record.py`: records a gameplay video. `FURNACE` sets where Furnace is; `play.sh` uses `blastem` from the `PATH`.

## License and credits
- Game: GPLv3, by the Tuxemon project (William Edwards, Benjamin Bean and contributors). This port is under the same license.
- Art and texts: mostly CC BY-SA. The author of each picture is in `ATTRIBUTIONS.md` (copied from the original).
- Music: JRPG Collection by Yubatake (CC BY 3.0), rearranged for the console's sound chips.
- FM patches from Wohlstand's XG bank (`tools/data/xg.wopn`, MIT); drums from FluidR3 GM (MIT). The battle song uses the author's own
  MD Tracker patches (guitars, bass, brass).
