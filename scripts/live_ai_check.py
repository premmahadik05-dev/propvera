"""Run the real-provider checks once, on your own machine, with your own key.

    cd backend
    ..\\.venv\\Scripts\\python ..\\scripts\\live_ai_check.py        (Linux/macOS: ../.venv/bin/python ../scripts/live_ai_check.py)

It reads ANTHROPIC_API_KEY from .env / the environment, makes a few small real API calls (a few cents at most), and prints
PASS / FAIL / NOT TESTED for each capability. It never prints the key. Nothing is written to your database.
If no key is set, every check prints NOT TESTED and the script exits with code 2.
"""
from __future__ import annotations

import base64
import os
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
os.environ.setdefault("PROPVERA_DATA_DIR", str(Path(__file__).resolve().parent.parent / "data"))

from app import ai, config  # noqa: E402
from app.intelligence import copilot  # noqa: E402


def png(w=64, h=64, rgb=(150, 100, 60)) -> bytes:
    """A plain brown square. The vision check only proves the request/response path works; it cannot judge image understanding quality."""
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


CHECKS = [
    ("classification", lambda: ai.classify("Smell of gas in kitchen", "Strong gas smell near the stove since this morning.", "Austin, unit 3B")),
    ("message draft", lambda: ai.draft_message("tenant", {"first_name": "Sam", "unit": "3B", "issue": "Kitchen sink leak", "schedule": "not yet scheduled"})),
    ("history summary", lambda: ai.summarize_history("Unit 3B", [{"title": "Sink leak", "status": "closed", "category": "plumbing"}, {"title": "Sink leak again", "status": "open", "category": "plumbing"}])),
    ("copilot question routing", lambda: ai.route_question("which requests are overdue right now?", copilot.INTENTS)),
    ("photo intake (vision request path)", lambda: ai.extract_intake_from_image(png(), "image/png", "Austin, unit 3B")),
    ("voice transcript extraction", lambda: ai.extract_intake_from_transcript("The kitchen tap has been dripping since Monday and the cupboard below is wet.", "Austin, unit 3B")),
]


def main() -> int:
    st = ai.ai_status()
    print(f"Provider: {st['provider']}  model: {st['model']}  key set: {bool(config.ANTHROPIC_API_KEY)}")
    if not config.ANTHROPIC_API_KEY or st["provider"] != "anthropic":
        for name, _ in CHECKS:
            print(f"  NOT TESTED  {name}  (no ANTHROPIC_API_KEY)")
        print("\nNothing was called. Put your key in .env and run this again.")
        return 2
    failed = 0
    for name, fn in CHECKS:
        try:
            out = fn()
            print(f"  PASS        {name}  (model {getattr(out, 'model', '?')})")
        except ai.AIError as e:
            failed += 1
            print(f"  FAIL        {name}  [{e.code}] {e.message}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"  FAIL        {name}  {type(e).__name__}")
    print("\nPASS means the call succeeded and the answer parsed. It does not measure answer quality." + ("" if not failed else f" {failed} check(s) failed."))
    print("Audio transcription and embeddings use separate providers and are not covered here.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
