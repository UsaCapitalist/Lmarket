"""
مرحله‌ی 6h3 (رفع R-31): «رهاشده» فقط برای کسی ثبت می‌شود که خودش در معامله کاری کرده است.

قاعده: هنگام پاک‌سازی معامله‌ی هرگز قفل‌نشده، abandoned_n هر طرف فقط وقتی یک واحد بالا می‌رود که
آن طرف سازنده‌ی معامله باشد، یا خودش دست‌کم یک واریز موفق کرده باشد (buyer_dep_n / seller_dep_n > 0).
دلیل: هر کسی می‌تواند با آدرس دیگری معامله بسازد و حذفش کند؛ طرف بی‌کنش نباید سابقه‌ی منفی بگیرد.
abandoned_withdraw_n تغییری نمی‌کند (برداشت بدون واریز ممکن نیست).

قرمز پیش از پیاده‌سازی: طرف بی‌کنش abandoned_n = 1 می‌گیرد. خطای overspend، import یا اتصال قرمز معتبر نیست.
تست‌هایی که هر دو طرف در آن‌ها کنش دارند از پیش سبزند و نگهبان رفتار درست هستند.
"""
import pytest

import config
import helpers
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 2 * ALGO
UNTOUCHED = (0, 0)          # (abandoned_n, abandoned_withdraw_n)


@pytest.fixture
def factory():
    return helpers.deploy_factory(helpers.new_actor("deployer"))


def rich(name):
    return helpers.new_actor(name, funded=60 * ALGO)


def make(factory, creator, buyer, seller):
    return helpers.create_deal(factory, creator, buyer.address, seller.address, AGREED, 7 * DAY)


def abandoned(factory, who, role):
    rep = helpers.read_rep(factory, who.address)
    return rep[f"{role}.abandoned_n"], rep[f"{role}.abandoned_withdraw_n"]


def parties(creator_role, alice, bob):
    """bob خریدار و alice فروشنده است؛ خروجی: (سازنده، نقشش، طرف دیگر، نقشش)."""
    if creator_role == "buyer":
        return bob, "buyer", alice, "seller"
    return alice, "seller", bob, "buyer"


@pytest.mark.parametrize("creator_role", ["seller", "buyer"])
def test_a_party_that_never_acted_is_not_marked(factory, alice, bob, creator_role):
    creator, role, other, other_role = parties(creator_role, alice, bob)
    app = make(factory, creator, bob, alice)          # حتی فعال‌سازی هم لازم نیست
    before = helpers.read_rep(factory, other.address)
    helpers.delete_app(app, creator)
    assert not helpers.app_exists(app)
    assert abandoned(factory, creator, role) == (1, 0), "the creator must be marked"
    assert helpers.read_rep(factory, other.address) == before, "an idle counterparty was marked (R-31)"


@pytest.mark.parametrize("creator_role", ["seller", "buyer"])
def test_the_creators_own_deposits_do_not_mark_the_idle_side(factory, alice, bob, creator_role):
    creator, role, other, other_role = parties(creator_role, alice, bob)
    app = make(factory, creator, bob, alice)
    helpers.activate(app, creator, config.APP_FUND)
    helpers.deposit(app, creator, ALGO)
    helpers.withdraw(app, creator, ALGO)
    helpers.delete_app(app, creator)
    assert abandoned(factory, creator, role) == (1, 1)
    assert abandoned(factory, other, other_role) == UNTOUCHED, "an idle counterparty was marked (R-31)"


@pytest.mark.parametrize("creator_role", ["seller", "buyer"])
def test_a_counterparty_that_deposited_is_marked_even_if_the_creator_did_not(factory, alice, bob, creator_role):
    creator, role, other, other_role = parties(creator_role, alice, bob)
    app = make(factory, creator, bob, alice)
    helpers.activate(app, creator, config.APP_FUND)
    helpers.deposit(app, other, ALGO)
    helpers.withdraw(app, other, ALGO)
    helpers.delete_app(app, creator)
    assert abandoned(factory, creator, role) == (1, 0), "the creator is always marked"
    assert abandoned(factory, other, other_role) == (1, 1), "a depositor must be marked"


def test_a_rejected_deposit_is_not_an_action(factory, alice, bob):
    app = make(factory, alice, bob, alice)
    with rejected("contract not activated"):
        helpers.deposit(app, bob, ALGO)
    helpers.delete_app(app, alice)
    assert abandoned(factory, alice, "seller") == (1, 0)
    assert abandoned(factory, bob, "buyer") == UNTOUCHED, "a rejected deposit must not count"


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
    assert abandoned(factory, attacker, "seller") == (3, 0), "the attacker only marks itself"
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
    assert abandoned(factory, alice, "seller") == (2, 0)
    assert abandoned(factory, bob, "buyer") == (1, 1), "only the deal with a deposit counts for the buyer"
