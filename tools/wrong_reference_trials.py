#!/usr/bin/env python3
"""Check that the checker rejects wrong references in functions that are about to be graded.

Takes the linked build, points one call or data reference of each function at a wrong address, runs
the checker, and repeats that for every reference with two different wrong addresses. A function may
be marked O only if all of them are rejected. The checker's answer "ok" with a non-empty
unverified_data list counts as rejected, because docs/checker_policy.md does not allow grading that.

  python3 tools/wrong_reference_trials.py --workers 8 0x7100962d00 0x71000c48c0
  python3 tools/wrong_reference_trials.py --workers 8 --functions-file list.txt

Run it right after `python3 tools/build.py`. The build is copied first, so a later build does not
disturb a running test. An interrupted run continues where it stopped when it is started again with
the same --output and the same build. Each worker needs about 0.3 GB of disk and 1.5 GB of memory.
Exit status: 0 when every wrong reference was rejected, 1 when one was accepted, 2 on bad input.
"""
import argparse
import collections
import concurrent.futures
import csv
import hashlib
import json
import mmap
import queue
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from validation.elf import Elf  # noqa: E402

VERSION = "2.7.7"
BUILD = f"build/{VERSION}"
DATA = f"data/{VERSION}"
NOP = 0xD503201F
CALL_MASK = 0x03FFFFFF
TABLES = ("functions.csv", "function_files.csv", "data_symbols.csv", "duplicate_names.csv", "main.elf")


def word(data, at):
    return struct.unpack_from("<I", data, at)[0]


def signed(value, bits):
    return (value ^ (1 << (bits - 1))) - (1 << (bits - 1))


def read_map(path):
    """Symbols by (source file, name), and the object each came from."""
    symbols, objects, files = {}, {}, collections.defaultdict(list)
    source = None
    for line in open(path):
        fields = line.split()
        if len(fields) >= 5 and ".obj:(" in line:
            obj = line.split(".obj:(")[0]
            source, obj = obj.split("/src/", 1)[-1], obj.split()[-1] + ".obj"
        elif len(fields) == 5 and source and (source, fields[4]) not in symbols:
            symbols[source, fields[4]] = int(fields[0], 16)
            objects[source, fields[4]] = obj
            files[fields[4]].append(source)
    return symbols, objects, files


def local_object(path):
    """The build container sees this checkout as /work."""
    return ROOT / path[len("/work/"):] if path.startswith("/work/") else Path(path)


