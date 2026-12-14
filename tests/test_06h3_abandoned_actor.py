"""
مرحله‌ی 6h3 (R-31، R-36): «رهاشده» دو شمارنده دارد؛ هر دو فقط هنگام پاک‌سازی معامله‌ی هرگز قفل‌نشده:
  * abandoned_created_n: کیف پولی که سازنده‌ی معامله است (همیشه)؛
  * abandoned_joined_n: طرف مقابل سازنده، فقط اگر خودش دست‌کم یک واریز موفق کرده باشد.
طرف بی‌کنش هیچ‌کدام را نمی‌گیرد (R-31). abandoned_withdraw_n برداشت‌های همان معامله را در هر حال می‌شمارد.

روال از ۲۰۲۶-۱۲-۱۳: قرارداد و تست با هم نوشته می‌شوند؛ قرمز/سبز مرحله‌ای نداریم. این فایل رفتار مالی
و مقاومت را می‌سنجد: اعداد دقیق، جداسازی نقش‌ها، رد شدن واریز نامعتبر، و بازساخت دقیق از replay.
"""
import pytest

import config
import helpers
import registry as rg
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 2 * ALGO
FIELDS = ("abandoned_created_n", "abandoned_joined_n", "abandoned_withdraw_n")


@pytest.fixture
def factory():
    return helpers.deploy_factory(helpers.new_actor("deployer"))


def rich(name):
    return helpers.new_actor(name, funded=60 * ALGO)


def make(factory, creator, buyer, seller):
    return helpers.create_deal(factory, creator, buyer.address, seller.address, AGREED, 7 * DAY)


def triple(factory, who, role):
    """(ساخته‌شده، پیوسته، برداشت) برای کیف پول در نقش داده‌شده."""
    rep = helpers.read_rep(factory, who.address)
    return tuple(rep[f"{role}.{k}"] for k in FIELDS)


def parties(creator_role, alice, bob):
    """bob خریدار و alice فروشنده است؛ خروجی: (سازنده، نقشش، طرف دیگر، نقشش)."""
    if creator_role == "buyer":
        return bob, "buyer", alice, "seller"
    return alice, "seller", bob, "buyer"


def assert_matches_replay(factory, abandoned):
    expected, _ = rg.replay([], abandoned=tuple(abandoned))
    assert expected, "replay must name at least one wallet"
    for address, exp in expected.items():
        actual = helpers.read_rep(factory, address)
        diff = {k: (actual[k], v) for k, v in exp.items() if actual[k] != v}
        assert not diff, f"rep box differs from replay (box, replay): {diff}"


# ---------------------------------------------------------------- سازنده و طرف بی‌کنش
@pytest.mark.parametrize("creator_role", ["seller", "buyer"])
def test_an_idle_counterparty_is_never_marked(factory, alice, bob, creator_role):
    creator, role, other, other_role = parties(creator_role, alice, bob)
    app = make(factory, creator, bob, alice)                     # بدون فعال‌سازی و بدون واریز
    before = helpers.read_rep(factory, other.address)
    helpers.delete_app(app, creator)
    assert not helpers.app_exists(app)
    assert triple(factory, creator, role) == (1, 0, 0), "the creator must be marked as created"
    assert triple(factory, other, other_role) == (0, 0, 0), "an idle counterparty was marked (R-31)"
    assert helpers.read_rep(factory, other.address) == before


@pytest.mark.parametrize("creator_role", ["seller", "buyer"])
def test_the_creators_deposits_do_not_mark_the_idle_side(factory, alice, bob, creator_role):
    creator, role, other, other_role = parties(creator_role, alice, bob)
    app = make(factory, creator, bob, alice)
    helpers.activate(app, creator, config.APP_FUND)
    helpers.deposit(app, creator, ALGO)
    helpers.withdraw(app, creator, ALGO)
    helpers.delete_app(app, creator)
    assert triple(factory, creator, role) == (1, 0, 1), "a creator who deposited is still only 'created'"
    assert triple(factory, other, other_role) == (0, 0, 0), "an idle counterparty was marked (R-31)"


