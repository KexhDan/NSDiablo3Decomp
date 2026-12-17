# 2.7.7 data references and error sounds

These are module offsets. Rebuilt offsets describe the linked comparison with #482 and #483
and will move on other links. The evidence standard is in [checker_policy.md](checker_policy.md).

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

## Still M

The following whole candidate objects agree byte for byte. Their addresses still lack
independent proof under the naming rule. No data rows were added for them.

- **GetSetItemTooltip.** The 15-entry hireling slot list, including its terminator, occurs
  twice in each image. The separate copy at 0xed282c is named and used by both
  `PowerGetPetTypeFromItemSlot` and `sGetCurrentItemPassivePowerHostItem`. The tooltip's copy has no distinct rebuilt symbol.
  Inference: the two 4-byte objects hold the old and new Ring of Royal Grandeur IDs and
  the two 8-byte objects are their guards. The two string hashes and guard paths occur
  only in this function. The tutorial global is eight bytes before the group in both
  images, but the following named objects move. An independent identification of the
  four zero-filled objects and a way to distinguish the two slot lists are missing.
- **dmTimeOfImpact.** The 65,534 pointers of `dmWorld::s_aWorlds` start at
  0x187c0f0 and end just before 0x18fc0e0. The next named object,
  `s_aFreeCounts`, starts at 0x18fc0f0. Exactly four 32-bit words fit in the gap.
  The four consecutive GOT entries at 0x1154a00 point to offsets 0, 4, 12 and 8
  within it. Inference: the increment at entry counts calls, the loop increments
  count distance iterations, and the two maximum updates track root iterations
  and distance iterations, respectively. The earlier rebuild in the table above
  included an unused `dm_toiRootIterCount` at 0x1103a78. No code referred to it.
  Removing it puts `dm_toiRootIterMax` at 0x1103a78 in the comparison based on
  4cb4d6f. Both groups now contain the same 16 zero bytes and have the same GOT
  target order. A scan of each word in both images still finds only
  `dmTimeOfImpact`. The named neighbours differ in the rebuild, and four
  unverified addresses preclude the single-variable proof. Keep M until
  independent evidence identifies the individual words.
- **ExtendedProcessorFeatures.** Inference: the 44-byte object is the local static
  `s_features`. Its size agrees with the processor structure, but the whole initial value
  is zero. The slot list and boot time variables sit around it in the original. In the
  rebuild the thread variables follow it, moving the boot time variables away. A caller
  receives a copy and supplies no independent reference to the static storage.

## Error sound table

`DisplayError` indexes 32-bit tags by `GameError`. The original address was correct.
The old mixed bootstrap used 185 entries from the earlier version. Generating the
2.7.7 overrides now replaces that include with all 196 entries from the update. The
784-byte table also agrees with the console table digest in `desktop_small_tables.py`.
The mixed and update-only paths produce the same pinned include. Existing mixed
checkouts need to regenerate the private includes before rebuilding.
