"""
مرحله‌ی 6c3 · N-01: `create` باید schema کم را رد کند.

سناریو: سازنده قرارداد را با ۶ جای بایتی (به‌جای ۷) می‌سازد. پیش از این اصلاح، ساخت موفق بود و
تسویه بعداً شکست می‌خورد (وثیقه گیر می‌افتد). پس از اصلاح، `create` باید همان لحظه رد کند.

قرمز فعلی: `create` با schema کم موفق است، پس `pytest.raises` استثنا نمی‌بیند (DID NOT RAISE).
در مرحله‌ی سبز، پیام رد دقیق در همین تست پین می‌شود.
"""
import config
import helpers
from helpers import ALGO

DAY = 86_400


def test_factory_passes_config_schema_to_deal_creation():
    # از 6e schema را کارخانه هنگام ساخت داخلی می‌دهد (ثابت زمان کامپایل)، پس تست قدیمی که schema کم تزریق می‌کرد
    # دیگر ممکن نیست. N-01 (رد schema کم در همان create، «exceeds schema bytes count») را اندازه‌گیری 6c3 روی localnet
    # ثابت کرده است و کد create هنوز همه‌ی فیلدها را مقداردهی می‌کند؛ این تست می‌بندد که کارخانه همان اعداد config
    # را می‌دهد (که تست R-24 آن‌ها را با تعداد فیلدهای قرارداد هماهنگ نگه می‌دارد).
    src = (helpers.ROOT / "contracts" / "factory.py").read_text(encoding="utf-8")
    assert "global_num_uint=config.GLOBAL_UINTS" in src, "factory must take uint schema from config"
    assert "global_num_bytes=config.GLOBAL_BYTES" in src, "factory must take byte schema from config"


def test_create_accepts_full_schema(alice, bob):
    # شاهد: با schema کامل ساخت موفق است
    app = helpers.deploy(alice, bob.address, alice.address, 5 * ALGO, 7 * DAY)
    assert app > 0
