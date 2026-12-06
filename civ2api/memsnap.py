"""
In-memory snapshot / restore of the game data: a fast replacement for save -> load
when the same move is retried (village hunt).

    snap = memsnap.take(game)        # ~150 KB, a few ms
    ...                              # step onto the village, read popups
    r = memsnap.restore(game, snap)  # writes back only the bytes that changed, then verifies

What is restored: TGame, the whole units array (2048 slots), cities, civs, map tiles,
the per-civ "known terrain" layers, cursor and UnitSelected.
What is NOT restored (on purpose or because the address is unknown): the RNG (so every
retry gives a new outcome, like a file load), the next-unit-id counter, civ name
strings, AI-internal state, open windows. Use it ONLY during our own turn, with no popup
open, between our own moves. Never across End Turn: use a real save/load for that.
"""
from __future__ import annotations

import struct
import time

from . import memmap as M

# TGame bytes the game rewrites by itself right after we write them (seen on a live game,
# 2026-12-06): they are written back but not compared, otherwise every restore "fails".
#   +0x16 ActiveUnitIndex (i16), +0xF0 (2 bytes, inside WonderCities; meaning unclear)
VOLATILE = {"game": ((0x16, 0x18), (0xF0, 0xF2))}

UNIT_SLOTS = 0x800
CITY_SLOTS = 0x100
CIV_COUNT = 8


def _regions(game) -> list[tuple[str, int, int]]:
    """(name, address, size) of every block in a snapshot, read fresh from the game."""
    p = game.p
    regs = [
        ("game", M.GAME, M.GAME_SIZE),
        ("units", game.units_base, UNIT_SLOTS * M.UNIT_SIZE),
        ("cities", M.CITIES, CITY_SLOTS * M.CITY_SIZE),
        ("civs", M.CIVS, CIV_COUNT * M.CIV_SIZE),
        ("cursor_y", M.CURSOR_Y, 2),
        ("cursor_x", M.CURSOR_X, 2),
        ("unit_selected", M.UNIT_SELECTED, 4),
    ]
    area = struct.unpack("<h", p.read(M.MAP_HEADER + 4, 2))[0]
    tiles = p.u32(M.MAP_DATA_PTR)
    if area > 0 and tiles:
        regs.append(("tiles", tiles, area * M.TILE_SIZE))
        for c in range(CIV_COUNT):
            ptr = p.u32(M.MAP_CIV_DATA + 4 * c)
            if ptr:
                regs.append((f"known{c}", ptr, area))
    return regs


def take(game) -> dict:
    t0 = time.perf_counter()
    blocks = [(name, addr, game.p.read(addr, size)) for name, addr, size in _regions(game)]
    return {"blocks": blocks, "turn": struct.unpack("<h", blocks[0][2][M.G_TURN:M.G_TURN + 2])[0],
            "taken": time.time(), "ms": round((time.perf_counter() - t0) * 1000, 1),
            "bytes": sum(len(b) for _, _, b in blocks)}


def _diff_ranges(old: bytes, new: bytes, gap: int = 16) -> list[tuple[int, int]]:
    """Byte ranges [start, end) where old != new; ranges closer than `gap` are merged."""
    out: list[list[int]] = []
    i, n = 0, len(old)
    while i < n:
        if old[i] != new[i]:
            j = i + 1
            while j < n and old[j] != new[j]:
                j += 1
            if out and i - out[-1][1] < gap:
                out[-1][1] = j
            else:
                out.append([i, j])
            i = j
        else:
            i += 1
    return [(a, b) for a, b in out]


def _masked(name: str, data: bytes) -> bytes:
    """data with the VOLATILE ranges of block `name` zeroed (for comparisons only)."""
    rs = VOLATILE.get(name)
    if not rs:
        return data
    b = bytearray(data)
    for a, e in rs:
        b[a:e] = bytes(e - a)
    return bytes(b)


def _differs(p, blocks) -> list[str]:
    return [name for name, addr, data in blocks
            if _masked(name, p.read(addr, len(data))) != _masked(name, data)]


def restore(game, snap: dict, writer=None, verify: bool = True) -> dict:
    """Write the snapshot back. Refuses if the map moved (different game loaded) or a popup is open."""
    t0 = time.perf_counter()
    p = game.p
    if p.u32(M.CURR_POPUP):
        return {"ok": False, "error": "a popup is open"}
    now = {name: (addr, size) for name, addr, size in _regions(game)}
    for name, addr, data in snap["blocks"]:
        if now.get(name) != (addr, len(data)):
            return {"ok": False, "error": f"layout changed for {name} (another game loaded?)"}
    own = writer is None
    if own:
        from . import win32
        writer = win32.ProcessWriter(p.pid)
    written, changed = 0, {}

    def write_all(blocks):
        nonlocal written
        for name, addr, data in blocks:
            cur = p.read(addr, len(data))
            if cur == data:
                continue
            rs = _diff_ranges(cur, data)
            for a, b in rs:
                writer.write(addr + a, data[a:b])
                written += b - a
            changed[name] = changed.get(name, 0) + len(rs)

    bad = []
    try:
        write_all(snap["blocks"])
        if verify:
            bad = _differs(p, snap["blocks"])
            if bad:                          # something else moved meanwhile: write those blocks once more
                write_all([b for b in snap["blocks"] if b[0] in bad])
                bad = _differs(p, snap["blocks"])
    finally:
        if own:
            writer.close()
    return {"ok": not bad, "error": f"read-back differs: {bad}" if bad else None,
            "bytes": written, "changed": changed,
            "ms": round((time.perf_counter() - t0) * 1000, 1)}
