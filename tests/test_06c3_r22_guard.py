"""
مرحله‌ی 6c3 · R-22 (تست محافظ): سورس قرارداد هنوز هیچ box یا عملیات دارایی (ASA) ندارد.

انتظار: سبز. اگر کسی در `6g`/`6h` box یا عملیات دارایی اضافه کند، این تست قرمز می‌شود تا قاعده‌ی
README و تست حذف قبل از ادغام به‌روز شوند (وگرنه `close_remainder_to` بسته نمی‌شود).
"""
import pathlib
import re

CONTRACT = pathlib.Path(__file__).resolve().parent.parent / "contracts" / "lmarket.py"
FORBIDDEN = re.compile(
    r"\bBox(Map|Value|Ref)?\s*\("
    r"|\bAssetHolding\w*"
    r"|\bAssetTransfer\b|\bAssetOptIn\b|\bAssetConfig\b|\bAssetDestroy\b"
    r"|\bitxn\.Asset\w*"
)


def _code_lines() -> str:
    lines = CONTRACT.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


def test_contract_has_no_box_or_asset_operations():
    hits = [m.group(0) for m in FORBIDDEN.finditer(_code_lines())]
    assert not hits, (
        f"contract uses box or asset operations {hits}; update the R-22 rule in README "
        "and the delete tests before merging"
    )
