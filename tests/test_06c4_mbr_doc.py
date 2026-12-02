"""
مرحله‌ی 6c4 · R-08: حداقل موجودی قرارداد (MBR) باید در README به‌صورت یک خط مشخص ثبت شود،
و این عدد باید برابر min-balance واقعی حساب قرارداد روی algod باشد.

قالب خط README:  حداقل موجودی قرارداد (MBR) = `X.XXXX` ALGO
قرمز فعلی: README چنین خطی ندارد (خطای «README has no MBR line»).
"""
import pathlib
import re

from algosdk import encoding

import helpers
from helpers import ALGO

ROOT = pathlib.Path(__file__).resolve().parent.parent
DAY = 86_400


def test_readme_states_onchain_mbr(alice, bob):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    m = re.search(r"حداقل موجودی قرارداد \(MBR\)\s*=\s*`(\d+\.\d{4})`\s*ALGO", readme)
    assert m, "README has no MBR line (R-08)"
    documented = m.group(1)

    app = helpers.deploy(alice, bob.address, alice.address, 5 * ALGO, 7 * DAY)
    micro = helpers.min_balance(helpers.app_address(app))
    onchain = f"{micro / 1_000_000:.4f}"
    assert documented == onchain, f"README MBR {documented} != on-chain min-balance {onchain} ({micro} µALGO)"
