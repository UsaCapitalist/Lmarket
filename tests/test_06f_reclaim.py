"""
مرحله‌ی 6f: reclaim(app_id) — بازگشت MBR_DEAL از کارخانه پس از حذف برنامه‌ی معامله.

رفتار مورد انتظار (طرح: docs/PROGRESS.md بخش ۱۰):
- فقط ثبت‌کننده (آدرس داخل box `deal:<app_id>`) و فقط وقتی برنامه‌ی معامله دیگر وجود ندارد.
- دقیقاً MBR_DEAL به ثبت‌کننده برمی‌گردد، box پاک می‌شود و حداقل موجودی کارخانه به قبل از ساخت برمی‌گردد.
- یک‌بار: تکرار با «unknown deal» رد می‌شود (box دیگر نیست).
- کارمزد (بیرونی + داخلی) را فراخواننده می‌دهد؛ از موجودی کارخانه هیچ کارمزدی خرج نمی‌شود.
6g (قدم برگشت کنترل‌شده): boxهای رجیستری دائمی‌اند و reclaim آن‌ها را برنمی‌گرداند؛ پس «حالت اولیه‌ی کارخانه»
به‌اضافه‌ی MBR رجیستریِ کیف پول‌ها و جفت‌های تازه است.

ثبت‌کننده همیشه همان سازنده‌ی معامله است (create_deal فرستنده را در هر دو جا می‌نویسد).

قرمز پیش از پیاده‌سازی: کارخانه متد reclaim ندارد؛ تست‌های موفق با خطای منطق و تست‌های رد با
«rejected for the wrong reason» قرمز می‌شوند. overspend یا خطای import قرمز معتبر نیست.
"""
import pytest

import config
import helpers
import registry as rg
from codes import buyer_code, lock_app, seller_code
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 2 * ALGO

R_UNKNOWN = "unknown deal"
R_REGISTRANT = "only registrant may reclaim"
R_EXISTS = "deal still exists"


@pytest.fixture
def factory():
    # کارخانه‌ی تازه در هر تست تا عددهای موجودی دقیق باشند
    return helpers.deploy_factory(helpers.new_actor("deployer"))


def snapshot(factory):
    fa = helpers.app_address(factory)
    return helpers.balance(fa), helpers.min_balance(fa)


def plus(snap, amount):
    """حالت کارخانه پس از افزودن MBR دائمی رجیستری."""
    return snap[0] + amount, snap[1] + amount


def make(factory, who, buyer, seller, **kw):
    return helpers.create_deal(factory, who, buyer.address, seller.address, AGREED, 7 * DAY, **kw)


def deleted_deal(factory, alice, bob):
    """معامله‌ی هرگز فعال‌نشده که سازنده‌اش (آلیس) آن را حذف کرده است."""
    app = make(factory, alice, bob, alice)
    helpers.delete_app(app, alice)
    assert not helpers.app_exists(app)
    return app


def assert_reclaim_pays_exactly(factory, who, app):
    mbr = helpers.expected_mbr_deal()
    who0 = helpers.balance(who.address)
    bal0, min0 = snapshot(factory)
    helpers.reclaim(factory, who, app)
    bal1, min1 = snapshot(factory)
    assert helpers.balance(who.address) - who0 == mbr - helpers.RECLAIM_FEE, "registrant must get exactly MBR_DEAL minus fees"
    assert bal0 - bal1 == mbr, "factory must pay out exactly MBR_DEAL and no fee"
    box_mbr = 2_500 + 400 * (len(helpers.DEAL_BOX_PREFIX) + 8 + 32)
    assert min0 - min1 == box_mbr, "reclaim must free exactly the box minimum balance"
    assert not helpers.deal_box_exists(factory, app), "deal box must be deleted"


# ---------------------------------------------------------------- مسیر موفق
def test_full_cycle_returns_factory_to_its_starting_state(factory, alice, bob):
    start = snapshot(factory)
    alice0 = helpers.balance(alice.address)
    app = deleted_deal(factory, alice, bob)
    assert helpers.deal_box_exists(factory, app), "box must survive deal deletion until reclaim"
    assert_reclaim_pays_exactly(factory, alice, app)
    assert snapshot(factory) == plus(start, rg.NEW_PAIR_MBR), "only the permanent registry MBR may remain"
    # کل هزینه‌ی چرخه‌ی ساخت، حذف و بازپس‌گیری فقط کارمزد است
    min_fee = helpers.algod_client().suggested_params().min_fee
    fees = min_fee + helpers.CREATE_DEAL_FEE + helpers.DELETE_FEE + helpers.RECLAIM_FEE
    assert alice0 - helpers.balance(alice.address) == fees + rg.NEW_PAIR_MBR


def test_buyer_registrant_gets_the_refund(factory, alice, bob):
    app = make(factory, bob, bob, alice)
    helpers.delete_app(app, bob)
    alice0 = helpers.balance(alice.address)
    assert_reclaim_pays_exactly(factory, bob, app)
    assert helpers.balance(alice.address) == alice0, "counterparty balance must not change"


def test_reclaim_after_settlement_and_delete(factory, alice, bob):
    start = snapshot(factory)
    app = make(factory, alice, bob, alice)
    helpers.activate(app, alice, config.APP_FUND)
    sk_b, sk_s = lock_app(app, alice, bob, AGREED)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))
    helpers.delete_app(app, alice)
    assert_reclaim_pays_exactly(factory, alice, app)
    assert snapshot(factory) == plus(start, rg.NEW_PAIR_MBR)


