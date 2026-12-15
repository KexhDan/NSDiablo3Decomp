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

    def test_return_address_not_restored(self):
        self.rejects(lambda at, value: [SAVE, page(at, value), load(value), cbz(1, 2), BR_X1, RESTORE, RET])


if __name__ == '__main__':
    unittest.main()
