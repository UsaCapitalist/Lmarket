"""
مرحله‌ی 6c2 (R-21): پرداخت‌های ورودی نباید close_remainder_to داشته باشند.
اگر پرداخت این فیلد را داشته باشد، کل موجودی فرستنده به آدرس دیگری می‌رود و قرارداد آن را نمی‌بیند.

هر دو مسیر اکنون به خود قرارداد می‌رسند و با پیام قرارداد رد می‌شوند:
- فعال‌سازی: تا 6d فرستنده‌ی activate سازنده‌ی برنامه بود و شبکه بستن حسابش را پیش از قرارداد رد می‌کرد
  («cannot close: min balance … created apps»). از 6e برنامه را کارخانه می‌سازد، پس حساب سازنده بسته‌شدنی است
  و فقط بررسی قرارداد جلویش را می‌گیرد؛ دفاع قرارداد اکنون قابل آزمودن است (helpers.activate(fee_payer=...)).
- واریز: فرستنده‌ی deposit حساب بدون برنامه است؛ شبکه بستن را می‌پذیرد و فقط بررسی قرارداد جلویش را
  می‌گیرد. این همان مسیر R-21 است و با پیام قرارداد رد می‌شود.
  نکته: پرداخت با close_remainder_to حساب فرستنده را خالی می‌کند؛ اگر کارمزد فراخوانیِ همان گروه هم از همان حساب باشد،
  شبکه «overspend» می‌دهد و قرارداد دیده نمی‌شود. پس کارمزد گروه را شخص دیگری می‌دهد (helpers.deposit(fee_payer=...)).
"""
import config
import helpers
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 5 * ALGO
R_CLOSE = "payment may not close remainder"


def pending_app(alice, bob):
    return helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY)


def test_activation_with_close_remainder_is_rejected_and_nothing_moves(alice, bob, mallory):
    app = pending_app(alice, bob)
    before = helpers.read_state(app)
    mal_before, alice_before = helpers.balance(mallory.address), helpers.balance(alice.address)
    with rejected(R_CLOSE):
        helpers.activate(app, alice, config.APP_FUND, close_to=mallory.address, fee_payer=bob)
    assert helpers.read_state(app) == before
    assert helpers.balance(mallory.address) == mal_before
    assert helpers.balance(alice.address) == alice_before


def test_fee_pooled_activation_without_close_remainder_works(alice, bob):
    """شاهد: روش کارمزد-مشترک خودش فعال‌سازی عادی را خراب نمی‌کند (تست بالا به آن نیاز دارد)."""
    app = pending_app(alice, bob)
    helpers.activate(app, alice, config.APP_FUND, fee_payer=bob)
    assert helpers.read_state(app)["activated"] == 1


def test_activation_without_close_remainder_still_works(alice, bob):
    app = pending_app(alice, bob)
    helpers.activate(app, alice, config.APP_FUND)              # شاهد
    assert helpers.read_state(app)["activated"] == 1


def funded_buyer_app(alice):
    buyer = helpers.new_actor("buyer40", funded=40 * ALGO)     # خریدار بودجه‌ی دو واریز را دارد
    app = helpers.deploy(alice, buyer.address, alice.address, AGREED, 7 * DAY)
    helpers.activate(app, alice, config.APP_FUND)
    return app, buyer


def test_fee_pooled_deposit_without_close_remainder_works(alice, mallory):
    """شاهد: خودِ روش کارمزد-مشترک (که تست پایین به آن نیاز دارد) واریز عادی را خراب نمی‌کند."""
    app, buyer = funded_buyer_app(alice)
    helpers.deposit(app, buyer, AGREED, fee_payer=mallory)
    assert helpers.read_state(app)["buyer_dep"] == AGREED


def test_deposit_with_close_remainder_is_rejected_by_the_contract(alice, mallory):
    """
    پرداخت با close_remainder_to حساب خریدار را خالی می‌کند. اگر فراخوانی deposit از همان حساب کارمزد بدهد،
    شبکه پیش از قرارداد «overspend» می‌دهد و قرارداد هرگز دیده نمی‌شود؛ پس کارمزد را شخص دیگری (alice) می‌دهد
    تا تنها چیزی که جلوی تراکنش را می‌گیرد بررسی قرارداد باشد.
    """
    app, buyer = funded_buyer_app(alice)
    helpers.deposit(app, buyer, AGREED)                        # شاهد: واریز عادی خریدار
    before = helpers.read_state(app)
    mal_before, buyer_before = helpers.balance(mallory.address), helpers.balance(buyer.address)
    with rejected(R_CLOSE):
        helpers.deposit(app, buyer, AGREED, close_to=mallory.address, fee_payer=alice)
    assert helpers.read_state(app) == before
    assert helpers.balance(mallory.address) == mal_before
    assert helpers.balance(buyer.address) == buyer_before     # گروه کامل برنگشته است و هیچ پولی نرفته
