# Checker trust policy and P19 audit

Audit baseline: `dd66601b04b24776de7de23a64f5c00f5571bb3d`. This is a source audit
of the checked-out Viking implementation and its reproducible patches, not a fresh
full-game validation. No inventory, ELF or vendored source was changed for this audit.
Any later fixes must retain negative tests and update this document with their evidence.

## What a match currently means

The project completion contract counts only inventory quality `O`. The checker uses
relocation-aware instruction equivalence, including an explicit trap substitution;
this is not literal equality of every byte in independently linked ELF files. A local
`try_file.py` result is provisional and cannot establish relocation target identity.

| Layer | Actual policy | Evidence |
|---|---|---|
| Local object comparison | Equal function size; compare four-byte words after masking relocation-filled bits. CALL26/JUMP26 mask 26 immediate bits, ADR/ADRP mask page/address bits, and supported ADD/LDST relocations mask lo12 bits. Relocation symbol identity is not compared. | `tools/validation/elf.py`: `MASKS`; `tools/validation/scoring.py`: `score`; `tools/try_file.py` |
| Local trap substitution | Original `0xe7ffdefe` accepts a rebuilt BRK of any immediate using mask `0xffe0001f == 0xd4200000`. | `tools/validation/scoring.py`: `score` |
| Full instruction comparison | Equal byte length, then Capstone instruction IDs and usually raw instruction bytes. Branches outside the original function are compared by target name/address; ADRP pairs use data lookup. | `tools/common/viking/src/checks.rs`: `check`, `check_range` |
| Calls and tail branches | Original target must resolve to an inventory/PLT function. Named target must exist in rebuilt symbols or PLT, and rebuilt target address must match it. Unnamed or unknown original targets fail. | `checks.rs`: `check_function_call` |
| Data | Only data represented by the loaded known-data map and recognized addressing forms gets target validation. Unknown references can pass. Data contents are not compared. | `checks.rs`: `KnownDataSymbolMap`, `check_data_symbol`, `check_data_symbol_ptr` |
| Function identity | Bare names use first retained ELF symbol with that name. `name@file` resolves a unique link-map suffix and retrieves the function symbol at its address. | `elf.rs`: `make_symbol_map_by_name`, `resolve_qualified_in_map`, `add_qualified_names` |
| Batch selection | Exact requested original address and name must agree with CSV; no fuzzy matching. Missing/invalid identities report `not-checkable`. Comparisons still use the same FunctionChecker. | `tools/check.rs`: `check_batch` |
| Quality mutation | A successful comparison can promote a row to `O`; a missing row is not a successful comparison. Default full mode can nevertheless exit successfully on missing built symbols. | `tools/check.rs`: `check_function`, `check_all`, `check_batch` |

The configuration `tools/config.toml` does not override
`check_unimplemented_references`, so its effective value is `true`. If set to false,
PLT targets are intentionally skipped; a missing PLT section also returns success
through `?` in that branch. Such a configuration must not be presented as strict target
verification.

## Two-tier O

`O` is **tier 1**. Every selected identity is checker `ok` in both normal and Lua
candidate results; `integration.comparison(before, after, targets)` reports
`regressions == 0` and `owner_not_ok == 0`; no candidate row is `error`; and a
recorded, hash-pinned independent source review exists. The review stays a
non-automated gate. **Tier 2** adds data/relocation target identity, unwind and
build-lineage proof. Tier-2 gaps are tracked per function, never hidden or waived.

Evidence for the split: all 1,525 existing O rows failing the current checker fail
only on proof gaps (unknown original GOT targets, rebuilt undefined GOT targets,
ADRP pairs under indirect flow, unproven jump tables), not on differing instructions.

`data/2.6.2/proof_debt.csv` (`Address,Name,Mode,Category,Reason`) lists every O
identity and mode that is not `ok`. `tools/proof_debt.py` regenerates it from both
modes' checker `result.json` and `functions.csv`; `--check` reports staleness.
Categories are stable slugs of the reason's first line; unknown reasons are `other`.

`tools/tier1.py promote` re-verifies retained receipts (bindings, attempt inputs,
file hashes, complete batch requests) and both modes' results, then changes only the
selected U/M rows to O and replaces their ledger rows in one local commit. It
fails closed on missing/changed receipts, review pins, scope or lineage and never
rebuilds. The commit message and retained `build/tier1-land/` record name the
pending tier-2 proof and review obligations accepted as `safe-uncertified`.
`--dry-run` and `scan` write nothing. `--allow-pruned` admits receipts
whose ELF/map/object copies were deleted, recording a build-lineage gap;
`--descendant` admits a later HEAD that changed no owner, header, toolchain or
checker input. Both are explicit opt-ins. It is a separate tool because recovery
receipts pin the hashes of the recovery validators.

