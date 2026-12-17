#!/usr/bin/env python3
"""Check evidence for naming data that only one function uses.

docs/checker_policy.md lets data_symbols.csv name such an address when all of these hold:

  - in the original, only the given function uses it, and in the rebuilt game only the same function does;
  - the rebuilt variable has the same starting contents, and neither copy holds a pointer;
  - the checker accepts the function, and leaves only this address unverified, or only a group of
    addresses that are all given here, all pass, and all lie at one distance from their rebuilt variables.

  python3 tools/private_data.py 0x71000b61d0 0x710109ab48 NAME_OF_THE_VARIABLE
  python3 tools/private_data.py FUNCTION ADDRESS NAME ADDRESS NAME ...

Run it after `python3 tools/build.py`, before the names are added to data_symbols.csv. It follows the
addresses that each function forms along every path, so a register that only might still hold the
address counts as a use. It cannot see a use through an index from another object.
Exit status: 0 when the evidence holds, 1 when it does not, 2 on bad input.
"""
import argparse
import csv
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = "2.7.7"
BASE = 0x7100000000
RELATIVE, SYMBOLIC = 1027, (257, 1025)  # R_AARCH64_RELATIVE; ABS64 and GLOB_DAT
OUTSIDE = "code outside every function"
REACH = 0x8000  # the longest offset of a load or store
CALLED = (*range(19), 30)  # registers a call may change


def signed(value, bits):
    return (value ^ (1 << (bits - 1))) - (1 << (bits - 1))


class Image:
    """Load segments, relocations and named symbols of one linked game."""

    def __init__(self, data):
        self.data = data
        header = struct.unpack_from("<QQ", data, 32)
        count = struct.unpack_from("<H", data, 56)[0]
        programs = [struct.unpack_from("<IIQQQQQQ", data, header[0] + 56 * i) for i in range(count)]
        self.loads = [(p[3], p[2], p[5], p[6], p[1]) for p in programs if p[0] == 1]
        count = struct.unpack_from("<H", data, 60)[0] if header[1] else 0
        self.sections = [struct.unpack_from("<IIQQQQIIQQ", data, header[1] + 64 * i) for i in range(count)]
        self.symbols = {}
        for section in self.sections:
            if section[1] == 2:
                for at in range(section[4], section[4] + section[5], 24):
                    name, info, _, where, value, size = struct.unpack_from("<IBBHQQ", data, at)
                    if where and info & 15 < 3:
                        self.symbols.setdefault(self.text(section[6], name), []).append((value, size, info & 15))
        self.pointers = dict(self.relocated(programs))  # place: address it holds, or None

    def text(self, section, at):
        start = self.sections[section][4] + at
        return self.data[start:self.data.index(0, start)].decode("latin-1")

    def relocated(self, programs):
        dynamic = {}
        for p in programs:
            if p[0] == 2:
                for at in range(p[2], p[2] + p[5], 16):
                    tag, value = struct.unpack_from("<qQ", self.data, at)
                    dynamic.setdefault(tag, value)
        symbols = dynamic.get(6)
        for start, size in ((7, 8), (23, 2)):  # DT_RELA, DT_JMPREL
            for at in range(0, dynamic.get(size, 0), 24):
                place, info, addend = struct.unpack("<QQq", self.read(dynamic[start] + at, 24))
                target = None
                if info & 0xFFFFFFFF == RELATIVE:
                    target = addend
                elif info & 0xFFFFFFFF in SYMBOLIC:
                    where, value = struct.unpack("<6xHQ8x", self.read(symbols + (info >> 32) * 24, 24))
                    target = value + addend if where else None
                yield place, target

    def read(self, at, size):
        """Contents at an address, or None when it is not all inside one segment."""
        for address, offset, stored, total, _ in self.loads:
            if address <= at and at + size <= address + total:
                found = self.data[offset + at - address:offset + min(at + size - address, stored)]
                return found + bytes(size - len(found))
        return None

    def code(self):
        return [(address, stored) for address, _, stored, _, flags in self.loads if flags & 1]


