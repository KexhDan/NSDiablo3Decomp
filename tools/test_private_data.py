#!/usr/bin/env python3
"""Asset-free tests for private_data.py: which functions may use a variable."""
import struct
import unittest

import private_data as tool

CODE, DATA = 0x1000, 0x20008
NOP, RET, CALL, JUMP = 0xD503201F, 0xD65F03C0, 0x94000000, 0xD61F0000
LOAD, STORE, ADD, MOVE = 0xB9400000, 0xB9000000, 0x91000000, 0xAA0003E0


def page(at, target, register):
    pages = (target >> 12) - (at >> 12)
    return 0x90000000 | (pages & 3) << 29 | (pages >> 2 & 0x7FFFF) << 5 | register


def access(kind, value, base, offset=0):
    return kind | (offset // (1 if kind == ADD else 8 if kind == 0xF9400000 else 4)) << 10 | base << 5 | value


class Game:
    """One linked game with the functions, contents and pointers a test needs."""

    def __init__(self, functions, contents=b"\1\0\0\0", pointers=(), place=DATA, size=4):
        self.memory, self.functions, at = {}, [], CODE
        for name, words in functions:
            self.memory[at] = struct.pack(f"<{len(words)}I", *words)
            self.functions.append((at, len(words) * 4, name))
            at += 0x100
        self.memory[place] = contents
        self.pointers = dict(pointers)
        self.symbols = {"variable": [(place, size, 1)]}

    def read(self, at, size):
        return next((data[at - start:at - start + size] for start, data in self.memory.items()
                     if start <= at and at + size <= start + len(data)), None)


def reader(at=CODE, target=DATA):
    return [page(at, target, 8), access(LOAD, 0, 8, target & 0xFFF), RET]


class PrivateDataTests(unittest.TestCase):
    def used(self, words, target=DATA, size=4, pointers=()):
        found, _ = tool.users(Game([("reader", words)], pointers=pointers), [(CODE, len(words) * 4, "reader")],
                              target, size, [])
        return bool(found)

    def test_finds_every_kind_of_use(self):
        offset = DATA & 0xFFF
        for name, words in {
                "load": reader(),
                "store": [page(CODE, DATA, 8), access(STORE, 0, 8, offset), RET],
                "address": [page(CODE, DATA, 8), access(ADD, 0, 8, offset), RET],
                "page moved to another register": [page(CODE, DATA, 8), MOVE | 8 << 16 | 9, page(CODE, 0x90000, 8),
                                                   access(LOAD, 0, 9, offset), RET],
                "offset from an object before it": [page(CODE, DATA, 8), access(ADD, 9, 8, 0),
                                                    access(LOAD, 0, 9, offset), RET],
                "page kept during a call": [page(CODE, DATA, 19), CALL, access(LOAD, 0, 19, offset), RET],
                "second word of a pair": [page(CODE, DATA, 8), 0x29400100 | (offset // 4 - 1) << 15 | 1 << 10, RET],
                "base moved along by a load": [page(CODE, DATA, 8), access(ADD, 8, 8, offset - 4), 0xB8404D00,
                                               RET],
                "base moved along after a load": [page(CODE, DATA, 8), access(ADD, 8, 8, offset - 4), 0xB8404500,
                                                  access(LOAD, 0, 8), RET],
        }.items():
            with self.subTest(name):
                self.assertTrue(self.used(words))

    def test_follows_every_path(self):
        offset = DATA & 0xFFF
        # One way forms the page, the other forms another; either may reach the load.
        branches = [0x34000080, page(CODE + 4, DATA, 8), 0x14000002, NOP, page(CODE + 16, 0x90000, 8),
                    access(LOAD, 0, 8, offset), RET]
        branches[2] = 0x14000003
        self.assertTrue(self.used(branches))
        # An indirect jump may lead anywhere in the function.
        self.assertTrue(self.used([access(LOAD, 0, 8, offset), RET, page(CODE + 8, DATA, 8), JUMP | 9 << 5]))
        self.assertFalse(tool.users(Game([(tool.OUTSIDE, words := [access(LOAD, 0, 8, offset), RET,
                                                                   page(CODE + 8, DATA, 8), JUMP | 9 << 5])]),
                                    [(CODE, len(words) * 4, tool.OUTSIDE)], DATA, 4, [])[0])
        # Around a loop, back to a load that stands before the page.
        self.assertTrue(self.used([access(LOAD, 0, 8, offset), page(CODE + 4, DATA, 8), 0x17FFFFFE]))

    def test_leaves_out_other_addresses(self):
        offset = DATA & 0xFFF
        for name, words in {
                "variable next to it": [page(CODE, DATA, 8), access(LOAD, 0, 8, offset + 4), RET],
                "pair before it": [page(CODE, DATA, 8), access(ADD, 8, 8, 0), 0x29400100, RET],
                "base moved along only after the load": [page(CODE, DATA, 8), access(ADD, 8, 8, offset - 4),
                                                         0xB8404500, RET],
                "register used again": [page(CODE, DATA, 8), page(CODE + 4, 0x90000, 8), access(LOAD, 0, 8, offset),
                                        RET],
                "register changed by a call": [page(CODE, DATA, 8), CALL, access(LOAD, 0, 8, offset), RET],
        }.items():
            with self.subTest(name):
                self.assertFalse(self.used(words))

    def test_follows_a_pointer_the_code_loads(self):
        slot = 0x30010
        words = [page(CODE, slot, 8), access(0xF9400000, 8, 8, slot & 0xFFF), access(LOAD, 0, 8), RET]
        self.assertTrue(self.used(words, pointers={slot: DATA}))
        self.assertFalse(self.used(words, pointers={slot: DATA + 0x100}))

    def test_a_pointer_to_a_larger_object_counts(self):
        slot, before = 0x30010, DATA - 8
        words = [page(CODE, slot, 8), access(0xF9400000, 8, 8, slot & 0xFFF), access(LOAD, 0, 8, 8), RET]
        game = Game([("reader", words)], pointers={slot: before})
        self.assertTrue(tool.users(game, game.functions, DATA, 4, [])[0])
        self.assertTrue(tool.users(game, game.functions, DATA, 4, [before])[0])
        # Another object starts in between, so the first one ends before this variable.
        self.assertFalse(tool.users(game, game.functions, DATA, 4, [before, before + 4])[0])

    def check(self, original=None, rebuilt=None, unverified=(DATA,), status="ok", name="variable"):
        original = original or Game([("reader", reader()), ("other", [NOP, RET])])
        rebuilt = rebuilt or Game([("reader", reader()), ("other", [NOP, RET])])
        return tool.problems((CODE, "reader"), DATA, name, original, original.functions, rebuilt,
                             rebuilt.functions, list(unverified), status)

    def test_accepts_a_variable_of_one_function(self):
        self.assertEqual(self.check(), [])

    def test_refuses_weak_evidence(self):
        both = [("reader", reader()), ("other", reader(CODE + 0x100))]
        renamed = [("someone", reader()), ("reader", [NOP, RET])]
        pointer = {0x50000: DATA}
        for reason, case in (
                ("other", dict(original=Game(both))),
                ("other", dict(rebuilt=Game(both))),
                ("someone", dict(rebuilt=Game(renamed))),
                ("contents", dict(rebuilt=Game([("reader", reader())], contents=b"\2\0\0\0"))),
                ("holds a pointer", dict(original=Game([("reader", reader())], pointers={DATA: 0x1000}))),
                ("loaded by no function", dict(original=Game([("reader", reader())], pointers=pointer))),
                ("loaded by no function", dict(rebuilt=Game([("reader", reader())], pointers=pointer))),
                ("unverified", dict(unverified=(DATA, DATA + 8))),
                ("unverified", dict(unverified=())),
                ("mismatch", dict(status="mismatch")),
                ("not one variable", dict(name="missing")),
                ("not one variable", dict(rebuilt=Game([("reader", reader())], size=0)))):
            with self.subTest(reason):
                self.assertIn(reason, "\n".join(self.check(**case)))

    def test_several_variables_of_one_function(self):
        def group(second=DATA + 4, name="second", place=DATA + 0x104, unverified=None, users=1):
            def words(at, base):
                return [page(at, base, 8), access(LOAD, 0, 8, base & 0xFFF), access(LOAD, 1, 8, (base & 0xFFF) + 4), RET]
            functions = [("reader", words(CODE, DATA))] + [("other", words(CODE + 0x100, DATA))] * (users - 1)
            original = Game(functions, contents=bytes(8))
            rebuilt = Game([("reader", words(CODE, DATA + 0x100))], contents=bytes(8), place=DATA + 0x100)
            rebuilt.symbols["second"] = [(place, 4, 1)]
            variables = [(DATA, "variable"), (second, name)]
            wrong = tool.apart(variables, rebuilt)
            for at, variable in variables:
                wrong += tool.problems((CODE, "reader"), at, variable, original, original.functions, rebuilt,
                                       rebuilt.functions, unverified or [DATA + 4, DATA], "ok", (),
                                       [value for value, _ in variables])
            return "\n".join(wrong)
        self.assertEqual(group(), "")
        for reason, case in (
                ("same distance", dict(place=DATA + 0x100)),
                ("same distance", dict(place=DATA + 0x108)),
                ("given twice", dict(second=DATA)),
                ("given twice", dict(name="variable")),
                ("not one variable", dict(name="missing")),
                ("unverified", dict(unverified=[DATA])),
                ("unverified", dict(unverified=[DATA, DATA + 4, DATA + 8])),
                ("other", dict(users=2))):
            with self.subTest(reason):
                self.assertIn(reason, group(**case))

    def test_code_outside_the_listed_functions_counts(self):
        functions = tool.with_gaps([(CODE, 0x10, "first"), (CODE + 0x20, 0x10, "second")], [(CODE, 0x40)])
        self.assertEqual([(at - CODE, size) for at, size, _ in functions], [(0, 0x10), (0x20, 0x10), (0x10, 0x10),
                                                                             (0x30, 0x10)])


if __name__ == "__main__":
    unittest.main()