## Findings requiring closure

These findings describe baseline behavior. They do not establish that a specific existing
O row is false; that requires a controlled fixture or revalidation of the affected row.

### F1 — incomplete disassembly can return success

`check_range` iterates `while let (Some(i1), Some(i2)) = (...)` and returns `Ok(None)`
after either iterator stops. It does not assert that both streams consumed every byte.
Equal function lengths alone cannot protect against an unsupported word followed by
changed instructions. The existing trap segmentation fixes the particular NX trap word,
but other undecodable words and asymmetric decode termination remain unguarded.

Required regression: place an undecodable word before a changed suffix, both symmetrically
and in only one stream; neither case may receive an exact result. Also cover non-word-sized
ranges. The comparator must distinguish complete comparison from unsupported decoding.

### F2 — trap equivalence exceeds exact encoding and is inconsistent

`check` accepts NX `0xe7ffdefe` against rebuilt bytes when byte 3 is `0xd4` and the top
three bits of byte 2 are `001`. That predicate does not check the fixed low five bits
required by BRK. For example `0xd4200001` satisfies it but fails the local BRK mask.
Even a valid BRK substitution is an intentional nonidentical encoding, including any
BRK immediate. Retain this as a named policy exception, rather than describing it as
literal byte identity. Tighten the predicate to the same valid BRK mask used locally.

Required regression: valid BRK, identical NX trap, invalid low bits, nontrap replacement,
and changed instructions after a trap. The last case must remain a mismatch.

### F3 — absent data evidence is treated as success

`KnownDataSymbolMap::load` omits CSV data names absent from the rebuilt symbol map.
`check_data_symbol` returns `None` for unknown original addresses; its caller then sets
`diff_ok = true`. `check_data_symbol_ptr` similarly returns `None` for a missing original
GOT section, non-GOT address, unreadable original pointer, unknown symbol, or missing
rebuilt GLOB_DAT entry. Those paths accept a relocated difference without resolving the
target. Plain ADRP accepts a changed page without requiring any subsequent verified use.

Required regression: wrong known data target must fail; unknown/missing data, missing
GOT mapping, direct load/store outside GOT and unconsumed ADRP must be distinguished
from verified equivalence. Closing this comprehensively requires P17 data evidence;
silently counting unchecked references as exact is not a closure strategy.

### F4 — data interior offsets are not preserved

Known-data ranges use rebuilt `st_size` at the original base. `get_symbol` can therefore
identify an original interior address, but `check_data_symbol_ex` compares the rebuilt
address against the symbol base, not base plus original offset. Original `symbol + 8`
versus rebuilt `symbol` can pass, while correct `symbol + 8` can fail. Zero-sized data
never covers even its base; overlapping ranges lack an ambiguity check.

Required regression: equal interior offsets pass; changed/dropped offsets fail; explicitly
cover zero-sized and overlapping symbols. Original range evidence must not be inferred
solely from a potentially incorrect rebuilt definition.

### F5 — normalized instruction paths do not compare every semantic field

The external `B`/`BL` path compares targets but not condition codes. Capstone represents
conditional B instructions under the B instruction ID, so equal targets with changed
branch conditions need explicit coverage. The ADD-pair path compares register IDs and
immediate values but does not explicitly compare operand shifts; the load/store pair
path skips entire memory operands and later compares only their base and displacement.
Index registers, addressing/writeback modes and other encoding bits need validation
before a relocation difference is excused. These are source-inspection risks requiring
executable negative fixtures, not claims about a measured frequency in the game.

The ADRP state tracks forward edges, not a fixed-point control-flow graph. Calls do not
explicitly clear ABI-clobbered pair registers; backward edges are not merged. Retain
forward-join tests and add clobber/backedge cases before claiming complete flow analysis.

### F6 — missing formerly matching symbols need a hard failure

`check_function` prints a warning and returns `CheckResult::Ok` on a missing rebuilt
symbol unless `--warnings-as-errors` is supplied. A missing U row and Library row are
intentionally skipped earlier. Missing O rows remain O. `tools/land.py` invokes the
checker without the flag and then detects lost O rows by CSV status, so that protection
does not independently catch disappearance of a formerly matching symbol.