class Trials:
    def __init__(self, addresses, checker, output, workers):
        self.output = output
        self.scratch = output / "tree"
        shutil.rmtree(self.scratch, ignore_errors=True)
        pristine = self.scratch / "pristine"
        for folder in (BUILD, DATA, "tools", "src"):
            (pristine / folder).mkdir(parents=True)
        for name in ("d3", "d3.map", "d3.map.provenance"):
            shutil.copyfile(ROOT / BUILD / name, pristine / BUILD / name)
        for name in TABLES:
            shutil.copyfile(ROOT / DATA / name, pristine / DATA / name)
        shutil.copy(ROOT / "tools/config.toml", pristine / "tools/config.toml")
        shutil.copy(checker, pristine / "tools/check")

        self.provenance = json.loads((pristine / BUILD / "d3.map.provenance").read_text())
        self.functions_csv = (pristine / DATA / "functions.csv").read_bytes()
        rows = {int(r["Address"], 16): r for r in csv.DictReader(open(pristine / DATA / "functions.csv"))}
        missing = [hex(a) for a in addresses if a not in rows]
        if missing:
            raise SystemExit(f"not in functions.csv: {', '.join(missing)}")
        self.rows = [rows[a] for a in addresses]
        self.names = {r["Address"]: r["Name"] for r in self.rows}

        self.rebuilt = Elf(pristine / BUILD / "d3")
        self.segments = list(self.rebuilt.phdrs)
        handle = open(pristine / BUILD / "d3", "rb")
        self.image = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
        self.find_sites(pristine)

        stamp = hashlib.sha256(self.image).hexdigest() + hashlib.sha256(Path(checker).read_bytes()).hexdigest()
        stamp += hashlib.sha256(self.functions_csv + (pristine / DATA / "data_symbols.csv").read_bytes()
                                + " ".join(sorted(self.names)).encode()).hexdigest()
        self.journal = output / "journal.jsonl"
        self.done = {}
        if self.journal.exists():
            lines = [json.loads(x) for x in open(self.journal) if x.endswith("\n")]
            if lines and lines[0] == ["stamp", stamp]:
                self.done = {key: value for key, value in lines[1:]}
        if not self.done:
            self.journal.write_text(json.dumps(["stamp", stamp]) + "\n")

        self.trees = queue.Queue()
        for i in range(workers):
            tree = self.scratch / f"worker{i}"
            shutil.copytree(pristine, tree)
            self.trees.put(tree)

    def offset(self, address):
        return next(o + address - va for va, o, size in self.segments if va <= address < va + size)

    def find_sites(self, tree):
        """Every reference the linker filled in: (address in our build, offset, kind)."""
        symbols, objects, files = read_map(tree / BUILD / "d3.map")
        source_of = {r["Address"]: r["File"] for r in csv.DictReader(open(tree / DATA / "function_files.csv"))}
        parsed = {}
        self.sites = {}
        for row in self.rows:
            source, name = source_of[row["Address"]], row["Name"].split("@")[0]
            if (source, name) not in symbols:
                alias = re.sub(r"([CD])1E", r"\g<1>2E", name, count=1)
                if (source, alias) in symbols:
                    name = alias
                elif len(files[name]) == 1:
                    source = files[name][0]
                else:
                    raise SystemExit(f"{row['Address']}: {name} is not in the link map")
            path = objects[source, name]
            if path not in parsed:
                parsed[path] = Elf(local_object(path)).functions()
            code, masks = parsed[path][name]
            size = int(row["Size"])
            if len(code) != size:
                raise SystemExit(f"{row['Address']}: our size is {len(code)}, the original's is {size}")
            start = symbols[source, name]
            linked = self.rebuilt.read_vaddr(start, size)
            sites, pages = [], set()
            for at in range(0, size, 4):
                instruction = word(linked, at)
                if at not in masks:
                    # MOV Xd, Xn: a page may be used through a copy.
                    if instruction & 0xFFE0FFE0 == 0xAA0003E0 and (instruction >> 16) & 31 in pages:
                        pages.add(instruction & 31)
                    continue
                if instruction == NOP:
                    continue  # left over where the linker shortened a thread-local access
                if instruction & 0xFFE0001F in (0xD2A00000, 0xF2800000):
                    kind = "thread"  # MOVZ and MOVK X0: a thread-local variable's fixed offset
                elif masks[at] == CALL_MASK:
                    kind = "call"
                elif instruction & 0x9F000000 == 0x90000000:
                    kind = "page"
                    pages.add(instruction & 31)
                elif (instruction >> 5) & 31 not in pages:
                    raise SystemExit(f"{row['Address']}+{at:#x}: no page instruction for this reference")
                else:
                    kind = "add" if instruction & 0xFF800000 == 0x91000000 else "load"
                sites.append((start, at, kind))
            self.sites[row["Address"]] = sites
        # Small leaf functions that stand in as a wrong call target.
        self.stand_ins = sorted({v for (f, _), v in symbols.items() if "Domino/Common/dmMath" in f})[:2]

    def wrong(self, start, at, kind, variant):
        """The instruction with its reference moved: nearer in variant 0 for pages, further in 1."""
        place = self.offset(start + at)
        u = word(self.image, place)
        if kind == "call":
            target = start + at + 4 * signed(u & CALL_MASK, 26)
            new = next(x for x in self.stand_ins if x != target) if variant == 0 else target + 4
            u = (u & 0xFC000000) | (((new - start - at) >> 2) & CALL_MASK)
        elif kind == "thread":
            u = (u & ~(0xFFFF << 5)) | ((((u >> 5) & 0xFFFF) + (4, 16)[variant]) & 0xFFFF) << 5
        elif kind == "page":
            page = ((((u >> 5) & 0x7FFFF) << 2) | ((u >> 29) & 3)) + (1 if variant == 0 else 2)
            u = (u & 0x9F00001F) | ((page & 3) << 29) | (((page >> 2) & 0x7FFFF) << 5)
        else:
            step = ((8, 4) if kind == "add" else (1, 2))[variant]
            low = (u >> 10) & 0xFFF
            low = low + step if low + step < 4096 else low - step
            u = (u & ~(0xFFF << 10)) | (low << 10)
        return place, u

    def check(self, edits, addresses):
        tree = self.trees.get()
        target, undo = tree / BUILD / "d3", []
        try:
            with open(target, "r+b") as handle:
                for place, instruction in edits:
                    handle.seek(place)
                    undo.append((place, handle.read(4)))
                    handle.seek(place)
                    handle.write(struct.pack("<I", instruction))
            with open(target, "rb") as handle:
                digest = hashlib.file_digest(handle, "sha256").hexdigest()
            (tree / BUILD / "d3.map.provenance").write_text(json.dumps({**self.provenance, "elf_sha256": digest}))
            (tree / DATA / "functions.csv").write_bytes(self.functions_csv)  # the checker rewrites the labels
            request = {"functions": [{"address": a, "name": self.names[a]} for a in addresses]}
            (tree / "build/request.json").write_text(json.dumps(request))
            answer = tree / "build/answer.json"
            answer.unlink(missing_ok=True)
            run = subprocess.run([str(tree / "tools/check"), "--batch", "build/request.json",
                                  "--batch-output", "build/answer.json"], cwd=tree, capture_output=True, text=True)
            if run.returncode:
                raise RuntimeError(run.stderr[-800:])
            return {r["address"]: r["status"] == "ok" and not r.get("unverified_data")
                    for r in json.loads(answer.read_text())["results"]}
        finally:
            with open(target, "r+b") as handle:
                for place, old in undo:
                    handle.seek(place)
                    handle.write(old)
            self.trees.put(tree)

    def round(self, job):
        variant, index = job
        hit = {a: s[index] for a, s in self.sites.items() if index < len(s)}
        key = f"{variant} {index}"
        if key not in self.done:
            edits = [self.wrong(*site, variant) for site in hit.values()]
            passed = self.check(edits, list(hit))
            self.done[key] = passed
            with open(self.journal, "a") as handle:
                handle.write(json.dumps([key, passed]) + "\n")
        return variant, hit, self.done[key]

    def run(self, workers):
        clean = self.check([], list(self.sites))
        failing = [a for a in self.sites if not clean.get(a)]
        if failing:
            raise SystemExit(f"these do not pass before any change: {', '.join(failing)}")
        rounds = max(len(s) for s in self.sites.values())
        jobs = [(variant, index) for variant in (0, 1) for index in range(rounds)]
        print(f"{len(self.sites)} functions, {sum(map(len, self.sites.values()))} references, {len(jobs)} rounds, "
              f"{len(self.done)} already done", flush=True)
        tried, accepted = 0, []
        with concurrent.futures.ThreadPoolExecutor(workers) as pool:
            for count, (variant, hit, passed) in enumerate(pool.map(self.round, jobs), 1):
                for address, (_, at, kind) in hit.items():
                    tried += 1
                    if passed[address]:
                        accepted.append({"address": address, "offset": hex(at), "kind": kind, "variant": variant})
                if count % 100 == 0:
                    print(f"round {count} of {len(jobs)}, accepted {len(accepted)}", flush=True)
        return {"functions": sorted(self.sites), "tried": tried, "accepted": accepted}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("addresses", nargs="*", help="function addresses, such as 0x7100962d00")
    parser.add_argument("--functions-file", type=Path, help="a file with one address on each line")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--checker", type=Path, default=ROOT / "tools/check")
    parser.add_argument("--output", type=Path, default=ROOT / "build/wrong-reference-trials")
    args = parser.parse_args()
    texts = args.addresses + (args.functions_file.read_text().split() if args.functions_file else [])
    addresses = sorted({int(x, 16) for x in texts})
    if not addresses or args.workers < 1:
        parser.error("give at least one function address and one worker")
    args.output.mkdir(parents=True, exist_ok=True)
    trials = Trials(addresses, args.checker.resolve(), args.output.resolve(), args.workers)
    result = trials.run(args.workers)
    (args.output / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    print(f"{result['tried']} wrong references tried, {len(result['accepted'])} accepted")
    for entry in result["accepted"]:
        print(f"  {entry['address']}+{entry['offset']} {entry['kind']} variant {entry['variant']}")
    return 1 if result["accepted"] else 0


if __name__ == "__main__":
    sys.exit(main())
