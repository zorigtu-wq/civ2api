"""Offline tests for fair-play filtering (civ2api/fairplay.py)."""
import sys
import types
import unittest
from pathlib import Path

fake_win32 = types.ModuleType("civ2api.win32")
fake_win32.ProcessReader = object
fake_win32.find_pids = lambda *a: []
sys.modules.setdefault("civ2api.win32", fake_win32)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from civ2api import fairplay as F      # noqa: E402

ME, AI1, AI2 = 1, 2, 3


def state():
    treaties = [0] * 8
    treaties[AI1] = F.CONTACT | F.EMBASSY
    treaties[AI2] = 0                                     # never met
    return {
        "human_civ": ME,
        "units": [
            {"id": 1, "owner": ME, "visible_to_mask": 0},
            {"id": 2, "owner": AI1, "visible_to_mask": 1 << ME},   # in sight
            {"id": 3, "owner": AI1, "visible_to_mask": 1 << AI1},  # hidden
        ],
        "cities": [
            {"index": 0, "id": 10, "name": "Roma", "owner": ME, "x": 1, "y": 1, "size": 3,
             "producing": {"name": "Warriors"}, "known_to_mask": 1 << ME},
            {"index": 1, "id": 11, "name": "Babylon", "owner": AI1, "x": 5, "y": 5, "size": 4,
             "producing": {"name": "Pyramids"}, "shields": 40, "known_to_mask": (1 << ME) | (1 << AI1)},
            {"index": 2, "id": 12, "name": "Thebes", "owner": AI2, "x": 9, "y": 9, "size": 2,
             "known_to_mask": 1 << AI2},
        ],
        "civs": [
            {"id": ME, "name": "Romans", "gold": 50, "treaties": treaties},
            {"id": AI1, "name": "Babylonians", "alive": True, "gold": 300, "techs": 9, "beakers": 7},
            {"id": AI2, "name": "Egyptians", "alive": True, "gold": 999},
        ],
    }


class FilterState(unittest.TestCase):
    def test_units(self):
        self.assertEqual([u["id"] for u in F.filter_state(state())["units"]], [1, 2])

    def test_cities(self):
        cs = F.filter_state(state())["cities"]
        self.assertEqual([c["name"] for c in cs], ["Roma", "Babylon"])
        self.assertIn("producing", cs[0])                      # own city in full
        self.assertNotIn("producing", cs[1])                   # foreign: public fields only
        self.assertNotIn("shields", cs[1])
        self.assertEqual(cs[1]["size"], 4)

    def test_civs(self):
        cv = {c["id"]: c for c in F.filter_state(state())["civs"]}
        self.assertEqual(set(cv), {ME, AI1})                   # AI2 never contacted
        self.assertEqual(cv[AI1]["gold"], 300)                 # embassy shows the treasury
        self.assertNotIn("beakers", cv[AI1])

    def test_contact_without_embassy(self):
        st = state()
        st["civs"][0]["treaties"][AI1] = F.CONTACT
        cv = {c["id"]: c for c in F.filter_state(st)["civs"]}
        self.assertNotIn("gold", cv[AI1])

    def test_hotseat_handover(self):
        st = state()
        st["human_civ"] = -1
        out = F.filter_state(st)
        self.assertEqual((out["units"], out["cities"], out["civs"]), ([], [], []))

    def test_input_not_mutated(self):
        st = state()
        F.filter_state(st)
        self.assertEqual(len(st["units"]), 3)


class FilterTiles(unittest.TestCase):
    def test_tiles(self):
        W2 = 8
        tiles = [{"x": 0, "y": 0, "explored_mask": 1 << ME, "road": True, "terrain": "Grassland"},
                 {"x": 2, "y": 0, "explored_mask": 1 << AI1, "road": True, "terrain": "Hills"}]
        known = bytes([0x04, 0x10, 0, 0, 0, 0, 0, 0])          # tile 0 remembered as irrigated, no road
        out = F.filter_tiles(tiles, ME, known, W2)
        self.assertTrue(out[0]["explored"])
        self.assertFalse(out[0]["road"])
        self.assertTrue(out[0]["irrigation"])
        self.assertEqual(out[1], {"x": 2, "y": 0, "explored": False})


class Endpoints(unittest.TestCase):
    def test_allowed(self):
        self.assertTrue(F.allowed("GET", "/state"))
        self.assertTrue(F.allowed("POST", "/act"))
        for m, p in [("POST", "/hunt"), ("POST", "/campaign"), ("POST", "/tax_rates"), ("POST", "/buy"),
                     ("POST", "/rollback"), ("GET", "/dev/read"), ("POST", "/tasks"), ("GET", "/plan")]:
            self.assertFalse(F.allowed(m, p), p)


if __name__ == "__main__":
    unittest.main()
