"""
مرحله‌ی 6c2 (R-01): پس از تسویه، هیچ متد ثبتی نباید کار کند.
mark_paid، mark_shipped، register_key و rotate_key پس از settled = 1 باید با پیام "already settled" رد شوند،
و حالت قرارداد بایت‌به‌بایت ثابت بماند. شاهد موفق: همین متدها پیش از تسویه کار می‌کنند.
"""
import os

import config
import helpers
from codes import buyer_code, keypair, locked_app_with_keys, seller_code
from helpers import ALGO, rejected

AGREED = 2 * ALGO
R_SETTLED = "already settled"


def settled_app(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))
    assert helpers.read_state(app)["settled"] == 1
    return app


# ---------------------------------------------------------------- شاهد: پیش از تسویه کار می‌کنند
def test_methods_work_before_settlement(alice, bob):
    # rotate_key فقط پیش از قفل مجاز است؛ ثبت کلید دوم و تکمیل واریزی‌ها سپس قفل را ایجاد می‌کند.
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * 86_400)
    helpers.activate(app, alice, config.APP_FUND)
    _, buyer_key = keypair()
    _, seller_key = keypair()
    helpers.register_key(app, bob, buyer_key)
    helpers.rotate_key(app, bob, keypair()[1])                   # 6j: کلید واقعی؛ ساختگی دیگر پذیرفته نمی‌شود
    assert helpers.read_state(app)["buyer_key_n"] == 1
    helpers.register_key(app, alice, seller_key)
    helpers.deposit(app, bob, AGREED)
    helpers.deposit(app, alice, AGREED)
    assert helpers.read_state(app)["locked"] == 1
    helpers.mark_paid(app, bob)
    helpers.mark_shipped(app, alice)
    assert helpers.read_state(app)["paid"] == 1
    assert helpers.read_state(app)["shipped"] == 1


# ---------------------------------------------------------------- رد پس از تسویه، بدون تغییر حالت
def test_mark_paid_rejected_after_settlement(alice, bob):
    app = settled_app(alice, bob)
    before = helpers.read_state(app)
    with rejected(R_SETTLED):
        helpers.mark_paid(app, bob)
    assert helpers.read_state(app) == before


def test_mark_shipped_rejected_after_settlement(alice, bob):
    app = settled_app(alice, bob)
    before = helpers.read_state(app)
    with rejected(R_SETTLED):
        helpers.mark_shipped(app, alice)
    assert helpers.read_state(app) == before


def test_register_key_rejected_after_settlement(alice, bob):
    app = settled_app(alice, bob)
    before = helpers.read_state(app)
    with rejected(R_SETTLED):
        helpers.register_key(app, bob, os.urandom(32))
    assert helpers.read_state(app) == before


def test_rotate_key_rejected_after_settlement(alice, bob):
    app = settled_app(alice, bob)
    before = helpers.read_state(app)
    with rejected(R_SETTLED):
        helpers.rotate_key(app, alice, os.urandom(32))
    assert helpers.read_state(app) == before


def test_final_record_unchanged_by_late_calls(alice, bob):
    app = settled_app(alice, bob)
    record = helpers.read_state(app)
    for call in (
        lambda: helpers.mark_paid(app, bob),
        lambda: helpers.mark_shipped(app, alice),
        lambda: helpers.register_key(app, bob, os.urandom(32)),
        lambda: helpers.rotate_key(app, alice, os.urandom(32)),
    ):
        with rejected(R_SETTLED):
            call()
    assert helpers.read_state(app) == record
