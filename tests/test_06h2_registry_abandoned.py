"""
مرحله‌ی 6h2: ثبت رفتار «تسویه‌نشده» در رجیستری اعتبار (قالب: tests/registry.py، بخش EXTRA).

دو چیز تا امروز در رجیستری دیده نمی‌شد و چون کارخانه پس از استقرار تغییرناپذیر است، باید همین حالا ثبت شوند:
- اعلام paid/shipped در معامله‌ای که هرگز تسویه نشد. معامله‌ی قفل‌شده‌ی تسویه‌نشده هرگز حذف نمی‌شود، پس اعلام باید
  همان لحظه‌ی اعلام نوشته شود (declared_all_n). اعلام تأییدنشده = declared_all_n − declared_n.
- معامله‌ی هرگز قفل‌نشده‌ای که سازنده‌اش حذفش کرد: abandoned_n برای سازنده و طرفی که واریز کرده (6h3، R-31)، و abandoned_withdraw_n برای
  برداشت‌های هر طرف در همان معامله.

قواعد مالی و امنیتی:
- اعلام هیچ پولی جابه‌جا نمی‌کند و MBR کارخانه را تغییر نمی‌دهد (اندازه‌ی box ثابت است).
- هر اعلام فقط یک‌بار شمرده می‌شود؛ اعلام رد‌شده (طرف نادرست، دوباره، کارمزد یا ارجاع ناکافی) هیچ‌چیز را عوض نمی‌کند.
- فقط خود برنامه‌ی معامله می‌تواند record_declared را بزند («caller must be the deal»).
- معامله‌ی تسویه‌شده هرگز «رهاشده» شمرده نمی‌شود و معامله‌ی قفل‌شده هرگز حذف نمی‌شود؛ حذف ردشده چیزی را عوض نمی‌کند.
- هر عدد box برابر replay() روی رویدادها (اعلام‌ها، تسویه‌ها و پاک‌سازی‌ها) است.

قرمز پیش از پیاده‌سازی: فیلدهای تازه در box rep نیست (اندازه‌ی ۳۹۲ به‌جای ۴۴۰) و record_declared وجود ندارد.
overspend، خطای import یا اتصال، و «unavailable Account» قرمز معتبر نیست.
"""
import pytest
from algosdk import encoding
from algosdk.error import AlgodHTTPError

import config
import helpers
import records
import registry as rg
from codes import buyer_code, lock_app, seller_code
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 2 * ALGO
R_CALLER = "caller must be the deal"
R_PAID_TWICE = "already marked paid"
R_SHIPPED_TWICE = "already marked shipped"
R_ONLY_BUYER = "only buyer may mark paid"
R_ONLY_SELLER = "only seller may mark shipped"
R_NEEDS_LOCK = "mark paid requires lock"
R_UNSETTLED = "delete requires settlement"
R_CREATOR = "only creator may delete"
NONE = {"buyer": 0, "seller": 0}
EXTRA_KEYS = ("declared_all_n", "abandoned_created_n", "abandoned_joined_n", "abandoned_withdraw_n")


@pytest.fixture
def factory():
    return helpers.deploy_factory(helpers.new_actor("deployer"))


def rich(name):
    return helpers.new_actor(name, funded=60 * ALGO)


def make(factory, creator, buyer, seller, agreed=AGREED, burn=0):
    return helpers.create_deal(factory, creator, buyer.address, seller.address, agreed, 7 * DAY, burn=burn)


def locked_deal(factory, buyer, seller, agreed=AGREED):
    """فروشنده سازنده است؛ (app, sk_b, sk_s)."""
    app = make(factory, seller, buyer, seller, agreed)
    helpers.activate(app, seller, config.APP_FUND)
    sk_b, sk_s = lock_app(app, seller, buyer, agreed)
    return app, sk_b, sk_s


def settle(app, buyer, seller, sk_b, sk_s):
    helpers.submit_code(app, buyer, 1, seller_code(app, sk_s))
    logs = helpers.submit_code_logs(app, seller, 2, buyer_code(app, sk_b))
    [rec] = records.settled_records(logs, encoding.encode_address)
    return rec


