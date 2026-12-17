# 2.7.7 data references and error sounds

These are module offsets. Unless stated otherwise, rebuilt offsets describe the link with #482
and #483 and will move on other links. The evidence standard is in [checker_policy.md](checker_policy.md).

## Reference inventory

For each row, the function shown was the only static user found in each image. The search
covered executable sections, direct branches and address materializations, including GOT
loads through relative relocations. Register definitions and control flow distinguish actual
page uses from instructions that later reuse the register. The offsets of the uses within
each function agree. A reference to a whole object can also serve later accesses to its fields.

| Original | Rebuilt | Bytes | User in both images | Original / rebuilt function | Reference offsets |
| --- | --- | ---: | --- | --- | --- |
| 0xec9100 | 0x2518d0 | 60 | GetSetItemTooltip | 0x66c3c0 / 0xbc8a80 | 0x258 |
| 0x191cab8 | 0x19d6988 | 4 | GetSetItemTooltip | 0x66c3c0 / 0xbc8a80 | 0x7b4, 0x80c, 0x12d8 |
| 0x191cabc | 0x19d698c | 4 | GetSetItemTooltip | 0x66c3c0 / 0xbc8a80 | 0x1318 |
| 0x191cac0 | 0x19d6990 | 8 | GetSetItemTooltip | 0x66c3c0 / 0xbc8a80 | 0x780, 0x12bc |
| 0x191cac8 | 0x19d6998 | 8 | GetSetItemTooltip | 0x66c3c0 / 0xbc8a80 | 0x790, 0x12ec, 0x12fc |
| 0x18fc0e0 | 0x1103a6c | 4 | dmTimeOfImpact | 0x440bf0 / 0x3efd30 | 0x24 |
| 0x18fc0e4 | 0x1103a70 | 4 | dmTimeOfImpact | 0x440bf0 / 0x3efd30 | 0x218, 0x7e0, 0x800 |
| 0x18fc0e8 | 0x1103a74 | 4 | dmTimeOfImpact | 0x440bf0 / 0x3efd30 | 0x838 |
| 0x18fc0ec | 0x1103a7c | 4 | dmTimeOfImpact | 0x440bf0 / 0x3efd30 | 0x7bc |
| 0x1766708 | 0x1102228 | 44 | ExtendedProcessorFeatures | 0xa2a0 / 0x3d5ae0 | 0x4 |
| 0x1162000 | 0x13d2000 | 6,295,552 | nnMain | 0x480 / 0xbbc060 | 0xd0, 0x544 |
| 0x1764038 | 0x19d4038 | 8 | nnMain | 0x480 / 0xbbc060 | 0xc0, 0x534, 0x574 |
| 0xc3683c | 0xfc0770 | 480 | der_encode_setof | 0xc3645c / 0xfc0390 | 0x30c |
| 0xebb7f0 | 0x23e010 | 784 | DisplayError | 0x3d65e0 / 0x812360 | 0x200 |

## Proven identities

**nnMain.** The 0x601000-byte socket configuration fits exactly between two independently
identified objects after alignment. In both images, round the end of the 0x4000-byte
`UserExceptionHandlerStack` up to the next 4 KiB boundary. This gives 0x1162000 and
0x13d2000 respectively. The 0x600000-byte pool starts one page into the configuration and
ends exactly at `sCrashInfoFilePath`, also used by `UserExceptionHandler` (0xd10).
The older symbol gives the same size. The pool type specifies the alignment.
The eight-byte initialization guard is 52 bytes after the file's `LocalLoopbackIpv4Address`
and 24 bytes before `sBuildVersionString` in both images. The file initializer (0xe80)
and exception handler independently reference those neighbours. Both complete objects
start zero-filled. The constructor writes the pool pointer during initialization.

**der_encode_setof.** The supplied comparison function is `qsort_helper@der_encode_setof.c`.
The entire 480-byte callback agrees except for the relocated call at +0x9c, which resolves
to `memcmp` in both images. The link map ties it to the SET OF object. The other local
`qsort_helper`, in the SET object, is 164 bytes. The callback stays L and has a qualified
function identity.

