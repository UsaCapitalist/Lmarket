"""
مرحله‌ی 6c3 · R-03: لنگر اعتماد باید هش بایت‌کد باشد، نه هش متن TEAL.

پس از اجرای `scripts/build.py`، هش `sha256(base64decode(approval-program))` از `algod.compile` روی متن TEAL ساخته‌شده باید با خط «approval bytecode sha256» در BUILD.md برابر باشد. Build این لنگر را خودکار ثبت می‌کند؛ این تست بررسی می‌کند مقدار ثبت‌شده با خروجی واقعی algod همان اجرای محلی سازگار باشد.
"""
import base64
import hashlib
import pathlib
import re

import helpers

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEAL = ROOT / "build" / "Lmarket.approval.teal"
BUILD_MD = ROOT / "BUILD.md"


def _recorded_bytecode_hash() -> str:
    text = BUILD_MD.read_text(encoding="utf-8")
    m = re.search(r"approval bytecode sha256[^`]*`([0-9a-f]{64})`", text, re.IGNORECASE)
    assert m, "BUILD.md has no 'approval bytecode sha256' anchor (R-03)"
    return m.group(1)


def test_recorded_anchor_matches_compiled_bytecode():
    assert TEAL.is_file(), "run scripts/build.py first; build/Lmarket.approval.teal is missing"
    recorded = _recorded_bytecode_hash()
    result = helpers.algod_client().compile(TEAL.read_text(encoding="utf-8"))
    actual = hashlib.sha256(base64.b64decode(result["result"])).hexdigest()
    assert actual == recorded, f"bytecode sha256 mismatch: recorded {recorded}, compiled {actual}"
