#!/usr/bin/env python3
"""Prove the 2.7.7 DemonWare startup set against a linked build. No inventory writes."""
import csv
import hashlib
import itertools
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

from indirect_flow_evidence import decode_adrp
import private_data as pd
from validation.elf import MASKS
from wrong_reference_trials import read_map

ROOT = Path(__file__).resolve().parents[1]
DATA, BUILD = Path("data/2.7.7"), Path("build/2.7.7")
DW = "Contrib/Contrib/DemonWare/"
PREFIX = "_GLOBAL__sub_I_"
TARGETS = (0xbf3ab0, 0xbf71e0, 0xbf86c0)
FILES = tuple(DW + "bdLobby/bdContentStreaming/" + name + ".cpp" for name in
              ("bdContentStreamingBase", "bdFileMetaData", "bdSummaryMetaHandler"))
SIZE, WIDTH = 144, 28
NAMES = {0: "_ZN2nn3ldnL14ZeroMacAddressE", 8: "_ZN2nn3ldnL19BroadcastMacAddressE",
         16: "_ZN2nn3ldnL24LocalLoopbackIpv4AddressE"}
# SHA-256 of the common object body with the nine relocation fields cleared.
BODY = "6a9f202823d5de525231549459b061d142142d957fe3fcb036f59ccd8ac14713"


def remaining(files, owned):
    files, owned = tuple(files), tuple(owned)
    if len(set(files)) != len(files) or len(set(owned)) != len(owned) or not set(owned) <= set(files):
        raise ValueError("duplicate or absent startup file")
    left = tuple(sorted(set(files) - set(owned)))
    if left != FILES or len(left) != len(TARGETS):
        raise ValueError(f"unexpected remaining files: {left}")
    return left


def assignments(files, check):
    if tuple(sorted(files)) != FILES:
        raise ValueError("incomplete set")
    count = 0
    for order in itertools.permutations(files):
        if not check(dict(zip(TARGETS, order))):
            raise ValueError(f"checker rejected assignment {order}")
        count += 1
    return count


def page_address(words, index, start):
    page = decode_adrp(words[index])
    if page is None:
        raise ValueError("missing page reference")
    return ((start + 4 * index) & ~4095) + page[1] + ((words[index + 1] >> 10) & 4095)


def decode(image, start):
    """The pinned body stores two MACs and three IPv4s. Resolve every variable field."""
    words = list(struct.unpack("<36I", image.read(start, SIZE)))
    calls = set()
    for i in (7, 15, 21):
        calls.add(start + 4*i + 4*pd.signed(words[i] & MASKS[283], 26))
        words[i] &= ~MASKS[283]
    places = []
    for i in (23, 27, 8):
        places.append(page_address(words, i, start))
        words[i] &= ~MASKS[275]
        words[i+1] &= ~MASKS[277]
    if len(calls) != 1 or hashlib.sha256(struct.pack("<36I", *words)).hexdigest() != BODY:
        raise ValueError(f"unexpected startup body at {start:#x}")
    base = places[0]
    return base, tuple(p - base for p in places), calls.pop()


def direct_target(word, pc):
    if word & 0xfc000000 == 0x94000000:  # BL also falls through in private_data.branch
        return pc + pd.signed(word & MASKS[283], 26) * 4
    return pd.branch(word, pc)[0]