**GetSetItemTooltip slot lists, rechecked on 24eb90d.** The two automatic arrays
in the old source already compiled into adjacent read-only initializers. Giving
those initializers local names and keeping the stack copies preserves the code,
the bytes and the original order in the rebuilt object. The names describe their
roles. The original source spellings are unknown.

| List | Original | Rebuilt | Bytes including terminator | Reference in 0x66c3c0 |
| --- | --- | --- | ---: | --- |
| `sPlayerSlots` | 0xec90c8 | 0x251898 | 56 | +0x230 |
| `sHirelingSlots` | 0xec9100 | 0x2518d0 | 60 | +0x258 |

The contents test in [checker_policy.md](checker_policy.md#naming-an-unverified-address)
applies. Neither array contains a pointer. Search the allocated file-backed sections
of each ELF for both lists separately, then for their concatenation. The player list
is unique. The hireling list occurs twice, but the full 116-byte sequence occurs
exactly once in each image, even before the source change. The other copy at 0xed282c
maps to the already named `sgePaperDollSlots` at 0x255db0. Both 0x9cb0f0 and 0x9cb3a0
use that copy at +0x9c. This distinguishes the two addresses independently of the
tooltip. Redirecting either list to its counterpart, or the hireling list to the
identical copy at 0x255db0, caused three wrong-data mismatches in isolated links.

## Named as a group

Added after the notes below were written. `GetSetItemTooltip` (0x66c3c0) and `dmTimeOfImpact`
(0x440bf0) each leave four private variables unverified. `tools/private_data.py` shows that only the one
function uses them in both images, that their contents agree, and that each group lies at one distance
from the rebuilt one. That is the group case in [checker_policy.md](checker_policy.md#naming-an-unverified-address),
so all eight are named and both functions are `O`.

## Still M before that rule

- **GetSetItemTooltip** (0x66c3c0). The four remaining zero-filled objects at
  0x191cab8, 0x191cabc, 0x191cac0 and 0x191cac8 appear to be the old and new
  Ring of Royal Grandeur IDs and their guards. Only the tooltip uses them in
  either image. It hashes the strings on first use. No independent startup
  writer or pointer to the group was found. The tutorial global precedes the
  group by eight bytes in both images. The next named normal in
  `sub_71006739b0.cpp` is at +0x1c in the original and +0x2164 on the new link.
  `TypeDescriptor_VisualItem` is at +0x70 versus +0x18. There is no second
  consistent neighbour. Four open addresses prevent a single-variable proof.
- **dmTimeOfImpact** (0x440bf0). The 65,534 pointers of `dmWorld::s_aWorlds`
  start at 0x187c0f0 and end at 0x18fc0e0 exclusive. Exactly four 32-bit words
  fit before `s_aFreeCounts` at 0x18fc0f0. The earlier build in the table above
  had an unused fifth word, `dm_toiRootIterCount`, between the two maxima.
  Commit 1eb340d already removed it. The older symbol inventory also lists only
  four counters. There is no evidence of a fifth emitted counter in 2.7.7.
  The binary cannot exclude a source declaration discarded before linking.

  On the new link the four words occupy 0x1103a6c through 0x1103a78, ending
  with `dm_toiRootIterMax`. The four GOT entries at 0x1154a00 and 0x10e2490
  point into their respective groups at offsets 0, 4, 12 and 8. Both groups
  start with 16 zero bytes. The earlier gap has gone, but the rebuilt neighbours
  are `dm_satCacheSeparatedCount` and `dmPoolAllocator::s_objectSizeLookup`.
  The worlds array follows at 0x1104000 and the free counts are at 0x1103f80.
  Only `dmTimeOfImpact` uses the words. Its increments suggest calls and
  distance iterations, and its maximum updates suggest distance and root
  iterations. Neither that interpretation nor GOT order independently
  establishes the four names.
- **ExtendedProcessorFeatures.** Inference: the 44-byte object is the local static
  `s_features`. Its size agrees with the processor structure, but the whole initial value
  is zero. The slot list and boot time variables sit around it in the original. In the
  rebuild the thread variables follow it, moving the boot time variables away. A caller
  receives a copy and supplies no independent reference to the static storage.

## Language buffers in ApplyLanguageRules (0xa444e0)

The three buffers start zero-filled and contain no pointers in either image. The
rebuilt offsets below are from the comparison against f2b9fe5 and can move.

| Name | Original | Rebuilt | Bytes |
| --- | --- | --- | ---: |
| `output8` | 0x1a60438 | 0x19fc2c0 | 2,048 |
| `_ZL6text16` | 0x1a5b060 | 0x19eea78 | 8,192 |
| `_ZL8output16` | 0x1a5d060 | 0x19f0a78 | 8,192 |

**The UTF-8 buffer can be located independently of this function.** The
LanguageRules initializer at 0xa48020 loads the GOT slot for the destructor
of `LanguageRulesGlobals` at +0x30. The preceding slot is the sole relocation
into the buffer. Its target is exactly 0x800 bytes before the uppercase table
that the UnicodeText initializer at 0xa4b950 addresses at +0x1d4 and +0x1d8.
The eight-byte frequency written by `Stopwatch::InitializeForApp` at 0xa49ca0
ends at the other edge of that gap.

| Image | Destructor slot | Preceding slot points to | Uppercase table |
| --- | --- | --- | --- |
| 2.6.2 | 0x10f4ff8 | 0x196e9e8 (`output8`) | 0x196f1e8 |
| 2.7.7 | 0x115a780 | 0x1a60438 | 0x1a60c38 |
| Rebuilt | 0x10f2250 | 0x19fc2c0 (`output8`) | 0x19fcac0 |

The link map places `output8` first in the UnicodeText .bss section. The six
named objects after it have the same offsets in 2.7.7 and the link
(+0x800, +0x2058, +0x38b0, +0x38b4, +0x38b8 and +0x38c0). The stopwatch moved
in the link. Within ApplyLanguageRules, the 0x800-byte copy and the stores at
+0x7fd and +0x7ff account for the full extent.

**The two UTF-16 buffers form a private pair.** With only `output8` named, the
checker accepted the function and left exactly these two addresses unverified.
Each is an array of 2,048 four-byte elements. They are adjacent in both images
with the same displacement of 0x6c5e8 from rebuilt to original. The first is the
destination of ConvertUTF8to16 and the second the source of ConvertUTF16to8.

The conservative scan in `private_data.py` counts even an ADRP that forms an
intermediate page address. Only ApplyLanguageRules references `text16`. For
`output16`, inspect the other candidates returned by `users` with `uses` over
the entire buffer. Each hits just one address, the base of the final page.
Following the register through the offset resolves every such hit.

* In the original, 24 other functions form 0x1a5f000 at 28 sites. The buffer
  ends at 0x1a5f060 exclusive. At 24 sites the next ADD overwrites the page
  register. Four select the language globals (+0x68), two the initialization
  flag (+0xfc) and 18 the nil string buffer (+0x108). SetClientGender stores
  at +0xe8 and returns. At the other three sites, in 0xa489b0, 0xa48bb0
  and 0xa48d80, the page registers X24, X20 and X23 respectively supply
  only two loads of the mutex at +0x100 before restoration.
* In the link, the Constraint initializer at 0xeb3ab0 forms 0x19f2000 at
  +0x24. The next ADD replaces X19 with 0x19f2a78, the first byte of
  `ConstraintParameters_Fields` immediately after the buffer.

For the use count, the scan can stop within a function once it finds a use
and has seen every pointer slot for the buffer. The two XML conversion loops
at 0xecfd50 and 0xecfe80 in this link can also be bounded directly. Their only
nearby page is 0x19ff000, above the end of `output8` (0x19fcac0). They form
the XML buffer at +0xd40 and advance only forward.

This leaves ApplyLanguageRules as the only static user of each buffer in
both images, with the [usual limits on indexed uses](checker_policy.md#naming-an-unverified-address).

## Error sound table

`DisplayError` indexes 32-bit tags by `GameError`. The original address was correct.
The old mixed bootstrap used 185 entries from the earlier version. Generating the
2.7.7 overrides now replaces that include with all 196 entries from the update. The
784-byte table also agrees with the console table digest in `desktop_small_tables.py`.
The mixed and update-only paths produce the same pinned include. Existing mixed
checkouts need to regenerate the private includes before rebuilding.
