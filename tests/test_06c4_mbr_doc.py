"""
مرحله‌ی 6c4 · R-08 (به‌روز در 6e): هزینه‌ی MBR ساخت معامله باید در README به‌صورت یک خط مشخص ثبت شود،
و این عدد باید برابر افزایش min-balance حساب «کارخانه» باشد (از 6e ساخت فقط از کارخانه است؛ فراخواننده
همراه create_deal پول می‌دهد و روی حساب خودش min-balance اضافه نمی‌شود). مقدار config.MBR_DEAL نیز باید همین باشد.

6g (قدم برگشت کنترل‌شده): اولین معامله‌ی هر جفت boxهای رجیستری را هم می‌سازد؛ MBR هر معامله روی معامله‌ی دوم
همان جفت سنجیده می‌شود (هزینه‌ی رجیستری جداگانه در test_06g_registry_record.py است).

قالب خط README:  حداقل موجودی قرارداد (MBR) = `X.XXXX` ALGO (روی حساب کارخانه ...)
"""
import pathlib
import re

import config
import helpers
from helpers import ALGO

ROOT = pathlib.Path(__file__).resolve().parent.parent
DAY = 86_400


def test_readme_states_factory_mbr(alice, bob):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    m = re.search(r"حداقل موجودی قرارداد \(MBR\)\s*=\s*`(\d+\.\d{4})`\s*ALGO", readme)
    assert m, "README has no MBR line (R-08)"
    documented = m.group(1)

    factory = helpers.deploy_factory(helpers.new_actor("deployer"))
    fa = helpers.app_address(factory)
    helpers.create_deal(factory, alice, bob.address, alice.address, 5 * ALGO, 7 * DAY)   # رجیستری این جفت
    before = helpers.min_balance(fa)
    helpers.create_deal(factory, alice, bob.address, alice.address, 5 * ALGO, 7 * DAY)
    delta = helpers.min_balance(fa) - before                       # هزینه‌ی برنامه + schema + box روی کارخانه
    onchain = f"{delta / 1_000_000:.4f}"
    assert documented == onchain, f"README MBR {documented} != factory min-balance increase {onchain} ({delta} µALGO)"
    assert delta == config.MBR_DEAL, f"config.MBR_DEAL={config.MBR_DEAL} != measured {delta}"
