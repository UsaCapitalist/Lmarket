"""
مرحله‌ی 7g (تست خصمانه): رفتار پس از تسویه و حذف. بدون تغییر قرارداد.
پس از حذف برنامه هیچ فراخوانی پذیرفته نمی‌شود و پرداخت همراه آن هم اجرا نمی‌شود (گروه اتمی).
"""
import pytest

import helpers
from codes import buyer_code, locked_app_with_keys, seller_code
from helpers import ALGO

AGREED = 2 * ALGO


def test_calls_to_a_deleted_deal_fail_and_move_no_money(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))
    helpers.delete_app(app, alice)
    assert not helpers.app_exists(app)
    b0 = helpers.balance(bob.address)
    with pytest.raises(helpers.AlgodHTTPError):
        helpers.deposit(app, bob, 1_000_000)
    with pytest.raises(helpers.AlgodHTTPError):
        helpers.withdraw(app, bob, 1)
    assert helpers.balance(bob.address) == b0, "the payment in a failed group must not be charged"
    assert helpers.balance(helpers.app_address(app)) == 0
