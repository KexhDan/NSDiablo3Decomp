#!/usr/bin/env python3
"""Adversarial real-ELF tests for bounded signed-offset switch recovery.

Run with D3_CHECKER pointing at the candidate checker. Every invocation uses
private inventories and a freshly hash-bound ELF/link map; no game data changes.
"""
import hashlib
import json
import struct
import subprocess
import unittest

import test_checker as common


def with_table(path, functions, address, entries, flags=2, declared_size=None, relocation=False, load_flags=5):
    """Add an allocated table section to the minimal ELF, preserving its symbols."""
    common.write_elf(path, functions)
    payload = bytearray(path.read_bytes())
    shoff = struct.unpack_from('<Q', payload, 40)[0]
    shnum = struct.unpack_from('<H', payload, 60)[0]
    sections = [list(struct.unpack_from('<IIQQQQIIQQ', payload, shoff + 64 * i))
                for i in range(shnum)]
    names = bytes(payload[sections[4][4]:sections[4][4] + sections[4][5]])
    name_offset = len(names)
    names += b'.rodata\0'
    sections[4][4:6] = [len(payload), len(names)]
    payload.extend(names)
    # Do not overlap the table with the synthetic executable section.
    sections[1][5] = max(addr + len(code) for _, addr, code in functions) - 0x1000
    raw = struct.pack('<' + 'i' * len(entries), *entries)
    payload[address:address + len(raw)] = raw
    sections.append([name_offset, 1, flags, address, address,
                     len(raw) if declared_size is None else declared_size, 0, 0, 4, 0])
    if relocation:
        sections[5][4:6] = [len(payload), 24]
        payload.extend(struct.pack('<QQq', address, 1027, 0))  # R_AARCH64_RELATIVE
    new_shoff = len(payload)
    for section in sections:
        payload.extend(struct.pack('<IIQQQQIIQQ', *section))
    struct.pack_into('<Q', payload, 40, new_shoff)
    struct.pack_into('<H', payload, 60, len(sections))
    # This fixture's code and tables are in a read/execute load segment.
    struct.pack_into('<I', payload, 68, load_flags)
    # Cover the appended section headers within the existing load segment.
    struct.pack_into('<QQ', payload, 96, len(payload), len(payload))
    path.write_bytes(payload)