def test_reclaim_after_cleanup_of_burned_deal(factory, alice, bob):
    start = snapshot(factory)
    app = make(factory, alice, bob, alice, burn=config.MIN_BURN)
    helpers.activate(app, alice, config.APP_FUND + config.MIN_BURN, burn=config.MIN_BURN)
    helpers.delete_app(app, alice)
    assert_reclaim_pays_exactly(factory, alice, app)      # مقدار سوخته برنمی‌گردد؛ فقط MBR_DEAL
    assert snapshot(factory) == plus(start, rg.NEW_PAIR_MBR)


# ---------------------------------------------------------------- تا برنامه هست، پولی برنمی‌گردد
@pytest.mark.parametrize("stage", ["created", "activated", "locked", "settled"])
def test_reclaim_is_rejected_while_deal_exists(factory, alice, bob, stage):
    app = make(factory, alice, bob, alice)
    if stage != "created":
        helpers.activate(app, alice, config.APP_FUND)
    if stage in ("locked", "settled"):
        sk_b, sk_s = lock_app(app, alice, bob, AGREED)
    if stage == "settled":
        helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
        helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))
    before, state, alice0 = snapshot(factory), helpers.read_state(app), helpers.balance(alice.address)
    with rejected(R_EXISTS, program="Factory"):
        helpers.reclaim(factory, alice, app)
    assert snapshot(factory) == before and helpers.balance(alice.address) == alice0
    assert helpers.read_state(app) == state
    assert helpers.deal_box_exists(factory, app)
    # شاهد: همین معامله پس از رسیدن به حالت قابل‌حذف و حذف، بازپس‌گرفته می‌شود
    if stage == "locked":
        helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
        helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))
    helpers.delete_app(app, alice)
    assert_reclaim_pays_exactly(factory, alice, app)


# ---------------------------------------------------------------- فقط ثبت‌کننده، فقط یک‌بار
@pytest.mark.parametrize("who", ["counterparty", "outsider"])
def test_only_registrant_may_reclaim(factory, alice, bob, mallory, who):
    app = deleted_deal(factory, alice, bob)
    thief = bob if who == "counterparty" else mallory
    before, thief0 = snapshot(factory), helpers.balance(thief.address)
    with rejected(R_REGISTRANT, program="Factory"):
        helpers.reclaim(factory, thief, app)
    assert snapshot(factory) == before and helpers.balance(thief.address) == thief0
    assert helpers.read_deal_box(factory, app) == helpers.address_bytes(alice.address)
    assert_reclaim_pays_exactly(factory, alice, app)


def test_reclaim_cannot_be_repeated_to_take_other_deals_money(factory, alice, bob):
    first = deleted_deal(factory, alice, bob)
    second = deleted_deal(factory, alice, bob)            # پولش هنوز در کارخانه است
    assert_reclaim_pays_exactly(factory, alice, first)
    before, alice0 = snapshot(factory), helpers.balance(alice.address)
    with rejected(R_UNKNOWN, program="Factory"):
        helpers.reclaim(factory, alice, first)
    assert snapshot(factory) == before and helpers.balance(alice.address) == alice0
    assert helpers.deal_box_exists(factory, second)
    assert_reclaim_pays_exactly(factory, alice, second)


def test_reclaim_leaves_other_users_deal_untouched(factory, alice, bob, mallory):
    start = snapshot(factory)
    mine = deleted_deal(factory, alice, bob)
    other = make(factory, mallory, bob, mallory)
    assert_reclaim_pays_exactly(factory, alice, mine)
    assert helpers.read_deal_box(factory, other) == helpers.address_bytes(mallory.address)
    bal, mn = snapshot(factory)
    mbr = helpers.expected_mbr_deal()
    registry = 3 * rg.REP_MBR + 2 * rg.PAIR_MBR           # سه کیف پول، دو جفت
    assert (bal, mn) == plus(plus(start, registry), mbr), "the other deal must stay fully funded"
    helpers.delete_app(other, mallory)
    assert_reclaim_pays_exactly(factory, mallory, other)
    assert snapshot(factory) == plus(start, registry)


def test_unknown_app_id_is_rejected(factory, alice, bob):
    real = deleted_deal(factory, alice, bob)
    before = snapshot(factory)
    with rejected(R_UNKNOWN, program="Factory"):
        helpers.reclaim(factory, alice, real + 1_000_000)  # برنامه‌ای که هرگز وجود نداشته
    assert snapshot(factory) == before
    assert_reclaim_pays_exactly(factory, alice, real)


def test_deal_of_another_factory_is_rejected(factory, alice, bob):
    other_factory = helpers.deploy_factory(helpers.new_actor("deployer2"))
    foreign = deleted_deal(other_factory, alice, bob)
    mine = deleted_deal(factory, alice, bob)
    before = snapshot(factory)
    with rejected(R_UNKNOWN, program="Factory"):
        helpers.reclaim(factory, alice, foreign)
    assert snapshot(factory) == before
    assert_reclaim_pays_exactly(factory, alice, mine)
    assert_reclaim_pays_exactly(other_factory, alice, foreign)


# ---------------------------------------------------------------- کارمزد و پیام‌ها
def test_factory_never_pays_the_inner_fee(factory, alice, bob):
    app = deleted_deal(factory, alice, bob)
    before, alice0 = snapshot(factory), helpers.balance(alice.address)
    min_fee = helpers.algod_client().suggested_params().min_fee
    with rejected("fee too small", program="Factory"):
        helpers.reclaim(factory, alice, app, fee=min_fee)
    assert snapshot(factory) == before and helpers.balance(alice.address) == alice0
    assert_reclaim_pays_exactly(factory, alice, app)


def test_factory_teal_keeps_reclaim_messages():
    teal = (helpers.ROOT / config.BUILD_DIR / "Factory.approval.teal").read_text(encoding="utf-8")
    for msg in (R_UNKNOWN, R_REGISTRANT, R_EXISTS):
        assert msg in teal, f"assert message {msg!r} missing from Factory TEAL"