def abandoned_deal(factory, creator, buyer, seller, withdrawals=0):
    """معامله‌ی هرگز قفل‌نشده؛ هر طرف (اگر withdrawals>0) آن‌قدر واریز و کامل برداشت می‌کند. (app)"""
    app = make(factory, creator, buyer, seller)
    helpers.activate(app, creator, config.APP_FUND)
    for _ in range(withdrawals):
        helpers.deposit(app, buyer, ALGO)
        helpers.withdraw(app, buyer, ALGO)
        helpers.deposit(app, seller, ALGO // 2)
        helpers.withdraw(app, seller, ALGO // 2)
    return app


def record(buyer, seller, creator, buyer_n=0, seller_n=0):
    """ورودی abandoned برای replay؛ در این فایل هر واریز کامل برداشت می‌شود، پس dep_n == wd_n."""
    return dict(buyer=buyer, seller=seller, creator=creator, buyer_dep_n=buyer_n, seller_dep_n=seller_n,
                buyer_wd_n=buyer_n, seller_wd_n=seller_n)


def extras(factory, who, role):
    rep = helpers.read_rep(factory, who.address)
    # 6h3: دو شمارنده‌ی «رهاشده» (ساخته‌شده و پیوسته) در این فایل به‌صورت مجموع دیده می‌شوند؛
    # تفکیک آن‌ها در tests/test_06h3_abandoned_actor.py آزموده می‌شود.
    return (rep[f"{role}.declared_all_n"],
            rep[f"{role}.abandoned_created_n"] + rep[f"{role}.abandoned_joined_n"],
            rep[f"{role}.abandoned_withdraw_n"])


def snapshot(factory):
    fa = helpers.app_address(factory)
    return helpers.balance(fa), helpers.min_balance(fa)


def assert_matches_replay(factory, deals=(), declared=(), abandoned=()):
    """هر rep box باید دقیقاً برابر جمع‌بندی مستقل رویدادها باشد (فقط کیف پول‌های نام‌برده‌شده در replay)."""
    expected_reps, _ = rg.replay(list(deals), tuple(declared), tuple(abandoned))
    assert expected_reps, "replay must name at least one wallet"
    for address, expected in expected_reps.items():
        actual = helpers.read_rep(factory, address)
        assert actual is not None, "rep box missing"
        diff = {k: (actual[k], v) for k, v in expected.items() if actual[k] != v}
        assert not diff, f"rep box differs from replay (box, replay): {diff}"


# ---------------------------------------------------------------- اعلام بدون تسویه
def test_a_declaration_is_recorded_the_moment_it_is_made(factory, alice, bob):
    app, _, _ = locked_deal(factory, bob, alice)
    assert extras(factory, bob, "buyer") == (0, 0, 0) and extras(factory, alice, "seller") == (0, 0, 0)
    helpers.mark_paid(app, bob)
    assert extras(factory, bob, "buyer") == (1, 0, 0)
    assert extras(factory, alice, "seller") == (0, 0, 0), "a buyer declaration must not touch the seller"
    helpers.mark_shipped(app, alice)
    assert extras(factory, alice, "seller") == (1, 0, 0)
    assert extras(factory, bob, "buyer") == (1, 0, 0)
    rep_b = helpers.read_rep(factory, bob.address)
    assert rep_b["buyer.declared_n"] == 0 and rep_b["buyer.settled_n"] == 0, "unconfirmed: nothing settled"
    assert_matches_replay(factory, declared=[(bob.address, "buyer"), (alice.address, "seller")])


def test_a_declaration_moves_no_money_and_changes_no_box_cost(factory, alice, bob):
    app, _, _ = locked_deal(factory, bob, alice)
    f0 = snapshot(factory)
    app_bal = helpers.balance(helpers.app_address(app))
    bob0, alice0 = helpers.balance(bob.address), helpers.balance(alice.address)
    helpers.mark_paid(app, bob)
    helpers.mark_shipped(app, alice)
    assert snapshot(factory) == f0, "factory balance and minimum balance must not change"
    assert helpers.balance(helpers.app_address(app)) == app_bal
    fee = 2 * helpers.algod_client().suggested_params().min_fee
    assert helpers.balance(bob.address) == bob0 - fee and helpers.balance(alice.address) == alice0 - fee, (
        "each declarer pays exactly the fee of two transactions and nothing else")


def test_a_second_declaration_is_rejected_and_counted_once(factory, alice, bob):
    app, _, _ = locked_deal(factory, bob, alice)
    helpers.mark_paid(app, bob)
    with rejected(R_PAID_TWICE):
        helpers.mark_paid(app, bob)
    helpers.mark_shipped(app, alice)
    with rejected(R_SHIPPED_TWICE):
        helpers.mark_shipped(app, alice)
    assert extras(factory, bob, "buyer")[0] == 1 and extras(factory, alice, "seller")[0] == 1


def test_wrong_party_or_unlocked_declarations_are_rejected_and_not_counted(factory, alice, bob, mallory):
    app = make(factory, alice, bob, alice)
    helpers.activate(app, alice, config.APP_FUND)
    with rejected(R_NEEDS_LOCK):
        helpers.mark_paid(app, bob)                                # پیش از قفل
    sk_b, sk_s = lock_app(app, alice, bob, AGREED)
    for who in (alice, mallory):
        with rejected(R_ONLY_BUYER):
            helpers.mark_paid(app, who)
    for who in (bob, mallory):
        with rejected(R_ONLY_SELLER):
            helpers.mark_shipped(app, who)
    assert extras(factory, bob, "buyer") == (0, 0, 0) and extras(factory, alice, "seller") == (0, 0, 0)
    assert helpers.read_state(app)["paid"] == 0 and helpers.read_state(app)["shipped"] == 0


@pytest.mark.parametrize("fee,refs", [(1_000, True), (2_000, False), (1_000, False)])
def test_declaration_without_enough_fee_or_references_fails_whole(factory, alice, bob, fee, refs):
    """اتمی بودن: اگر ثبت در رجیستری نشود، خود اعلام هم ثبت نمی‌شود (هیچ اعلامِ بی‌ردپا در رجیستری)."""
    app, _, _ = locked_deal(factory, bob, alice)
    with pytest.raises(AlgodHTTPError):
        helpers.declare_raw(app, bob, "mark_paid()void", fee, refs)
    assert helpers.read_state(app)["paid"] == 0
    assert extras(factory, bob, "buyer") == (0, 0, 0)
    helpers.mark_paid(app, bob)                                    # راه درست همچنان باز است
    assert extras(factory, bob, "buyer") == (1, 0, 0)


def test_only_the_deal_itself_can_call_record_declared(factory, alice, bob, mallory):
    app, _, _ = locked_deal(factory, bob, alice)
    helpers.mark_paid(app, bob)
    before = [helpers.read_rep(factory, a.address) for a in (bob, alice)]
    for who in (mallory, alice, bob):
        for role in (1, 2):
            with rejected(R_CALLER, program="Factory"):
                helpers.record_declared_direct(factory, who, app, role)
    assert [helpers.read_rep(factory, a.address) for a in (bob, alice)] == before


def test_a_foreign_app_cannot_inflate_declarations(factory, alice, bob, mallory):
    app, _, _ = locked_deal(factory, bob, alice)
    helpers.mark_paid(app, bob)
    proxy = helpers.deploy_proxy(mallory)
    helpers.proxy_call(proxy, mallory, factory, "official()byte[]", app)       # شاهد: پروکسی خودش کار می‌کند
    before = helpers.read_rep(factory, bob.address)
    with pytest.raises(AlgodHTTPError):
        helpers.proxy_call(proxy, mallory, factory, "record_declared(uint64,uint64)void", app)
    assert helpers.read_rep(factory, bob.address) == before


def test_a_confirmed_declaration_counts_in_both_fields_and_matches_replay(factory, alice, bob):
    app, sk_b, sk_s = locked_deal(factory, bob, alice)
    helpers.mark_paid(app, bob)
    helpers.mark_shipped(app, alice)
    rec = settle(app, bob, alice, sk_b, sk_s)
    assert extras(factory, bob, "buyer")[0] == 1 == helpers.read_rep(factory, bob.address)["buyer.declared_n"]
    assert extras(factory, alice, "seller")[0] == 1 == helpers.read_rep(factory, alice.address)["seller.declared_n"]
    assert_matches_replay(factory, deals=[(rec, NONE)])


def test_unconfirmed_declarations_are_the_difference_between_the_two_counters(factory):
    alice, bob = rich("alice"), rich("bob")
    app1, sk_b, sk_s = locked_deal(factory, bob, alice)
    helpers.mark_paid(app1, bob)
    helpers.mark_shipped(app1, alice)
    rec = settle(app1, bob, alice, sk_b, sk_s)
    app2, _, _ = locked_deal(factory, bob, alice)              # این یکی هرگز تسویه نمی‌شود
    helpers.mark_paid(app2, bob)
    rep = helpers.read_rep(factory, bob.address)
    assert rep["buyer.declared_all_n"] - rep["buyer.declared_n"] == 1
    assert helpers.read_rep(factory, alice.address)["seller.declared_all_n"] == 1
    assert_matches_replay(factory, deals=[(rec, NONE)], declared=[(bob.address, "buyer")])


# ---------------------------------------------------------------- معامله‌ی رهاشده
@pytest.mark.parametrize("creator_role", ["seller", "buyer"])
def test_cleanup_of_an_untouched_deal_is_recorded_for_the_creator_only(factory, alice, bob, creator_role):
    creator = alice if creator_role == "seller" else bob
    app = abandoned_deal(factory, creator, bob, alice, withdrawals=0)
    helpers.delete_app(app, creator)
    assert not helpers.app_exists(app)
    assert extras(factory, bob, "buyer") == (0, int(creator_role == "buyer"), 0)
    assert extras(factory, alice, "seller") == (0, int(creator_role == "seller"), 0)
    rep_b = helpers.read_rep(factory, bob.address)
    assert rep_b["buyer.settled_n"] == 0 and rep_b["counterparties"] == 0, "an abandoned deal is never a settled one"
    assert extras(factory, bob, "seller") == (0, 0, 0) and extras(factory, alice, "buyer") == (0, 0, 0)
    assert_matches_replay(factory, abandoned=[record(bob.address, alice.address, creator.address)])


def test_withdrawals_in_an_abandoned_deal_are_recorded_per_role(factory, alice, bob):
    app = abandoned_deal(factory, alice, bob, alice, withdrawals=2)    # هر طرف دو برداشت
    helpers.delete_app(app, alice)
    assert extras(factory, bob, "buyer") == (0, 1, 2)
    assert extras(factory, alice, "seller") == (0, 1, 2)
    assert_matches_replay(factory, abandoned=[record(bob.address, alice.address, alice.address, 2, 2)])


def test_only_the_withdrawing_side_gets_withdrawals(factory, alice, bob):
    app = make(factory, alice, bob, alice)
    helpers.activate(app, alice, config.APP_FUND)
    helpers.deposit(app, bob, ALGO)
    helpers.withdraw(app, bob, ALGO)                                   # فقط خریدار برداشت می‌کند
    helpers.delete_app(app, alice)
    assert extras(factory, bob, "buyer") == (0, 1, 1)
    assert extras(factory, alice, "seller") == (0, 1, 0), "the seller never withdrew"


def test_abandoned_deals_accumulate_across_deals_and_counterparties(factory):
    alice, bob, carol = rich("alice"), rich("bob"), rich("carol")
    app1 = abandoned_deal(factory, alice, bob, alice, withdrawals=1)
    app2 = abandoned_deal(factory, alice, bob, alice, withdrawals=2)
    app3 = abandoned_deal(factory, carol, alice, carol, withdrawals=1)   # آلیس این بار خریدار است
    for app, creator in ((app1, alice), (app2, alice), (app3, carol)):
        helpers.delete_app(app, creator)
    assert extras(factory, bob, "buyer") == (0, 2, 3)
    assert extras(factory, alice, "seller") == (0, 2, 3)
    assert extras(factory, alice, "buyer") == (0, 1, 1)
    assert extras(factory, carol, "seller") == (0, 1, 1)
    assert_matches_replay(factory, abandoned=[
        record(bob.address, alice.address, alice.address, 1, 1),
        record(bob.address, alice.address, alice.address, 2, 2),
        record(alice.address, carol.address, carol.address, 1, 1),
    ])


def test_cleanup_changes_only_the_new_fields_and_costs_the_registry_nothing(factory, alice, bob):
    app = abandoned_deal(factory, alice, bob, alice, withdrawals=1)
    before = {a.address: helpers.read_rep(factory, a.address) for a in (bob, alice)}
    helpers.delete_app(app, alice)
    for a in (bob, alice):
        after = helpers.read_rep(factory, a.address)
        changed = {k for k in after if after[k] != before[a.address][k]}
        assert changed <= {f"{r}.{k}" for r in ("buyer", "seller") for k in EXTRA_KEYS}, changed
    assert helpers.read_pair(factory, bob.address, alice.address) == {"settled_n": 0, "volume": 0}


def test_rejected_cleanups_change_nothing(factory, alice, bob, mallory):
    app = abandoned_deal(factory, alice, bob, alice, withdrawals=1)
    before = [helpers.read_rep(factory, a.address) for a in (bob, alice)]
    for who in (mallory, bob):
        with rejected(R_CREATOR):
            helpers.delete_app(app, who)
    assert [helpers.read_rep(factory, a.address) for a in (bob, alice)] == before
    assert helpers.app_exists(app)
    helpers.delete_app(app, alice)                                     # و پاک‌سازی درست هنوز یک‌بار شمرده می‌شود
    assert extras(factory, bob, "buyer") == (0, 1, 1)


def test_a_deal_with_deposits_cannot_be_cleaned_up_so_it_is_not_counted(factory, alice, bob):
    app = abandoned_deal(factory, alice, bob, alice)
    helpers.deposit(app, bob, ALGO)
    with rejected("deposits must be withdrawn first"):
        helpers.delete_app(app, alice)
    assert extras(factory, bob, "buyer") == (0, 0, 0)


def test_a_locked_deal_can_never_be_deleted_so_it_is_never_abandoned(factory, alice, bob):
    app, _, _ = locked_deal(factory, bob, alice)
    helpers.mark_paid(app, bob)
    with rejected(R_UNSETTLED):
        helpers.delete_app(app, alice)
    assert helpers.app_exists(app)
    assert extras(factory, bob, "buyer") == (1, 0, 0), "declared but not abandoned"
    assert extras(factory, alice, "seller") == (0, 0, 0)


def test_a_settled_deal_is_never_counted_as_abandoned_when_deleted(factory, alice, bob):
    app, sk_b, sk_s = locked_deal(factory, bob, alice)
    helpers.mark_paid(app, bob)
    rec = settle(app, bob, alice, sk_b, sk_s)
    helpers.delete_app(app, alice)
    assert extras(factory, bob, "buyer") == (1, 0, 0) and extras(factory, alice, "seller") == (0, 0, 0)
    assert_matches_replay(factory, deals=[(rec, NONE)])


def test_everything_together_still_matches_the_replay(factory):
    alice, bob = rich("alice"), rich("bob")
    app1, sk_b, sk_s = locked_deal(factory, bob, alice)
    helpers.mark_paid(app1, bob)
    helpers.mark_shipped(app1, alice)
    rec = settle(app1, bob, alice, sk_b, sk_s)
    app2 = abandoned_deal(factory, alice, bob, alice, withdrawals=1)
    helpers.delete_app(app2, alice)
    app3, _, _ = locked_deal(factory, bob, alice)                      # قفل‌شده و بی‌پایان
    helpers.mark_shipped(app3, alice)
    assert_matches_replay(
        factory,
        deals=[(rec, NONE)],
        declared=[(alice.address, "seller")],
        abandoned=[record(bob.address, alice.address, alice.address, 1, 1)],
    )
    rep_a = helpers.read_rep(factory, alice.address)
    assert (rep_a["seller.declared_all_n"], rep_a["seller.declared_n"], rep_a["seller.abandoned_created_n"]) == (2, 1, 1)


# ---------------------------------------------------------------- خالص (بدون زنجیره)
def test_layout_has_four_extra_counters_per_role_after_the_role_blocks():
    assert rg.EXTRA == EXTRA_KEYS
    assert rg.FIELDS[49:] == tuple(f"{r}.{k}" for r in ("buyer", "seller") for k in EXTRA_KEYS)
    assert rg.FIELDS.index("buyer.declared_all_n") == 49 and rg.FIELDS.index("seller.declared_all_n") == 53
    assert rg.REP_SIZE == 456 and rg.REP_MBR == 199_300


def test_replay_by_hand_for_unsettled_behaviour():
    reps, pairs = rg.replay(
        [], declared=[("B", "buyer"), ("B", "buyer"), ("S", "seller")],
        abandoned=[dict(buyer="B", seller="S", creator="S", buyer_dep_n=3, seller_dep_n=0, buyer_wd_n=3, seller_wd_n=0)],
    )
    assert reps["B"]["buyer.declared_all_n"] == 2 and reps["B"]["buyer.abandoned_joined_n"] == 1
    assert reps["B"]["buyer.abandoned_created_n"] == 0 and reps["B"]["buyer.abandoned_withdraw_n"] == 3
    assert reps["S"]["seller.abandoned_created_n"] == 1 and reps["S"]["seller.abandoned_joined_n"] == 0
    assert reps["S"]["seller.abandoned_withdraw_n"] == 0 and reps["S"]["seller.declared_all_n"] == 1
    assert reps["B"]["buyer.settled_n"] == 0 and pairs == {}


def test_replay_by_hand_skips_the_idle_side():
    idle = dict(buyer="B", seller="S", creator="S", buyer_dep_n=0, seller_dep_n=0, buyer_wd_n=0, seller_wd_n=0)
    reps, _ = rg.replay([], abandoned=[idle])
    assert reps["S"]["seller.abandoned_created_n"] == 1
    assert reps["B"]["buyer.abandoned_created_n"] == 0 and reps["B"]["buyer.abandoned_joined_n"] == 0
