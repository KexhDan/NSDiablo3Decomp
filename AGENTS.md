# AGENTS.md

Notes for people and coding agents working in this repository. The project overview is in
[README.md](README.md). This file covers the **2.7.7-only setup**: building every generated
input from the 2.7.7 update alone, with no 2.6.2 cartridge dump. It covers how to extract
the update, what to run, what the tools changed to make it work, and what is left
unverified.

Paths below are placeholders. Replace `/path/to/...` with your own folders, and never write
a real home-directory path into the repository.

## Ground rules

- Nothing from the game goes into git: no `exefs/`, `romfs/`, `main.elf`, NCAs, NSPs,
  XCIs, keys or title keys. `data/2.7.7/main.elf`, `build/` and the generated files under
  `src/X/Common/` are already ignored. Keep it that way.
- This repository gives out no keys and does not explain how to get them. Use keys dumped
  from your own console.
- Run Python tools from the repository root. On Windows, use `python` in place of `python3`.
- Tests are plain `unittest`: `cd tools && python3 -m unittest test_bootstrap_game_data`
  (and `test_game_generation`, `test_global_sno_map`, `test_bootstrap_protobuf`).

## Experimental desktop v1 bootstrap (without Switch inputs)

The whole route, from a PS4 copy to a running game, is written up step by step in
NSD3Recomp's `docs/PS4-ONLY.md`. Use a dedicated 2.7.7 decomp worktree. This path intentionally does **not** use a Switch
NSO/ELF, RomFS or extracted bindings, even for an intermediate step. Its input is a private
directory of already-accessible PS4 2.7.7 metadata. NSD3Recomp's
`tools/stage_desktop_metadata.py` stages local PS4 CPK metadata, including the game's XOR64-coded data packets.
Alternatively supply metadata that is already readable. Do not open PS4 executables or modules
or bypass console protections. The one exception: the staging tool finds the game's text colour
and error sound tables and the actor particle table in the player's own `eboot.bin` by SHA-256
and stages them as `font-colors.bin`, `error-sounds.bin` and `actor-particles.bin`, which
`tools/desktop_small_tables.py` and `tools/desktop_game_tables.py` check against the same
hashes (issues 245, 252). It also stages the game's 24 protobuf descriptors and four
saved-attribute tables as `console-formats/`; with them, `tools/desktop_console_formats.py`
builds the console's own bindings and attribute includes (as the Switch bootstrap does) and a
private `save_upgrade.inc` with which NSD3Recomp upgrades desktop v1 saves once. The marker then
says `"formats": "console"`. Without them (a copy without the 2.7.7 update) the desktop v1
schemas are used. Only the hashes are tracked.

- Keep the staging directory outside tracked source. It can contain `CoreTOC.dat`,
  `UI/GameHUDPC.ui`, the console achievement `.achu` and applicable
  `GameBalance/*.gam` files. A base-version CoreTOC or a names-only catalog is suitable
  for preview, not as a substitute for the 2.7.7 CoreTOC.
- Preview a component in an empty ignored folder, without touching the generated source paths:
  `python3 tools/bootstrap_game_data.py --no-switch /path/to/staged-metadata --desktop-component small --desktop-preview build/desktop-small`.
  Options include `tables`, `sno`, `lua`, `attributes`, and `protobuf`; the last
  takes `--protoc /path/to/protoc-2.6.0`.
- Full generation is `python3 tools/bootstrap_game_data.py --no-switch /path/to/staged-metadata --protoc /path/to/protoc-2.6.0`.
  The local PS4 2.7.7 metadata passed this command and produced 57 private outputs. It fails if
  required input or coverage is missing, and only stamps the ignored desktop v1 manifest after
  the full include and binding inventory has been generated. The SNO generator reports known
  platform exclusions and explicitly allowed catalog omissions separately and rejects ambiguity. Never substitute Switch-derived files to get through the gate.
- To configure a fresh Recomp test build, use `-DD3_NO_SWITCH=ON -DD3_SIZE_HINTS=`,
  point `D3_DECOMP_DIR` at this worktree, and select a separate, verified compatible PS4
  runtime asset tree. The metadata directory is not a runtime asset tree.
