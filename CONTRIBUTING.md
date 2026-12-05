# Contributing

Thanks for helping. civ2api talks to a running `CIV2.EXE`, so a few rules keep it safe and honest.

## Setup

- Windows with Civilization II: Multiplayer Gold Edition 5.4.0f (`CIV2.EXE` = 2,489,344 bytes) for live work. The offline tests run anywhere.
- Python 3.8+, **standard library only**. Please don't add third-party packages.

## Tests

```bash
python -X utf8 -m unittest discover -s tests -p "test_*.py" -v
```

On Windows you can run `run_tests.bat` (writes `logs\tests.txt`). CI runs the same command on Linux and Windows (Python 3.12, plus 3.8 on Windows) for every push and pull request.

New code that decodes memory should come with an offline test that builds a fake memory image (see `tests/test_offline.py`).

## Memory addresses

- Every address goes into `civ2api/memmap.py` **and** `memory-map.md`, with its source (file:line in Civ2-UI-Additions, a SAV cross-check, or how you verified it on a running game) and a status: **SRC**, **SAV**, **RUN** or **?**.
- Don't mark an address **RUN** unless you checked it on a running game, and say how.

## Writing game memory

- All writes go through `MemWriter._write()` in `civ2api/memwrite.py`. It refuses any address outside the `WRITABLE` list (cities, civs, one game-options dword).
- Widening `WRITABLE` needs a reason in the pull request, a read-back check, and a test in `tests/test_safety.py`.
- Never patch code bytes or modify `CIV2.EXE` on disk.

## Server

- The server listens on `127.0.0.1` only and checks the Host and Origin headers. Keep it that way.
- `/dev/*` endpoints are off unless the server is started with `--dev`, and they only accept windows owned by the attached `civ2.exe`. Any new endpoint that takes an `hwnd` must use `_civ2_hwnd()`.

## Pull requests

- One topic per pull request; describe what you verified live and what only offline.
- Don't commit saves, logs or game files (`.gitignore` covers the usual ones).
