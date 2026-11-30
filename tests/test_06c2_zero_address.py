"""
مرحله‌ی 6c2 (R-06): ساخت قرارداد با آدرس صفر به‌عنوان خریدار یا فروشنده رد می‌شود.
معامله‌ای با آدرس صفر هیچ‌وقت تسویه نمی‌شود و وثیقه‌ی طرف مقابل را گیر می‌اندازد.

یادداشت: برابری با آدرس خود قرارداد (Global.current_application_address) در همین مرحله
با تست مستقیم سنجیده نمی‌شود، چون آدرس قرارداد به شناسه‌ی برنامه وابسته است و هنگام ساخت شناخته نیست.
این بررسی دفاعی است و پیام آن در قرارداد می‌ماند؛ تصمیم در PROGRESS ثبت شده است.
"""
from algosdk import encoding

import config
import helpers
from helpers import ALGO, rejected

DAY = 86_400
ZERO = encoding.encode_address(bytes(32))

R_ZERO_BUYER = "buyer may not be zero address"
R_ZERO_SELLER = "seller may not be zero address"


def test_zero_buyer_is_rejected(alice, bob):
    helpers.deploy(alice, bob.address, alice.address, 5 * ALGO, 7 * DAY)   # شاهد: معامله‌ی معتبر
    with rejected(R_ZERO_BUYER):
        helpers.deploy(alice, ZERO, alice.address, 5 * ALGO, 7 * DAY)


def test_zero_seller_is_rejected(alice, bob):
    helpers.deploy(alice, alice.address, bob.address, 5 * ALGO, 7 * DAY)   # شاهد
    with rejected(R_ZERO_SELLER):
        helpers.deploy(bob, bob.address, ZERO, 5 * ALGO, 7 * DAY)


def test_zero_address_rejected_even_with_valid_other_fields(alice, bob):
    # همه‌ی فیلدهای دیگر در حد مجاز؛ فقط آدرس صفر خطاست
    with rejected(R_ZERO_BUYER):
        helpers.deploy(alice, ZERO, alice.address, config.MIN_AGREED, config.MIN_DUE_SECS)