def written(word):
    """Registers certainly overwritten. When unsure it says none, so an old address stays in view."""
    target = word & 31
    if word & 0xFC000000 == 0x94000000 or word & 0xFFFFFC1F == 0xD63F0000:
        return CALLED
    if word & 0x1C000000 == 0x10000000:
        return (target,)
    if word & 0x0E000000 == 0x0A000000:
        return () if word & 0x1FE00000 == 0x1A400000 else (target,)  # not a conditional compare
    if word & 0x3E000000 == 0x28000000 and word & 0x00400000:
        return (target, word >> 10 & 31)  # load pair
    if word & 0x3F000000 == 0x18000000 or word & 0x3E000000 == 0x38000000 and word & 0x00C00000:
        return () if word >> 24 == 0xD8 or word >> 22 in (0x3E2, 0x3E6) else (target,)  # not a prefetch
    return ()


def branch(word, at):
    """Target of a direct branch, and whether the next instruction can follow."""
    if word & 0xFC000000 == 0x14000000:
        return at + signed(word & 0x3FFFFFF, 26) * 4, False
    if word & 0xFF000010 == 0x54000000 or word & 0x7E000000 == 0x34000000:
        return at + signed(word >> 5 & 0x7FFFF, 19) * 4, True
    if word & 0x7E000000 == 0x36000000:
        return at + signed(word >> 5 & 0x3FFF, 14) * 4, True
    return None, word & 0xFFFFFC1F not in (0xD61F0000, 0xD65F0000)


