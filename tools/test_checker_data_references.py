#!/usr/bin/env python3
"""Asset-free tests for checker patches 0017 to 0019: wrong data addresses are rejected.

Each case pairs a correct rebuilt reference with wrong ones. The original image
is stripped like 2.7.7's: it has .got.plt but no .got section header.
"""
import struct
import unittest
from unittest.mock import patch

import test_checker as fixtures

BASE_WRITER = fixtures.write_elf
RODATA, DATA, GOT_PLT, GOT, INIT_ARRAY, BSS = 0x3000, 0x3800, 0x3C00, 0x3C40, 0x3D00, 0x3E00
LINKER_SYMBOL = '__dso_handle'
LDR_S, LDR_X, STR_W = 0xBD400000, 0xF9400000, 0xB9000000


def image_elf(path, functions, objects, *, contents, slots, got_header):
    """Split the fixture's single section into code, constants, data and GOT."""
    BASE_WRITER(path, functions, objects)
    data = bytearray(path.read_bytes())
    for addr, value in contents.items():
        data[addr:addr + len(value)] = value
    shoff = struct.unpack_from('<Q', data, 40)[0]
    count = struct.unpack_from('<H', data, 60)[0]
    sections = [list(struct.unpack_from('<IIQQQQIIQQ', data, shoff + i * 64)) for i in range(count)]
    sections[1][5] = RODATA - 0x1000
    names = bytearray(data[sections[4][4]:sections[4][4] + sections[4][5]])
    extra = [('.rodata', 1, 2, RODATA, DATA), ('.data', 1, 3, DATA, GOT_PLT),
             ('.got.plt', 1, 3, GOT_PLT, GOT), ('.init_array', 14, 3, INIT_ARRAY, INIT_ARRAY + 8),
             ('.bss', 8, 3, BSS, BSS + 0x100)]
    if got_header:
        extra.append(('.got', 1, 3, GOT, INIT_ARRAY))
    for name, kind, flags, start, end in extra:
        sections.append([len(names), kind, flags, start, start, end - start, 0, 0, 8, 0])
        names += name.encode() + b'\0'
    sections[4][4], sections[4][5] = len(data), len(names)
    data.extend(names)
    if any(name == LINKER_SYMBOL for name, _, _ in objects):
        data[symbol_entry(data, sections, LINKER_SYMBOL)[1] + 4] = 0  # local, no type
    # A slot holds a plain address, or (name, addend) for a symbol the image leaves undefined.
    relocations = b''
    for slot, target in slots.items():
        if isinstance(target, tuple):
            index = undefine(data, sections, target[0])
            relocations += struct.pack('<QQq', slot, index << 32 | 1025, target[1])
        else:
            relocations += struct.pack('<QQq', slot, 1027, target)
    sections[5][4], sections[5][5] = len(data), len(relocations)
    data.extend(relocations)
    shoff = len(data)
    for section in sections:
        data.extend(struct.pack('<IIQQQQIIQQ', *section))
    struct.pack_into('<Q', data, 40, shoff)
    struct.pack_into('<H', data, 60, len(sections))
    struct.pack_into('<QQ', data, 64 + 32, len(data), len(data))
    path.write_bytes(data)