def dispatch(at, table, *, guard=8, bound=1, before_guard=None,
             before_load=common.NOP, copy=0x2A0003E9, load=0xB8A9790A,
             target_add=0x8B08014A):
    # The spare instruction slots allow mutations without moving targets.
    # nop; cmp w0,#1; b.hi default; adrp/add x8; mov w9,w0;
    # nop; ldrsw x10,[x8,x9,lsl#2]; add x10,x10,x8; br x10.
    compare = 0x7100001F | (bound << 10)
    prefix = [common.NOP, compare] if before_guard is None else [compare, before_guard]
    return prefix + [
            0x54000000 | (((56 - 8) // 4) << 5) | guard,
            common.adrp(at + 12, table, 8), common.add_immediate(8, 8, table & 0xFFF),
            copy, before_load, load, target_add, 0xD61F0140,
            0x52800021, common.RET, 0x52800041, common.RET, common.RET]


class SwitchTests(unittest.TestCase):
    setUp = common.CheckerTests.setUp

    def check_switch(self, *, original_code=None, rebuilt_code=None,
                     original_targets=(40, 48), rebuilt_targets=(40, 48),
                     original_flags=2, rebuilt_flags=2, original_size=None,
                     rebuilt_size=None, owner='src/switch.cpp.obj', section='.rodata.switcher',
                     bind=True, original_table=0x3100, rebuilt_table=0x4200, original_relocation=False,
                     rebuilt_relocation=False, original_load_flags=5, rebuilt_load_flags=5):
        original_code = original_code or dispatch(0x1000, original_table)
        rebuilt_code = rebuilt_code or dispatch(0x2000, rebuilt_table)
        original = [('switcher', 0x1000, common.words(*original_code))]
        rebuilt = [('switcher', 0x2000, common.words(*rebuilt_code))]
        original_path = self.root / 'data/main.elf'
        rebuilt_path = self.root / 'build/fixture'
        with_table(original_path, original, original_table,
                   [0x1000 + target - original_table for target in original_targets],
                   original_flags, original_size, original_relocation, original_load_flags)
        with_table(rebuilt_path, rebuilt, rebuilt_table,
                   [0x2000 + target - rebuilt_table for target in rebuilt_targets],
                   rebuilt_flags, rebuilt_size, rebuilt_relocation, rebuilt_load_flags)
        (self.root / 'data/functions.csv').write_text(
            f'Address,Quality,Size,Name\n0x{common.BASE + 0x1000:x},O,{len(original_code) * 4},switcher\n')
        (self.root / 'data/data_symbols.csv').write_text('Address,Name\n')
        map_text = common.link_map([('switcher', 0x2000, 'src/switch.cpp.obj', len(rebuilt_code) * 4)])
        map_text += f'{rebuilt_table:16x} {rebuilt_table:16x} {len(rebuilt_targets) * 4:8x} {4:5d} ' + (
            '        ' + owner + ':(' + section + ')\n')
        map_path = self.root / 'build/fixture.map'
        map_path.write_text(map_text)
        if bind:
            (self.root / 'build/fixture.map.provenance').write_text(json.dumps({
                'format': 1, 'elf_sha256': hashlib.sha256(rebuilt_path.read_bytes()).hexdigest(),
                'map_sha256': hashlib.sha256(map_path.read_bytes()).hexdigest()}))
        else:
            (self.root / 'build/fixture.map.provenance').unlink(missing_ok=True)
        (self.root / 'request.json').write_text(json.dumps({'functions': [
            {'address': hex(common.BASE + 0x1000), 'name': 'switcher'}]}))
        run = subprocess.run([str(common.CHECKER), '--batch', 'request.json',
                              '--batch-output', 'result.json'], cwd=self.root,
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        return json.loads((self.root / 'result.json').read_text())['results'][0]

    def test_matching_relocated_switch(self):
        self.assertEqual(self.check_switch()['status'], 'ok')

    def test_loop_rechecks_guard_and_reconstructs_table_base(self):
        self.assertEqual(self.check_switch(original_targets=(0, 40),
                                           rebuilt_targets=(0, 40))['status'], 'ok')

    def test_table_base_can_be_hoisted_before_adjacent_guard(self):
        def hoisted(at, table):
            code = dispatch(at, table)
            code[:7] = [common.adrp(at, table, 8),
                        common.add_immediate(8, 8, table & 0xFFF),
                        0x7100041F, 0x54000168, 0x2A0003E9, common.NOP, common.NOP]
            return code
        self.assertEqual(self.check_switch(original_code=hoisted(0x1000, 0x3100),
                                           rebuilt_code=hoisted(0x2000, 0x4200))['status'], 'ok')

    def test_table_base_set_once_before_a_loop(self):
        # The loop's first block (+12) comes before the code that reaches it, so an
        # analysis in address order meets it before it knows the base.
        def loop(at, table, start=common.NOP):
            code = dispatch(at, table)
            code[:7] = [common.adrp(at, table, 8), common.add_immediate(8, 8, table & 0xFFF),
                        common.branch(at + 8, at + 16, False), start,
                        0x7100041F, 0x54000128, 0x2A0003E9]  # cmp w0,#1; b.hi default; mov w9,w0
            return code

        for name, start, expected in (('kept', common.NOP, 'ok'),
                                      ('moved on', common.add_immediate(8, 8, 4), 'mismatch'),
                                      ('replaced', 0xAA0103E8, 'mismatch')):  # mov x8,x1
            with self.subTest(base=name):
                self.assertEqual(self.check_switch(
                    original_targets=(12, 40), rebuilt_targets=(12, 40),
                    original_code=loop(0x1000, 0x3100, start),
                    rebuilt_code=loop(0x2000, 0x4200, start))['status'], expected)
        self.assertEqual(self.check_switch(
            original_targets=(12, 40), rebuilt_targets=(12, 44),
            original_code=loop(0x1000, 0x3100), rebuilt_code=loop(0x2000, 0x4200))['status'], 'mismatch')

    def test_index_kept_on_the_stack(self):
        # Unoptimised code: copy the index, compare with a SUBS that overwrites it,
        # park the copy on the stack and reload it for the dispatch.
        copy, park, spill = 0x2A0003E9, 0xF90007E9, 0xB90007E0  # mov w9,w0; str x9,[sp,#8]; str w0,[sp,#4]
        reload = 0xF94007E9  # ldr x9,[sp,#8]

        def unoptimised(at, table, changes):
            code = [copy, 0x71000400, park, spill, 0x54000168,  # subs w0,w0,#1; b.hi default
                    common.adrp(at + 20, table, 8), common.add_immediate(8, 8, table & 0xFFF),
                    reload] + dispatch(at, table)[7:]
            for position, word in changes.items():
                code[position] = word
            return code

        for name, changes, expected in (
                ('as compiled', {}, 'ok'),
                ('copy left in its register', {7: common.NOP}, 'ok'),
                ('slot overwritten', {3: 0xF90007E0}, 'mismatch'),           # str x0,[sp,#8]
                ('slot half overwritten', {3: 0xB9000FE0}, 'mismatch'),      # str w0,[sp,#12]
                ('store through another base', {3: 0xF9000060}, 'mismatch'), # str x0,[x3]
                ('parked before the compare', {1: park, 2: 0x2A0303E2, 3: 0x71000400}, 'ok'),  # mov w2,w3
                ('stack pointer moved', {1: park, 2: 0x910043FF, 3: 0x71000400}, 'mismatch'),  # add sp,sp,#16
                ('call in between', {1: park, 2: common.branch(0x1008, 0x1100, True), 3: 0x71000400}, 'mismatch'),
                ('another slot', {7: 0xF9400BE9}, 'mismatch'),               # ldr x9,[sp,#16]
                ('low half only', {7: 0xB9400FE9}, 'mismatch'),              # ldr w9,[sp,#12]
                ('copy of another register', {0: 0x2A0103E9}, 'mismatch'),   # mov w9,w1
                ('high half not cleared', {0: 0xAA0003E9}, 'mismatch'),      # mov x9,x0
                ('result of the subtraction', {7: 0x2A0003E9}, 'mismatch'),  # mov w9,w0
                ('flags changed after the compare', {3: 0x7100045F}, 'mismatch')):  # cmp w2,#1
            with self.subTest(name=name):
                self.assertEqual(self.check_switch(
                    original_targets=(44, 52), rebuilt_targets=(44, 52),
                    original_code=unoptimised(0x1000, 0x3100, changes),
                    rebuilt_code=unoptimised(0x2000, 0x4200, changes))['status'], expected)

    def test_scheduled_instructions_between_compare_and_branch(self):
        def scheduled(at, table, words):
            # cmp w0,#1; <words>; b.hi default; mov w9,w0; ldrsw; add; br x10
            code = [0x7100041F, *words]
            code += [0x54000000 | (9 - len(words) + 1) << 5 | 8] + [common.NOP] * (3 - len(words))
            return (code + [common.adrp(at + 20, table, 8), common.add_immediate(8, 8, table & 0xFFF)]
                    + dispatch(at, table)[5:6] + dispatch(at, table)[7:])

        stp, movz, mov, orr = 0xA9017FE2, 0x52800063, 0x2A0403E3, 0x320003E3
        for name, words, expected in (
                ('paired store, constant, move', (stp, movz, mov), 'ok'),
                ('byte store, ORR constant, SUB', (0x39000064, orr, 0xD1000463), 'ok'),
                ('index replaced', (stp, 0x528000A0), 'mismatch'),        # mov w0,#5
                ('index moved over', (stp, 0x2A0403E0), 'mismatch'),      # mov w0,w4
                ('flags replaced by SUBS', (stp, 0x71000463), 'mismatch'),
                ('flags replaced by ANDS', (0x6A04007F,), 'mismatch'),    # tst w3,w4
                ('flags replaced by CCMP', (0x7A401864,), 'mismatch'),
                ('flags replaced by FCMP', (0x1E212000,), 'mismatch'),
                ('paired store with writeback', (0xA9BF7FE2,), 'mismatch'),
                ('load', (0xB9400063,), 'mismatch')):
            with self.subTest(name=name):
                self.assertEqual(self.check_switch(
                    original_targets=(44, 52), rebuilt_targets=(44, 52),
                    original_code=scheduled(0x1000, 0x3100, words),
                    rebuilt_code=scheduled(0x2000, 0x4200, words))['status'], expected)

    def check_layouts(self, layout, targets, cases):
        for name, changes, expected in cases:
            def code(at, table):
                words = [common.adrp(at, table, 8), common.add_immediate(8, 8, table & 0xFFF)] + layout(at)
                for position, word in changes.items():
                    words[position] = word
                return words
            with self.subTest(name=name):
                self.assertEqual(self.check_switch(
                    original_targets=targets, rebuilt_targets=targets,
                    original_code=code(0x1000, 0x3100), rebuilt_code=code(0x2000, 0x4200))['status'], expected)

    def test_byte_load_in_the_guard(self):
        # mov w9,w0; cmp w0,#1; 16 scheduled words; b.hi; ldrsw; add; br
        # x8 already holds the table. The lookup uses a copy made before CMP.
        move, byte = 0x2A0003E9, 0x39408043  # ldrb w3,[x2,#32]
        self.check_layouts(lambda at: [
            move, 0x7100041F, byte, *([0x52800065] * 15), 0x540000C8,
            0xB8A9790A, 0x8B08014A, 0xD61F0140, common.RET, common.RET, common.RET],
            (96, 100), (
                ('one byte among sixteen', {}, 'ok'),
                ('seventeen', {2: 0x7100041F, 3: move}, 'mismatch'),
                ('two loads', {6: byte}, 'mismatch'),
                ('original used after replacement', {4: 0x39408040, 5: move}, 'mismatch'),
                ('index copy overwritten', {4: 0x39408049}, 'mismatch'),
                ('table overwritten', {4: 0x39408048}, 'mismatch'),
                ('pre-index', {4: 0x38401C43}, 'mismatch'),
                ('post-index', {4: 0x38401443}, 'mismatch'),
                ('flags changed', {5: 0x6A04007F}, 'mismatch'),
                ('side entry', {24: 0x17FFFFEC}, 'mismatch'),
                ('wrong condition', {20: 0x540000CC}, 'mismatch'),
                ('another index', {3: 0x7100043F}, 'mismatch')))

    def test_guard_by_conditional_compare(self):
        # +8: cmp w1,#0; ccmp w0,#1,#2,ne; b.hi +44; mov w9,w0; ldrsw; add; br
        self.check_layouts(lambda at: [
            0x7100003F, 0x7A411802, 0x540000E8, 0x2A0003E9,
            0xB8A9790A, 0x8B08014A, 0xD61F0140, common.RET, common.RET, common.RET], (36, 40), (
                ('flags say higher', {}, 'ok'),
                ('flags say higher, N and V set', {3: 0x7A41180B}, 'ok'),
                ('flags say lower', {3: 0x7A411800}, 'mismatch'),
                ('flags say equal', {3: 0x7A411804}, 'mismatch'),
                ('flags say equal with carry', {3: 0x7A411806}, 'mismatch'),
                ('another register', {3: 0x7A411862}, 'mismatch'),
                ('compared with a register', {3: 0x7A411002}, 'mismatch'),
                ('conditional negative compare', {3: 0x3A411802}, 'mismatch'),
                ('higher limit', {3: 0x7A421802}, 'mismatch')))

    def test_code_between_the_compare_and_its_branch(self):
        # +8: cmp w0,#1; <tested>; b.hi +44; mov w9,w0; ldrsw; add; br
        self.check_layouts(lambda at: [
            0x7100041F, 0x34000101, 0x540000E8, 0x2A0003E9,
            0xB8A9790A, 0x8B08014A, 0xD61F0140, common.RET, common.RET, common.RET], (36, 40), (
                ('CBZ', {}, 'ok'),
                ('TBZ', {3: 0x36000101}, 'ok'),
                ('B.EQ', {3: 0x54000100}, 'ok'),
                ('LSL', {3: 0x53103C21}, 'ok'),
                ('BFI', {3: 0x331F1461}, 'ok'),
                ('EOR', {3: 0x521A0021}, 'ok'),
                ('STRB, register offset', {3: 0x3823685F}, 'ok'),
                ('LSL by a register', {3: 0x1AC22021}, 'ok'),
                ('CSET of another register', {3: 0x1A9F17E1}, 'ok'),
                ('CSET of the index', {3: 0x1A9F17E0}, 'mismatch'),
                ('LSL of the index', {3: 0x1AC22000}, 'mismatch'),
                ('ADCS', {3: 0x3A020021}, 'mismatch'),
                ('load of another register', {3: 0xB9400041}, 'mismatch'),
                ('load of the index', {3: 0xB9400040}, 'mismatch'),
                ('index replaced', {3: 0x2A0303E0}, 'mismatch'),
                ('TST immediate', {3: 0x7200003F}, 'mismatch'),
                ('TST register', {3: 0x6A01003F}, 'mismatch'),
                ('CMN', {3: 0x3100043F}, 'mismatch'),
                ('CMP of another register', {3: 0x7100047F}, 'mismatch'),
                ('call', {3: 0xD63F0040}, 'mismatch'),
                ('branch entered from elsewhere', {11: 0x17FFFFF9}, 'mismatch')))

    def test_code_between_the_table_entry_and_the_jump(self):
        # +8: cmp w0,#1; b.hi +64; mov w9,w0; ldrsw; mov x20,x0; add; 5 moves; br
        move = 0xAA0003F4
        self.check_layouts(lambda at: [
            0x7100041F, 0x540001A8, 0x2A0003E9, 0xB8A9790A, move, 0x8B08014A,
            move, move, move, move, move, 0xD61F0140, common.RET, common.RET, common.RET], (56, 60), (
                ('moves', {}, 'ok'),
                ('vector move with the number of the target', {8: 0x4EA01C0A}, 'ok'),
                ('FMUL', {8: 0x1E20082A}, 'ok'),
                ('FMADD', {8: 0x1F00042A}, 'ok'),
                ('SCVTF', {8: 0x1E22002A}, 'ok'),
                ('load of S10', {8: 0xBD40002A}, 'ok'),
                ('load of S10 before the ADD', {6: 0xBD40002A}, 'ok'),
                ('load of D10 and D8', {8: 0x6D40202A}, 'ok'),
                ('vector FMUL', {8: 0x6E22DC2A}, 'ok'),
                ('vector FMUL before the ADD', {6: 0x6E22DC2A}, 'ok'),
                ('scalar FADDP', {8: 0x7E30D82A}, 'ok'),
                ('DUP from the target', {8: 0x4E040D4A}, 'ok'),
                ('SMOV to the target', {8: 0x4E042C0A}, 'mismatch'),
                ('UMOV Xd to the target', {8: 0x4E083C0A}, 'mismatch'),
                ('UMOV to the entry', {6: 0x0E043C0A}, 'mismatch'),
                ('FCVTZS to the target', {8: 0x1E38000A}, 'mismatch'),
                ('FMOV to the target', {8: 0x9E66000A}, 'mismatch'),
                ('UMOV to the target', {8: 0x0E043C0A}, 'mismatch'),
                ('FCVTZS to the entry', {6: 0x1E38000A}, 'mismatch'),
                ('load of the low half of the target', {8: 0xB940002A}, 'mismatch'),
                ('pair load of the target', {8: 0xA9402823}, 'mismatch'),
                ('vector load that moves the target', {8: 0xBC404540}, 'mismatch'),
                ('target replaced', {8: 0xD28000AA}, 'mismatch'),
                ('base replaced before the ADD', {6: 0xAA0103E8}, 'mismatch'),
                ('call', {8: 0xD63F0040}, 'mismatch')))

    def test_load_that_overwrites_its_table_address(self):
        # +8: cmp w0,#1; b.hi +44; mov w9,w0; mov x11,x8; ldrsw x8,[x8,x9,lsl#2]; add x8,x8,x11; br x8
        self.check_layouts(lambda at: [
            0x7100041F, 0x54000108, 0x2A0003E9, 0xAA0803EB,
            0xB8A97908, 0x8B0B0108, 0xD61F0100, common.RET, common.RET, common.RET], (36, 40), (
                ('copied first', {}, 'ok'),
                ('no copy', {5: common.NOP}, 'mismatch'),
                ('copy of something else', {5: 0xAA0103EB}, 'mismatch'),
                ('copy of the low half', {5: 0x2A0803EB}, 'mismatch'),
                ('copy moved on', {5: 0x9100110B}, 'mismatch'),
                ('original moved on', {5: 0x91001108}, 'mismatch'),
                ('index added instead', {7: 0x8B090108}, 'mismatch')))

    def test_base_copied_after_loading_the_entry(self):
        # ldrsw x10,[x8,x9,lsl #2]; ...; mov x11,x8; mov w8,#6;
        # add x11,x10,x11; mov w10,#10; br x11
        copy, reuse = 0xAA0803EB, 0x528000C8
        self.check_layouts(lambda at: [
            0x7100041F, 0x54000168, 0x2A0003E9, 0xB8A9790A,
            0xAA0003F4, copy, reuse, 0x8B0B014B, 0x5280014A, 0xD61F0160,
            common.RET, common.RET, common.RET], (48, 52), (
                ('reuse after copy', {}, 'ok'),
                ('low half', {7: 0x2A0803EB}, 'mismatch'),
                ('too late', {7: reuse, 8: copy}, 'mismatch'),
                ('wrong source', {7: 0xAA0103EB}, 'mismatch'),
                ('second copy', {6: copy}, 'mismatch'),
                ('base overwritten first', {6: reuse}, 'mismatch'),
                ('entry replaces base', {5: 0xB8A97908, 9: 0x8B0B010B}, 'mismatch'),
                ('signed load overwrites base', {6: 0xB9800028}, 'mismatch'),
                ('entry overwritten', {8: 0x528000CA}, 'mismatch'),
                ('copy overwritten', {8: 0x528000CB}, 'mismatch'),
                ('different add', {9: 0x8B0B012B}, 'mismatch'),
                ('shifted add', {9: 0x8B0B054B}, 'mismatch'),
                ('wrong scale', {5: 0xB8A9690A}, 'mismatch'),
                ('target overwritten', {10: 0x5280014B}, 'mismatch'),
                ('side entry at copy', {12: 0x17FFFFFB}, 'mismatch'),
                ('side entry at add', {12: 0x17FFFFFD}, 'mismatch'),
                ('unbounded index', {4: 0x2A0103E9}, 'mismatch')))

    def test_guard_behind_the_taken_edge_of_another_branch(self):
        # +8: cmp w0,#1; cbz w1,+20; ret; b.hi +48; mov w9,w0; ldrsw; add; br
        self.check_layouts(lambda at: [
            0x7100041F, 0x34000041, common.RET, 0x540000E8, 0x2A0003E9,
            0xB8A9790A, 0x8B08014A, 0xD61F0140, common.RET, common.RET, common.RET], (40, 44), (
                ('CBZ', {}, 'ok'),
                ('B.EQ', {3: 0x54000040}, 'ok'),
                ('another way in', {4: common.NOP}, 'mismatch'),
                ('another way in with other flags', {4: 0x7100FC1F}, 'mismatch'),
                ('limit of another register', {2: 0x7100043F}, 'mismatch'),
                ('no compare', {2: common.NOP}, 'mismatch'),
                ('other index', {6: 0x2A0103E9}, 'mismatch')))

    def test_index_extracted_again_after_the_guard(self):
        # +8: and w11,w0,#7; cmp w11,#1; b.hi +48; nop; and x9,x0,#7; ldrsw; add; br
        self.check_layouts(lambda at: [
            0x1200080B, 0x7100057F, 0x54000108, common.NOP, 0x92400809,
            0xB8A9790A, 0x8B08014A, 0xD61F0140, common.RET, common.RET, common.RET], (40, 44), (
                ('same bits', {}, 'ok'),
                ('same bits by UBFX', {2: 0x53010C0B, 6: 0xD3410C09}, 'ok'),
                ('low half of the compared register', {2: common.NOP, 3: 0x7100041F, 6: 0x92407C09}, 'ok'),
                ('wider mask', {6: 0x92400C09}, 'mismatch'),
                ('narrower compared mask', {2: 0x1200040B}, 'mismatch'),
                ('other bits', {6: 0xD3410C09}, 'mismatch'),
                ('rotated mask', {6: 0x927F0809}, 'mismatch'),
                ('mask reaching the high half', {2: common.NOP, 3: 0x7100041F, 6: 0x92408009}, 'mismatch'),
                ('another source', {6: 0x92400829}, 'mismatch'),
                ('source replaced in between', {5: 0x2A0103E0}, 'mismatch')))

    def test_high_half_cleared_on_every_path(self):
        # +8: cbz w1,+20; mov w9,w0; b +24; ldr w9,[x2]; cmp w9,#1; b.hi +52; ldrsw; add; br
        self.check_layouts(lambda at: [
            0x34000061, 0x2A0003E9, common.branch(at + 16, at + 24, False), 0xB9400049, 0x7100053F, 0x540000C8,
            0xB8A9790A, 0x8B08014A, 0xD61F0140, common.RET, common.RET, common.RET], (44, 48), (
                ('both clear it', {}, 'ok'),
                ('a full register on the first', {3: 0xAA0003E9}, 'mismatch'),
                ('a 64-bit load on the second', {5: 0xF9400049}, 'mismatch'),
                ('a signed load on the second', {5: 0xB9800049}, 'mismatch'),
                ('nothing written on the second', {5: common.NOP}, 'mismatch')))

    def test_index_copy_made_before_another_branch(self):
        # +8: mov w9,w0; cbnz x1,+44; cmp w0,#1; b.hi +44; ldrsw; add; br
        self.check_layouts(lambda at: [
            0x2A0003E9, 0xB5000101, 0x7100041F, 0x540000C8,
            0xB8A9790A, 0x8B08014A, 0xD61F0140, common.RET, common.RET, common.RET], (36, 40), (
                ('copy of the compared register', {}, 'ok'),
                ('copy of another register', {2: 0x2A0303E9}, 'mismatch'),
                ('full copy', {2: 0xAA0003E9}, 'mismatch'),
                # Patch 0033 follows both ways; before it, any second way was refused.
                ('another way to the compare', {11: 0x17FFFFF9}, 'ok'),
                ('another way that replaces the copy', {10: 0x2A0303E9, 11: 0x17FFFFF9, 3: 0xB50000E1}, 'mismatch'),
                ('another way that replaces the index', {10: 0x2A0303E0, 11: 0x17FFFFF9, 3: 0xB50000E1}, 'mismatch')))

    def test_registers_reused_after_the_target_is_known(self):
        # +8: cmp w0,#1; b.hi +48; mov w9,w0; ldrsw x10; add x11,x10,x8; two moves; br x11
        move = 0xAA0003F4  # mov x20,x0
        self.check_layouts(lambda at: [
            0x7100041F, 0x54000128, 0x2A0003E9, 0xB8A9790A, 0x8B08014B, move, move,
            0xD61F0160, common.RET, common.RET, common.RET], (40, 44), (
                ('nothing', {}, 'ok'),
                ('entry and base', {7: 0x5280012A, 8: 0xAA0103E8}, 'ok'),  # mov w10,#9; mov x8,x1
                ('index', {7: 0x52800129}, 'ok'),
                ('index not copied', {4: move}, 'mismatch'),
                ('entry between load and ADD', {6: 0x5280012A, 7: 0x8B08014B}, 'mismatch'),
                ('base between load and ADD', {6: 0xAA0103E8, 7: 0x8B08014B}, 'mismatch'),
                ('target', {8: 0x5280012B}, 'mismatch')))

    def test_guard_far_from_the_dispatch(self):
        def far(at, table, changes):
            code = [common.adrp(at, table, 8), common.add_immediate(8, 8, table & 0xFFF),
                    0x7100041F, 0x54000009 | 200 << 5, common.RET]  # cmp w0,#1; b.ls +812
            code += [common.RET] * (203 - len(code))
            code += [0x2A0003E9, 0xB8A9790A, 0x8B08014A, 0xD61F0140, common.RET, common.RET]
            for position, word in changes.items():
                code[position] = word
            return code

        for name, changes, expected in (
                ('kept', {}, 'ok'),
                ('signed condition', {3: 0x5400000D | 200 << 5}, 'mismatch'),
                ('higher limit', {2: 0x7100081F}, 'mismatch'),
                ('another register', {2: 0x7100045F}, 'mismatch'),
                ('entered from above', {202: common.NOP, 4: common.branch(16, 808, False)}, 'mismatch')):
            with self.subTest(name=name):
                self.assertEqual(self.check_switch(
                    original_targets=(828, 832), rebuilt_targets=(828, 832),
                    original_table=0x3500, rebuilt_table=0x4500,
                    original_code=far(0x1000, 0x3500, changes),
                    rebuilt_code=far(0x2000, 0x4500, changes))['status'], expected)

    def test_many_stores_between_the_compare_and_its_branch(self):
        for count, expected in ((10, 'ok'), (16, 'ok'), (17, 'mismatch')):
            def code(at, table):
                return [common.adrp(at, table, 8), common.add_immediate(8, 8, table & 0xFFF), 0x7100041F,
                        *[0xA9017FE2] * count, 0x540000E8, 0x2A0003E9, 0xB8A9790A, 0x8B08014A, 0xD61F0140,
                        common.RET, common.RET, common.RET]
            targets = tuple((count + 8 + extra) * 4 for extra in (0, 1))
            with self.subTest(count=count):
                self.assertEqual(self.check_switch(
                    original_targets=targets, rebuilt_targets=targets,
                    original_code=code(0x1000, 0x3100), rebuilt_code=code(0x2000, 0x4200))['status'], expected)

    def test_index_from_a_load_with_writeback(self):
        # +8: <load>; cmp w0,#1; b.hi +48; <load>; ldrsw x10,[x8,x0,lsl#2]; add; br
        self.check_layouts(lambda at: [
            0xB8404C20, 0x7100041F, 0x540000E8, common.NOP, 0xB8A0790A, 0x8B08014A, 0xD61F0140,
            common.RET, common.RET, common.RET], (36, 40), (
                ('loaded before the compare', {}, 'ok'),                         # ldr w0,[x1,#4]!
                ('loaded before it, post-index', {2: 0xB8404420}, 'ok'),
                ('64 bits loaded', {2: 0xF8408C20}, 'mismatch'),
                ('sign-extended to 64 bits', {2: 0xB8804C20}, 'mismatch'),
                ('replaced after the compare', {2: 0xB8404420, 5: 0xB8404C20}, 'mismatch'),
                ('replaced, post-index', {2: 0xB8404420, 5: 0xB8404420}, 'mismatch'),
                ('replaced by a byte', {2: 0xB8404420, 5: 0x38401C20}, 'mismatch'),
                ('first of a pair', {2: 0xB8404420, 5: 0x29C10C20}, 'mismatch'),               # ldp w0,w3,[x1,#8]!
                ('second of a pair', {2: 0xB8404420, 5: 0x28C10023}, 'mismatch'),              # ldp w3,w0,[x1],#8
                ('store with writeback', {2: 0xB8404420, 5: 0xB8004C22}, 'ok')))

    def test_index_and_compared_copy_made_before_a_join(self):
        # +8: mov w9,w0; mov w12,w0; cbz w2,+24; <word>; +24: cmp w12,#1; b.hi +52;
        # ldrsw x10,[x8,x9,lsl#2]; add; br
        self.check_layouts(lambda at: [
            0x2A0003E9, 0x2A0003EC, 0x34000042, common.NOP, 0x7100059F, 0x540000C8,
            0xB8A9790A, 0x8B08014A, 0xD61F0140, common.RET, common.RET, common.RET], (44, 48), (
                ('kept', {}, 'ok'),
                ('source replaced on one path', {5: 0x2A0103E0}, 'ok'),            # mov w0,w1
                ('copied again on one path', {5: 0x2A0C03E9}, 'ok'),               # mov w9,w12
                ('compared copy with its high half', {3: 0xAA0003EC}, 'ok'),       # mov x12,x0
                ('index with its high half', {2: 0xAA0003E9}, 'mismatch'),         # mov x9,x0
                ('index replaced on one path', {5: 0x2A0103E9}, 'mismatch'),       # mov w9,w1
                ('compared copy replaced on one path', {5: 0x2A0103EC}, 'mismatch'),
                ('call on one path', {5: 0xD63F0060}, 'mismatch'),  # blr x3
                ('one added on one path', {5: 0x11000529}, 'mismatch'),
                ('copies of different registers', {2: 0x2A0103E9}, 'mismatch')))

    def test_table_behind_another_table(self):
        # The second table's address (x12) is set before the first dispatch, and
        # only the first table leads to the code that uses the second.
        def nested(at, table, changes):
            code = [common.adrp(at, table, 8), common.add_immediate(8, 8, table & 0xFFF),
                    common.adrp(at + 8, table + 8, 12), common.add_immediate(12, 12, (table + 8) & 0xFFF),
                    0x7100041F, 0x540001C8, 0x2A0003E9,            # cmp w0,#1; b.hi +76; mov w9,w0
                    0xB8A9790A, 0x8B08014A, 0xD61F0140,            # ldrsw x10,[x8,x9,lsl#2]; add; br
                    common.NOP,                                    # +40
                    0x7100043F, 0x540000E8, 0x2A0103E9,            # cmp w1,#1; b.hi +76; mov w9,w1
                    0xB8A9798A, 0x8B0C014A, 0xD61F0140,            # ldrsw x10,[x12,x9,lsl#2]; add; br
                    common.NOP, common.RET, common.RET]            # +68
            for position, word in changes.items():
                code[position] = word
            return code

        back = common.branch(72, 40, False)
        for name, changes, targets, expected in (
                ('kept', {}, None, 'ok'),
                ('going round', {18: back}, None, 'ok'),
                ('going round with another address', {17: 0xAA0103EC, 18: back}, None, 'mismatch'),  # mov x12,x1
                ('address replaced', {10: 0xAA0103EC}, None, 'mismatch'),
                ('no guard on the second', {11: common.NOP}, None, 'mismatch'),
                ('another target in the second', {}, (40, 72, 64, 64), 'mismatch'),
                ('into the second guard', {}, (48, 72, 60, 64), 'mismatch'),
                ('second leads past its guard', {}, (40, 72, 44, 64), 'mismatch')):
            with self.subTest(name=name):
                # Entries 2 and 3 are relative to the second table, 8 bytes on.
                usual = (40, 72, 60, 64)
                both = name != 'another target in the second'
                self.assertEqual(self.check_switch(
                    original_targets=(targets or usual) if both else usual, rebuilt_targets=targets or usual,
                    original_code=nested(0x1000, 0x3100, changes),
                    rebuilt_code=nested(0x2000, 0x4200, changes))['status'], expected)

    def test_rotated_loop_with_a_guard_at_each_entrance(self):
        def rotated(at, table, changes):
            code = [common.adrp(at, table, 8), common.add_immediate(8, 8, table & 0xFFF),
                    0x7100041F, 0x54000128,                       # cmp w0,#1; b.hi +48
                    0x2A0003E9, 0xB8A9790A, 0x8B08014A, 0xD61F0140,  # +16: mov w9,w0; ldrsw; add; br
                    0x2A0103E0, 0x7100041F, 0x54FFFF49,           # +32: mov w0,w1; cmp w0,#1; b.ls +16
                    common.RET, common.RET]
            for position, word in changes.items():
                code[position] = word
            return code

        for name, changes, expected in (
                ('same guard', {}, 'ok'),
                ('higher limit', {9: 0x7100081F}, 'mismatch'),
                ('lower limit', {9: 0x7100001F}, 'mismatch'),
                ('another register', {9: 0x7100045F}, 'mismatch'),
                ('signed condition', {10: 0x54FFFF4D}, 'mismatch'),
                ('opposite condition', {10: 0x54FFFF48}, 'mismatch'),
                ('no guard', {10: common.branch(0x1028, 0x1010, False)}, 'mismatch'),
                ('index replaced after the compare', {8: 0x7100041F, 9: 0x2A0103E0}, 'mismatch'),
                ('table address moved', {8: common.add_immediate(8, 8, 4)}, 'mismatch')):
            with self.subTest(name=name):
                self.assertEqual(self.check_switch(
                    original_targets=(32, 48), rebuilt_targets=(32, 48),
                    original_code=rotated(0x1000, 0x3100, changes),
                    rebuilt_code=rotated(0x2000, 0x4200, changes))['status'], expected)

    def test_cycle_cannot_supply_its_own_guard_or_base(self):
        for bypass in (12, 20, 28):
            with self.subTest(bypass=bypass):
                self.assertEqual(self.check_switch(original_targets=(bypass, 40),
                                                   rebuilt_targets=(bypass, 40))['status'], 'mismatch')

    def test_unsigned_low_or_same_guard_uses_taken_edge(self):
        def taken(at, table):
            code = dispatch(at, table)
            code[2:7] = [0x54000049, common.branch(at + 12, at + 56, False),
                         common.adrp(at + 16, table, 8),
                         common.add_immediate(8, 8, table & 0xFFF), 0x2A0003E9]
            return code
        self.assertEqual(self.check_switch(original_code=taken(0x1000, 0x3100),
                                           rebuilt_code=taken(0x2000, 0x4200))['status'], 'ok')

    def test_full_width_unsigned_guard_bounds_the_index(self):
        for guard in (8, 9):  # HI guards fallthrough; LS guards the taken edge.
            def code(at, table):
                result = dispatch(at, table, copy=0xAA0003E9)  # mov x9,x0
                result[1] = 0xF100041F  # cmp x0,#1
                if guard == 9:
                    result[2:7] = [0x54000049, common.branch(at + 12, at + 56, False),
                                   common.adrp(at + 16, table, 8),
                                   common.add_immediate(8, 8, table & 0xFFF), 0xAA0003E9]
                return result
            with self.subTest(guard=guard):
                self.assertEqual(self.check_switch(original_code=code(0x1000, 0x3100),
                                                   rebuilt_code=code(0x2000, 0x4200))['status'], 'ok')

    def test_full_width_guard_does_not_accept_wrong_tables_or_edges(self):
        def code(at, table):
            result = dispatch(at, table, copy=0xAA0003E9)
            result[1] = 0xF100041F
            return result

        for change, word in (('wrong register', 0xF100043F),
                             ('only low half bounded', 0x7100041F),
                             ('shifted immediate', 0xF140041F),
                             ('stack pointer', 0xF10007FF)):
            with self.subTest(change=change):
                original, rebuilt = code(0x1000, 0x3100), code(0x2000, 0x4200)
                original[1] = rebuilt[1] = word
                self.assertEqual(self.check_switch(original_code=original, rebuilt_code=rebuilt)
                                 ['status'], 'mismatch')

        original, rebuilt = code(0x1000, 0x3100), code(0x2000, 0x4200)
        for kwargs in ({'rebuilt_targets': (48, 40)}, {'rebuilt_size': 4},
                       {'original_targets': (8, 40), 'rebuilt_targets': (8, 40)},
                       {'original_targets': (28, 40), 'rebuilt_targets': (28, 40)}):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(self.check_switch(original_code=original, rebuilt_code=rebuilt,
                                                   **kwargs)['status'], 'mismatch')

    def test_one_scheduled_store_preserves_guard(self):
        for full_width, store in ((False, 0xB90007E1), (True, 0xF90007E1)):
            def code(at, table):
                result = dispatch(at, table, before_guard=store,
                                  copy=0xAA0003E9 if full_width else 0x2A0003E9)
                if full_width:
                    result[0] = 0xF100041F
                return result
            with self.subTest(store=store):
                kwargs = dict(original_code=code(0x1000, 0x3100), rebuilt_code=code(0x2000, 0x4200))
                self.assertEqual(self.check_switch(**kwargs)['status'], 'ok')
                self.assertEqual(self.check_switch(**kwargs, rebuilt_targets=(48, 40))
                                 ['status'], 'mismatch')
                # Both images' table targets now jump directly to the STR,
                # skipping the CMP on the next trip through the guard.
                self.assertEqual(self.check_switch(**kwargs, original_targets=(4, 40),
                                                   rebuilt_targets=(4, 40))['status'], 'mismatch')

    def test_scheduled_guard_rejects_writeback_or_flags_clobber(self):
        for gap in (0xF8008400,  # str x0,[x0],#8 (writes the index)
                    0xF100043F,  # cmp x1,#1 (writes NZCV)
                    0xF94007E0):  # ldr x0,[sp,#8] (writes the index)
            def code(at, table):
                result = dispatch(at, table, before_guard=gap, copy=0xAA0003E9)
                result[0] = 0xF100041F
                return result
            with self.subTest(gap=gap):
                self.assertEqual(self.check_switch(original_code=code(0x1000, 0x3100),
                                                   rebuilt_code=code(0x2000, 0x4200))['status'], 'mismatch')

    def test_changed_target_is_rejected(self):
        self.assertEqual(self.check_switch(rebuilt_targets=(48, 40))['status'], 'mismatch')

    def test_identical_instructions_do_not_hide_changed_table(self):
        # Matching code bytes cannot prove the out-of-line branch destinations.
        for targets, expected in (((40, 48), 'ok'), ((48, 40), 'mismatch')):
            with self.subTest(targets=targets):
                self.assertEqual(self.check_switch(rebuilt_table=0x4100,
                                                   rebuilt_targets=targets)['status'], expected)

    def test_unverified_switch_does_not_fall_back_to_code_equality(self):
        for kwargs in ({'rebuilt_flags': 3}, {'owner': 'src/unrelated.cpp.obj'},
                       {'rebuilt_size': 4}, {'bind': False}):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(self.check_switch(rebuilt_table=0x4100,
                    rebuilt_targets=(48, 40), **kwargs)['status'], 'mismatch')

    def test_unknown_indirect_edge_cannot_bypass_switch_guard(self):
        original = dispatch(0x1000, 0x3100)
        rebuilt = dispatch(0x2000, 0x4100)
        # The default branch can re-enter the load with an unbounded index.
        # First two entries agree; an unchecked third entry deliberately differs.
        original[-1] = rebuilt[-1] = 0xD61F0160  # br x11
        self.assertEqual(self.check_switch(original_code=original, rebuilt_code=rebuilt,
            rebuilt_table=0x4100, original_targets=(40, 48, 40),
            rebuilt_targets=(40, 48, 48))['status'], 'mismatch')

    def test_guard_must_dominate_dispatch(self):
        for bypass in ('entry', 'taken_guard'):
            with self.subTest(bypass=bypass):
                original = dispatch(0x1000, 0x3100)
                rebuilt = dispatch(0x2000, 0x4200)
                if bypass == 'entry':
                    # A direct entry edge skips the textual CMP/B.HI entirely.
                    original[0] = rebuilt[0] = common.branch(0, 12, False)
                else:
                    # The supposedly out-of-range edge also reaches dispatch.
                    original[2] = rebuilt[2] = 0x54000028  # b.hi +4
                self.assertEqual(self.check_switch(original_code=original,
                                                   rebuilt_code=rebuilt)['status'], 'mismatch')

    def test_changed_guard_count_is_rejected(self):
        self.assertEqual(self.check_switch(rebuilt_code=dispatch(0x2000, 0x4200, bound=0))['status'],
                         'mismatch')

    def test_invalid_table_targets_are_rejected(self):
        for targets in ((40, 41), (40, 60), (40, -4)):
            with self.subTest(targets=targets):
                self.assertEqual(self.check_switch(original_targets=targets,
                                                   rebuilt_targets=targets)['status'], 'mismatch')

    def test_truncated_tables_are_rejected(self):
        for key in ('original_size', 'rebuilt_size'):
            with self.subTest(key=key):
                self.assertEqual(self.check_switch(**{key: 4})['status'], 'mismatch')

    def test_tables_require_read_only_allocated_sections(self):
        for key in ('original_flags', 'rebuilt_flags'):
            for flags in (0, 3, 6):
                with self.subTest(key=key, flags=flags):
                    self.assertEqual(self.check_switch(**{key: flags})['status'], 'mismatch')

    def test_read_only_section_in_writable_load_segment_is_rejected(self):
        for key in ('original_load_flags', 'rebuilt_load_flags'):
            with self.subTest(key=key):
                self.assertEqual(self.check_switch(**{key: 7})['status'], 'mismatch')

    def test_loader_relocations_cannot_rewrite_proved_table(self):
        for key in ('original_relocation', 'rebuilt_relocation'):
            with self.subTest(key=key):
                self.assertEqual(self.check_switch(**{key: True})['status'], 'mismatch')

    def test_table_requires_correct_bound_map_owner(self):
        for kwargs in ({'owner': 'src/unrelated.cpp.obj'}, {'section': '.rodata.unrelated'},
                       {'bind': False}):
            with self.subTest(kwargs=kwargs):
                self.assertEqual(self.check_switch(**kwargs)['status'], 'mismatch')

    def test_guard_must_bound_the_actual_index(self):
        for change in ({'guard': 12},  # signed GT admits large unsigned indices
                       {'before_guard': 0x52800FE0},  # mov w0,#127 preserves flags but loses bound
                       {'before_guard': 0x7100043F},  # cmp w1,#1 overwrites NZCV
                       {'before_load': 0x91000508},  # add x8,x8,#1 corrupts table base
                       {'before_load': 0x11000529},  # add w9,w9,#1 after bounds check
                       {'copy': 0x2A0103E9},  # mov w9,w1: wrong source
                       {'copy': 0xAA0003E9}):  # mov x9,x0 does not zero high bits
            with self.subTest(change=change):
                self.assertEqual(self.check_switch(
                    original_code=dispatch(0x1000, 0x3100, **change),
                    rebuilt_code=dispatch(0x2000, 0x4200, **change))['status'], 'mismatch')

    def test_dispatch_registers_and_scale_are_semantic(self):
        for change in ({'load': 0xB8A9690A},  # no LSL #2
                       {'load': 0xB8AB790A},  # different index x11
                       {'target_add': 0x8B08054A}):  # shifted ADD
            with self.subTest(change=change):
                self.assertEqual(self.check_switch(
                    original_code=dispatch(0x1000, 0x3100, **change),
                    rebuilt_code=dispatch(0x2000, 0x4200, **change))['status'], 'mismatch')


if __name__ == '__main__':
    unittest.main(verbosity=2)
