"""
مرحله‌ی 6c3 · R-26: read_state باید کلیدهای ۳۲بایتیِ Ed25519 را به‌صورت بایت برگرداند، نه آدرس.

وضعیت انتظار:
- test_key_fields_are_read_as_raw_bytes: قرمز. امروز read_state هر مقدار ۳۲بایتی را آدرس می‌کند،
  پس buyer_key و seller_key (کلید عمومی، نه آدرس) به‌صورت رشته‌ی آدرس برمی‌گردند.
- test_account_fields_are_still_read_as_addresses: سبز (کنترل). فیلدهای حساب باید آدرس بمانند.
"""
from codes import locked_app_with_keys
from helpers import ALGO, read_state

AGREED = 2 * ALGO


def test_key_fields_are_read_as_raw_bytes(alice, bob):
    app, _sk_b, _sk_s = locked_app_with_keys(alice, bob, AGREED)
    s = read_state(app)
    for field in ("buyer_key", "seller_key"):
        value = s[field]
        assert isinstance(value, bytes) and len(value) == 32, (
            f"{field} should be a raw 32-byte public key, got {type(value).__name__}: {value!r}"
        )


def test_account_fields_are_still_read_as_addresses(alice, bob):
    app, _sk_b, _sk_s = locked_app_with_keys(alice, bob, AGREED)
    s = read_state(app)
    assert s["creator"] == alice.address
    assert s["buyer"] == bob.address