def symbol_entry(data, sections, symbol):
    """Index and file offset of a symbol."""
    table, strings = sections[2], sections[3]
    for index in range(1, table[5] // 24):
        at = table[4] + index * 24
        begin = strings[4] + struct.unpack_from('<I', data, at)[0]
        if data[begin:data.find(0, begin)].decode() == symbol:
            return index, at
    raise AssertionError(symbol)


def undefine(data, sections, symbol):
    """Make a symbol undefined and return its index."""
    index, at = symbol_entry(data, sections, symbol)
    struct.pack_into('<HQQ', data, at + 6, 0, 0, 0)
    return index


def access(at, target, instruction, width):
    """adrp x8, page(target); instruction with lo12(target); ret."""
    return fixtures.words(fixtures.adrp(at, target, 8),
                          instruction | 8 << 5 | ((target & 0xFFF) // width) << 10, fixtures.RET)


class DataReferenceTests(unittest.TestCase):
    def check(self, original, rebuilt, *, contents=({}, {}), slots=({}, {}), objects=(), data=(),
              helpers=(), got_header=False, owners=()):
        test = fixtures.CheckerTests(methodName='runTest')
        test.setUp()
        self.addCleanup(test.doCleanups)

        def writer(path, functions, symbols=()):
            side = 0 if path.parent.name == 'data' else 1
            image_elf(path, functions, symbols, contents=contents[side], slots=slots[side],
                      got_header=bool(side) or got_header)

        with patch.object(fixtures, 'write_elf', writer):
            return test.check([('reader', 0x1000, original), *[(n, a, c) for n, a, _, c in helpers]],
                              [('reader', 0x2000, rebuilt), *[(n, b, c) for n, _, b, c in helpers]],
                              objects=objects, data=data, owners=owners)

    def assert_wrong(self, result, reason):
        self.assertEqual(result['status'], 'mismatch', result)
        self.assertIn(reason, result['reason'])

    def test_named_variable_loads_and_stores(self):
        objects = [('right', BSS + 0x40, 8), ('wrong', BSS + 0x48, 8)]
        for instruction, width in ((LDR_X, 8), (STR_W, 4)):
            for rebuilt, status in ((BSS + 0x40, 'ok'), (BSS + 0x48, 'mismatch')):
                with self.subTest(instruction=hex(instruction), status=status):
                    result = self.check(access(0x1000, BSS, instruction, width),
                                        access(0x2000, rebuilt, instruction, width),
                                        objects=objects, data=[('right', BSS)])
                    self.assertEqual(result['status'], status, result)
                    self.assertEqual(result['unverified_data'], [])

    def test_page_kept_on_the_stack(self):
        """The page is followed through a slot that only one store can write."""
        spill, reload = 0xF90007E8, 0xF94007E8  # str x8, [sp, #8]; ldr x8, [sp, #8]

        def code(at, target, *, skip=fixtures.NOP, store=spill, extra=fixtures.NOP):
            return fixtures.words(
                0xD10083FF, fixtures.adrp(at + 4, target, 8), skip, store, 0xAA1F03E8, extra, reload,
                LDR_X | 8 << 5 | ((target & 0xFFF) // 8) << 10, 0x910083FF, fixtures.RET)

        objects = [('right', BSS + 0x40, 8), ('wrong', BSS + 0x48, 8)]
        for name, rebuilt, changes, status in (
                ('right address', BSS + 0x40, {}, 'ok'),
                ('wrong address', BSS + 0x48, {}, 'mismatch'),
                ('another slot is written', BSS + 0x40, {'extra': 0xF9000BE9}, 'ok'),
                ('the slot is written again', BSS + 0x40, {'extra': 0xF90007E9}, 'mismatch'),
                ('half the slot is written again', BSS + 0x40, {'extra': 0xB9000FE9}, 'mismatch'),
                ('an address above the slot', BSS + 0x40, {'extra': 0x910043E0}, 'ok'),
                ('the address of the slot', BSS + 0x40, {'extra': 0x910023E0}, 'mismatch'),
                ('a path around the store', BSS + 0x40, {'skip': 0x34000049}, 'mismatch'),
                ('another register is stored', BSS + 0x40, {'store': 0xF90007E9}, 'mismatch')):
            with self.subTest(name):
                result = self.check(code(0x1000, BSS, **changes), code(0x2000, rebuilt, **changes),
                                    objects=objects, data=[('right', BSS)])
                self.assertEqual((result['status'], result['unverified_data']), (status, []), result)

    def test_literal_constant(self):
        contents = ({RODATA: struct.pack('<f', 0.5)},
                    {RODATA + 0x20: struct.pack('<f', 0.5), RODATA + 0x24: struct.pack('<f', 0.50000006)})
        code = access(0x1000, RODATA, LDR_S, 4)
        good = self.check(code, access(0x2000, RODATA + 0x20, LDR_S, 4), contents=contents)
        self.assertEqual((good['status'], good['unverified_data']), ('ok', []))
        self.assert_wrong(self.check(code, access(0x2000, RODATA + 0x24, LDR_S, 4), contents=contents),
                          'hold different values')

    def test_string_literal(self):
        contents = ({RODATA: b'ready %d\0'}, {RODATA + 0x20: b'ready %d\0', RODATA + 0x40: b'ready %u\0'})
        code = fixtures.data_address(0x1000, RODATA)
        good = self.check(code, fixtures.data_address(0x2000, RODATA + 0x20), contents=contents)
        self.assertEqual((good['status'], good['unverified_data']), ('ok', []))
        self.assert_wrong(self.check(code, fixtures.data_address(0x2000, RODATA + 0x40),
                                     contents=contents), 'hold different strings')

    def test_number_table_that_looks_like_text(self):
        """18000 is stored as "PF" and two zero bytes."""
        def table(*numbers):
            return struct.pack(f'<{len(numbers)}I', *numbers)

        def check(target, guard, original, *load):
            load = load or (0xB8687920,)  # ldr w0, [x9, x8, lsl #2]

            def code(at, address):
                before = fixtures.words(0xB9400028, 0x7100091F, 0x540000A8) if guard else b''  # x8 = 0 to 2
                at += len(before)
                return before + fixtures.words(fixtures.adrp(at, address, 9),
                                               0x91000129 | (address & 0xFFF) << 10, *load, fixtures.RET,
                                               fixtures.RET)
            other = table(18000, 18000, 36000, 18000, 144000)
            return self.check(code(0x1000, RODATA), code(0x2000, target),
                              contents=({RODATA: original}, {RODATA + 0x20: other}))

        numbers = table(18000, 18000, 36000)
        sxtw = 0xB868D920  # ldr w0, [x9, w8, sxtw #2]
        for target, reason in ((0x20, None), (0x24, 'different values'), (0x2C, 'different values')):
            with self.subTest(target=hex(target)):
                result = check(RODATA + target, True, numbers, sxtw)
                if reason:
                    self.assert_wrong(result, reason)
                else:
                    self.assertEqual((result['status'], result['unverified_data']), ('ok', []))
        # The index may be multiplied before the load: sbfiz x10, x8, #2, #32; ldr w0, [x9, x10].
        for target, reason in ((0x20, None), (0x24, 'different values'), (0x2C, 'different values')):
            with self.subTest(multiplied=hex(target)):
                result = check(RODATA + target, True, numbers, 0x937E7D0A, 0xB86A6920)
                if reason:
                    self.assert_wrong(result, reason)
                else:
                    self.assertEqual((result['status'], result['unverified_data']), ('ok', []))
        # Multiplied by 8 instead, it reads past what the check allows for.
        result = check(RODATA + 0x20, True, numbers, 0x937D7D0A, 0xB86A6920)
        self.assertEqual((result['status'], result['unverified_data']), ('ok', [hex(RODATA)]))
        # Without a certain limit on the index, the first number proves nothing.
        for target in (0x20, 0x24, 0x2C):
            with self.subTest(unlimited=hex(target)):
                result = check(RODATA + target, False, numbers)
                self.assertEqual((result['status'], result['unverified_data']), ('ok', [hex(RODATA)]))
        # Text read byte by byte is still a string.
        result = check(RODATA + 0x20, False, b'PF\0', 0x38686920)  # ldrb w0, [x9, x8]
        self.assertEqual((result['status'], result['unverified_data']), ('ok', []))

    def test_table_behind_a_second_test(self):
        """Every entry the range check allows is equal, or the table stays unverified."""
        def table(*numbers):
            return struct.pack(f'<{len(numbers)}I', *numbers)

        def code(at, address, skips_check):
            # tbz w2, #0, +3 (or nop); cmp w19, #2; b.hi out; tbz w1, #0, out; nop; nop;
            # adrp x9; add x9, x9, lo12; ldr w0, [x9, w19, sxtw #2]; ret; out: ret
            return fixtures.words(
                0x36000062 if skips_check else fixtures.NOP, 0x71000A7F, 0x54000108, 0x360000E1,
                fixtures.NOP, fixtures.NOP, fixtures.adrp(at + 24, address, 9),
                0x91000129 | (address & 0xFFF) << 10, 0xB873D920, fixtures.RET, fixtures.RET)

        original = table(70001, 70002, 70003, 5)
        for name, rebuilt, skips_check, proven in (
                ('equal', (70001, 70002, 70003, 6), False, True),
                ('first entry', (70009, 70002, 70003, 6), False, False),
                ('middle entry', (70001, 70009, 70003, 6), False, False),
                ('last entry', (70001, 70002, 70009, 6), False, False),
                ('way around the range check', (70001, 70002, 70003, 6), True, False)):
            with self.subTest(name):
                result = self.check(code(0x1000, RODATA, skips_check),
                                    code(0x2000, RODATA + 0x20, skips_check),
                                    contents=({RODATA: original}, {RODATA + 0x20: table(*rebuilt)}))
                if name == 'first entry':
                    self.assert_wrong(result, 'different values')
                else:
                    self.assertEqual((result['status'], result['unverified_data']),
                                     ('ok', [] if proven else [hex(RODATA)]))

    def test_empty_string_literal(self):
        contents = ({RODATA: b'first\0\0second\0'},
                    {RODATA + 0x20: b'a\0\0other\0', RODATA + 0x40: b'\1\2\0\0\0\0'})
        code = fixtures.data_address(0x1000, RODATA + 6)
        good = self.check(code, fixtures.data_address(0x2000, RODATA + 0x22), contents=contents)
        self.assertEqual((good['status'], good['unverified_data']), ('ok', []))
        self.assert_wrong(self.check(code, fixtures.data_address(0x2000, RODATA + 0x23),
                                     contents=contents), 'hold different values')
        # Neither is the end of another string, which a wrong address can reach.
        end = self.check(code, fixtures.data_address(0x2000, RODATA + 0x21), contents=contents)
        self.assertEqual((end['status'], len(end['unverified_data'])), ('ok', 1))
        # A zero among other data is not known to be an empty string.
        unsure = self.check(code, fixtures.data_address(0x2000, RODATA + 0x43), contents=contents)
        self.assertEqual((unsure['status'], len(unsure['unverified_data'])), ('ok', 1))

    def test_undefined_global_is_matched_by_name(self):
        objects = [('right', BSS + 0x40, 8), ('wrong', BSS + 0x48, 8)]
        code = access(0x1000, GOT, LDR_X, 8), access(0x2000, GOT, LDR_X, 8)

        def check(target, data=(('right', BSS),)):
            return self.check(*code, slots=({GOT: BSS}, {GOT: target}), objects=objects, data=data)

        good = check(('right', 0))
        self.assertEqual((good['status'], good['unverified_data']), ('ok', []))
        self.assert_wrong(check(('wrong', 0)), 'rebuilt undefined GOT target')
        self.assert_wrong(check(('right', 8)), 'rebuilt undefined GOT target')
        self.assertEqual(len(check(('right', 0), data=())['unverified_data']), 1)

    def test_local_name_shared_by_two_files(self):
        here, there = BSS + 0x40, BSS + 0x60
        objects = [('local', here, 8), ('local', there, 8)]
        owners = [('local', here, '/w/src/A/One.cpp.obj', 8), ('local', there, '/w/src/A/Two.cpp.obj', 8)]
        code = access(0x1000, BSS, LDR_X, 8)

        def check(target, name):
            return self.check(code, access(0x2000, target, LDR_X, 8), objects=objects,
                              data=[(name, BSS)], owners=owners)

        good = check(here, 'local@One.cpp')
        self.assertEqual((good['status'], good['unverified_data']), ('ok', []))
        self.assert_wrong(check(there, 'local@One.cpp'), 'wrong data reference')
        self.assert_wrong(check(here, 'local@Two.cpp'), 'wrong data reference')
        # A name that does not say which file, or names an unknown one, proves nothing.
        for name in ('local', 'local@Three.cpp'):
            with self.subTest(name=name):
                self.assertEqual(len(check(here, name)['unverified_data']), 1)

    def test_symbol_the_linker_defines(self):
        objects = [(LINKER_SYMBOL, 0, 0), ('other', BSS + 0x40, 8)]
        named, other = fixtures.data_address(0x1000, DATA), fixtures.data_address(0x1000, BSS)

        def check(code, target):
            return self.check(code, fixtures.data_address(0x2000, target), objects=objects,
                              data=[(LINKER_SYMBOL, DATA)])

        good = check(named, 0)
        self.assertEqual((good['status'], good['unverified_data']), ('ok', []))
        self.assert_wrong(check(named, BSS + 0x40), 'the linker defines')
        self.assert_wrong(check(other, 0), 'the linker defines')

    def test_constant_without_a_symbol(self):
        table = bytes(range(1, 17))
        code = fixtures.data_address(0x1000, RODATA)

        def check(rebuilt, original=table):
            return self.check(code, fixtures.data_address(0x2000, RODATA + 0x20),
                              contents=({RODATA: original}, {RODATA + 0x20: rebuilt}))

        good = check(table + bytes(16))
        self.assertEqual((good['status'], good['unverified_data']), ('ok', []))
        # Equal first bytes do not prove it, and neither does a table with a twin.
        for rebuilt, original in ((table[:15] + b'\0', table), (table + b'\0' + table, table),
                                  (table, table + b'\0' + table)):
            with self.subTest(rebuilt=rebuilt, original=original):
                self.assertEqual(len(check(rebuilt, original)['unverified_data']), 1)
        self.assert_wrong(check(b'\7' + table[1:]), 'hold different values')

    def test_constants_that_begin_alike(self):
        table = bytes(range(1, 17))
        first, second = table + b'A' * 8, table + b'B' * 8
        code = fixtures.data_address(0x1000, RODATA)

        def check(offset, original=first + second, rebuilt=second + first):
            return self.check(code, fixtures.data_address(0x2000, RODATA + 0x20 + offset),
                              contents=({RODATA: original}, {RODATA + 0x20: rebuilt}))

        good = check(24)
        self.assertEqual((good['status'], good['unverified_data']), ('ok', []))
        # The other one stays unproven, and so do twins that agree for 64 bytes.
        self.assertEqual(len(check(0)['unverified_data']), 1)
        twins = table * 5
        self.assertEqual(len(check(0, twins, twins)['unverified_data']), 1)
        # A later difference counts even when the first 16 bytes are unique in neither.
        self.assertEqual(len(check(24, rebuilt=second + table + b'C' * 8)['unverified_data']), 1)

    def test_unnamed_constant_object_is_compared_whole(self):
        table = bytes(range(1, 17))
        contents = ({RODATA: table}, {RODATA + 0x20: table, RODATA + 0x40: table[:15] + b'\0'})
        objects = [('same', RODATA + 0x20, 16), ('changed', RODATA + 0x40, 16)]
        code = fixtures.data_address(0x1000, RODATA)
        good = self.check(code, fixtures.data_address(0x2000, RODATA + 0x20), contents=contents,
                          objects=objects)
        self.assertEqual((good['status'], good['unverified_data']), ('ok', []))
        self.assert_wrong(self.check(code, fixtures.data_address(0x2000, RODATA + 0x40),
                                     contents=contents, objects=objects), 'hold different values')

    def test_unnamed_variable_is_reported(self):
        result = self.check(access(0x1000, BSS, LDR_X, 8), access(0x2000, BSS + 0x40, LDR_X, 8))
        self.assertEqual(result['status'], 'ok')
        self.assertEqual([int(a, 16) & 0xFFFFFFFF for a in result['unverified_data']], [BSS])

    def test_unnamed_variable_may_not_use_data_known_elsewhere(self):
        self.assert_wrong(self.check(access(0x1000, BSS, LDR_X, 8), access(0x2000, BSS + 0x40, LDR_X, 8),
                                     objects=[('other', BSS + 0x40, 8)], data=[('other', BSS + 0x80)]),
                          'known to be elsewhere')

    def test_variable_with_another_initial_value(self):
        self.assert_wrong(self.check(access(0x1000, DATA, LDR_X, 8), access(0x2000, BSS, LDR_X, 8),
                                     contents=({DATA: b'\1'}, {})), 'hold different values')

    def test_function_address(self):
        helpers = [('right', 0x1100, 0x2100, fixtures.words(fixtures.RET)),
                   ('wrong', 0x1200, 0x2200, fixtures.words(fixtures.RET))]
        code = fixtures.data_address(0x1000, 0x1100)
        self.assertEqual(self.check(code, fixtures.data_address(0x2000, 0x2100),
                                    helpers=helpers)['status'], 'ok')
        self.assert_wrong(self.check(code, fixtures.data_address(0x2000, 0x2200), helpers=helpers),
                          'wrong function call')
        self.assert_wrong(self.check(code, fixtures.data_address(0x2000, BSS)),
                          'one address is code and the other is data')

    def test_got_slot_without_section_header(self):
        objects = [('right', BSS + 0x40, 8), ('wrong', BSS + 0x48, 8)]
        slots = ({GOT: BSS}, {GOT + 8: BSS + 0x40, GOT + 16: BSS + 0x48})
        code = access(0x1000, GOT, LDR_X, 8)
        for slot, status in ((GOT + 8, 'ok'), (GOT + 16, 'mismatch'), (GOT + 24, 'mismatch')):
            with self.subTest(slot=hex(slot)):
                result = self.check(code, access(0x2000, slot, LDR_X, 8), slots=slots, objects=objects,
                                    data=[('right', BSS)])
                self.assertEqual(result['status'], status, result)

    def test_got_slot_to_unnamed_data(self):
        contents = ({RODATA: b'ready\0'}, {RODATA + 0x20: b'ready\0', RODATA + 0x40: b'steady\0'})
        slots = ({GOT: RODATA, GOT + 8: BSS}, {GOT: RODATA + 0x20, GOT + 8: RODATA + 0x40, GOT + 16: BSS})
        code = access(0x1000, GOT, LDR_X, 8)
        self.assertEqual(self.check(code, access(0x2000, GOT, LDR_X, 8), contents=contents,
                                    slots=slots)['status'], 'ok')
        self.assert_wrong(self.check(code, access(0x2000, GOT + 8, LDR_X, 8), contents=contents,
                                     slots=slots), 'hold different strings')
        # Without a name or contents the pair is accepted only as unverified,
        # and an image that still has its .got header keeps rejecting it.
        unnamed = access(0x1000, GOT + 8, LDR_X, 8), access(0x2000, GOT + 16, LDR_X, 8)
        result = self.check(*unnamed, slots=slots)
        self.assertEqual([int(a, 16) & 0xFFFFFFFF for a in result['unverified_data']], [BSS])
        self.assert_wrong(self.check(*unnamed, slots=slots, got_header=True),
                          'lacks known data identity')

    def test_got_slot_may_not_replace_a_direct_reference(self):
        self.assert_wrong(self.check(access(0x1000, BSS, LDR_X, 8), access(0x2000, GOT, LDR_X, 8),
                                     slots=({}, {GOT: BSS})), 'outside the GOT')


if __name__ == '__main__':
    unittest.main()
