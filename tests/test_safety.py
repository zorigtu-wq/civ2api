"""Offline safety checks (no Win32): memwrite whitelist and the /dev/* guards in server.py."""
import re
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
fake_win32 = types.ModuleType("civ2api.win32")
fake_win32.ProcessReader = object
fake_win32.ProcessWriter = object
fake_win32.find_pids = lambda *a: []
sys.modules.setdefault("civ2api.win32", fake_win32)
sys.path.insert(0, str(ROOT))

from civ2api import memmap as M                 # noqa: E402
from civ2api.memwrite import writable            # noqa: E402


class Whitelist(unittest.TestCase):
    def test_allowed(self):
        self.assertEqual(writable(M.CITIES + 3 * M.CITY_SIZE + M.C_BUILDING, 1), "cities")
        self.assertEqual(writable(M.CITIES + (M.CITIES_MAX - 1) * M.CITY_SIZE, M.CITY_SIZE), "cities")
        self.assertEqual(writable(M.CIVS + 5 * M.CIV_SIZE + M.CV_SCIENCE_RATE, 2), "civs")
        self.assertEqual(writable(M.GAME + 0x02, 4), "game options")

    def test_refused(self):
        for addr, n in [(M.UNITS, 4),                                  # units array
                        (M.GAME + M.G_TURN, 2),                        # other game fields
                        (M.CITIES - 1, 2),                             # straddles the start
                        (M.CITIES + M.CITIES_MAX * M.CITY_SIZE - 1, 2),  # straddles the end
                        (M.GAME + 0x02, 5),                            # past the options dword
                        (0x00401000, 1),                               # code
                        (M.CITIES, 0)]:
            self.assertIsNone(writable(addr, n), hex(addr))


class DevGuards(unittest.TestCase):
    src = (ROOT / "civ2api" / "server.py").read_text(encoding="utf-8")

    def test_dev_off_by_default(self):
        self.assertIn("DEV = False", self.src)
        self.assertEqual(len(re.findall(r'startswith\("/dev/"\) and not DEV', self.src)), 2)  # GET and POST

    def test_every_hwnd_is_checked(self):
        raw = re.findall(r'int\(body\["hwnd"\]\)', self.src)
        self.assertEqual(len(raw), 1, "only _civ2_hwnd() may read body['hwnd']")


if __name__ == "__main__":
    unittest.main()