Required regression: a missing O symbol, including unresolved qualified name, must fail
the acceptance gate. A missing U symbol should remain open. Batch callers must reject
`not-checkable` for every required comparison, not rely on process success alone.

### F7 — duplicate/static ownership and aliases remain evidence-dependent

Qualified suffix resolution rejects zero or multiple matching objects and never falls
back to the bare name. This is a useful protection. However, unresolved qualifiers are
skipped by `add_qualified_names`; default full checking then has the F6 warning behavior.
Bare duplicate names retain the first ELF symbol, with no ambiguity rejection. A stale
map pointing at another existing function address can satisfy the qualified lookup:
the code checks the address's type, not matching ELF name or a map/ELF generation hash.

ELF symbols sharing an address can act as aliases: call checks compare addresses, so
same-address aliases pass. That can be intentional constructor/destructor aliasing, but
it is not proof of original source ownership. Address maps keep the first ELF entry;
the original known-function map keeps the last row per original address. Neither creates
an explicit alias proof or rejects contradictory duplicate metadata.

Required regression: two same-named static functions with different bodies, ambiguous
suffixes, wrong-owner suffix, missing map, stale map, valid same-address alias, and
conflicting alias sizes. Retain source ownership review even after code equality passes.

## Patch provenance and safe validation

`tools/common/` is vendored and must not be hand-edited. Existing project changes are
retained as:

- `tools/patches/0001-viking-compare-across-trap-words.patch`: trap segmentation and
  ADRP state support.
- `tools/patches/0002-viking-name-at-file-link-map.patch`: qualified ownership.
- `tools/patches/0003-viking-batch-checker.patch`: exact batch identity selection.
- `tools/patches/0004-viking-flow-sensitive-adrp-pairing.patch`: forward branch pairing.

New fixes belong in reproducible project patches and should be tested in an isolated
copy with synthetic ELF/CSV/map fixtures. Do not run `tools/check` against shared live
inventory merely to probe a failure: full, single and batch paths can update CSV state.
Keep fixture results separate from original-function progress; no synthetic match adds
an O row. A clean build and full check belong to the serial landing workflow.

P19 is not complete solely because this audit exists. Closure requires retained positive
and negative evidence for the policies above, an acceptance gate that fails closed on
required but uncheckable functions, and explicit accounting for any remaining unchecked
reference classes. P20 must also tie the executed checker binary to the patched source
used to build it; inspection of source alone does not prove the installed binary matches.

## P19 implementation outcome

P19 closed the audit's bounded
implementation work: patch 0005 fixes F1/F2 and the external branch condition portion
of F5; the landing gate now uses `--warnings-as-errors` for F6. Synthetic fixtures cover
correct/wrong known targets, qualified owners, missing symbols and same-address aliases.
The full implemented inventory retains every prior O result. Earlier descriptions in
this document are explicitly baseline findings, not a claim these fixed paths persist.

P19 is complete as an audit with negative tests and revision/toolchain evidence. Remaining
remediation is not waived: P19-F01 covers F3/F4, P19-F02 covers residual F5, and P19-F03
covers F7. Their acceptance criteria live in `config/project_jobs.json`. P20 clean-build
reproducibility remains separate.

## P19-F02 follow-up

Patch 0006 closes the residual F5 operand and direct-control-flow work: 27 executable
fixture groups pass, while the isolated full regression conservatively rejects 423
existing O rows with unresolved indirect flow. None is silently credited as freshly verified. The installed checker and
live inventory remain unchanged. P19-F04 tracks indirect-target proof and rollout.
F3/F4 and F7 remain open under P19-F01 and P19-F03.

## P19-F03 follow-up

Patch 0007 closes F7's bounded identity checks: ambiguous bare functions and
conflicting aliases are rejected; qualified lookup requires matching ELF metadata
and link-time SHA256 provenance. It also closes PLT, literal-qualifier and exact-name
fuzzy-selection bypasses.
All 40 fixture groups pass, and the full 14,644-row comparison adds no rejections
relative to patch 0006. The existing 423 indirect-flow failures remain under P19-F04;
the installed checker is not replaced. F3/F4 remain P19-F01. Source ownership review
remains necessary: unsigned link provenance detects stale artifacts, not deliberate
rewriting of the artifacts and record together.

## P19-F04 bounded follow-up and deferrals

