#!/usr/bin/env python3
"""The middleware launcher must pick each library's own backend flags."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('lua_compile', ROOT / 'toolchain/lua/compile.py')
launcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)
CONTRIB = ROOT / 'src/Contrib/Contrib'
CONFIG = json.loads((ROOT / 'toolchain/lua/config.json').read_text())
OLDER_LLVM = {'-aarch64-experiment-separate-csr-stack-bump=true',
              '-aarch64-experiment-mov-high-first=true', '-aarch64-experiment-reserve-lr=true',
              '-aarch64-experiment-fold-free-zext=true', '-aarch64-experiment-no-sext-shift-extract=true',
              '-experiment-disable-o0-store-chain=true', '-experiment-keep-o0-shared-trunc=true',
              '-experiment-void-memcpy-libcall=true'}


class LauncherTests(unittest.TestCase):
    def test_flag_list_per_library(self):
        for path, key in (('lua/src/lapi.c', 'flags'), ('lua/src/nested/x.c', None),
                          ('DemonWare/external/libtommath/bn_mp_mul.c', 'libtom_flags'),
                          ('DemonWare/external/libtomcrypt/src/misc/zeromem.c', 'libtom_flags'),
                          ('DemonWare/bdCore/x.c', None), ('OggVorbis/x.c', None)):
            with self.subTest(path=path):
                self.assertEqual(launcher.flags_key(CONTRIB / path), key)

    def test_older_llvm_switches_stay_out_of_lua(self):
        self.assertTrue(OLDER_LLVM <= set(CONFIG['libtom_flags']))
        self.assertFalse(OLDER_LLVM & set(CONFIG['flags']))

    def test_only_lua_keeps_unused_loads(self):
        flag = '-experiment-keep-o0-unused-loads=true'
        self.assertIn(flag, CONFIG['flags'])
        self.assertNotIn(flag, CONFIG['libtom_flags'])

    def test_other_commands_run_unchanged(self):
        command = ['clang', '-c', str(CONTRIB / 'OggVorbis/x.c'), '-o', 'x.o']
        with patch.object(launcher.sys, 'argv', ['compile.py', *command]), \
             patch.object(launcher.os, 'execvp', side_effect=SystemExit) as run:
            self.assertRaises(SystemExit, launcher.main)
        run.assert_called_once_with('clang', command)

    def test_mixed_libraries_are_refused(self):
        command = ['clang', '-c', str(CONTRIB / 'lua/src/lapi.c'),
                   str(CONTRIB / 'DemonWare/external/x.c'), '-o', 'x.o']
        with patch.object(launcher.sys, 'argv', ['compile.py', *command]), \
             self.assertRaisesRegex(SystemExit, 'different backend flags'):
            launcher.main()


if __name__ == '__main__':
    unittest.main()
