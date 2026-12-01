"""
مرحله‌ی 6c2 (R-24): اندازه‌ی حافظه‌ی سراسری در config.py باید دقیقاً با فیلدهای قرارداد یکی باشد.
تا امروز عددها دستی بالا می‌رفتند و هیچ تستی با افزودن فیلد قرمز نمی‌شد (در بازبینی ۲۰۲۶-۱۱-۳۰ کد ۳۰ uint داشت
و config.py ۳۱). هر اسلات اضافی موجودی حداقلِ سازنده را بالا می‌برد و عدد کم‌تر ساخت قرارداد را رد می‌کند؛
پس برابری دقیق می‌خواهیم. فیلد تازه بدون به‌روزکردن config.py این تست را قرمز می‌کند.

شمارش از روی متن قرارداد با ast است (بدون زنجیره). uint = GlobalState(UInt64)؛
بایت = GlobalState(Bytes) و GlobalState(Account) (آدرس ۳۲ بایت است). نوع ناشناخته تست را می‌شکند تا
کسی آگاهانه تصمیم بگیرد در کدام دسته می‌رود.
"""
import ast

import pytest

import config
import helpers

UINT_TYPES = {"UInt64"}
BYTES_TYPES = {"Bytes", "Account"}


def count_global_state(source: str) -> tuple[int, int]:
    """(تعداد uint، تعداد بایت) فیلدهای GlobalState(...) در متن قرارداد."""
    ints = byts = 0
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "GlobalState":
            arg = node.args[0] if node.args else None
            name = arg.id if isinstance(arg, ast.Name) else ast.dump(arg) if arg is not None else "<none>"
            if name in UINT_TYPES:
                ints += 1
            elif name in BYTES_TYPES:
                byts += 1
            else:
                raise AssertionError(f"GlobalState of unknown type {name!r}: decide uint or bytes in this test")
    return ints, byts


def test_counter_logic_on_a_snippet():
    src = (
        "class C:\n"
        "    def __init__(self):\n"
        "        self.a = GlobalState(UInt64)\n"
        "        self.b = GlobalState(UInt64)\n"
        "        self.k = GlobalState(Bytes)\n"
        "        self.who = GlobalState(Account)\n"
    )
    assert count_global_state(src) == (2, 2)
    assert count_global_state("x = 1") == (0, 0)


def test_counter_rejects_unknown_type():
    with pytest.raises(AssertionError, match="unknown type"):
        count_global_state("self.s = GlobalState(String)")


def test_config_schema_matches_contract_exactly():
    src = (helpers.ROOT / config.CONTRACT_FILE).read_text(encoding="utf-8")
    ints, byts = count_global_state(src)
    assert (config.GLOBAL_UINTS, config.GLOBAL_BYTES) == (ints, byts), (
        f"config.py says {config.GLOBAL_UINTS} uints / {config.GLOBAL_BYTES} bytes, "
        f"contract uses {ints} uints / {byts} bytes: update config.py (R-24)")


def test_contract_has_no_local_state():
    src = (helpers.ROOT / config.CONTRACT_FILE).read_text(encoding="utf-8")
    assert "LocalState(" not in src
