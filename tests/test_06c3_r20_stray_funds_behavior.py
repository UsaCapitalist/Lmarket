"""
مرحله‌ی 6c3 · R-20: وجوه اضافی (شخص ثالث) پس از تسویه، هنگام حذف به سازنده برمی‌گردد.

انتظار: سبز (رفتار فعلی قرارداد همین را انجام می‌دهد؛ این تست آن را برای شخص ثالثی که نه
خریدار است نه فروشنده قفل می‌کند). اگر این تست قرمز شود، قاعده‌ی مستندشده در README با کد
هم‌خوان نیست.
"""
import config
import helpers
from codes import locked_app_with_keys

from test_06b_delete import AGREED, app_balance, settle

STRAY = 250_000


def test_third_party_stray_funds_after_settlement_return_to_creator(alice, bob):
    carol = helpers.new_actor("carol")
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    settle(app, alice, bob, sk_b, sk_s)

    helpers.send_payment(carol, helpers.app_address(app), STRAY)   # ثالث: نه خریدار، نه فروشنده
    a_before = helpers.balance(alice.address)
    b_before = helpers.balance(bob.address)
    c_before = helpers.balance(carol.address)
    held = app_balance(app)
    assert held == config.APP_FUND + STRAY

    helpers.delete_app(app, alice)

    assert helpers.balance(helpers.app_address(app)) == 0
    assert helpers.balance(alice.address) - a_before == held - helpers.DELETE_FEE
    assert helpers.balance(bob.address) == b_before      # خریدار چیزی نگرفت
    assert helpers.balance(carol.address) == c_before    # ثالث هم چیزی پس نگرفت
