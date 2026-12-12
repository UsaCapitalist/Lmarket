"""
مرحله‌ی 6g: تسویه‌ی دیرتر از مهلت باید late_n را بالا ببرد.

کمترین مهلت قرارداد یک ساعت است، پس زمان localnet (فقط حالت dev) جلو برده می‌شود. پس از آن زمان بلوک‌ها از
ساعت واقعی جلوتر می‌ماند و تست‌های زمان‌دار دیگر را خراب می‌کند. بنابراین این فایل در اجرای عادی انتخاب
نمی‌شود (pytest.ini)؛ جداگانه اجرا و بعدش localnet ریست شود (docs/PROGRESS.md بخش ۲).
"""
import pytest

import config
import helpers
import records
import registry as rg
from algosdk import encoding
from codes import buyer_code, lock_app, seller_code
from helpers import ALGO

pytestmark = pytest.mark.timetravel


def test_settlement_after_the_deadline_is_counted_as_late(alice, bob):
    factory = helpers.deploy_factory(helpers.new_actor("deployer"))
    app = helpers.create_deal(factory, alice, bob.address, alice.address, 2 * ALGO, config.MIN_DUE_SECS)
    helpers.activate(app, alice, config.APP_FUND)
    sk_b, sk_s = lock_app(app, alice, bob, 2 * ALGO)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    code = buyer_code(app, sk_b)
    try:
        helpers.set_timestamp_offset(config.MIN_DUE_SECS + 600)
        logs = helpers.submit_code_logs(app, alice, 2, code)
    finally:
        helpers.set_timestamp_offset(0)
    [rec] = records.settled_records(logs, encoding.encode_address)
    assert rec["settled_at"] - rec["locked_at"] > config.MIN_DUE_SECS, "time offset had no effect"
    b = helpers.read_rep(factory, bob.address)
    s = helpers.read_rep(factory, alice.address)
    assert b["buyer.late_n"] == 1 and s["seller.late_n"] == 1
    assert b["buyer.settle_time_sum"] == rec["settled_at"] - rec["locked_at"]
    expected, _ = rg.replay([(rec, {"buyer": 0, "seller": 0})])
    assert b == expected[bob.address] and s == expected[alice.address]