def paths(image, words, start):
    """Avoid treating a proved forward switch as a loop back through earlier string code.

    Recognize a single SUB W8 / CMP / B.HI guard, a load into X23, then
    ADRP+ADD X9 / LDRSW X8,[X9,X8,LSL #2] / ADD X8,X8,X9 / BR X8.
    Follow every arm with private_data.uses. Other jumps retain its full overestimate.
    """
    jumps = [i for i, w in enumerate(words) if w & 0xfffffc1f == 0xd61f0000]
    if len(jumps) != 1 or jumps[0] < 8:
        return [words]
    i = jumps[0]
    sub, cmp, hi, load, page, add, entry, combine, jump = words[i-8:i+1]
    if not (sub & 0xffc003ff == 0x51000108 and cmp & 0xffc003ff == 0x7100011f
            and hi & 0xff00001f == 0x54000008 and load == 0xf9400137
            and page & 0x9f00001f == 0x90000009 and add & 0xffc003ff == 0x91000129
            and entry == 0xb8a87928 and combine == 0x8b090108 and jump == 0xd61f0100):
        return [words]
    for j, w in enumerate(words):
        dest = direct_target(w, j*4)
        if dest is not None and ((i-8)*4 < dest <= i*4 or j > i and 0 <= dest <= i*4):
            return [words]  # a path bypasses the guard or could visit this dispatch twice
    table, size = page_address(words, i-4, start), 4 * (1 + ((cmp >> 10) & 4095))
    if (not any(a <= table and table+size <= a+n and flags == 4 for a, _, n, _, flags in image.loads)
            or any(table-8 < p < table+size for p in image.pointers)):
        return [words]
    offsets = {table + k - (start + i*4) for k, in struct.iter_unpack("<i", image.read(table, size))}
    if any(k % 4 or not 0 < k < (len(words)-i)*4 for k in offsets):
        return [words]
    # Only the analysis graph changes. Neither the ELF nor the checker's input changes.
    return [words[:i] + (0x14000000 | (k // 4),) + words[i+1:] for k in offsets]


def separate_object(words, start, seeds, objects):
    """Can every nearby page reference only identify a different, sized object?

    A loop indexing another array is not evidence of a reference beyond its end.
    Require an exact ADRP+ADD into that object and bound even the sum of all
    fixed displacements without repeating an instruction. Keep scanning if unsure.
    """
    for i in seeds:
        page = decode_adrp(words[i])
        if not page or i+1 == len(words) or words[i+1] & 0xffc003ff != 0x91000000 | page[0]*33:
            return False
        if page_address(words, i, start) not in objects:
            return False
    reach = 0
    for i, w in enumerate(words):
        if w & 0xff800000 in (0x91000000, 0xd1000000):
            if i-1 not in seeds:
                reach += ((w >> 10) & 4095) << (12 if w & 0x400000 else 0)
        elif w & 0x3a000000 == 0x28000000:
            reach += (abs(pd.signed(w >> 15 & 127, 7)) + 2) * 16
        elif w & 0x3a000000 == 0x38000000:
            reach += 16 + ((w >> 10 & 4095) * 16 if w & 0x01000000 else abs(pd.signed(w >> 12 & 511, 9)))
    return all(reach < objects[page_address(words, i, start)] for i in seeds)


def check_predecessor(image, start):
    # An entry after a return, an unconditional jump or UDF #0 padding is isolated.
    previous = image.read(start - 4, 4)
    if previous and any(previous) and pd.branch(int.from_bytes(previous, "little"), start - 4)[1]:
        raise ValueError(f"possible fall-through into {start:#x}")


def verify_image(image, functions, blocks, named):
    """Check every byte, including padding. Batch the address walk over all blocks."""
    data = {p: f for f, base in blocks.items() for p in range(base, base+WIDTH)}
    code = {p: f for f in blocks for p in range(f, f+SIZE)}
    if len(data) != WIDTH*len(blocks) or len(code) != SIZE*len(blocks) or data.keys() & code.keys():
        raise ValueError("overlapping members")
    slots = {p for s in image.sections if s[1] == 14 for p in range(s[3], s[3]+s[5], 8)}
    entries = []
    for p, dest in image.pointers.items():
        if dest in code:
            if dest not in blocks or p not in slots:
                raise ValueError(f"non-startup pointer into {code[dest]:#x}")
            entries.append(dest)
        if dest in data or p in data or p+7 in data:
            raise ValueError(f"pointer to or inside private data at {p:#x}")
    if sorted(entries) != sorted(blocks):
        raise ValueError("expected exactly one startup slot per member")
    pointers = {}
    for function, base in blocks.items():
        check_predecessor(image, function)
        if not any(flags & 2 and a <= base and base+WIDTH <= a+total for a, _, _, total, flags in image.loads):
            raise ValueError(f"not writable data at {base:#x}")
        if image.read(base, WIDTH) != bytes(WIDTH):
            raise ValueError(f"nonzero or missing block at {base:#x}")
        first = max((p for p in named if p < base), default=0)
        pointers.update((p, t) for p, t in image.pointers.items()
                        if t is not None and max(first, base-pd.REACH) <= t < base)
    near = pd.Near(range(min(data), max(data)+1), set(pointers) | set(code))
    wanted, users = set(data) | set(code), set()
    objects = {p: n for items in image.symbols.values() for p, n, kind in items
               if kind == 1 and n >= 4096 and p+n <= min(data) and p >= near.first
               and not any(p <= slot < p+n for slot in pointers)}
    for start, size, name in functions:
        words = struct.unpack(f"<{size//4}I", image.read(start, size & ~3))
        seeds = set()
        for i, w in enumerate(words):
            pc = start + i*4
            dest = direct_target(w, pc)
            if dest in code:
                raise ValueError(f"branch from {pc:#x} to {dest:#x}")
            if w & 0x1f000000 == 0x10000000:
                offset = pd.signed((w >> 5 & 0x7ffff) << 2 | w >> 29 & 3, 21)
                address = (pc & ~4095) + offset*4096 if w >> 31 else pc + offset
                if address in near:
                    seeds.add(i)
        if seeds and not separate_object(words, start, seeds, objects):
            for path in paths(image, words, start):
                for p in pd.uses(path, start, wanted, pointers, near, name != pd.OUTSIDE):
                    if p in code or data[p] != start:
                        raise ValueError(f"unexpected reference from {start:#x} to {p:#x}")
                    users.add(start)
    if users != set(blocks):
        raise ValueError("missing private data user")


def read_rows(path):
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    indexed = {int(row["Address"], 16) - pd.BASE: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"duplicate address in {path.name}")
    return indexed


def write_rows(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, next(iter(rows.values())).keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows[p] for p in sorted(rows))


def propose(mapping, blocks, functions, owners, labels):
    """Return independent copies. Only the function, file and its three references move."""
    functions, owners, labels = functions.copy(), owners.copy(), labels.copy()
    for at, source in mapping.items():
        file = Path(source).name
        functions[at] = dict(functions[at], Name=PREFIX + file.replace("-", "_"))
        owners[at] = dict(owners[at], File=source, Compiler="5.0.1")
        for offset, name in NAMES.items():
            p = blocks[at] + offset
            labels[p] = dict(Address=f"0x{pd.BASE+p:016x}", Name=name + "@" + file)
    return functions, owners, labels


def check_inventory(blocks, functions, owners, labels):
    """An existing independent name would break the symmetry. Never erase it."""
    chosen = dict(zip(TARGETS, FILES))
    proposed, files, data = propose(chosen, blocks, functions, owners, labels)
    assigned = set()
    for pc in chosen:
        row, owner = functions[pc], owners[pc]
        new = row["Quality"] == "U" and row["Name"] == f"sub_{pd.BASE+pc:x}"
        if not (new and not owner["File"] and not owner["Compiler"]):
            if row["Quality"] != "O" or proposed[pc] != row or files[pc] != owner:
                raise ValueError(f"conflicting owner at {pc:#x}")
            assigned.add(pc)
    if assigned and assigned != set(TARGETS):
        raise ValueError("partial assignment")
    inside = {p for pc in TARGETS for p in range(blocks[pc], blocks[pc]+WIDTH)}
    expected = {blocks[pc]+off: data[blocks[pc]+off] for pc in TARGETS for off in NAMES}
    names = {row["Name"] for row in expected.values()}
    found = {p: row for p, row in labels.items() if p in inside or row["Name"] in names}
    if found != (expected if assigned else {}):
        raise ValueError("conflicting private name")


def check_order(tree, mapping, blocks, tables):
    functions, owners, labels = propose(mapping, blocks, *tables)
    for file, rows in zip(("functions.csv", "function_files.csv", "data_symbols.csv"), (functions, owners, labels)):
        write_rows(tree / DATA / file, rows)
    expected = {(functions[a]["Address"], functions[a]["Name"]) for a in mapping}
    request = {"functions": [dict(address=a, name=n) for a, n in sorted(expected)]}
    (tree / "request.json").write_text(json.dumps(request))
    answer = tree / "answer.json"
    answer.unlink(missing_ok=True)
    subprocess.run(["tools/check", "--version", "2.7.7", "--batch", "request.json", "--batch-output", "answer.json"],
                   cwd=tree, check=True, capture_output=True)
    rows = json.loads(answer.read_text())["results"]
    return (len(rows) == len(expected) and {(r["address"], r["name"]) for r in rows} == expected
            and all(r["status"] == "ok" and r["unverified_data"] == [] for r in rows))


def main():
    original = pd.Image((ROOT / DATA / "main.elf").read_bytes())
    rebuilt = pd.Image((ROOT / BUILD / "d3").read_bytes())
    symbols, _, _ = read_map(ROOT / BUILD / "d3.map")
    tables = tuple(read_rows(ROOT / DATA / file)
                   for file in ("functions.csv", "function_files.csv", "data_symbols.csv"))
    functions, owners, labels = tables
    known = {p: owners[p]["File"] for p, row in functions.items() if p not in TARGETS
             and owners[p]["File"].startswith(DW) and row["Name"].startswith(PREFIX)}
    linked = [(file, at, name) for (file, name), at in symbols.items()
              if file.startswith(DW) and name.startswith(PREFIX)]
    left = remaining([file for file, _, _ in linked], known.values())
    starts = {file: at for file, at, _ in linked}
    for file, at, name in linked:
        if not (ROOT / "src" / file).is_file() or name != PREFIX + Path(file).name.replace("-", "_"):
            raise ValueError(f"missing or misnamed source {file}")
    if any(functions[p]["Quality"] != "O" or (f, functions[p]["Name"]) not in symbols for p, f in known.items()):
        raise ValueError("existing owners changed")
    controls = {p: f for p, f in known.items() if int(functions[p]["Size"]) == SIZE}
    if len(controls) != 14:
        raise ValueError("expected 14 existing owners")
    blocks, copies, calls, eligible = {}, {}, set(), {}
    for pc, file in {**controls, **dict(zip(TARGETS, left))}.items():
        at = starts[file]
        name = PREFIX + Path(file).name.replace("-", "_")
        if int(functions[pc]["Size"]) != SIZE or rebuilt.symbols.get(name) != [(at, SIZE, 2)]:
            raise ValueError(f"missing or ambiguous member {file}")
        base, layout, call = decode(original, pc)
        other, offsets, target = decode(rebuilt, at)
        if layout != tuple(NAMES) or offsets != tuple(NAMES):
            if pc in TARGETS:
                raise ValueError(f"different private data spacing at {pc:#x}")
            print(f"control {Path(file).name} excluded: offsets {layout}, {offsets}")
            continue
        if any(symbols.get((file, key)) != other+offset for offset, key in NAMES.items()):
            raise ValueError(f"wrong private labels for {file}")
        blocks[pc], copies[at] = base, other
        calls.add((call, target))
        if pc in controls:
            eligible[pc] = file
    if len(calls) != 1:
        raise ValueError("different call targets")
    check_inventory(blocks, *tables)
    originals = [(p, int(row["Size"]), row["Name"]) for p, row in functions.items()]
    ranges = {(p, n, k) for k, items in rebuilt.symbols.items() for p, n, kind in items if n and kind == 2}
    named = {p for items in rebuilt.symbols.values() for p, _, kind in items if kind != 2}
    verify_image(original, pd.with_gaps(originals, original.code()), blocks, labels)
    verify_image(rebuilt, pd.with_gaps(ranges, rebuilt.code()), copies, named)
    print(f"{len(blocks)} private blocks verified in both images", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        for folder in (DATA, BUILD, "tools", "src"):
            (tree / folder).mkdir(parents=True)
        for file in (DATA / "main.elf", DATA / "duplicate_names.csv", BUILD / "d3", BUILD / "d3.map",
                     BUILD / "d3.map.provenance", "tools/check", "tools/config.toml"):
            shutil.copy(ROOT / file, tree / file)
        def check(mapping):
            return check_order(tree, mapping, blocks, tables)
        # Keep the controls independent of the six trials. Rotate the compatible
        # owners together to test whether the checker can distinguish their files.
        files = list(eligible.values())
        if not check(dict(zip(eligible, files[1:] + files[:1]))):
            raise ValueError("control rotation failed")
        print(f"{len(files)} compatible controls also pass with rotated owners")
        print(f"{assignments(left, check)} assignments pass with all references verified")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, struct.error, subprocess.CalledProcessError) as error:
        sys.exit(f"startup set refused: {error}")
