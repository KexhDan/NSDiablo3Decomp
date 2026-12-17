"""Asset-free tests for the 2.7.7 start-up set."""
import itertools
import struct
import unittest

import startup_set as s
from test_private_data import CODE, DATA, NOP, RET, Game, page, reader


BLOCKS = {CODE + i * 0x100: DATA + i * 32 for i in range(3)}
SLOTS = 0x31000
OTHER = CODE + 0x300


def fixture(other=None):
    routines = [(f"init{i}", reader(pc, block)[:-1] + [NOP] * 33 + [RET])
                for i, (pc, block) in enumerate(BLOCKS.items())]
    if other:
        routines.append(("other", other))
    image = Game(routines, contents=bytes(28), size=28)
    image.memory.update({block: bytes(28) for block in BLOCKS.values()})
    image.pointers = {SLOTS + 8 * i: pc for i, pc in enumerate(BLOCKS)}
    image.loads = [(DATA, 0, 0, 96, 6)]
    image.sections = [(0, 14, 0, SLOTS, 0, 24, 0, 0, 8, 8)]
    return image


def verify(image, blocks=BLOCKS):
    s.verify_image(image, image.functions, blocks, set())


class StartupSetTests(unittest.TestCase):
    def test_exact_remainder(self):
        owned = ("known.cpp",)
        files = owned + s.FILES
        self.assertEqual(s.remaining(files[::-1], owned), s.FILES)
        for linked, taken in [(files[:-1], owned), (files + ("extra.cpp",), owned),
                              (files[:-1] + ("wrong.cpp",), owned), (files + files[-1:], owned),
                              (files, owned * 2), (s.FILES, owned)]:
            with self.subTest(linked=linked, taken=taken), self.assertRaises(ValueError):
                s.remaining(linked, taken)

    def test_every_assignment_is_required(self):
        seen = []

        def check(mapping):
            self.assertEqual(set(mapping), set(s.TARGETS))
            seen.append(tuple(mapping[pc] for pc in s.TARGETS))
            return True

        self.assertEqual(s.assignments(s.FILES, check), 6)
        self.assertCountEqual(seen, itertools.permutations(s.FILES))
        with self.assertRaises(ValueError):
            s.assignments(s.FILES, lambda m: tuple(m[pc] for pc in s.TARGETS) != seen[-1])

    def test_private_blocks(self):
        verify(fixture())
        verify(fixture(reader(OTHER, DATA + 28)))  # immediately past the block

    def test_shared_or_missing_user(self):
        last = 0x39400000 | ((DATA + 27) & 0xfff) << 10 | 8 << 5  # ldrb w0, [x8, ...]
        with self.assertRaises(ValueError):
            verify(fixture([page(OTHER, DATA, 8), last, RET]))
        image = fixture()
        image.memory[CODE] = struct.pack("<36I", *([NOP] * 35 + [RET]))
        with self.assertRaises(ValueError):
            verify(image)

    def test_overlapping_blocks(self):
        image = fixture()
        image.memory[DATA + 24] = bytes(28)
        with self.assertRaises(ValueError):
            verify(image, {**BLOCKS, CODE + 0x100: DATA + 24})

    def test_initial_contents(self):
        image = fixture()
        image.memory[DATA] = bytes(27) + b"\1"
        with self.assertRaises(ValueError):
            verify(image)

    def test_relocations(self):
        for slot, target in [(DATA + 24, OTHER), (SLOTS + 32, DATA + 27),
                             (SLOTS + 32, CODE), (SLOTS + 32, CODE + 4)]:
            image = fixture()
            image.pointers[slot] = target
            with self.subTest(slot=slot, target=target), self.assertRaises(ValueError):
                verify(image)
        image = fixture()
        del image.pointers[SLOTS]
        with self.assertRaises(ValueError):
            verify(image)

    def test_fall_through(self):
        image = fixture()
        for previous in (0, RET, 0x14000040):
            image.memory[CODE - 4] = struct.pack("<I", previous)
            s.check_predecessor(image, CODE)
        image.memory[CODE - 4] = struct.pack("<I", NOP)
        with self.assertRaises(ValueError):
            verify(image)

    def test_incoming_branches(self):
        delta = (CODE - OTHER) // 4
        for word in [0x94000000 | (delta & 0x3ffffff),  # bl to entry
                     0x94000000 | ((delta + 2) & 0x3ffffff),  # bl into body
                     0x14000000 | ((delta + 1) & 0x3ffffff),  # b into body
                     0x54000000 | ((delta + 35) & 0x7ffff) << 5]:  # b.eq to last word
            with self.subTest(word=hex(word)), self.assertRaises(ValueError):
                verify(fixture([word, RET]))

    def test_body_and_call_disagreement(self):
        # A synthetic body has its own pin. Only relocation fields may differ.
        import hashlib
        from unittest.mock import patch

        image = fixture()
        raw = [NOP] * 36
        for i in (7, 15, 21):
            raw[i] = 0x94000000
        for i in (23, 27, 8):
            raw[i], raw[i+1] = 0x90000008, 0x91000108
        pin = hashlib.sha256(struct.pack("<36I", *raw)).hexdigest()
        for i in (7, 15, 21):
            raw[i] |= 100 - i
        for i, offset in zip((23, 27, 8), (0, 8, 16)):
            raw[i] = page(CODE + 4*i, DATA, 8)
            raw[i+1] |= ((DATA & 4095) + offset) << 10
        with patch.object(s, "BODY", pin):
            image.memory[CODE] = struct.pack("<36I", *raw)
            self.assertEqual(s.decode(image, CODE), (DATA, (0, 8, 16), CODE+400))
            for index in (0, 7, 23, 28):
                bad = raw.copy()
                bad[index] ^= 1
                image.memory[CODE] = struct.pack("<36I", *bad)
                with self.assertRaises(ValueError):
                    s.decode(image, CODE)

    def test_forward_switch_needs_all_arms_and_guard(self):
        image = fixture()
        table = 0x8000
        image.loads = [(table, 0, 8, 8, 4)]
        image.memory[table] = struct.pack("<ii", CODE+40-table, CODE+48-table)
        words = (NOP, 0x51000508, 0x7100051f, 0x54000108, 0xf9400137,
                 page(CODE+20, table, 9), 0x91000129, 0xb8a87928, 0x8b090108,
                 0xd61f0100, NOP, RET, RET)
        paths = s.paths(image, words, CODE)
        self.assertEqual({s.pd.branch(v[9], 36)[0] for v in paths}, {40, 48})
        for index, value in [(0, 0x14000003), (0, 0x94000003), (3, NOP), (10, 0x17fffff6)]:
            changed = words[:index] + (value,) + words[index+1:]
            self.assertEqual(s.paths(image, changed, CODE), [changed])
        image.pointers[table] = CODE
        self.assertEqual(s.paths(image, words, CODE), [words])

    def test_recorded_owner_and_labels_cannot_be_overwritten(self):
        blocks = dict(zip(s.TARGETS, BLOCKS.values()))
        functions = {pc: dict(Quality="U", Name=f"sub_{s.pd.BASE+pc:x}") for pc in blocks}
        owners = {pc: dict(File="", Compiler="") for pc in blocks}
        s.check_inventory(blocks, functions, owners, {})
        chosen = dict(zip(s.TARGETS, s.FILES))
        rows, files, data = s.propose(chosen, blocks, functions, owners, {})
        for row in rows.values():
            row["Quality"] = "O"
        s.check_inventory(blocks, rows, files, data)
        with self.assertRaises(ValueError):
            s.check_inventory(blocks, rows, files, {**data, DATA+26: dict(Name="other")})
        with self.assertRaises(ValueError):
            s.check_inventory(blocks, functions, owners, {DATA+256: data[DATA]})
        with self.assertRaises(ValueError):
            s.check_inventory(blocks, rows, owners, data)

    def test_a_different_buffer_must_cover_the_fixed_offsets(self):
        base = 0x9000
        words = (page(CODE, base, 8), 0x91000108, 0x91000508, RET)
        objects = {base: 4096}
        self.assertTrue(s.separate_object(words, CODE, {0}, objects))
        self.assertFalse(s.separate_object(words, CODE, {0}, {}))
        # A shifted immediate reaches the next page.
        self.assertFalse(s.separate_object(words[:2] + (0x91400508, RET), CODE, {0}, objects))
        # An additional page reference needs independent evidence.
        self.assertFalse(s.separate_object(words + (page(CODE+16, DATA, 8), RET), CODE, {0, 4}, objects))

    def test_read_only_or_missing_block(self):
        image = fixture()
        image.loads = [(DATA, 0, 96, 96, 4)]
        with self.assertRaises(ValueError):
            verify(image)
        image = fixture()
        del image.memory[DATA]
        with self.assertRaises(ValueError):
            verify(image)


if __name__ == "__main__":
    unittest.main()
