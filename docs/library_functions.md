# Excluded functions (label L)

`data/2.6.2/functions.csv` uses one more Quality label besides O, M, W and U:

| Label | Meaning | Counted in progress |
|---|---|---|
| O | matching | yes |
| M / W | written, not matching | yes |
| U | unwritten | yes |
| L | excluded from the project: library, SDK runtime, or skipped | no |

L is for code that is not part of the game and cannot be reproduced here: either it cannot
be decompiled from evidence (no DWARF, no available source, no owner file), or it is
toolchain runtime that this build cannot define without changing how the program links. It is left out of every total (function and
byte percentages, the status page, the equivalence tiers) and is never sent to the checker.
The label comes from the shared nx-decomp-tools convention (`tools/common`, `tools/check`).

## What is labelled L

All 2,180 functions (815,076 bytes) that `function_files.csv` maps to no source file. They
are one contiguous block starting at `0x7100994f30`: FMOD Studio low-level API 1.10.05 and
the code built into it (its FLAC and Vorbis decoders, the NNAudio output plugin, the DSP
units). FMOD is closed source and these objects carry no debug info.

Nine Nintendo SDK startup functions (424 bytes) at the very start of the image, from
`rocrt.cpp`, `rocrt_LinkerSymbolGetter.cpp` and `MainRuntimeObject.cpp`: `_init`, `_fini`,
`__aeabi_atexit`, `__cxa_atexit`, `__cxa_finalize`, `__nnDetailNintendoSdkRuntimeObjectFile`,
`__nnDetailNintendoSdkRuntimeObjectFileRefer`, `nndetailRoGetRoDataStart` and
`nndetailRoGetRoDataEnd`. They have DWARF and an owner, but they are the SDK's runtime
object, not game code, and defining them in our build alters the link: `_init`/`_fini` set
`DT_INIT`/`DT_FINI`, and the `atexit` trio rebinds 114 existing callers under `-Bsymbolic`
(notes in `build/try/draft/rocrt*.txt`).

## Categories and reasons

The checker knows only the letter L, so every exclusion uses it. The reason is recorded in
`config/excluded_functions.csv` (Address, Name, Category, Reason):

| Category | Meaning | Listed in the file |
|---|---|---|
| library | closed-source third-party code with no debug info (FMOD) | no: any L row not in the file |
| sdk-runtime | Nintendo SDK startup code this build cannot define | yes, one row each |
| skipped | game or vendored code that cannot be reproduced or identified | yes, one row each, with the specific reason |

`skipped` is for single functions where the evidence needed no longer exists or the checker
cannot identify the function, and where writing it would mean inventing code. It is not for
functions that are merely hard: those stay U, or are written and marked M. Currently two:

- The two static `qsort_helper` functions of LibTomCrypt (`der_encode_set.c`,
  `der_encode_setof.c`, 644 bytes): vendored and compiled, but with no DWARF and a shared
  name the checker cannot tell them apart. They could move to M if the inventory names are
  ever made resolvable.

The `Blizzard::Lock::RefCounted` destructors (D2 and D0, 24 bytes) were on this list until
2026-11-21. They are emitted only with the class's vtable, which the original unit needed for
Jobs code the linker removed. That code is recorded well enough to write: the DWARF gives the
Job layout and `Job::~Job` (Job.cpp:35) with its size, inline tree and line rows. With
`Jobs.h` and that one destructor written, both RefCounted destructors match and `~Job`
compiles to its recorded 0x144 bytes.

`tools/status_report.py` reports the count and bytes per category and fails if the file lists
a function that is not labelled L. Adding a function to a category means setting its label to
L and adding its row, with a reason, in the same commit.

## What is not labelled L

- LibTomCrypt and LibTomMath also have no DWARF, but their upstream source is identified and
  vendored (`src/Contrib/Contrib/DemonWare/external/README.md`). They are faithful source
  that does not byte-match, so they stay M and count.
- Lua and every other unit with DWARF.

## Changing the set

A function leaves L by getting an owner in `function_files.csv` (through DWARF or
`config/function_file_supplement.csv`) and being set back to U; the landing flow then treats
it like any other function. The FLAC and Vorbis decoders inside FMOD derive from open-source
libraries and could be candidates if their exact versions are ever identified.
`tools/gen_functions_csv.py` keeps existing labels when it regenerates the inventory.

## 2.7.7 Vorbis FFT ownership

Keep the current labels pending an owner decision. The evidence favours **L
(library, FMOD's Vorbis variant)** for `drft_init` (0xb17150) and `drft_clear`
(0xb175c0). Both remain M here. The original link appears to have selected a
different implementation of these two C symbols than the callers expected.
There is no original object map to establish how the linker chose them.

### Callers and callees

Scanning direct branches and relocated pointers in the original finds two calls
to each entry and no pointers to either. All four calls come from the ordinary
OggVorbis `block.c` object.

| Entry | Calls from the ordinary codec | Allocation calls made by the entry |
| --- | --- | --- |
| `drft_init` | `_vds_shared_init` at 0xb47268 and 0xb47274 | +0x48 and +0x5c to `FMOD_OggVorbis_Calloc` (0xab52c0) |
| `drft_clear` | `vorbis_dsp_clear` at 0xb47780 and 0xb47788 | +0x24 and +0x34 to `FMOD_OggVorbis_Free` (0xab5380) |

At both init calls the caller passes the lookup in x0 and the length in w1.
The callee takes a context in x0, a lookup in x1 and a length in w2. Clear
likewise receives a lookup in x0 but interprets it as a context and takes the
lookup from x1. Both pass the context through to the allocator. The ordinary
codec uses `_ogg_calloc` and `_ogg_free` at 0xd68e0 and 0xd6910 elsewhere.
FMOD's own synthesis and DSP cleanup routines use the context-aware allocators.

The FFT block follows FMOD's NNAudio output routines and ends immediately
before Lua. The other four entries have no allocator dependency. The two
calls to `drft_forward` (0xb16ea0) come from `mapping0_forward` in the ordinary
codec's `mapping0.c`, at 0xb51de4 and 0xb51f90. Forward calls `dradf4`,
`dradf2` and `dradfg` at 0xb17610, 0xb17940 and 0xb17b00 respectively. All
four already match the vendored source.

### Compiler and interface controls

The existing 2.7.7 recipe uses Clang 5.0.1, AArch64 Linux, Cortex-A57, GNU89,
unsigned char, PIC, `-O3 -ffast-math -mimplicit-float` and the project's legacy
pass pipeline. With those settings the unmodified `smallft.c` builds init and
clear at 1,128 and 64 bytes. The original has 1,136 and 76 bytes. Disabling
implicit float gives 964 and 64 bytes. Neither lowering optimization to O2 or
Os nor disabling fast math reproduced both routines.

A scratch compile of the vendored source added a leading context argument
to these two entries and forwarded it to generic, declaration-only allocation
and release functions with 32-bit counts. With the existing recipe all six
functions then matched in size and all instruction bits outside relocations.
The three init constants at 0xeb2410, 0xeb083c and 0xeb14e8 also agreed.
The allocation calls still require a different interface. This experiment
does not establish a linked match and would be incompatible with the callers.

The only direct caller found for `_vds_shared_init` was `vorbis_synthesis_init`
at 0xb47884, passing zero for the encoding flag. That skips FFT initialization.
Cleanup has calls for both lookup slots when the backend exists. No runtime
path or audible effect was tested. The evidence does not establish a playback
failure.
