#!/usr/bin/env python3
"""Asset-free tests for checker patch 0020: jumps through a checked function pointer.

`if (callback) callback(...)` ends in CBZ and BR. The jump leaves the function only
when, on every path, its register holds a pointer that was loaded or passed in.
"""
import unittest

import test_checker as fixtures
from test_checker import NOP, RET, add_immediate, adrp, branch

ORIGINAL, REBUILT = 0x1000, 0x2000
VALUE = {ORIGINAL: 0x3100, REBUILT: 0x4200}
WRONG = 0x4300
BR_X1 = 0xD61F0020
MOV_X1_X2 = 0xAA0203E1
SAVE, RESTORE = 0xA9BF7BFD, 0xA8C17BFD  # stp/ldp x29, x30 around the body


def cbz(register, words_ahead):
    return 0xB4000000 | words_ahead << 5 | register


def adr(register, words_ahead):
    return 0x10000000 | words_ahead << 5 | register


def page(at, target):
    return adrp(at, target, 8)


def load(target, register=1):
    """ldr x<register>, [x8, lo12(target)]"""
    return 0xF9400000 | (target & 0xFFF) // 8 << 10 | 8 << 5 | register


class CallbackTests(unittest.TestCase):
    def check(self, body, wrong=False):
        """body(base, target) -> instructions; target is the address of `value`."""
        test = fixtures.CheckerTests(methodName='runTest')
        test.setUp()
        self.addCleanup(test.doCleanups)
        original = body(ORIGINAL, VALUE[ORIGINAL])
        rebuilt = body(REBUILT, WRONG if wrong else VALUE[REBUILT])
        return test.check(
            [('caller', ORIGINAL, fixtures.words(*original)), ('callee', 0x1800, fixtures.words(RET))],
            [('caller', REBUILT, fixtures.words(*rebuilt)), ('callee', 0x2800, fixtures.words(RET))],
            objects=[('value', VALUE[REBUILT], 8), ('other', WRONG, 8)], data=[('value', VALUE[ORIGINAL])])

    def accepts(self, body):
        self.assertEqual(self.check(body)['status'], 'ok')
        self.assertEqual(self.check(body, wrong=True)['status'], 'mismatch', 'a wrong address must still fail')

    def rejects(self, body):
        self.assertEqual(self.check(body)['status'], 'mismatch')

    def test_null_check_before_the_jump(self):
        self.accepts(lambda at, value: [page(at, value), load(value), cbz(1, 2), BR_X1, RET])

    def test_pointer_moved_before_the_null_check(self):
        self.accepts(lambda at, value: [page(at, value), load(value, 2), MOV_X1_X2, cbz(1, 2), BR_X1, RET])

    def test_pointer_passed_as_an_argument(self):
        self.accepts(lambda at, value: [MOV_X1_X2, cbz(1, 2), BR_X1, page(at, value), load(value, 0), RET])
        # Without the move nothing in the function says what the register holds.
        self.rejects(lambda at, value: [cbz(1, 2), BR_X1, page(at, value), load(value, 0), RET])

    def test_pointer_loaded_on_both_paths(self):
        self.accepts(lambda at, value: [
            page(at, value), cbz(0, 3), load(value), branch(at + 12, at + 20, False), load(value), BR_X1, RET])

    def test_local_address_on_one_path(self):
        # The instruction just before BR is a plain load, but the other path brings the address of RET.
        self.rejects(lambda at, value: [
            page(at, value), cbz(0, 3), adr(1, 4), branch(at + 12, at + 20, False), load(value), BR_X1, RET])

    def test_local_address_behind_a_move(self):
        self.rejects(lambda at, value: [
            page(at, value), load(value, 0), adr(2, 4), MOV_X1_X2, cbz(1, 2), BR_X1, RET])

    def test_address_arithmetic_and_other_loads(self):
        for name, word in (('add', add_immediate(1, 1, 8)), ('32-bit load', 0xB9400001),
                           ('register offset load', 0xF8697901), ('sub register', 0xCB020021)):
            with self.subTest(name=name):
                self.rejects(lambda at, value: [page(at, value), load(value), word, cbz(1, 2), BR_X1, RET])

    def test_register_not_set_by_the_function(self):
        self.rejects(lambda at, value: [page(at, value), load(value, 0), cbz(9, 2), 0xD61F0120, RET])

    def test_call_destroys_the_pointer(self):
        for wiped in (False, True):
            with self.subTest(wiped=wiped):
                def body(at, value):
                    callee = 0x1800 if at == ORIGINAL else 0x2800
                    first, second = (load(value), branch(at + 12, callee, True))
                    if not wiped:
                        first, second = branch(at + 8, callee, True), load(value)
                        return [SAVE, NOP, first, page(at, value), second, RESTORE, cbz(1, 2), BR_X1, RET]
                    return [SAVE, page(at, value), first, second, NOP, RESTORE, cbz(1, 2), BR_X1, RET]
                (self.rejects if wiped else self.accepts)(body)

    def test_incoming_callback_across_recursion(self):
        def body(at, value, changes):
            # Fast path jumps to the shared epilogue with untouched X4.
            # Slow path spills it once, calls itself and reloads before
            # either looping back to the call or taking the same exit.
            code = [
                0xD10083FF, 0xA9017BFD, 0x910043FD,  # sub sp,32; save fp/lr; set fp
                page(at + 12, value), load(value, 0),
                cbz(0, 7), 0xF90007E4, NOP,           # str x4,[sp,#8]
                branch(at + 32, at, True), NOP, 0xF94007E4,
                cbz(1, (-3) & 0x7FFFF),                  # another call with reloaded x4
                0xA9417BFD, 0x910083FF, 0xD61F0080]  # restore fp/lr; add sp,32; br x4
            for index, word in changes.items():
                code[index] = word
            return code

        self.accepts(lambda at, value: body(at, value, {}))
        for name, changes in (
                ('another untouched argument', {14: BR_X1}),
                ('untouched nonargument', {14: 0xD61F0120}),
                ('no spill or reload', {6: NOP, 8: NOP, 10: NOP}),
                ('replace the incoming argument', {2: 0xAA0103E4}),
                ('substitute a move for reload', {10: 0xAA0103E4}),
                ('pair overwrites x4', {7: 0x29401001}),
                ('call an unrelated function', {8: 0x940001F8}),
                ('write low half', {7: 0x52800004}),
                ('write before spill', {2: 0x52800004}),
                ('address arithmetic', {9: add_immediate(4, 4, 8)}),
                ('call without reload', {10: NOP}),
                ('wrong register saved', {6: 0xF90007E3}),
                ('narrow spill', {6: 0xB9000BE4}),
                ('narrow reload', {10: 0xB9400BE4}),
                ('wrong slot', {10: 0xF94003E4}),
                ('other base', {10: 0xF9400424}),
                ('second slot', {7: 0xF90003E4}),
                ('second store', {9: 0xF90007E1}),
                ('overlapping half', {7: 0xB9000FE1}),
                ('last byte', {9: 0x39003FE1}),
                ('through fp', {9: 0xB81FC3A1}),
                ('slot overlaps lr', {6: 0xF9000FE4, 10: 0xF9400FE4}),
                ('address of slot escapes', {7: 0x910023E0}),
                ('bypass spill', {5: cbz(0, 3)}),
                ('stack not restored', {13: NOP}),
                ('stack moves across call', {7: 0x910043FF, 9: 0xD10043FF}),
                ('lr not restored', {12: NOP}),
                ('partial lr restore', {12: 0xB9401BFE}),
                ('replace lr save', {7: 0xF9000FE1}),
                ('backedge misses reload', {9: cbz(0, (-1) & 0x7FFFF)}),
                ('loop leaves with clobbered x4', {9: cbz(0, (-4) & 0x7FFFF)}),
                ('unresolved branch', {9: 0xD61F0120})):
            with self.subTest(name=name):
                self.rejects(lambda at, value: body(at, value, changes))

    def test_callback_rechecks_paths_reached_only_through_a_table(self):
        from test_checker_switches import SwitchTests

        test = SwitchTests(methodName='runTest')
        test.setUp()
        self.addCleanup(test.doCleanups)

        def code(at, table, second_case):
            return [
                0xD10083FF, 0xA9017BFD, 0x910043FD, cbz(0, 15),
                0xF90007E4, 0x7100041F, 0x54000188,  # spill, compare, b.hi epilogue
                adrp(at + 28, table, 8), add_immediate(8, 8, table & 0xFFF),
                0x2A0003E9, 0xB8A9790A, 0x8B08014A, 0xD61F0140,
                branch(at + 52, at, True), 0xF94007E4, cbz(0, (-10) & 0x7FFFF),
                0x14000002, second_case,  # only the table leads to the second case
                0xA9417BFD, 0x910083FF, 0xD61F0080]

        for name, second, expected in (
                ('both cases call and reload', 0x17FFFFFC, 'ok'),
                ('second case writes W4', 0x52800004, 'mismatch'),
                ('second case calls without reloading', 0x97FFFFEF, 'mismatch'),
                ('second case bypasses LR restore', 0x14000002, 'mismatch')):
            with self.subTest(name=name):
                result = test.check_switch(
                    original_code=code(ORIGINAL, 0x3100, second),
                    rebuilt_code=code(REBUILT, 0x4200, second),
                    original_targets=(52, 68), rebuilt_targets=(52, 68))
                self.assertEqual(result['status'], expected, result)
                if expected == 'ok':
                    self.assertEqual(result['unverified_data'], [])

    def test_return_address_not_restored(self):
        self.rejects(lambda at, value: [SAVE, page(at, value), load(value), cbz(1, 2), BR_X1, RESTORE, RET])


if __name__ == '__main__':
    unittest.main()
