"""
مرحله‌ی 6c3 · N-01: `create` باید schema کم را رد کند.

سناریو: سازنده قرارداد را با ۶ جای بایتی (به‌جای ۷) می‌سازد. پیش از این اصلاح، ساخت موفق بود و
تسویه بعداً شکست می‌خورد (وثیقه گیر می‌افتد). پس از اصلاح، `create` باید همان لحظه رد کند.

قرمز فعلی: `create` با schema کم موفق است، پس `pytest.raises` استثنا نمی‌بیند (DID NOT RAISE).
در مرحله‌ی سبز، پیام رد دقیق در همین تست پین می‌شود.
"""
import pytest
from algosdk.error import AlgodHTTPError

import config
import helpers
from helpers import ALGO

DAY = 86_400


def test_create_rejects_short_byte_schema(alice, bob, monkeypatch):
    monkeypatch.setattr(config, "GLOBAL_BYTES", config.GLOBAL_BYTES - 1)
    # پیام واقعی روی localnet مالک: «store bytes count 7 exceeds schema bytes count 6» در app_global_put
    # برای settled_by؛ یعنی رد شدن در همان create، نه در تسویه.
    with pytest.raises(AlgodHTTPError) as exc:
        helpers.deploy(alice, bob.address, alice.address, 5 * ALGO, 7 * DAY)
    assert "exceeds schema bytes count" in str(exc.value), f"rejected for another reason: {exc.value}"


def test_create_accepts_full_schema(alice, bob):
    # شاهد: با schema کامل ساخت موفق است
    app = helpers.deploy(alice, bob.address, alice.address, 5 * ALGO, 7 * DAY)
    assert app > 0
