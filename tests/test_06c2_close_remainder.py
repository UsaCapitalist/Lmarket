"""
مرحله‌ی 6c2 (R-21): پرداخت‌های ورودی نباید close_remainder_to داشته باشند.
اگر پرداخت این فیلد را داشته باشد، کل موجودی فرستنده به آدرس دیگری می‌رود و قرارداد آن را نمی‌بیند.
activate و deposit باید چنین پرداختی را با پیام ثابت رد کنند و حالت و موجودی‌ها بدون تغییر بمانند.
"""
import config
import helpers
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 5 * ALGO
R_CLOSE = "payment may not close remainder"


def pending_app(alice, bob):
    return helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY)


def test_activation_with_close_remainder_is_rejected(alice, bob, mallory):
    app = pending_app(alice, bob)
    before, mal_before, alice_before = helpers.read_state(app), helpers.balance(mallory.address), helpers.balance(alice.address)
    with rejected(R_CLOSE):
        helpers.activate(app, alice, config.APP_FUND, close_to=mallory.address)
    assert helpers.read_state(app) == before
    assert helpers.balance(mallory.address) == mal_before
    assert helpers.balance(alice.address) == alice_before     # تراکنش گروه کامل برنگشته است


def test_activation_without_close_remainder_still_works(alice, bob):
    app = pending_app(alice, bob)
    helpers.activate(app, alice, config.APP_FUND)              # شاهد
    assert helpers.read_state(app)["activated"] == 1


def test_deposit_with_close_remainder_is_rejected(alice, bob, mallory):
    app = pending_app(alice, bob)
    helpers.activate(app, alice, config.APP_FUND)
    helpers.deposit(app, bob, AGREED)                          # شاهد: واریز عادی
    before, mal_before, bob_before = helpers.read_state(app), helpers.balance(mallory.address), helpers.balance(bob.address)
    with rejected(R_CLOSE):
        helpers.deposit(app, bob, AGREED, close_to=mallory.address)
    assert helpers.read_state(app) == before
    assert helpers.balance(mallory.address) == mal_before
    assert helpers.balance(bob.address) == bob_before