Patches 0008 and 0009 add guarded switch-table proof and recognized GOT slot
identity/offset checks. The pinned
full regression distinguishes fresh candidate acceptance from existing
O labels. Unknown indirect targets and unsupported switch shapes remain conservative;
R2's inferred tail calls are not treated as proven external targets. This does not
close all F3/F4 data-reference gaps or deploy a new installed checker.

Residual jobs are explicitly deferred in `config/project_jobs.json` with evidence-based
reopen conditions. Do not repeat the broad classification/audit on unchanged inputs
or infer closure from deferred status. Use another actionable job until a stated
trigger is met.

## P19-F01 follow-up: literal ADRP pages under unmodeled flow

Patch 0010 closes the unsupported-flow part of F3's unconsumed-ADRP finding. A
reachable BR or interior BL makes patch 0006 decline pair normalization, so no
ADRP pair reaches a use. The ADRP arm never compared its page, however: a changed
page passed whenever its lo12 use happened to be raw-equal, including with a wrong
target. Such functions now also require literal ADRP bytes. The rejection is
reported after the rest of the comparison, so existing diagnostics are unchanged.

`UIInventory::Console::FilteredInventoryView::sUpdateItemsForFilter`
(`0x710013c000`) ends in a memory-loaded tail `br`. It passed only because its five
rebuilt GOT loads coincidentally kept the original lo12 offsets. Unrelated link
layout changes flipped it to a mismatch with a byte-identical object. Rerunning
15,813 identities on four fresh links changed exactly this status in each baseline
link and nothing in either candidate link. Fresh setup therefore reports 1,525
unverified existing O rows in each mode instead of 1,524; this identity remains
under P19-F04-TAIL. `tools/test_checker.py` covers BR and interior BL, ADD and LDR
uses, right and wrong targets, trap segments and supported-flow controls.

Supported-flow variants remain open under P19-F01: a pair dropped at a conflicting
join, changed ADRPs reachable only outside the direct CFG (for example landing pads),
uses that are never normalized and ADRPs clobbered before any use.

## P19-F01 follow-up: references the symbol table cannot name

Until patch 0017 a wrong data address could pass in three ways:

- A direct load or store (`ADRP` + `LDR`/`STR`) was never compared, even when the
  original address had a name. Only `ADD` and GOT uses were.
- An original address without a name in `functions.csv` or `data_symbols.csv`, or with a
  name absent from the rebuilt image, was taken as correct.
- 2.7.7's `main.elf` has no `.got` section header, so its GOT loads were not recognized
  as GOT loads. The checker now takes the range between `.got.plt` and `.init_array`.

Patch 0017 compares every `ADRP` pair. Where the symbol table has no answer it looks at
what the two images hold, in this order:

1. An address of code must be the same function.
2. A load or store compares as many bytes as it moves. An address (`ADD`) compares the
   whole rebuilt object when it has a size, otherwise the text string, otherwise one byte.
   Relocated pointers must sit at the same offsets; their targets are not followed.
3. The rebuilt address must not belong to data that is known to be somewhere else in the
   original.

A contradiction is a mismatch. Equal read-only contents without pointers are proof. Anything
else, such as an unnamed variable in `.bss`, is accepted but listed per function as
`unverified_data` in the batch JSON. **A non-empty list is missing proof: do not promote the
function to O** until the address has a row in `data_symbols.csv` or another independent
proof. Existing O rows with such a list keep their label and remain under P19-F01.

An image with a real `.got` header keeps the stricter rule of patch 0009: a GOT slot without
known identity is rejected. `tools/test_checker_data_references.py` covers right and wrong
targets for each case without game files.

### Patch 0018: two more proofs

- An address whose byte is NUL is the string literal `""` when, in both images, it stands
  between two texts in a string pool. The end of another string and zero data stay unverified.
- A GOT slot that the rebuilt image leaves undefined is proven when the symbol it asks for is
  the name `data_symbols.csv` gives the original address, with no addend. Another name is a
  mismatch. Images with a `.got` header still reject every undefined target.

### Patch 0019: local names, linker symbols and unique constants

- `data_symbols.csv` accepts `name@File.cpp`, as `functions.csv` does, for file-local data whose
  name several files define. The link map picks the copy. A name that fits no file, or more than
  one, proves nothing.
- A listed symbol that the linker itself defines in the rebuilt image, such as `__dso_handle`, is
  compared with the address the linker gave it.
- A constant without a symbol is proven when the same 16 bytes, free of pointers, are at both
  addresses and appear exactly once in the read-only data of each image.

