"""
مرحله‌ی 7b (تست خصمانه): پیش‌پرداخت و اهدای ناخواسته به آدرس قرارداد معامله و به آدرس کارخانه.
بدون تغییر قرارداد. قاعده: حسابداری فقط از واریزی‌های ثبت‌شده می‌آید، نه از موجودی حساب؛ وجه اضافی ثالث
هنگام حذف به سازنده برمی‌گردد (R-20). آلیس فروشنده و سازنده، باب خریدار.
"""
import pytest

import config
import helpers
from codes import buyer_code, register_keys, seller_code
from helpers import ALGO, rejected

AGREED = 2 * ALGO
DAY = 86_400
STRAY = 250_000

R_FREE = "withdraw exceeds free balance"
R_UNDER = "payment below MBR_DEAL"


def app_balance(app):
    return helpers.balance(helpers.app_address(app))


def test_prefunding_before_activation_changes_no_accounting(alice, bob, mallory):
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY)
    helpers.send_payment(mallory, helpers.app_address(app), STRAY)            # پیش از activate
    helpers.activate(app, alice, config.APP_FUND)
    sk_b, sk_s = register_keys(app, alice, bob)
    helpers.deposit(app, bob, AGREED)
    helpers.deposit(app, alice, AGREED)
    s = helpers.read_state(app)
    assert s["locked"] == 1 and s["buyer_dep"] == s["seller_dep"] == AGREED
    for who in (bob, alice):                                                  # وجه اضافی «مازاد قابل برداشت» نمی‌شود
        with rejected(R_FREE):
            helpers.withdraw(app, who, 1)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))
    assert helpers.read_state(app)["settled"] == 1
    held = app_balance(app)
    assert held == config.APP_FUND + STRAY, "settlement must return only the recorded deposits"
    a0 = helpers.balance(alice.address)
    helpers.delete_app(app, alice)
    assert helpers.balance(alice.address) - a0 == held - helpers.DELETE_FEE   # وجه اضافی به سازنده رفت
    assert helpers.balance(helpers.app_address(app)) == 0


def test_a_donation_cannot_lock_the_deal(alice, bob, mallory):
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY)
    helpers.activate(app, alice, config.APP_FUND)
    register_keys(app, alice, bob)
    helpers.deposit(app, bob, AGREED)
    helpers.send_payment(mallory, helpers.app_address(app), 2 * AGREED)       # هدیه‌ی بزرگ‌تر از توافق
    s = helpers.read_state(app)
    assert s["locked"] == 0 and s["seller_dep"] == 0
    helpers.deposit(app, alice, AGREED)                                       # شاهد: فقط واریزی ثبت‌شده قفل می‌کند
    assert helpers.read_state(app)["locked"] == 1


@pytest.fixture
def factory():
    return helpers.deploy_factory(helpers.new_actor("deployer"))


def test_a_donation_to_the_factory_does_not_lower_the_required_payment(factory, alice, bob, mallory):
    helpers.send_payment(mallory, helpers.app_address(factory), 10 * ALGO)
    mbr = helpers.expected_mbr_deal()
    with rejected(R_UNDER, program="Factory"):
        helpers.create_deal(factory, alice, bob.address, alice.address, AGREED, 7 * DAY, pay_amount=mbr - 1)
    app = helpers.create_deal(factory, alice, bob.address, alice.address, AGREED, 7 * DAY)    # شاهد
    assert app > 0 and helpers.app_exists(app)
