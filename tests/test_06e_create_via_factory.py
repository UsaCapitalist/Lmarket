"""
مرحله‌ی 6e: ساخت معامله فقط از طریق کارخانه (create_deal) و رفتار مالی دقیق آن.

قرمز پیش از پیاده‌سازی: Factory هنوز فقط official() دارد و ساخت bare نمی‌پذیرد؛ create_deal و
`factory_id` و رد ساخت مستقیم وجود ندارند. قرمز معتبر یعنی: استقرار کارخانه یا فراخوانی create_deal رد شود
(نبود متد/ساخت bare)، یا «call was accepted but should have been rejected» برای ساخت مستقیم، یا نبود
`config.MBR_DEAL`؛ نه خطای تنظیم تست.

رفتار مالی (تصمیم مالک، ۲۰۲۶-۱۲-۰۴):
- فراخواننده در همان گروه به آدرس کارخانه MBR_DEAL «یا بیشتر» می‌پردازد؛ کمتر رد می‌شود؛ مازاد با تراکنش داخلی
  به همان پرداخت‌کننده برمی‌گردد (کارمزد آن در CREATE_DEAL_FEE است).
- MBR_DEAL = حداقل موجودی برنامه + schema + صفحه‌ی اضافه + box. همه‌ی آن روی حساب کارخانه قفل می‌شود:
  افزایش موجودی کارخانه = افزایش min-balance کارخانه = MBR_DEAL؛ هیچ مبلغی آزاد یا گیرکرده نمی‌ماند.
- حساب خود معامله تا activate صفر است (APP_FUND را همچنان سازنده در activate می‌پردازد).
- box `deal:<app_id>` مقدارش آدرس ثبت‌کننده (۳۲ بایت) است (برای reclaim در 6f).
قدم برگشت کنترل‌شده (helpers.deploy از کارخانه بگذرد) در مرحله‌ی سبز انجام می‌شود، نه اینجا.

6g (قدم برگشت کنترل‌شده): اولین معامله‌ی دو کیف پول تازه، علاوه بر MBR_DEAL، MBR boxهای رجیستری را هم
می‌پردازد (registry.NEW_PAIR_MBR، دائمی). سه تست «پول دقیق» همین مبلغ را به انتظار خود افزوده‌اند.
"""
import pytest

import config
import helpers
import registry as rg
from helpers import ALGO, rejected

DAY = 86_400

# پیام‌های assert (کارخانه: program="Factory"؛ معامله: پیش‌فرض)
R_UNDER = "payment below MBR_DEAL"
R_RECEIVER = "payment must go to the factory"
R_SENDER = "payment must come from the caller"
R_CLOSE = "payment may not close remainder"
R_OUTSIDER = "only buyer or seller may create"
R_DIRECT = "must be created by factory"
R_SAME = "buyer and seller must differ"


@pytest.fixture
def factory():
    # کارخانه مدیر ندارد؛ استقرارکننده هیچ اختیاری بعد از ساخت ندارد
    return helpers.deploy_factory(helpers.new_actor("deployer"))


def make(factory, who, buyer, seller, **kw):
    return helpers.create_deal(factory, who, buyer.address, seller.address, 5 * ALGO, 7 * DAY, **kw)


def _fees():
    min_fee = helpers.algod_client().suggested_params().min_fee
    return min_fee + helpers.CREATE_DEAL_FEE      # پرداخت (۱ تراکنش) + فراخوانی با کارمزد ثابت


# ---------------------------------------------------------------- پایه
def test_factory_deploys_and_is_funded(factory):
    assert factory > 0, "factory was not created"
    assert helpers.balance(helpers.app_address(factory)) == helpers.FACTORY_FUND


def test_config_mbr_deal_matches_formula():
    assert hasattr(config, "MBR_DEAL"), "config.MBR_DEAL missing"
    assert config.MBR_DEAL == helpers.expected_mbr_deal(), (
        f"config.MBR_DEAL={getattr(config, 'MBR_DEAL', None)} != formula {helpers.expected_mbr_deal()}")


# ---------------------------------------------------------------- مسیر موفق و حالت
def test_create_deal_records_terms_and_creator(factory, alice, bob):
    app = make(factory, alice, bob, alice, burn=config.MIN_BURN)
    s = helpers.read_state(app)
    assert s["creator"] == alice.address, "creator must be the caller, not the factory"
    assert s["buyer"] == bob.address and s["seller"] == alice.address
    assert s["agreed"] == 5 * ALGO and s["due_secs"] == 7 * DAY and s["burn"] == config.MIN_BURN
    assert s["factory_id"] == factory, "deal must record the creating factory"
    assert helpers.app_creator(app) == helpers.app_address(factory), "app creator address must be the factory"


def test_buyer_can_create_deal(factory, alice, bob):
    app = make(factory, bob, bob, alice)
    assert helpers.read_state(app)["creator"] == bob.address


def test_deal_is_usable_after_creation(factory, alice, bob):
    app = make(factory, alice, bob, alice)
    assert helpers.balance(helpers.app_address(app)) == 0, "deal account must be empty until activate"
    helpers.activate(app, alice, config.APP_FUND)
    assert helpers.read_state(app)["activated"] == 1
    assert helpers.balance(helpers.app_address(app)) == config.APP_FUND


def test_deal_box_holds_registrant_address(factory, alice, bob):
    app = make(factory, alice, bob, alice)
    assert helpers.read_deal_box(factory, app) == helpers.address_bytes(alice.address), (
        "box deal:<app_id> must hold the 32-byte registrant address")


