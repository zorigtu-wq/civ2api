## What and why

## Verified
- [ ] Offline tests pass: `python -X utf8 -m unittest discover -s tests -p "test_*.py"`
- [ ] Checked on a running game (say what you did and what you saw), or: offline only
- [ ] New or changed addresses are in `civ2api/memmap.py` and `memory-map.md` with source and status

## Safety
- [ ] No new memory-write address outside `memwrite.WRITABLE` (or: widened it, with the reason and a test in `tests/test_safety.py`)
- [ ] Any new endpoint that takes an `hwnd` uses `_civ2_hwnd()`
- [ ] No saves, logs or game files committed