@pytest.mark.parametrize("creator_role", ["seller", "buyer"])
def test_a_depositing_counterparty_is_joined_even_if_the_creator_never_deposited(factory, alice, bob, creator_role):
    creator, role, other, other_role = parties(creator_role, alice, bob)
    app = make(factory, creator, bob, alice)
    helpers.activate(app, creator, config.APP_FUND)
    helpers.deposit(app, other, ALGO)
    helpers.withdraw(app, other, ALGO)
    helpers.delete_app(app, creator)
    assert triple(factory, creator, role) == (1, 0, 0), "the creator is always 'created', never 'joined'"
    assert triple(factory, other, other_role) == (0, 1, 1), "a depositing counterparty must be 'joined'"


@pytest.mark.parametrize("creator_role", ["seller", "buyer"])
def test_both_parties_deposited_each_gets_its_own_counter(factory, alice, bob, creator_role):
    creator, role, other, other_role = parties(creator_role, alice, bob)
    app = make(factory, creator, bob, alice)
    helpers.activate(app, creator, config.APP_FUND)
    helpers.deposit(app, creator, ALGO)
    helpers.deposit(app, other, ALGO)
    helpers.withdraw(app, other, ALGO)
    helpers.withdraw(app, creator, ALGO)
    helpers.delete_app(app, creator)
    assert triple(factory, creator, role) == (1, 0, 1)
    assert triple(factory, other, other_role) == (0, 1, 1)


def test_a_rejected_deposit_is_not_an_action(factory, alice, bob):
    app = make(factory, alice, bob, alice)                       # فعال‌نشده: واریز رد می‌شود
    with rejected("contract not activated"):
        helpers.deposit(app, bob, ALGO)
    helpers.delete_app(app, alice)
    assert triple(factory, alice, "seller") == (1, 0, 0)
    assert triple(factory, bob, "buyer") == (0, 0, 0), "a rejected deposit must not count"


# ---------------------------------------------------------------- مقاومت در برابر تکرار
def test_repeated_create_and_delete_cannot_damage_a_victim(factory):
    attacker, victim = rich("attacker"), rich("victim")
    first = make(factory, attacker, victim, attacker)
    before = helpers.read_rep(factory, victim.address)
    victim_balance = helpers.balance(victim.address)
    helpers.delete_app(first, attacker)
    helpers.reclaim(factory, attacker, first)
    for _ in range(2):
        app = make(factory, attacker, victim, attacker)
        helpers.delete_app(app, attacker)
        helpers.reclaim(factory, attacker, app)
    assert triple(factory, attacker, "seller") == (3, 0, 0), "the attacker only marks itself"
    assert helpers.read_rep(factory, victim.address) == before, "the victim's record changed (R-31)"
    assert helpers.balance(victim.address) == victim_balance


def test_each_deal_is_judged_on_its_own(factory):
    """واریز در یک معامله نباید معامله‌ی بی‌کنش بعدی را هم به حساب همان طرف بنویسد."""
    alice, bob = rich("alice"), rich("bob")
    acted = make(factory, alice, bob, alice)
    helpers.activate(acted, alice, config.APP_FUND)
    helpers.deposit(acted, bob, ALGO)
    helpers.withdraw(acted, bob, ALGO)
    idle = make(factory, alice, bob, alice)
    helpers.delete_app(acted, alice)
    helpers.delete_app(idle, alice)
    assert triple(factory, alice, "seller") == (2, 0, 0)
    assert triple(factory, bob, "buyer") == (0, 1, 1), "only the deal with a deposit counts for the buyer"


def test_the_two_counters_match_an_independent_replay(factory, alice, bob):
    """بازساخت دقیق: هر عدد box باید همان چیزی باشد که از رویدادهای مستقل به دست می‌آید."""
    idle = make(factory, alice, bob, alice)                      # سازنده: فروشنده؛ خریدار بی‌کنش
    helpers.delete_app(idle, alice)
    joined = make(factory, alice, bob, alice)                    # خریدار واریز می‌کند
    helpers.activate(joined, alice, config.APP_FUND)
    helpers.deposit(joined, bob, ALGO)
    helpers.withdraw(joined, bob, ALGO)
    helpers.delete_app(joined, alice)
    assert_matches_replay(factory, abandoned=[
        dict(buyer=bob.address, seller=alice.address, creator=alice.address,
             buyer_dep_n=0, seller_dep_n=0, buyer_wd_n=0, seller_wd_n=0),
        dict(buyer=bob.address, seller=alice.address, creator=alice.address,
             buyer_dep_n=1, seller_dep_n=0, buyer_wd_n=1, seller_wd_n=0),
    ])
    assert triple(factory, alice, "seller") == (2, 0, 0)
    assert triple(factory, bob, "buyer") == (0, 1, 1)
