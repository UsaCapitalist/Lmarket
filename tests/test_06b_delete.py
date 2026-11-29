"""
مرحله‌ی 6b: حذف برنامه فقط توسط سازنده و فقط پس از تسویه؛ کل موجودی حساب قرارداد به سازنده برمی‌گردد.
هر رد‌شدن پیام assert مورد انتظار را می‌سنجد، یک شاهد موفق دارد، و ثابت می‌کند حالت دست‌نخورده ماند.
آلیس سازنده و فروشنده است و باب خریدار.
"""
import pytest

import config
import helpers
from codes import buyer_code, locked_app_with_keys, seller_code
from helpers import ALGO, rejected

AGREED = 2 * ALGO

R_UNSETTLED = "delete requires settlement"
R_CREATOR = "only creator may delete"
R_DEPOSITS = "deposits must be withdrawn first"


def app_balance(app):
    return helpers.balance(helpers.app_address(app))


def settle(app, alice, bob, sk_b, sk_s):
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))


def app_exists(app) -> bool:
    try:
        helpers.algod_client().application_info(app)
    except helpers.AlgodHTTPError:
        return False
    return True


# ---------------------------------------------------------------- پیش از تسویه
def test_delete_is_rejected_before_any_code(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    before = helpers.read_state(app)
    with rejected(R_UNSETTLED):
        helpers.delete_app(app, alice)                         # حتی سازنده
    assert helpers.read_state(app) == before
    assert app_balance(app) == config.APP_FUND + 2 * AGREED    # وثیقه‌ها دست‌نخورده
    settle(app, alice, bob, sk_b, sk_s)                        # شاهد: پس از تسویه حذف مجاز می‌شود
    helpers.delete_app(app, alice)
    assert not app_exists(app)


def test_delete_is_rejected_after_only_one_code(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    before = helpers.read_state(app)
    with rejected(R_UNSETTLED):
        helpers.delete_app(app, alice)
    assert helpers.read_state(app) == before
    assert app_balance(app) == config.APP_FUND + 2 * AGREED


def test_delete_is_rejected_for_an_unlocked_contract_that_holds_deposits(alice, bob):
    # از 6c پاک‌سازی قرارداد قفل‌نشده مجاز است، ولی فقط بدون واریزی (قدم برگشت کنترل‌شده نسبت به 6b)
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * 86_400)
    helpers.activate(app, alice, config.APP_FUND)
    helpers.deposit(app, bob, AGREED)                          # فقط یک طرف واریز کرده؛ قفل نشده
    before = helpers.read_state(app)
    with rejected(R_DEPOSITS):
        helpers.delete_app(app, alice)
    assert helpers.read_state(app) == before
    assert app_balance(app) == config.APP_FUND + AGREED


# ---------------------------------------------------------------- پس از تسویه
def test_only_creator_may_delete_after_settlement(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    settle(app, alice, bob, sk_b, sk_s)
    before = helpers.read_state(app)
    with rejected(R_CREATOR):
        helpers.delete_app(app, bob)                           # خریدار سازنده نیست
    assert helpers.read_state(app) == before and app_balance(app) == config.APP_FUND
    helpers.delete_app(app, alice)                             # شاهد: سازنده می‌تواند
    assert not app_exists(app)


def test_creator_delete_returns_whole_account_balance(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    settle(app, alice, bob, sk_b, sk_s)
    a_before, b_before = helpers.balance(alice.address), helpers.balance(bob.address)
    held = app_balance(app)
    assert held == config.APP_FUND
    helpers.delete_app(app, alice)
    assert not app_exists(app)
    assert helpers.balance(helpers.app_address(app)) == 0      # حساب قرارداد کاملاً بسته شد
    assert helpers.balance(alice.address) - a_before == held - helpers.DELETE_FEE
    assert helpers.balance(bob.address) == b_before            # طرف مقابل چیزی نگرفت و نداد


def test_stray_direct_payment_also_returns_to_creator(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    settle(app, alice, bob, sk_b, sk_s)
    helpers.send_payment(bob, helpers.app_address(app), 300_000)   # پرداخت مستقیم، خارج از deposit
    a_before = helpers.balance(alice.address)
    held = app_balance(app)
    assert held == config.APP_FUND + 300_000
    helpers.delete_app(app, alice)
    assert helpers.balance(helpers.app_address(app)) == 0
    assert helpers.balance(alice.address) - a_before == held - helpers.DELETE_FEE


def test_delete_logs_events(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    settle(app, alice, bob, sk_b, sk_s)
    logs = helpers.delete_app(app, alice)
    assert b"EVENT:delete_attempt" in logs and b"EVENT:deleted" in logs


def test_delete_cannot_be_repeated(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    settle(app, alice, bob, sk_b, sk_s)
    helpers.delete_app(app, alice)
    with pytest.raises(helpers.AlgodHTTPError):
        helpers.delete_app(app, alice)                         # برنامه دیگر وجود ندارد


def test_update_and_optin_stay_impossible_after_settlement(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    settle(app, alice, bob, sk_b, sk_s)
    for kind in ("update", "optin"):
        with pytest.raises(helpers.AlgodHTTPError):
            helpers.raw_app_txn(alice, kind, app)
    assert helpers.read_state(app)["settled"] == 1
    helpers.delete_app(app, alice)                             # شاهد: حذف هنوز ممکن است