### Patch 0020: jumps through a checked callback

`if (callback) callback(...)` at the end of a function compiles to a null check and `BR`. Patch
0014 proves that such a jump leaves the function only when the load sits directly before it, so
the null check in between left the whole function unproven. The register is now followed back
along every path. Each path must end at a plain 64-bit load, or at a register move from an
argument. Address arithmetic, other loads, a call that destroys the register, or a register the
function never sets still refuse the proof. Patch 0014 looked at one path only and could miss a
local address arriving on another; that is now refused too.
`tools/test_checker_tail_calls.py` covers right and wrong cases without game files.

### Patches 0021 to 0026: more jump-table proofs

- 0021 fixes how patch 0013 finds a table address that is set once before a loop. It visited code
  in address order and recorded "unknown" for a block whose predecessors it had not seen yet. In a
  loop that answer then kept itself alive. Such a block now waits, as in the tail-call analysis. A
  loop that changes the register is still refused.
- 0022 follows copies of the table index. Unoptimised code (Lua, LibTomCrypt) copies the index,
  stores the copy on the stack, compares with a `SUBS` that overwrites the original and reloads the
  copy. A register or stack slot counts as the index only when it holds the same zero-extended value
  within one straight run of code. A store that overlaps the slot, a store through another base, a
  call or a moved stack pointer ends the proof.
- 0023 allows up to eight scheduled instructions between the compare and its branch, instead of one
  store. Only encodings that cannot change the flags are on the list (stores without writeback,
  `ADRP`, `ADD`/`SUB` immediate, constants and register moves), and what they overwrite is tracked.
- 0024 accepts a dispatch that a rotated loop enters from several places. Each entrance must pass
  the whole guard proof by itself, with the same limit and the same table address.
- 0025 proves more indexes to be within the compared limit. It follows register copies back through
  earlier branches while there is only one way to the compare. It treats the same bits taken twice
  from one register (`AND` with a low mask, `UBFX`) as equal. And it knows a 64-bit index equals the
  32-bit value compared when every path to the compare clears the high half.
- 0026 accepts `CCMP Rn,#limit` as the limit check when the flags it sets on a failed condition mean
  "higher", so that the bounded edge is only reached after a real comparison. It also lets more
  instructions stand between the compare and its branch: logical and bit-field operations, register
  additions, register-offset stores, and branches that do not change the flags. Loads stay refused.

- 0027 follows four more layouts of the same dispatch, under the same guard and table checks:
  - Up to sixteen instructions, instead of four, may stand between the load of the entry and the
    jump. Each must still leave the target, entry and base registers alone. A vector register no
    longer counts as the general register with the same number. Instructions that move a vector
    value to a general register (`FCVTZS`, `FMOV Xd`, `UMOV`) still do.
  - The load may overwrite its own base register when the `ADD` uses a copy. Both registers must
    hold the same proven table address at the load.
  - The check of the limit may be reached through the taken edge of another branch on the same
    flags, as long as there is only one way to it.
  - Shifts by a register and conditional selects may stand between the compare and its branch. They
    read flags at most, and what they overwrite is tracked.

`tools/test_checker_switches.py` has right and wrong cases for each.

### Patch 0028: constants that begin alike

Patch 0019 proves an unnamed constant by 16 bytes that appear once in each image. Two constants that
begin alike failed that. The run now grows in steps of 8 up to 64 bytes until it is unique in both.
Every byte of the run must be equal and free of pointers, so a run that goes on into the next constant
asks for more agreement, not less. Constants that are alike for all 64 bytes stay unverified.

### Patch 0029: tables read behind a range check

The compiler turns a switch that only picks a value into a range check and one indexed load. The table
has no name, so it stayed unverified unless it was unique. When the function itself limits the index,
the number of entries it can read is known, and comparing those entries compares everything it can see:

- The index is a 32-bit register that the load scales by its own width. A 64-bit index counts when the
  compared value came from a load that extends it. The limit is `CMP Wn,#imm` with `B.HI` or `B.HS`
  leaving, or a `CSET`, which gives two entries.
- From the compare to the load there is one straight way in, and nothing changes the index.
- The address has no other use: no path reads the register again before it is overwritten.
- A second test on the way, such as a bit mask, ends the proof. What the table holds for values the
  mask leaves out is the compiler's choice.

