"""Offline test for civ2api.memsnap (no Win32): fake memory, change it, restore, compare."""
import struct
import sys
import types
import unittest
from pathlib import Path

fake_win32 = types.ModuleType("civ2api.win32")
fake_win32.ProcessReader = object
fake_win32.find_pids = lambda *a: []
sys.modules.setdefault("civ2api.win32", fake_win32)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from civ2api import memmap as M      # noqa: E402
from civ2api import memsnap          # noqa: E402

TILES, KNOWN = 0x00900000, 0x00A00000
AREA = 40 * 25


class Mem:
    pid = 1

    def __init__(self):
        self.b = bytearray(0x01000000)

    def read(self, a, n):
        return bytes(self.b[a:a + n])

    def u32(self, a):
        return struct.unpack("<I", self.read(a, 4))[0]

    def write(self, a, d):
        self.b[a:a + len(d)] = d
        self.writes.append((a, len(d)))

    def close(self):
        pass


class Game:
    def __init__(self):
        self.p = Mem()
        self.units_base = M.UNITS
        p = self.p.b
        struct.pack_into("<hhh", p, M.MAP_HEADER, 80, 25, AREA)
        struct.pack_into("<I", p, M.MAP_DATA_PTR, TILES)
        for c in range(8):
            struct.pack_into("<I", p, M.MAP_CIV_DATA + 4 * c, KNOWN + c * AREA if c else 0)
        struct.pack_into("<h", p, M.GAME + M.G_TURN, 7)


class T(unittest.TestCase):
    def test_roundtrip(self):
        g = Game()
        p = g.p
        snap = memsnap.take(g)
        self.assertEqual(snap["turn"], 7)
        names = [n for n, _, _ in snap["blocks"]]
        self.assertIn("tiles", names)
        self.assertNotIn("known0", names)          # null pointer skipped
        before = bytes(p.b)
        # village outcome: new unit, gold, hut gone, tile known, cursor moved
        p.b[M.UNITS + 5 * 0x20 + M.U_ID:M.UNITS + 5 * 0x20 + M.U_ID + 4] = b"\x09\0\0\0"
        struct.pack_into("<i", p.b, M.CIVS + 3 * M.CIV_SIZE + 2, 50)
        p.b[TILES + 6 * 123 + 5] = 0x3F
        p.b[KNOWN + AREA + 7] = 0x10
        struct.pack_into("<h", p.b, M.CURSOR_X, 99)
        p.writes = []
        r = memsnap.restore(g, snap, writer=p)
        self.assertTrue(r["ok"], r)
        self.assertEqual(bytes(p.b), before)
        self.assertLessEqual(r["bytes"], 32)        # only the changed bytes were written
        self.assertEqual(set(r["changed"]), {"units", "civs", "tiles", "known1", "cursor_x"})

    def test_refuses_popup_and_other_game(self):
        g = Game()
        snap = memsnap.take(g)
        struct.pack_into("<I", g.p.b, M.CURR_POPUP, 0x1234)
        self.assertFalse(memsnap.restore(g, snap, writer=g.p)["ok"])
        struct.pack_into("<I", g.p.b, M.CURR_POPUP, 0)
        struct.pack_into("<I", g.p.b, M.MAP_DATA_PTR, TILES + 0x1000)   # map reallocated = new game
        r = memsnap.restore(g, snap, writer=g.p)
        self.assertFalse(r["ok"])
        self.assertIn("layout", r["error"])

    def test_volatile_game_bytes_ignored(self):
        """The game rewrites ActiveUnitIndex right after a restore; that must not fail it."""
        g = Game()
        snap = memsnap.take(g)
        struct.pack_into("<h", g.p.b, M.GAME + M.G_TURN, 8)            # something to restore

        class Racy:
            def __init__(self, mem):
                self.mem = mem

            def write(self, a, d):
                self.mem.b[a:a + len(d)] = d
                struct.pack_into("<h", self.mem.b, M.GAME + 0x16, 5)   # game changes the active unit

            def close(self):
                pass
        r = memsnap.restore(g, snap, writer=Racy(g.p))
        self.assertTrue(r["ok"], r)

    def test_diff_ranges(self):
        self.assertEqual(memsnap._diff_ranges(b"aaaaaaaa", b"aXaaaaXa", gap=2), [(1, 2), (6, 7)])
        self.assertEqual(memsnap._diff_ranges(b"aaaaaaaa", b"aXaaaaXa", gap=16), [(1, 7)])


if __name__ == "__main__":
    unittest.main()
