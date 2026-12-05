"""
Fair-play mode (`server --fair-play`): the agent sees roughly what a human player sees.

- units: own units, plus foreign units the human civ can currently see (unit visibility mask)
- cities: own cities in full; foreign cities only if known to the human civ, and then only
  name, owner, position and size
- civs: own civ in full; other civs only after contact, and their treasury, research and
  techs only with an embassy
- tiles: unexplored tiles are blanked; explored tiles show terrain improvements as the human
  civ remembers them (per-civ known layer), not the live map
- endpoints: only reads and keystroke actions. Memory writes, save/load loops (village hunt,
  campaign, rollback), /dev/* and the job runners are refused.

Not covered (documented limits): popup text is shown as the game shows it; the goto
pathfinder (/tasks) is disabled because it plans over the whole map.
"""
from __future__ import annotations

FAIR_GET = {"/health", "/state", "/state/units", "/events", "/tiles", "/huts", "/unit_types", "/dialogs"}
FAIR_POST = {"/act", "/answer_dialog", "/end_turn", "/activate", "/game/save"}

CONTACT, EMBASSY = 0x1, 0x80
CITY_PUBLIC = ("index", "id", "name", "owner", "x", "y", "size", "coastal")
CIV_PUBLIC = ("id", "alive", "name", "name_source")
CIV_EMBASSY = CIV_PUBLIC + ("gold", "government", "researching", "techs")


def allowed(method: str, path: str) -> bool:
    return path in (FAIR_GET if method == "GET" else FAIR_POST)


def _me(st: dict) -> int | None:
    me = st.get("human_civ")
    return me if isinstance(me, int) and 0 <= me < 8 else None


def filter_state(st: dict) -> dict:
    """A copy of a read_state() dict reduced to what the human civ knows."""
    me = _me(st)
    out = dict(st)
    out["fair_play"] = True
    if me is None:                     # hot-seat hand-over: nobody's view, show nothing foreign
        out["units"], out["cities"], out["civs"] = [], [], []
        return out
    bit = 1 << me
    out["units"] = [u for u in st.get("units", [])
                    if u["owner"] == me or u.get("visible_to_mask", 0) & bit]
    cities = []
    for c in st.get("cities", []):
        if c["owner"] == me:
            cities.append(c)
        elif c.get("known_to_mask", 0) & bit:
            cities.append({k: c[k] for k in CITY_PUBLIC if k in c})
    out["cities"] = cities
    mine = next((c for c in st.get("civs", []) if c["id"] == me), None)
    treaties = (mine or {}).get("treaties") or [0] * 8
    civs = []
    for c in st.get("civs", []):
        if c["id"] == me:
            civs.append(c)
            continue
        t = treaties[c["id"]] if c["id"] < len(treaties) else 0
        if t & EMBASSY:
            civs.append({k: c[k] for k in CIV_EMBASSY if k in c})
        elif t & CONTACT:
            civs.append({k: c[k] for k in CIV_PUBLIC if k in c})
    out["civs"] = civs
    return out


def _features(f: int) -> dict:
    return {"unit": bool(f & 0x01), "city": bool(f & 0x02),
            "irrigation": (f & 0x0C) == 0x04, "mine": (f & 0x0C) == 0x08, "farmland": (f & 0x0C) == 0x0C,
            "road": bool(f & 0x10), "railroad": (f & 0x30) == 0x30,
            "fortress": bool(f & 0x40), "pollution": bool(f & 0x80)}


def filter_tiles(tiles: list[dict], me: int | None, known: bytes | None, width2: int) -> list[dict]:
    """Blank unexplored tiles; on explored ones show improvements as the civ remembers them."""
    out = []
    for t in tiles:
        if me is None or not t.get("explored_mask", 0) & (1 << me):
            out.append({"x": t["x"], "y": t["y"], "explored": False})
            continue
        t = dict(t, explored=True)
        if known is not None:
            idx = t["y"] * (width2 // 2) + t["x"] // 2
            if 0 <= idx < len(known):
                t.update(_features(known[idx]))
        out.append(t)
    return out