- Treat desktop v1 saves as isolated. Do not import Switch, PS4, or old Recomp saves.
  Use a new save directory. Changing attribute IDs, scopes or protobuf field tags or
  wire types after v1 is accepted would break existing desktop saves (and their upgrade
  to the console's format, which maps them by name).
- For a Switch oracle test use a separate scratch directory; neither the oracle nor its
  generated output is an input to this bootstrap. Use the existing Switch bootstrap
  in a separate checkout for the stock profile. Never commit game data, generated
  includes/bindings, descriptors, keys, SDK files or machine-specific paths.

## 1. Extract the 2.7.7 update with hactool

You need [hactool](https://github.com/SciresM/hactool) (on Windows, build it with MinGW),
your console's `prod.keys`, and the update's title key. hactool reads
`~/.switch/prod.keys` and `~/.switch/title.keys` on its own; otherwise pass `-k`
(and `--titlekey=` for the update NCA).

The title IDs are `01001B300B9BE000` (base game) and `01001B300B9BE800` (update). The
update NSP for 2.7.7 is version `C2.7.7.92380`.

1. Unpack the update NSP (a PFS0):

   ```sh
   hactool -k /path/to/prod.keys -t pfs0 --outdir /path/to/work/update_nsp /path/to/update.nsp
   ```

2. Find its **program** NCA. Run `hactool -k /path/to/prod.keys -i` on each `.nca` and pick
   the one with `Content Type: Program` and title ID `01001B300B9BE800`. It is usually the
   largest file.

3. Extract the ExeFS. It is complete in the update NCA, so the game-data step needs **only
   this**:

   ```sh
   hactool -k /path/to/prod.keys --exefsdir /path/to/2.7.7/exefs /path/to/work/update_nsp/<update program>.nca
   ```

4. To play the game you also need the RomFS. The update's RomFS is a patch (BKTR) on top
   of the base game, so hactool needs the base program NCA from your cartridge (XCI secure
   partition) or eShop base install. Only its RomFS is used; none of the base version's
   code or debug file is read.

   ```sh
   hactool -k /path/to/prod.keys -t xci --securedir /path/to/work/xci_secure /path/to/game.xci
   hactool -k /path/to/prod.keys --basenca=/path/to/work/xci_secure/<base program>.nca \
       --exefsdir /path/to/2.7.7/exefs --romfsdir /path/to/2.7.7/romfs \
       /path/to/work/update_nsp/<update program>.nca
   ```

   The RomFS takes about 16 GB.

The result is laid out the way NSD3Recomp expects in `game/2.7.7/`:

```
/path/to/2.7.7/
  exefs/main        (NSO0, plus main.npdm, rtld, sdk)
  romfs/...         (CPKs/, Update/, ...)
```

To check the right version, the decompressed `main` contains the string `C2.7.7.92380`.
`tools/nso2elf.py` also refuses an NSO whose segment hashes do not match its header.

## 2. Generate the game data from 2.7.7 alone

```sh
python3 tools/bootstrap_game_data.py --only 2.7.7 /path/to/2.7.7
```

This converts `/path/to/2.7.7/exefs/main` to `data/2.7.7/main.elf` (only when that file is
missing), then writes all 16 includes to `src/X/Common/generated-game-data/` and the SWIG
evidence to `build/try/lua_wrapper_evidence/`. It ends with a report sorting each include
into three groups: matches its 2.7.7 pin, differs from its pin, or has no 2.7.7 pin.

Expected report:

| Result | Includes |
|---|---|
| match the 2.7.7 pins | `account_attribs`, `account_wide_attribs`, `actor_particles`, `gbid_rows`, `hero_attribs`, `lua_tables` (and its SWIG evidence), `nvn_entry_points`, `partition_attribs`, `sno_calls` |
| not pinned for 2.7.7 | `achievement_events`, `button_maps`, `error_sounds`, `font_colors`, `hotbar_anchors`, `issuer_mapping`, `mirror_attacks` |

## 3. Generate the protobuf bindings

`bootstrap_protobuf.py` needs protoc **2.6.0** exactly (`protoc --version` must print
`libprotoc 2.6.0`). Either build one with `bootstrap_game_data.py --build-protoc`, which
needs a C++ compiler and Make, or use the prebuilt `protoc-2.6.0-win32.zip` from protobuf's
own [v2.6.0 release](https://github.com/protocolbuffers/protobuf/releases/tag/v2.6.0).
Unpack it into its own folder under `build/`.

```sh
python3 tools/bootstrap_protobuf.py --protoc /path/to/protoc-2.6.0
```

It writes the 48 files `src/X/Common/Protobuf/*.pb.{cc,h}`. Without
`data/2.6.2/main.elf` it prints a note and writes every header **without** the 2.6.2
layout `static_assert`s, because it cannot tell which descriptors are unchanged from 2.6.2.

## 4. Build NSD3Recomp

Point NSD3Recomp at this checkout as its README says, with the 2.7.7 folder as
`game/2.7.7/` (or `-DD3_GAME_DIR=/path/to/2.7.7`), and configure with
**`-DD3_SIZE_HINTS=`**. NSD3Recomp reads the 2.6.2 `.nss` only for data-symbol sizes. With
the option empty, each size comes from the distance to the next known symbol. Its link
order reads `data/2.6.2/function_files.csv`, which is in this repository, so no 2.6.2 dump
is needed. NSD3Recomp itself is written to build for macOS.

## What changed to make 2.7.7-only work

| File | Change |
|---|---|
| `tools/nso2elf.py` (new) | Pure-Python NSO to ELF converter standing in for `nx2elf`. It decompresses the LZ4 segments, checks their SHA-256, and writes three `PT_LOAD` segments plus `PT_DYNAMIC`/`PT_GNU_EH_FRAME` and the sections the tools look up (`.dynsym`, `.dynstr`, `.rela.dyn`, `.rela.plt`, `.eh_frame_hdr`, ...). Each defined `.dynsym` symbol is renumbered to the section holding its address, since LLVM's tools refuse the original link's section indices. Virtual addresses are the same as `nx2elf`'s; the bytes are not. |
| `tools/a64.py` (new) | Minimal AArch64 disassembler printing `llvm-objdump` syntax for the instructions the tools model. Other instructions print their written register so callers forget it. Used when `llvm-objdump` is not installed. |
| `tools/global_sno_map.py` | `_objdump` falls back to `a64.py`. `lookup_calls` now follows `ldr xN, [xN]` through a GOT slot, so a path read from a pointer variable is recorded as `variable` (its address) rather than lost. |
| `tools/game_sno_calls.py` | `sno_calls_fresh()` writes every `sLookupSNO` line from the decoded calls with no 2.6.2 template. `pointer_variables()` names variables from `data_symbols.csv`; the one such call is `ACTOR_DEFAULT_EFFECT_WEAPON_MANASTEAL_EFFECTGROUP`. |
| `tools/game_button_maps.py` | Split into `_rows` (emulation) and `_render`. `generate_buttons_version()` decodes all of `InputGfxInit` from `main.elf`, with call names from `functions.csv`. The constructor and destructor appear there as `C1`/`D1` (2.6.2's symbols said `C2`/`D2`); both are accepted. |
| `tools/bootstrap_game_data.py` | `--only VERSION` mode (`bootstrap_version_only`). The tables 2.6.2 read from the `.nss` take per-version addresses from `GAMEPLAY`. `error_sounds()` and `issuer_mapping()` are now functions. |
| `tools/bootstrap_protobuf.py` | With no `data/2.6.2/main.elf`, the baseline is empty, so no layout checks are added. |

### 2.7.7 table addresses (module base 0) and how they were found

| Table | 2.6.2 | 2.7.7 | Found from |
|---|---|---|---|
| achievement events, 135 x 24 B | `0x103b4e0` | `0x10a0b68` | the only run of 135 rows `{int, int, relocated label, int}` in `.data` (`EventGetByID` is inlined) |
| font colours, 40 x RGBA | `0xe538a0` | `0xec8fa0` | `FontGetColorForFontSpecifier` adrp/add |
| hotbar anchors, 4 pointers | `0x104ad30` | `0x10aeb80` | `PlayerSetHotbarBtnAssignment` adrp/add |
| Mirror Image attacks, 3 pointers | `0x1097e08` | `0x10fce68` | `MirrorImageBrainActionUpdate` adrp/add |
| error sounds, u32 | `0xe4495c` x 185 | `0xebb7f0` x **196** | `UIGame::DisplayError` adrp/add; 196 = `GAMEERROR_COUNT` |
| issuer JSON, 406 B | `0xe3ca60` | `0xeb2d5c` | `_ZL23BD_DEFAULT_ISS_ENV_JSON` in `data/2.7.7/data_symbols.csv` |
| controller maps, 3 x 32 x 56 B | FULL/LEFT/RIGHT adjacent from `0x17713a0` | FULL `0x17d7ff8`, LEFT `0x17d8708`, RIGHT `0x17c6900` | the order `InputGfxInit` writes them in |

Things that look wrong but are not:

- In 2.7.7 the RIGHT controller map is not adjacent to the other two, and
  `data_symbols.csv`'s `_ZL17NPAD_JOY_LEFT_MAP` (`0x17ddaa0`) is not where the code writes.
  The maps are identified by code order (MAP_GAME for FULL, LEFT, RIGHT, then MAP_UI for
  each) and by content: FULL's rows test single face-button bits (`0x1`, `0x2`, `0x8`),
  LEFT's are labelled with the arrow buttons (`Rarrow_label`, ...), and RIGHT's add bit
  `0x20` to the face buttons.
- The first 53 extras calls in `sno_calls.inc` name their path through an `ACTOR_DEFAULT_EFFECT_*`
  variable, not the string itself. Writing the string makes `GlobalSNOListRefresh` 204 bytes short.

## What is not verified

- The seven includes with no 2.7.7 pin decode to sensible contents (real issuer URLs,
  `Item Equipped by Player`, `Wizard_MagicMissile`, and so on), but no hash checks them.
- `nso2elf.py`'s ELF does not match `nx2elf`'s SHA-256 in the README. The pinned 2.7.7
  includes matching is the evidence that it reads correctly.
- Nothing pins the 2.7.7 protobuf bindings, and their headers have no layout checks.
- The full 2.6.2 path (`bootstrap_game_data.py GAME_DIR`) is unchanged, but this setup has
  not rerun it against a 2.6.2 dump.
