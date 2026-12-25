"""
مرحله‌ی 6k (R-38): پس از lock_by سازنده معامله‌ی قفل‌نشده را می‌بندد و هر واریزی دقیقاً به صاحبش برمی‌گردد.
کمترین مهلت قفل یک ساعت است، پس مثل 6g و 6i زمان localnet جلو برده می‌شود؛ این فایل در اجرای عادی انتخاب
نمی‌شود (pytest.ini) و پس از آن localnet ریست می‌شود (docs/PROGRESS.md بخش ۲، «روش ۳»).
هر رد شدن شاهد موفق دارد و حالت را بی‌تغییر می‌گذارد. آلیس سازنده و فروشنده، باب خریدار.
"""
import pytest

import config
import helpers
from codes import buyer_code, lock_app, seller_code
from helpers import ALGO, rejected

pytestmark = pytest.mark.timetravel

DAY = 86_400
AGREED = 2 * ALGO
LATE = config.MIN_DUE_SECS + 600
R_CREATOR = "only creator may delete"
R_LOCKED = "delete requires settlement"
FEE = helpers.DELETE_STALE_FEE


def make(alice, bob):
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY, lock_secs=config.MIN_DUE_SECS)
    helpers.activate(app, alice, config.APP_FUND)
    return app


def travel(seconds):
    helpers.set_timestamp_offset(seconds)


def held(app):
    return helpers.balance(helpers.app_address(app))


def test_a_one_microalgo_squatter_cannot_freeze_the_creators_funds(alice, bob):
    app = make(alice, bob)
    helpers.deposit(app, bob, 1)
    factory = helpers.read_state(app)["factory_id"]
    assert helpers.read_open(factory, bob.address, app) is not None
    try:
        travel(LATE)
        h, a0, b0 = held(app), helpers.balance(alice.address), helpers.balance(bob.address)
        helpers.delete_app(app, alice, fee=FEE)
    finally:
        travel(0)
    assert not helpers.app_exists(app)
    assert helpers.balance(bob.address) - b0 == 1, "the squatter gets exactly his own deposit back"
    assert helpers.balance(alice.address) - a0 == h - 1 - FEE, "the creator recovers everything else"
    assert helpers.read_open(factory, bob.address, app) is None, "the open-deal registry entry is closed"


def test_both_deposits_return_to_their_owners_when_the_deal_never_locked(alice, bob):
    app = make(alice, bob)
    helpers.deposit(app, bob, AGREED)                                     # بدون ثبت کلید: هرگز قفل نمی‌شود
    helpers.deposit(app, alice, AGREED)
    assert helpers.read_state(app)["locked"] == 0
    try:
        travel(LATE)
        h, a0, b0 = held(app), helpers.balance(alice.address), helpers.balance(bob.address)
        helpers.delete_app(app, alice, fee=FEE)
    finally:
        travel(0)
    assert not helpers.app_exists(app)
    assert helpers.balance(bob.address) - b0 == AGREED
    assert helpers.balance(alice.address) - a0 == h - AGREED - FEE        # واریزی خودش + APP_FUND
    assert helpers.balance(helpers.app_address(app)) == 0


def test_only_the_creator_may_close_a_stale_deal(alice, bob, mallory):
    app = make(alice, bob)
    helpers.deposit(app, bob, AGREED)
    try:
        travel(LATE)
        before = helpers.read_state(app)
        for who in (bob, mallory):
            with rejected(R_CREATOR):
                helpers.delete_app(app, who, fee=FEE)
        assert helpers.read_state(app) == before and helpers.app_exists(app)
        helpers.delete_app(app, alice, fee=FEE)                           # شاهد
    finally:
        travel(0)
    assert not helpers.app_exists(app)


def test_a_locked_deal_is_never_closed_this_way(alice, bob):
    app = make(alice, bob)
    sk_b, sk_s = lock_app(app, alice, bob, AGREED)
    try:
        travel(LATE)
        with rejected(R_LOCKED):
            helpers.delete_app(app, alice, fee=FEE)
        assert helpers.app_exists(app) and helpers.read_state(app)["locked"] == 1
        helpers.submit_code(app, bob, 1, seller_code(app, sk_s))          # شاهد: همچنان تسویه می‌شود
        helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))
    finally:
        travel(0)
    assert helpers.read_state(app)["settled"] == 1
