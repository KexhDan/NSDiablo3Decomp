# NSDiablo3Decomp

A C/C++ decompilation of **Diablo III for Nintendo Switch**, version **2.7.7**
(`C2.7.7.92380`), the game's last update. It is the source that
[NSD3Recomp](https://github.com/loremipsum1077/NSD3Recomp) compiles into a native
desktop game. The work started on the cartridge version 2.6.2, which ships NSS debug
files with DWARF types, symbols and ownership information; the project used
that evidence to recover the source and port it to 2.7.7.

> **Not affiliated with Blizzard Entertainment or Nintendo.** This is an unofficial
> fan project for research and preservation, not endorsed by either company.
> Diablo is a trademark of Blizzard Entertainment, Inc.; Nintendo Switch is a
> trademark of Nintendo. This repository contains no game executables, assets, data
> files, keys or Nintendo SDK files. Building it needs your own legally obtained copy
> of Diablo III: Eternal Collection for Nintendo Switch. The MIT licence in
> [`LICENSES/`](LICENSES/) covers only the project's own tooling, as listed in
> [`REUSE.toml`](REUSE.toml); it grants no rights in the game.

## Project status

<!-- progress:start -->
![Functions](https://img.shields.io/badge/functions-100.0%25-brightgreen) ![Code bytes](https://img.shields.io/badge/code_bytes-100.0%25-brightgreen) ![Version](https://img.shields.io/badge/game_version-2.7.7-blue) ![Status](https://img.shields.io/badge/status-decompilation_complete-blue)

<p align="center"><img src="docs/progress.svg?v=complete" alt="Decompilation progress infographic" width="880"></p>

| | Functions | Original code |
|---|---:|---:|
| **Matching byte for byte** | 34,812 (100.0%) | 11,994,984 B (100.0%) |
| Written, not byte-identical | 0 | 0 B |
| Not written as its own symbol | 0 | 0 B |
| **Total counted** | 34,812 | 11,994,984 B |

**2.7.7 is 100% decompiled.** All 34,812 counted functions match under the project’s [matching rules](docs/decomp_workflow.md#landing), covering 11,994,984 bytes of original code. The count excludes 2,193 FMOD and SDK runtime functions. See [library_functions.md](docs/library_functions.md).

<sub>Regenerate with `python3 tools/progress_graphic.py` after landing functions.</sub>
<!-- progress:end -->

The inventory marks a function `O` when the checker accepts it in a full build,
or when every instruction matches and the only outstanding issue is an unresolved
reference. [`tools/land.py`](tools/land.py) applies this rule. The percentages measure
individual functions and their original sizes. They do not establish that the
entire rebuilt executable is byte-identical or playable.

## Branches

- **`dev`**: 2.7.7. All work happens here.
- **`2.6.2`**: the finished decompilation of the cartridge version `2.6.2.52309`. It is
  kept as it is and changes only if 2.6.2 itself needs a fix.

How the port was made, and its details, are in [docs/port_2_7_7.md](docs/port_2_7_7.md).

## Setting up for 2.7.7

2.7.7 ships no debug (`.nss`) file, so the verified game-data step needs **two** dumps
of your own copy (or see [With only the 2.7.7 update](#with-only-the-277-update-no-262-dump)
for an unverified path that needs only the update): the cartridge version 2.6.2 (laid out as described below), and the
game's program after updating to 2.7.7.

With no Switch copy at all, NSD3Recomp's
[PS4-only guide](https://github.com/loremipsum1077/NSD3Recomp/blob/dev/docs/PS4-ONLY.md)
generates these inputs from your own PS4 copy instead (experimental).

1. Do the 2.6.2 steps under [Getting the game files](#getting-the-game-files) and
   [Generate private build inputs](#generate-private-build-inputs), up to and including
   `python3 setup.py`, which also fetches the pinned `nx2elf`.
2. Convert the 2.7.7 update's `exefs/main` and check it (on Linux, use the `linux` folder):

   ```sh
   toolchain/nx-decomp-tools-binaries/macos/nx2elf /path/to/2.7.7/exefs/main --export-elf data/2.7.7/main.elf
   shasum -a 256 data/2.7.7/main.elf   # b462b3f68d0afc80eb2331b2b18c96a86046ef5a459bedc2439aa7959cfa13c5
   ```

3. Generate the game data for 2.7.7. The first command proves the tables against the
   2.6.2 dump, then replaces the ones 2.7.7 changed from `data/2.7.7/main.elf`; the
   second writes the 2.7.7 protobuf bindings:

   ```sh
   python3 tools/bootstrap_game_data.py /path/to/2.6.2 --build-protoc
   python3 tools/bootstrap_protobuf.py
   python3 tools/bootstrap_protobuf.py --check   # 0 of 48 differ
   ```

That is all NSD3Recomp needs: point it at this checkout.

### With only the 2.7.7 update (no 2.6.2 dump)

If you do not have the cartridge version 2.6.2, every generated file can instead come
from the 2.7.7 update's `exefs/main` alone. No `nx2elf`, LLVM or C++ compiler is needed:
the steps below use Python 3.10+ and a prebuilt `protoc` 2.6.0.

1. Extract the 2.7.7 update's ExeFS (and, to play, its RomFS) from your own dump. One way
   to do that with hactool is in [AGENTS.md](AGENTS.md#1-extract-the-277-update-with-hactool).
2. Generate the game data. This converts `exefs/main` to `data/2.7.7/main.elf` with
   [`tools/nso2elf.py`](tools/nso2elf.py) when it is missing, then writes all 16 includes:

   ```sh
   python3 tools/bootstrap_game_data.py --only 2.7.7 /path/to/2.7.7
   ```

3. Generate the protobuf bindings with protoc 2.6.0. Use a copy you build with
   `--build-protoc`, or the `protoc-2.6.0-win32.zip` attached to protobuf's own
   [v2.6.0 release](https://github.com/protocolbuffers/protobuf/releases/tag/v2.6.0) on Windows:

   ```sh
   python3 tools/bootstrap_protobuf.py --protoc /path/to/protoc-2.6.0
   ```

What this path cannot prove:

- Its `main.elf` is not byte-identical to `nx2elf`'s, so the SHA-256 above does not apply.
  The 9 includes the manifest pins for 2.7.7 still match their pins exactly.
- Seven includes are pinned only for 2.6.2, from its `.nss`, so nothing checks their
  2.7.7 contents: `achievement_events`, `button_maps`, `error_sounds`, `font_colors`,
  `hotbar_anchors`, `issuer_mapping` and `mirror_attacks`.
- The protobuf headers leave out the 2.6.2 layout `static_assert`s, and nothing pins the
  2.7.7 bindings.

In NSD3Recomp, configure with `-DD3_SIZE_HINTS=` so it does not look for the 2.6.2
`.nss`. Data sizes then come from the distance to the next symbol. Details, and what each
step changed, are in [AGENTS.md](AGENTS.md). To build the Switch binary
itself and compare it with the original, see
[Setting up a checkout](docs/port_2_7_7.md#setting-up-a-checkout) (2.7.7 uses clang
7.1.0).

## Source and tooling

See the [exact-decompilation operating plan](docs/exact_decompilation.md) for the
compiler, proof and build-resource background. Native desktop recompilation is not done
here but in [NSD3Recomp](https://github.com/loremipsum1077/NSD3Recomp), which builds
this source for macOS. The [native subsystem harness](desktop/README.md) is preserved
for anyone who wants to take it further.

The repository supplies no game originals, assets, keys or playable game;
contributors supply their own legally obtained inputs. Open source-origin questions and third-party notices are listed in the [provenance inventory](docs/source_provenance.md).

Recovered implementation lives in [`src/`](src/) (game code in [`src/X/`](src/X/),
middleware in [`src/Contrib/`](src/Contrib/)); declarations primarily live in
headers alongside source under `src/`. [`include/`](include/) contains compatibility
headers. Original owner paths and function identities are indexed
in [`data/2.7.7/`](data/2.7.7/) and, for 2.6.2, [`data/2.6.2/`](data/2.6.2/). See the [documentation index](docs/index.md)
for tooling and technical references.

## Not planned

- **Library and SDK runtime** (label `L`). NSD3Recomp supplies its own audio and
  platform support in place of FMOD and the Nintendo SDK runtime.
- **2.6.2's evidence tooling** (receipts, recovery, proof-debt ledgers) reads the 2.6.2
  debug file, which 2.7.7 does not have. It is not ported; use it on the `2.6.2` branch.

A handful of functions the build refers to are still undefined; NSD3Recomp stubs each
one with a stop that prints its name (`src/replace/unimplemented.c` there). None has
been reached in play so far.

## License

The project-authored tools listed in [REUSE.toml](REUSE.toml) are available under the
[MIT License](LICENSES/MIT.txt). Reusers may modify, redistribute and sell them
with the copyright and permission notice. Third-party components carry their own
terms. See the [source provenance inventory](docs/source_provenance.md) for
upstream notices and the status of recovered game and SDK source.

## Getting the game files

Nothing from the game is included here, and nobody can give it to you. You make the
inputs yourself from a copy of the game you own:

1. **Own the game.** Diablo III: Eternal Collection for Nintendo Switch (title ID
   `01001B300B9BE000`), on cartridge or bought from the eShop.
2. **Have the right version: 2.6.2.52309.** The title screen shows it in small print
   at the bottom (`C2.6.2.52309`). Any other version, older or newer, will not
   match: the files are checked byte for byte. (For 2.7.7 you also need the 2.7.7
   update's program, a second dump; see [Setting up for 2.7.7](#setting-up-for-277).)
   This is the version on the cartridge, with no updates installed. A copy that has
   been updated to a later version will not match.
3. **Dump it from your own Switch.** This needs a console that can run homebrew,
   and a dumping tool such as nxdumptool, which reads the installed game with your
   console's own keys. Follow that tool's documentation; this project does not
   provide keys, firmware or instructions for getting around the console's
   protections. Do not download the game or keys from anywhere else.
4. **Extract the ExeFS and RomFS** of the game's program (most dumping tools can do
   this directly) and lay them out as:

   ```
   <your folder>/
     exefs/main
     romfs/DiabloIIINX64r.nss
     romfs/...            (the rest of the RomFS)
   ```

   Allow about 30 GB of free space while extracting.
5. **Check them** with `python3 -B tools/verify_original_inputs.py --input-root <your folder>`.
   It needs no network or extra tools and reports exactly which file is missing or
   wrong. See [original input identity](docs/original_inputs.md) for the hashes.

Keep the dump private: do not commit it, upload it or share it.

## Generate private build inputs

From the repository root, point the bootstrap at your own extracted Switch 2.6.2
directory containing `exefs/main` and `romfs/DiabloIIINX64r.nss`.

```sh
python3 tools/bootstrap_game_data.py /path/to/game --build-protoc
```

The script verifies the game version and recovers the 24 game-specific Protobuf
schemas, controller maps, SWIG registrations and NVN graphics entry points locally.
It also recovers achievement events, font colors, hotbar anchors, Mirror Image attack names,
the Switch issuer mapping, and the sound, particle and saved-attribute tables.
It also writes the Lua table evidence used by the wrapper audit under `build/try/lua_wrapper_evidence/`.
It writes ignored files under `src/X/Common/`, where the existing build expects
them. It requires Python 3.10+ and an AArch64-capable `llvm-objdump`. On the first
run, `--build-protoc` downloads the checksum-pinned public Protobuf 2.6.0 release
and builds its compiler under `build/` using a host C++ compiler and Make.
For offline generation, pass `--protoc /path/to/protoc-2.6.0` or
`--protoc-archive /path/to/protobuf-2.6.0.tar.bz2`. The script checks generated
bindings against the hashes of the matching project sources before installing them.
When migrating an existing private checkout, `--bindings-from /path/to/old/src/X/Common/Protobuf`
reuses the 48 previously verified files and still regenerates every table from the game.
For a full build, place the verified inputs under `build/exefs/` and `build/romfs/` and run
`python3 setup.py`. With those inputs in place the wizard can run the bootstrap for you.

## Not maintained

This is a personal project, shared as it is. I will not be maintaining this
repository: issues and pull requests will not be reviewed or merged. If you want to
take it further, you are encouraged to do so in your own fork. The tools, the
[startup guide](docs/contributor_startup.md) and the
[decompilation workflow](docs/decomp_workflow.md) are all here for that; see
[CONTRIBUTING.md](CONTRIBUTING.md).

[Completion plan](docs/project_plan.md) · [Technical reference](docs/technical_reference.md)
· [Local reports and PR checks](docs/contributor_ci.md)