def uses(words, start, wanted, pointers, near, whole=True):
    """The wanted addresses that the code may form, load or store.

    An indirect jump may lead anywhere in a whole function. Elsewhere, as in the linker's stubs, it leaves.
    """
    found, count = set(), len(words)
    states, work, anywhere = [{}] * count, list(range(count - 1, -1, -1)), set()

    def enter(index, state):
        if not state or not 0 <= index < count:
            return
        old = states[index]
        if state is old or all(old.get(register, frozenset()) >= values for register, values in state.items()):
            return
        states[index] = {**old, **{r: old.get(r, frozenset()) | values for r, values in state.items()}}
        work.append(index)

    while work:
        index = work.pop()
        word, at, state = words[index], start + index * 4, states[index]
        base, result, moved = state.get(word >> 5 & 31, ()), None, None
        if word & 0x1F000000 == 0x10000000:
            offset = signed((word >> 5 & 0x7FFFF) << 2 | word >> 29 & 3, 21)
            value = (at & ~0xFFF) + offset * 4096 if word >> 31 else at + offset
            result = {value}
            found |= result & wanted
        elif word & 0xFF800000 in (0x91000000, 0xD1000000) and base:
            offset = (word >> 10 & 0xFFF) << (12 if word & 0x400000 else 0)
            result = {value + (-offset if word >> 30 & 1 else offset) for value in base}
            found |= result & wanted
        elif word & 0xFFE0FFE0 == 0xAA0003E0:
            result = state.get(word >> 16 & 31, ())
        elif word & 0x3A000000 == 0x38000000 or word & 0x3A000000 == 0x28000000:
            vector, places = word >> 26 & 1, base
            if word & 0x3A000000 == 0x28000000:  # pair
                each = 2 + (word >> 30) if vector else 2 + (word >> 31)
                size, step, mode = 2 << each, signed(word >> 15 & 0x7F, 7) << each, word >> 23 & 3
                places = {value + (0 if mode == 1 else step) for value in base}
                moved = {value + step for value in base} if mode & 1 else None
            else:
                each = 4 if vector and word & 0x00800000 else word >> 30
                size = 1 << each
                if word & 0x01000000:
                    places = {value + ((word >> 10 & 0xFFF) << each) for value in base}
                elif not word & 0x00200000:
                    step, mode = signed(word >> 12 & 0x1FF, 9), word >> 10 & 3
                    places = {value + (0 if mode == 1 else step) for value in base}
                    moved = {value + step for value in base} if mode & 1 else None
            found.update(*(wanted.intersection(range(place, place + size)) for place in places))
            if word & 0xFFC00000 == 0xF9400000:
                result = {pointers[place] for place in places if place in pointers}
                found |= result & wanted
            elif word & 0xC0C00000 == 0xC0000000 and not word & 0x04000000:
                found |= set(state.get(word & 31, ())) & wanted  # the address itself is stored
        after = dict(state)
        if moved:
            after[word >> 5 & 31] = frozenset(value for value in moved if value in near)
        for register in written(word):
            after.pop(register, None)
        if result:
            kept = frozenset(value for value in result if value in near)
            if kept and word & 31 != 31:
                after[word & 31] = kept
        target, falls = branch(word, at)
        if target is not None:
            enter((target - start) // 4, after)
        if word & 0xFFFFFC1F == 0xD61F0000 and whole:
            known = len(anywhere)
            anywhere |= {(register, value) for register, values in after.items() for value in values}
            if len(anywhere) > known:
                for following in range(count):
                    enter(following, after)
        elif falls:
            enter(index + 1, after)
    return found


class Near:
    """Addresses from which an instruction can still reach a wanted one."""

    def __init__(self, inside, slots):
        self.first, self.last = inside[0] - REACH, inside[-1] + REACH
        self.slots = {slot >> 12 for slot in slots}  # compilers load a pointer from its own page

    def __contains__(self, value):
        return self.first <= value <= self.last or value >> 12 in self.slots


def users(image, functions, address, size, named):
    """Functions that use an object, as (address, name), and pointers to it that no function loads."""
    inside = range(address, address + size)
    slots = {place for place, target in image.pointers.items() if target in inside}
    # A pointer may lead to a larger object around this one, but never past another named object.
    first = max((at for at in named if at < address), default=0)
    pointers = {place: target for place, target in image.pointers.items()
                if target is not None and max(first, address - REACH) <= target < address + size}
    wanted = {*inside, *slots}
    near, found_in, loaded = Near(inside, pointers), set(), set()
    for start, length, name in functions:
        code = image.read(start, length & ~3)
        if not code:
            continue
        words = struct.unpack(f"<{len(code) // 4}I", code)
        if any(word & 0x1F000000 == 0x10000000
               and ((start + i * 4 & ~0xFFF) + signed((word >> 5 & 0x7FFFF) << 2 | word >> 29 & 3, 21) * 4096
                    if word >> 31 else start + i * 4 + signed((word >> 5 & 0x7FFFF) << 2 | word >> 29 & 3, 21)) in near
               for i, word in enumerate(words)):
            found = uses(words, start, wanted, pointers, near, name != OUTSIDE)
            if found:
                found_in.add((start, name))
                loaded |= found & slots
    return found_in, slots - loaded


def with_gaps(functions, code):
    """Add the code that belongs to no listed function."""
    functions = sorted(functions)
    gaps = []
    for start, size in code:
        at = start
        for address, length, _ in functions:
            if start <= address < start + size:
                if address > at:
                    gaps.append((at, address - at, OUTSIDE))
                at = max(at, address + length)
        if at < start + size:
            gaps.append((at, start + size - at, OUTSIDE))
    return functions + gaps


def apart(group, rebuilt):
    """Why several variables of one function cannot be told apart. Empty when they can.

    One distance for the whole group keeps their order and spacing, so no two can trade places.
    """
    places = [{value for value, _, kind in rebuilt.symbols.get(name, ()) if kind != 2} for _, name in group]
    if len({address for address, _ in group}) < len(group) or len({name for _, name in group}) < len(group):
        return ["an address or a name is given twice"]
    if any(len(place) != 1 for place in places):
        return ["a name is not one variable in the rebuilt game"]
    if len({address - place.pop() for (address, _), place in zip(group, places)}) > 1:
        return ["the variables are not all at the same distance from the rebuilt ones"]
    return []


def problems(function, address, name, original, originals, rebuilt, rebuilts, unverified, status, named=(),
             group=()):
    """Why the evidence for one function (address, name) does not hold. Empty when it does.

    group lists every address proved together with this one, itself included.
    """
    known = [(value, size) for value, size, kind in rebuilt.symbols.get(name, ()) if kind != 2]
    if len(known) != 1 or not known[0][1]:
        return [f"{name} is not one variable with a size in the rebuilt game"]
    place, size = known[0]
    wrong = []
    if status != "ok" or sorted(unverified) != sorted(group or [address]):
        wrong.append(f"the checker says {status} and leaves {[hex(a) for a in unverified]} unverified")
    ours, theirs = rebuilt.read(place, size), original.read(address, size)
    if ours is None or ours != theirs:
        wrong.append("the starting contents differ")
    for image, at in ((original, address), (rebuilt, place)):
        if any(at - 8 < pointer < at + size for pointer in image.pointers):
            wrong.append("it holds a pointer")
            break
    variables = {value for places in rebuilt.symbols.values() for value, _, kind in places if kind != 2}
    for label, image, functions, at, starts in (("original", original, originals, address, named),
                                                ("rebuilt game", rebuilt, rebuilts, place, variables)):
        found, unread = users(image, functions, at, size, starts)
        right = len(found) == 1 and (next(iter(found)) == function if image is original else
                                     next(iter(found))[1] == function[1])
        if not right:
            listed = ", ".join(f"{user} at {start:#x}" for start, user in sorted(found))
            wrong.append(f"functions that may use it in the {label}: {listed or 'none'}")
        if unread:
            wrong.append(f"a pointer to it in the {label} is loaded by no function")
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("function", type=lambda text: int(text, 16))
    parser.add_argument("variables", nargs="+", metavar="ADDRESS NAME", help="every address left unverified")
    parser.add_argument("--checker", type=Path, default=ROOT / "tools/check")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    if len(args.variables) % 2:
        parser.error("give a name after every address")
    group = [(int(at, 16), name) for at, name in zip(args.variables[::2], args.variables[1::2])]
    data, build = args.root / "data" / VERSION, args.root / "build" / VERSION
    rows = list(csv.DictReader(open(data / "functions.csv")))
    named = {int(row["Address"], 16): row["Name"] for row in csv.DictReader(open(data / "data_symbols.csv"))}
    row = next((row for row in rows if int(row["Address"], 16) == args.function), None)
    if row is None or any(at in named or variable in named.values() for at, variable in group):
        print("not a function in functions.csv" if row is None else "an address or a name is taken already")
        return 2
    with tempfile.TemporaryDirectory() as folder:
        request, answer = Path(folder) / "request.json", Path(folder) / "answer.json"
        request.write_text(json.dumps({"format": 1, "functions": [{"address": row["Address"], "name": row["Name"]}]}))
        labels = (data / "functions.csv").read_bytes()
        try:
            subprocess.run([str(args.checker.resolve()), "--version", VERSION, "--batch", str(request),
                            "--batch-output", str(answer)], cwd=args.root, capture_output=True)
        finally:
            (data / "functions.csv").write_bytes(labels)  # the checker rewrites the labels
        result = json.loads(answer.read_text())["results"][0]
    original = Image((data / "main.elf").read_bytes())
    rebuilt = Image((build / "d3").read_bytes())
    name = row["Name"].split("@")[0]
    originals = with_gaps([(int(r["Address"], 16) - BASE, int(r["Size"]), r["Name"].split("@")[0]) for r in rows],
                          original.code())
    rebuilts = {}
    for symbol, places in rebuilt.symbols.items():
        for value, size, kind in places:
            if kind == 2 and size and (value not in rebuilts or symbol == name):
                rebuilts[value] = (value, size, symbol)
    rebuilts = with_gaps(rebuilts.values(), rebuilt.code())
    unverified = [int(a, 16) % BASE for a in result["unverified_data"]]
    group = [(at % BASE, variable) for at, variable in group]
    wrong = apart(group, rebuilt)
    for at, variable in group:
        wrong += [f"{variable}: {reason}" for reason in problems(
            (args.function % BASE, name), at, variable, original, originals, rebuilt, rebuilts, unverified,
            result["status"], [value - BASE for value in named], [value for value, _ in group])]
    print("\n".join(wrong) or f"evidence holds: only {name} uses {', '.join(variable for _, variable in group)}")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