# ---------------------------------------------------------------- پول دقیق
def test_exact_payment_moves_exactly_mbr_deal(factory, alice, bob):
    mbr = helpers.expected_mbr_deal()
    fa = helpers.app_address(factory)
    caller0, fac0, min0 = helpers.balance(alice.address), helpers.balance(fa), helpers.min_balance(fa)
    make(factory, alice, bob, alice)
    assert caller0 - helpers.balance(alice.address) == mbr + rg.NEW_PAIR_MBR + _fees(), "caller must pay exactly MBR_DEAL, registry MBR and fees"
    assert helpers.balance(fa) - fac0 == mbr + rg.NEW_PAIR_MBR, "factory balance must grow by exactly MBR_DEAL and registry MBR"
    assert helpers.min_balance(fa) - min0 == mbr + rg.NEW_PAIR_MBR, "factory min-balance must match the payment (nothing stuck or free)"


def test_overpayment_excess_is_refunded_to_payer(factory, alice, bob):
    mbr = helpers.expected_mbr_deal()
    fa = helpers.app_address(factory)
    caller0, fac0, min0 = helpers.balance(alice.address), helpers.balance(fa), helpers.min_balance(fa)
    make(factory, alice, bob, alice, pay_amount=mbr + 3 * ALGO)
    assert caller0 - helpers.balance(alice.address) == mbr + rg.NEW_PAIR_MBR + _fees(), "excess must come back; only required MBR and fees are spent"
    assert helpers.balance(fa) - fac0 == mbr + rg.NEW_PAIR_MBR, "factory must keep exactly the required MBR"
    assert helpers.min_balance(fa) - min0 == mbr + rg.NEW_PAIR_MBR


def test_two_deals_lock_twice_mbr_deal(factory, alice, bob):
    mbr = helpers.expected_mbr_deal()
    fa = helpers.app_address(factory)
    min0 = helpers.min_balance(fa)
    a1 = make(factory, alice, bob, alice)
    a2 = make(factory, alice, bob, alice)
    assert a1 != a2
    assert helpers.min_balance(fa) - min0 == 2 * mbr + rg.NEW_PAIR_MBR      # رجیستری فقط یک‌بار
    assert helpers.read_deal_box(factory, a1) == helpers.read_deal_box(factory, a2) == helpers.address_bytes(alice.address)


# ---------------------------------------------------------------- ردها (هر رد: حالت دست‌نخورده + شاهد موفق در بالا)
def _assert_untouched(factory, who, caller0, fac0):
    assert helpers.balance(who.address) == caller0, "a rejected group must not charge the caller"
    assert helpers.balance(helpers.app_address(factory)) == fac0, "a rejected group must not change the factory balance"


@pytest.mark.parametrize("short", [1, helpers.ALGO])
def test_underpayment_is_rejected(factory, alice, bob, short):
    mbr = helpers.expected_mbr_deal()
    fa = helpers.app_address(factory)
    caller0, fac0 = helpers.balance(alice.address), helpers.balance(fa)
    with rejected(R_UNDER, program="Factory"):
        make(factory, alice, bob, alice, pay_amount=mbr - short)
    _assert_untouched(factory, alice, caller0, fac0)


def test_payment_to_wrong_receiver_is_rejected(factory, alice, bob, mallory):
    fa = helpers.app_address(factory)
    caller0, fac0 = helpers.balance(alice.address), helpers.balance(fa)
    with rejected(R_RECEIVER, program="Factory"):
        make(factory, alice, bob, alice, receiver=mallory.address)
    _assert_untouched(factory, alice, caller0, fac0)


def test_payment_from_other_account_is_rejected(factory, alice, bob, mallory):
    fa = helpers.app_address(factory)
    caller0, fac0 = helpers.balance(alice.address), helpers.balance(fa)
    with rejected(R_SENDER, program="Factory"):
        make(factory, alice, bob, alice, pay_from=mallory)
    _assert_untouched(factory, alice, caller0, fac0)


def test_payment_closing_remainder_is_rejected(factory, alice, bob, mallory):
    # پرداخت با close_remainder_to حساب فرستنده را می‌بندد؛ کارمزد گروه روی همان پرداخت جمع می‌شود (helpers.create_deal)
    fa = helpers.app_address(factory)
    fac0 = helpers.balance(fa)
    with rejected(R_CLOSE, program="Factory"):
        make(factory, alice, bob, alice, close_to=mallory.address)
    assert helpers.balance(fa) == fac0


def test_outsider_cannot_create_deal(factory, alice, bob, mallory):
    fa = helpers.app_address(factory)
    mal0, fac0 = helpers.balance(mallory.address), helpers.balance(fa)
    with rejected(R_OUTSIDER, program="Factory"):
        make(factory, mallory, bob, alice)
    _assert_untouched(factory, mallory, mal0, fac0)


def test_deal_rules_still_apply_through_factory(factory, alice):
    # قاعده‌ی قدیمی create (خریدار و فروشنده یکی نباشند) از مسیر کارخانه هم برقرار است
    with rejected(R_SAME):
        make(factory, alice, alice, alice)


def test_direct_create_is_rejected(alice, bob):
    with rejected(R_DIRECT):
        helpers.deploy_direct(alice, bob.address, alice.address, 5 * ALGO, 7 * DAY)