Different entries are a mismatch. When entries are pointers, the rebuilt table must be a constant that
only the dynamic linker fills in (`.data.rel.ro`; the original's sections do not tell these apart), and
each entry must lead to the same string, function or named data. If one of them cannot be proven, the
table stays unverified.

This proved the tables in 41 functions already marked `O` and in ten others. It also found a missing
case in `RActorsACDAttributeChanged`: the count of buff icon 20 went to icon 0. Nothing else in that
function differed.

The tests are in `viking/src/value_tables.rs`, which the patch adds. Run them with `cargo test` there.

### Patch 0030: vector code before a table jump

Patch 0027 lets sixteen instructions stand between the load of the entry and the jump, and knows a few
floating-point ones that cannot touch a general register. Vector functions schedule whole calculations
there. All SIMD instructions now count as writing only vector registers, except `SMOV` and `UMOV`, and
up to 128 instructions may stand in between. Each must still leave the target, entry and base registers
alone, and the guard and table checks are the same.

### Patch 0031: tables behind other tables, and loads that move their base

A jump table counts only when every jump in the function is understood. Four things kept the checker from
understanding some of them:

- **Order.** Code behind one table may hold the next one. The second table's address is only known there
  once the first table's targets are, so the tables are now tried again for as long as that proves another.
  As before, every table must then pass a second time with all targets in place.
- **Distance.** The guard may be more than 128 instructions before the jump and branch to it. The branches
  that lead to the dispatch are now tried as well.
- **Reused registers.** Once `ADD` has made the target, the code may reuse the registers it came from. Only
  the target must stay until the jump.
- **Stores.** Up to sixteen instructions instead of eight may stand between the compare and its branch.

It also **closes a gap**. The disassembler doesn't list the loaded register for loads like
`LDR Wt,[Xn,#imm]!`, so the checker thought the register still held its old value. A table index replaced
that way after its range check was accepted. The patch reads these registers from the instruction itself.
No function marked `O` depended on it.

### Patch 0032: number tables that look like text

An unnamed address that holds the same printable text in both builds counts as the same string. Small
numbers can look like text too: 18000 is stored as `PF` and two zero bytes. A table that began with
such a number was accepted as that string, whatever came after it, so a wrong address that landed on
another 18000 passed. The wrong-reference tests found this in a function that wasn't marked `O` yet and
in one that was, 1605c0, where two wrong addresses for its second table passed.

An address is now never a string when the code looks up 2, 4, 8 or 16-byte values in it by an index,
or adds an index multiplied by a power of two to it. Such a table needs the same proof as any other,
and where patch 0029 knows its size, the whole table is compared before anything else.

Patch 0029 only knew loads that scale the index themselves. When two tables are read with one index,
the compiler multiplies it once, before both loads (`SBFIZ Xd,Xn,#2,#32`). The size is now known there
too: the multiplier must equal the load's width, and the register it multiplies needs the same range
check. 1605c0's tables are proved this way, and every function marked `O` still passes.

### Patch 0033: an index copied long before its range check

The compiler may copy a switch value into two registers at the top of a function, compare one copy
and look up the table with the other. The checker only followed copies back to the nearest place
where two paths meet, so it couldn't tell that the two were still equal.

It now finds the registers with equal low halves at that place, over every path from the start of
the function. Only a plain register move makes two registers equal, and anything that writes one of
them, a call included, ends it. The index must still have a zero upper half, and after the tables are
found everything is proved again with all their targets in place.

This changes the expected result of one earlier test. "Another way to the compare" was refused
because the checker couldn't see along both ways. The copy is the same on both, so it now passes,
and two new cases where the second way replaces a register are refused.

### Patch 0034: tables behind a second test

Patch 0029 stopped at a second test between the range check and the lookup, such as a bit mask, and at
any place where paths meet. A compiler may put both there, and calls as well: `sProcessGrouping` checks
the locale, tests a mask, calls two functions and only then reads its table of separators.

The range check still limits the index when every path back from the lookup reaches one before anything
writes the index register, a call included. A path that reaches the start of the function first, or code
that nothing is known to lead to, ends the proof. With several checks the largest limit counts.

The second test may leave out some entries, and what the table holds there is the compiler's choice. So
the table is proven only when **every** entry up to the limit is equal, those included. A difference
proves nothing either way and the table stays unverified, as before. Where patch 0029 applies, a
difference is still a mismatch.

Over all functions in the linked build this changed five results and no status: the tables of a4ae10,
0b6b80 and 230bd0 are proven, and 0737d0 and 0738e0 each have one unproven address fewer.

### Patch 0035: a page kept on the stack

Unoptimised code forms the page of a table once, stores it on the stack around calls and loads it back
before every use (`ADRP`, `STR X,[SP,#n]`, then `LDR X,[SP,#n]` and the access). The checker lost the
page at the store, so every later use was refused. der_encode_utctime in LibTomCrypt does this.

The page is now followed through the slot when, in the whole function:

- exactly one instruction writes any byte of the slot through `SP` or `x29`, a plain 64-bit store, and
  it lies on every path to the load,
- the distance of `SP`, and of `x29` where it is the base, from `SP` at the entry is known at every
  access to the frame,
- every other stack address the function forms lies above the slot, and
- `SP` and `x29` are not used in any way the checker doesn't know. Code that is not reached from the
  entry may not touch the frame at all.

A bare page, without the low bits of the address, is never a value of the source program. The slot is
the compiler's own, so no pointer leads to it and stores through other registers don't count. Anything
else ends the proof and the use is refused as before. The address itself still has to pass every check.

Over all functions in the linked build this changed one result: der_encode_utctime passes.

### Patch 0036 — a byte load before a switch branch

In `dmJoint::Create` the compiler reads a byte between the comparison and the branch.
One `LDRB Wt,[Xn,#imm]` with an unsigned offset can now occupy one of the existing
16 places there. It leaves the flags alone. The checker must see the write to the
whole destination register, so it forgets the old address, value and copies held
there. The same bounded, zero-extended index must still reach the table load.
Writeback, a changed flag, a missing base or a way around the comparison fails.
This exception applies only to switch guards.

### Patch 0037 — copying the switch base after the load

In `ACDInventoryIterateSlot`, X9 holds the table address when the code reads the
entry. It then copies X9 to X10 and reuses W9. The checker follows the unshifted
64-bit add back through one full register move to the register used for the load.
The old base must survive to the move, the copy and entry to the add, and the
result to the jump. Only register moves and constants may be interleaved in this
form. No branch may enter partway through. The range check still has to bound
the index used by the signed word load.

### Patch 0038 — a callback saved only on the recursive path

`sAnimTreeNodeRecursiveAnyTrueCallback` can jump to its fifth argument in X4
without touching it. On the other path it saves X4 once in a private eight-byte
stack slot before calling itself. A call loses X4. Only a full reload from that
slot recovers the argument. Both paths must reach the same tail jump.

The checker waits for the switch edges and follows each path from entry. It visits
a loop again whenever the state of X4 or its slot differs. A path that arrives
without the argument, a second store, an address taken into the frame or an
unknown jump ends the proof. The frame has one fixed size. Each exit must reload
the saved pairs, including the return address, and restore the stack pointer.
An untouched register alone still proves nothing.

### Checks for 0036 through 0038

The patches apply separately or together after 0035 on `73b51f9`. The tests in
`tools/test_checker_switches.py` and `tools/test_checker_tail_calls.py` include a
case where only a table entry leads to a path that destroys the callback.

On the same 2.7.7 link, comparing all 37,005 inventory rows with 0035 changed
only the three results below. Each went from a mismatch to a match with no
unverified data. The checker still compares every destination in order in both
images, checks the table's owner and extent, and repeats the proof with the
table edges in place.

| Patch | Function | Wrong references tried / accepted | Wrong table entries tried / accepted |
|---|---|---:|---:|
| 0036 | `42b7e0` | 78 / 0 | 7 / 0 |
| 0037 | `488690` | 20 / 0 | 21 / 0 |
| 0038 | `1198b0` | 12 / 0 | 7 / 0 |

Each table trial changed one entry to a different valid destination in the same
function, including each repeated entry. The nine recursive calls have no linker
relocations. Changing each twice gave 18 more refusals.

No previous O used these exact forms. As controls, `tools/wrong_reference_trials.py`
also tried 20 previous matches in each related group. Switches with instructions
between the comparison and branch rejected 318 of 318 changes, switches with
an earlier base copy or instructions around the add rejected 612 of 612, and
indirect tail calls rejected 176 of 176.

### Naming an unverified address

`data_symbols.csv` may name an address from the linked build only with evidence beyond the
function being graded. The rows added with patches 0018 and 0019 each pair one original address with one
rebuilt address in every function that passes, and also have at least one of:

- the same contents, with the same functions, strings or named data behind every pointer;
- named neighbours on both sides, in the same order and within 16 bytes of the same distance;
- at least two named neighbours within 2 KiB at exactly the same distance, and none that
  disagrees;
- writable data that at least two matched functions use, always as the same pair. Swapping two
  such variables everywhere would only rename them;
- zero-filled, file-local data that only its own file's start-up function refers to in the
  original.

One more case, added later, covers data that a single function uses, such as a static local variable.
Nothing else can confirm such a name. But no other code reads or writes the variable either, so a wrong
choice could only give a private variable another name. All of these must hold:

- only that function uses it in the original, and only the same function does in the linked build;
- both have the same size and starting contents, and hold no pointer. The original has no recorded
  size, so the size of the rebuilt one is compared;
- the function matches otherwise, and this is the only address it leaves unverified, or it leaves
  several and they pass as a group.

For a group, every address the function leaves unverified must be in it, each must pass the first two
tests alone, and all must lie at one distance from the rebuilt variables. That keeps their order and
spacing, so no two can trade places. Once named, the checker compares every use with its own variable,
so code that used one variable where the original uses another would fail. What stays open is only
what the original called them. Without the one distance, nothing tells which is which, and all stay
unverified.

`tools/private_data.py` checks this. It follows the addresses a function forms along every path,
through calls, indirect jumps and pointers the code loads. When it is not sure, it counts a use. It
cannot see a use through an index from another object. The wrong-reference trials must still pass.

A third case covers the constant tables one function declares as static locals, such as the field
offsets in a protobuf `AssignDesc` function. The compiler writes them out together, in order, but many
hold the same few bytes, so contents cannot tell them apart. Such a table may be named when at least
two other tables of the same function already have names, every table of that function, named or not,
sits at exactly the same distance between the two builds, and each has the same contents in both. The
function must match otherwise and the wrong-reference trials must still pass. Tried on tables that
already had a name, by leaving each one out in turn, this gave the recorded name 374 times out of 374.

Tried on addresses that already had a name, the first three gave the recorded variable 5,659
times out of 5,659. The fourth agreed 3,252 times out of 3,259. Five of the seven others were
another spelling of the same name and one is `__dso_handle`. The last was an error in the table:
`0x10aa834` was listed as `nScrollSpeed`, which starts at 1, but the original holds -1 there.

Names carried over from 2.6.2 by position are not evidence either. 99 `DT_*_MESSAGE` pointers and
the `D3::Items` offset tables were off by some entries because 2.7.7 added message types. The
original settles the pointers itself: each one leads to a descriptor that a start-up function
stores next to its type name, for example `"GBIDDataMessage"`. All 543 such rows that can be read
this way now agree with both images.

### Interchangeable DemonWare start-ups in 2.7.7

The three start-ups at `bf3ab0`, `bf71e0` and `bf86c0` may be graded **as a set**.
Which file owns which address is a choice. The evidence does not identify the original
owner of any of the three. A different choice can only permute private labels.

- Set aside these three rows. Subtract the already assigned DemonWare start-ups from
  the linked source files with start-ups. Exactly three files must remain, one each
  of `bdContentStreamingBase.cpp`, `bdFileMetaData.cpp` and `bdSummaryMetaHandler.cpp`.
  This depends on the current source set and existing owners. It cannot detect an
  original file missing from the reconstruction or prove an earlier assignment.
- In both images each function has one entry in the start-up array, no other pointer
  to its code and no direct branch, call or fall-through into it. All 144 bytes must agree after
  resolving the three calls to the same target and the three address pairs to the
  same offsets in each function's own block.
- The 28-byte blocks are disjoint, start at zero, contain no pointers and have no
  incoming pointers. Each has exactly one user, its own start-up, in both images.
  The same limits on detecting indexed uses apply as for `tools/private_data.py`.
- Move each file with its three qualified data names. All six assignments must pass
  the linked checker with no unverified data. The ordinary wrong-reference trials
  still apply to the chosen names.

Run `python3 tools/startup_set.py` after the linked build. It uses temporary inventories
for the assignments and checks the 14 previously assigned start-ups as controls.

The linked build at `d1b8655` passed all six assignments. Thirteen controls still passed
when their files and private names were rotated together. The rule excludes `bdNet.cpp`
because its IPv4 fields begin at byte 24 instead of 16. No control changes owners.

The check needs both ELFs to expose their start-up arrays. It follows every arm of a
bounded forward switch when the guard and table prove all destinations. It treats a
loop indexing a different named buffer as a use of that buffer when the fixed offsets
fit inside it. This checks static references. It cannot rule out an out-of-bounds index
from another object.
