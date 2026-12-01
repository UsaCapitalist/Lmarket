"""
مرحله‌ی 6c2 · R-24: تطابق شمار فیلدهای حافظه‌ی سراسری قرارداد با config.py.

شمارش مستقیم از متن contracts/lmarket.py انجام می‌شود (بدون کامپایل). هر GlobalState(UInt64) یک uint است؛
GlobalState(Account) و GlobalState(Bytes) هر دو بایت حساب می‌شوند.

قاعده: config باید بین «شمار واقعی» و «شمار واقعی + یک اسلات حاشیه» باشد. اگر فیلدی اضافه شود و config
بالا نرود، تست قرمز می‌شود. اگر config خیلی بزرگ شود (بیش از یک حاشیه)، آن هم قرمز می‌شود تا حاشیه‌ی بی‌حساب
پنهان نماند. هدف، نگه داشتن این دو عدد در یک فاصله‌ی معلوم است، نه یکسان بودنشان.
"""
import pathlib
import re

import config

CONTRACT = pathlib.Path(__file__).resolve().parent.parent / config.CONTRACT_FILE
MARGIN = 1  # اسلات حاشیه‌ی مجاز (طبق تفسیر config.py)


def _count(pattern: str) -> int:
    return len(re.findall(pattern, CONTRACT.read_text(encoding="utf-8")))


def _used_uints() -> int:
    return _count(r"GlobalState\(\s*UInt64\s*\)")


def _used_bytes() -> int:
    return _count(r"GlobalState\(\s*(?:Account|Bytes)\s*\)")


def test_contract_fields_are_counted():
    # اگر الگو هیچ فیلدی پیدا نکند، دو تست بعدی بی‌معنی و سبز می‌شدند.
    assert _used_uints() > 0, "no UInt64 GlobalState found; pattern is stale"
    assert _used_bytes() > 0, "no Account/Bytes GlobalState found; pattern is stale"


def test_global_uints_cover_contract_with_one_margin_slot():
    used, declared = _used_uints(), config.GLOBAL_UINTS
    assert used <= declared <= used + MARGIN, (
        f"config.GLOBAL_UINTS={declared} but contract uses {used} uint fields "
        f"(allowed range {used}..{used + MARGIN})"
    )


def test_global_bytes_cover_contract_with_one_margin_slot():
    used, declared = _used_bytes(), config.GLOBAL_BYTES
    assert used <= declared <= used + MARGIN, (
        f"config.GLOBAL_BYTES={declared} but contract uses {used} byte fields "
        f"(allowed range {used}..{used + MARGIN})"
    )
