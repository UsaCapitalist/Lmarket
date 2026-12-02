"""
مرحله‌ی 6c4 · R-08: هزینه‌ی MBR که سازنده هنگام ساخت قرارداد می‌پردازد (روی حساب سازنده، نه حساب قرارداد)
باید در README به‌صورت یک خط مشخص ثبت شود، و این عدد باید برابر افزایش min-balance حساب سازنده باشد.
حساب خود قرارداد فقط پایه‌ی ۰٫۱ ALGO دارد؛ هزینه‌ی schema روی سازنده است (اندازه‌گیری ۲۰۲۶-۱۲-۰۱: ۱٫۴۳۳۵ ALGO).

قالب خط README:  حداقل موجودی قرارداد (MBR) = `X.XXXX` ALGO (روی حساب سازنده)
قرمز فعلی: README چنین خطی ندارد (خطای «README has no MBR line»).
"""
import pathlib
import re

import helpers
from helpers import ALGO

ROOT = pathlib.Path(__file__).resolve().parent.parent
DAY = 86_400


def test_readme_states_creator_mbr(alice, bob):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    m = re.search(r"حداقل موجودی قرارداد \(MBR\)\s*=\s*`(\d+\.\d{4})`\s*ALGO", readme)
    assert m, "README has no MBR line (R-08)"
    documented = m.group(1)

    before = helpers.min_balance(alice.address)
    helpers.deploy(alice, bob.address, alice.address, 5 * ALGO, 7 * DAY)
    delta = helpers.min_balance(alice.address) - before          # هزینه‌ی schema روی حساب سازنده
    onchain = f"{delta / 1_000_000:.4f}"
    assert documented == onchain, f"README MBR {documented} != creator min-balance increase {onchain} ({delta} µALGO)"
