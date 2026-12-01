"""
مرحله‌ی 6c2 · R-25: rejected() باید پیام واقعی را با برابری کامل بسنجد، نه با زیررشته.

اگر پیام واقعی قرارداد طولانی‌تر از پیام مورد انتظار باشد (مثلاً «agreed below minimum extra»)،
زیررشته‌ی «agreed below minimum» را می‌پذیرد و رد شدن اشتباه را نمی‌بیند. این تست همان حالت را می‌سازد.
"""
import pytest
from algosdk.error import AlgodHTTPError

import helpers


def _run_rejected(actual_reason: str, expected: str):
    """یک رد شدن شبیه‌سازی‌شده با پیام واقعیِ داده‌شده را در rejected() اجرا می‌کند."""
    original = helpers.failure_reason
    helpers.failure_reason = lambda exc: actual_reason
    try:
        with helpers.rejected(expected):
            raise AlgodHTTPError("pc=5 assert failed")
    finally:
        helpers.failure_reason = original


def test_longer_actual_message_is_not_accepted():
    # قرمز تا وقتی rejected() زیررشته را می‌پذیرد (آن‌وقت هیچ استثنایی نمی‌دهد: DID NOT RAISE).
    # با برابری کامل، rejected() یک AssertionError با پیام «wrong reason» می‌دهد.
    with pytest.raises(AssertionError, match="rejected for the wrong reason"):
        _run_rejected("agreed below minimum extra", "agreed below minimum")


def test_exact_actual_message_is_accepted():
    # سبز: شاهد موفق با پیام دقیقاً برابر.
    _run_rejected("agreed below minimum", "agreed below minimum")
