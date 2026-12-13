"""
مرحله‌ی 6g: رجیستری اعتبار در boxهای کارخانه (قالب و معنای فیلدها: tests/registry.py).

رفتار مورد انتظار:
- create_deal علاوه بر MBR_DEAL، MBR boxهای رجیستریِ نبوده (`rep:` هر طرف، `pair:` جفت) را می‌گیرد و آن‌ها را
  همان لحظه با صفر می‌سازد. پرداخت کمتر با «payment below MBR_DEAL» رد می‌شود؛ مازاد برمی‌گردد.
- تسویه هیچ MBR تازه‌ای نمی‌خواهد؛ پس کمبود موجودی کارخانه هرگز وثیقه‌ها را گیر نمی‌اندازد.
- فقط با کد دوم، قرارداد معامله record_settled(app_id) را روی کارخانه صدا می‌زند (در همان تراکنش).
- record_settled فقط از خود برنامه‌ی همان معامله پذیرفته می‌شود («caller must be the deal»).
- هر عدد box باید برابر replay() روی EVENT:settled_v1 و EVENT:withdrawn_v1 باشد.
- boxهای رجیستری دائمی‌اند: delete و reclaim آن‌ها را تغییر نمی‌دهند.

بیرون از 6g: معامله‌های تسویه‌نشده (اعلام بدون تأیید) و برداشت در معامله‌ای که بدون قفل پاک می‌شود (6h).
تسویه‌ی دیرتر از مهلت (late_n = 1) در test_06g_late_timetravel.py است، چون زمان localnet را جلو می‌برد.

قرمز پیش از پیاده‌سازی: box رجیستری وجود ندارد، record_settled نیست و README هزینه‌ی رجیستری را ندارد.
overspend، خطای import یا اتصال قرمز معتبر نیست.
"""
import re
import time

import pytest
from algosdk import encoding

import config
import helpers
import records
import registry as rg
from codes import buyer_code, keypair, lock_app, register_keys, seller_code
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 2 * ALGO
R_UNDER = "payment below MBR_DEAL"
R_CALLER = "caller must be the deal"


@pytest.fixture
def factory():
    return helpers.deploy_factory(helpers.new_actor("deployer"))


def rich(name):
    return helpers.new_actor(name, funded=60 * ALGO)


def make(factory, creator, buyer, seller, agreed=AGREED, **kw):
    return helpers.create_deal(factory, creator, buyer.address, seller.address, agreed, 7 * DAY, **kw)


def locked_deal(factory, buyer, seller, agreed=AGREED):
    """فروشنده سازنده است؛ (app, sk_b, sk_s)."""
    app = make(factory, seller, buyer, seller, agreed)
    helpers.activate(app, seller, config.APP_FUND)
    sk_b, sk_s = lock_app(app, seller, buyer, agreed)
    return app, sk_b, sk_s


def second_code(app, seller, sk_b):
    """کد دوم (کد خریدار) و رکورد تسویه‌ی همان تراکنش."""
    logs = helpers.submit_code_logs(app, seller, 2, buyer_code(app, sk_b))
    [rec] = records.settled_records(logs, encoding.encode_address)
    return rec


def settle(app, buyer, seller, sk_b, sk_s):
    helpers.submit_code(app, buyer, 1, seller_code(app, sk_s))
    return second_code(app, seller, sk_b)


def snapshot(factory):
    fa = helpers.app_address(factory)
    return helpers.balance(fa), helpers.min_balance(fa)


def reps(factory, *actors):
    return [helpers.read_rep(factory, a.address) for a in actors]


def assert_registry_matches_logs(factory, deals):
    """boxها باید دقیقاً برابر جمع‌بندی مستقل logها باشند."""
    expected_reps, expected_pairs = rg.replay(deals)
    for address, expected in expected_reps.items():
        actual = helpers.read_rep(factory, address)
        assert actual is not None, "rep box missing"
        diff = {k: (actual[k], v) for k, v in expected.items() if actual[k] != v}
        assert not diff, f"rep box differs from log replay (box, replay): {diff}"
    for members, expected in expected_pairs.items():
        assert helpers.read_pair(factory, *sorted(members)) == expected


NO_WITHDRAWALS = {"buyer": 0, "seller": 0}


# ---------------------------------------------------------------- پول و ساخت boxها
def test_first_deal_pays_for_and_creates_empty_registry_boxes(factory, alice, bob):
    bal0, min0 = snapshot(factory)
    alice0 = helpers.balance(alice.address)
    make(factory, alice, bob, alice)
    cost = helpers.expected_mbr_deal() + rg.NEW_PAIR_MBR
    fees = helpers.algod_client().suggested_params().min_fee + helpers.CREATE_DEAL_FEE
    assert reps(factory, alice, bob) == [rg.empty_rep(), rg.empty_rep()]
    assert helpers.read_pair(factory, alice.address, bob.address) == {"settled_n": 0, "volume": 0}
    assert snapshot(factory) == (bal0 + cost, min0 + cost), "factory must lock exactly the paid MBR"
    assert alice0 - helpers.balance(alice.address) == cost + fees


def test_same_pair_pays_registry_only_once_even_with_reversed_roles(factory):
    a, b = rich("a"), rich("b")
    make(factory, a, b, a)
    bal0, min0 = snapshot(factory)
    make(factory, a, b, a)
    make(factory, a, a, b)                                  # نقش‌ها برعکس
    cost = 2 * helpers.expected_mbr_deal()
    assert snapshot(factory) == (bal0 + cost, min0 + cost)


def test_new_counterparty_pays_one_rep_and_one_pair(factory):
    a, b, c = rich("a"), rich("b"), rich("c")
    make(factory, a, b, a)
    bal0, min0 = snapshot(factory)
    make(factory, a, c, a)
    cost = helpers.expected_mbr_deal() + rg.REP_MBR + rg.PAIR_MBR
    assert snapshot(factory) == (bal0 + cost, min0 + cost)
    assert helpers.read_rep(factory, c.address) == rg.empty_rep()


@pytest.mark.parametrize("shortfall", [1, rg.NEW_PAIR_MBR])
def test_payment_without_full_registry_mbr_is_rejected(factory, alice, bob, shortfall):
    due = helpers.expected_mbr_deal() + rg.NEW_PAIR_MBR
    before, alice0 = snapshot(factory), helpers.balance(alice.address)
    with rejected(R_UNDER, program="Factory"):
        make(factory, alice, bob, alice, pay_amount=due - shortfall)
    assert snapshot(factory) == before and helpers.balance(alice.address) == alice0
    assert reps(factory, alice, bob) == [None, None]
    make(factory, alice, bob, alice, pay_amount=due)        # شاهد
    assert reps(factory, alice, bob) == [rg.empty_rep(), rg.empty_rep()]


def test_registry_overpayment_is_refunded(factory, alice, bob):
    due = helpers.expected_mbr_deal() + rg.NEW_PAIR_MBR
    bal0, min0 = snapshot(factory)
    make(factory, alice, bob, alice, pay_amount=due + 3 * ALGO)
    assert snapshot(factory) == (bal0 + due, min0 + due)


def test_settlement_never_needs_new_factory_funds(factory, alice, bob):
    app = make(factory, alice, bob, alice)
    before = snapshot(factory)
    helpers.activate(app, alice, config.APP_FUND)
    sk_b, sk_s = lock_app(app, alice, bob, AGREED)
    settle(app, bob, alice, sk_b, sk_s)
    # 6h: تسویه دو box «معامله‌ی باز» را حذف می‌کند؛ موجودی ثابت می‌ماند و فقط حداقل موجودی آزاد می‌شود
    assert snapshot(factory) == (before[0], before[1] - 2 * helpers.orr.OPEN_MBR)
    assert helpers.read_state(app)["settled"] == 1


# ---------------------------------------------------------------- چه وقت و چه چیزی ثبت می‌شود
def test_registry_does_not_change_before_the_second_code(factory, alice, bob):
    app, sk_b, sk_s = locked_deal(factory, bob, alice)
    empty = [rg.empty_rep(), rg.empty_rep()]
    assert reps(factory, bob, alice) == empty
    helpers.mark_paid(app, bob)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    declared = [dict(rg.empty_rep(), **{"buyer.declared_all_n": 1}), rg.empty_rep()]   # 6h2: اعلام همان لحظه ثبت می‌شود
    assert reps(factory, bob, alice) == declared
    assert helpers.read_pair(factory, bob.address, alice.address) == {"settled_n": 0, "volume": 0}
    rec = second_code(app, alice, sk_b)                     # شاهد
    assert_registry_matches_logs(factory, [(rec, NO_WITHDRAWALS)])


def test_delays_and_roles_are_recorded_exactly(factory, alice, bob):
    app = make(factory, alice, bob, alice, burn=config.MIN_BURN)
    helpers.activate(app, alice, config.APP_FUND + config.MIN_BURN, burn=config.MIN_BURN)
    sk_b, sk_s = register_keys(app, alice, bob)
    # همان دلیل Global.latest_timestamp: بدون وقفه‌ی پیش از اولین واریز، first_dep_at و locked_at هم‌ثانیه می‌شوند
    time.sleep(2)
    helpers.deposit(app, bob, AGREED)
    time.sleep(2)
    helpers.deposit(app, alice, AGREED)                     # آلیس قفل را کامل می‌کند
    time.sleep(2)
    helpers.mark_paid(app, bob)
    time.sleep(2)
    helpers.mark_shipped(app, alice)
    time.sleep(2)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    time.sleep(2)
    rec = second_code(app, alice, sk_b)
    assert_registry_matches_logs(factory, [(rec, NO_WITHDRAWALS)])

    b, s = reps(factory, bob, alice)
    assert b["buyer.declare_delay_sum"] == rec["paid_at"] - rec["locked_at"] > 0
    assert s["seller.declare_delay_sum"] == rec["shipped_at"] - rec["locked_at"] > 0
    assert s["seller.reply_delay_sum"] == rec["seller_code_at"] - rec["paid_at"] > 0
    assert b["buyer.reply_delay_sum"] == rec["buyer_code_at"] - rec["shipped_at"] > 0
    assert b["buyer.code_delay_sum"] == rec["buyer_code_at"] - rec["locked_at"]
    assert s["seller.code_delay_sum"] == rec["seller_code_at"] - rec["locked_at"]
    assert b["buyer.settle_time_sum"] == s["seller.settle_time_sum"] == rec["settled_at"] - rec["locked_at"] > 0
    assert b["buyer.due_sum"] == 7 * DAY and b["buyer.late_n"] == s["seller.late_n"] == 0
    assert s["seller.lock_completed_n"] == 1 and b["buyer.lock_completed_n"] == 0
    assert s["seller.lock_wait_sum"] == rec["locked_at"] - rec["first_dep_at"] > 0
    assert s["seller.own_burn"] == config.MIN_BURN and b["buyer.own_burn"] == 0
    assert b["buyer.deal_burn"] == s["seller.deal_burn"] == config.MIN_BURN
    assert all(b[f"seller.{f}"] == 0 and s[f"buyer.{f}"] == 0 for f in rg.ROLE), "roles must not mix"
    assert b["counterparties"] == s["counterparties"] == 1


def test_declaration_after_a_code_is_not_a_reply(factory, alice, bob):
    app, sk_b, sk_s = locked_deal(factory, bob, alice)
    # Global.latest_timestamp زمان آخرین بلوک ثبت‌شده است؛ بدون این وقفه، بلوک پیش از ثبت کد و بلوک ثبت کد
    # هم‌ثانیه می‌شوند و شرط «اعلام قطعاً بعد از کد» (paid_at > seller_code_at) به ساعت شبکه وابسته می‌ماند.
    time.sleep(2)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))      # کد فروشنده پیش از هر اعلام
    time.sleep(2)
    helpers.mark_paid(app, bob)
    time.sleep(2)
    rec = second_code(app, alice, sk_b)
    assert rec["paid_at"] > rec["seller_code_at"]
    assert_registry_matches_logs(factory, [(rec, NO_WITHDRAWALS)])
    b, s = reps(factory, bob, alice)
    assert b["buyer.declared_n"] == 1 and s["seller.declared_n"] == 0
    assert s["seller.reply_n"] == 0 and b["buyer.reply_n"] == 0


def test_withdrawals_before_lock_and_key_rotation_are_recorded(factory, alice, bob):
    app = make(factory, alice, bob, alice)
    helpers.activate(app, alice, config.APP_FUND)
    sk_b, _old = register_keys(app, alice, bob)
    sk_s, pk_s = keypair()
    helpers.rotate_key(app, alice, pk_s)
    helpers.deposit(app, bob, AGREED)
    logs = helpers.withdraw_logs(app, bob, AGREED)                # پیش از قفل
    helpers.deposit(app, bob, AGREED + 1 * ALGO)
    helpers.deposit(app, alice, AGREED)
    logs += helpers.withdraw_logs(app, bob, 1 * ALGO)             # مازاد، پس از قفل
    rec = settle(app, bob, alice, sk_b, sk_s)
    prelock = rg.prelock_counts(records.withdraw_records(logs))
    assert prelock == {"buyer": 1, "seller": 0}
    assert_registry_matches_logs(factory, [(rec, prelock)])
    b, s = reps(factory, bob, alice)
    assert (b["buyer.withdraw_n"], b["buyer.prelock_withdraw_n"]) == (2, 1)
    assert (s["seller.withdraw_n"], s["seller.prelock_withdraw_n"]) == (0, 0)
    assert s["seller.key_rotation_n"] == 1 and b["buyer.key_rotation_n"] == 0


def test_several_deals_accumulate_diversity_and_concentration(factory):
    alice, bob, carol = rich("alice"), rich("bob"), rich("carol")
    deals = []
    for buyer, seller, agreed in ((bob, alice, 1 * ALGO), (bob, carol, 3 * ALGO), (alice, bob, 5 * ALGO // 2)):
        app, sk_b, sk_s = locked_deal(factory, buyer, seller, agreed)
        deals.append((settle(app, buyer, seller, sk_b, sk_s), NO_WITHDRAWALS))
        time.sleep(2)
    assert_registry_matches_logs(factory, deals)
    b = helpers.read_rep(factory, bob.address)
    assert (b["buyer.settled_n"], b["buyer.volume"], b["buyer.largest"]) == (2, 4 * ALGO, 3 * ALGO)
    assert (b["seller.settled_n"], b["seller.volume"], b["seller.largest"]) == (1, 5 * ALGO // 2, 5 * ALGO // 2)
    assert b["counterparties"] == 2
    assert b["top_pair_volume"] == 7 * ALGO // 2, "top pair is the cumulative alice-bob volume, not the largest deal"
    assert b["first_settled_at"] == deals[0][0]["settled_at"] < b["last_settled_at"] == deals[2][0]["settled_at"]
    assert helpers.read_pair(factory, alice.address, bob.address) == {"settled_n": 2, "volume": 7 * ALGO // 2}


# ---------------------------------------------------------------- نمی‌شود دور زد یا جعل کرد
def test_second_code_cannot_settle_without_registry_references(factory, alice, bob):
    app, sk_b, sk_s = locked_deal(factory, bob, alice)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    before, boxes = helpers.read_state(app), reps(factory, bob, alice)
    with pytest.raises(helpers.AlgodHTTPError, match="unavailable|invalid Box reference"):
        helpers.submit_code(app, alice, 2, buyer_code(app, sk_b), registry=False)
    assert helpers.read_state(app) == before and reps(factory, bob, alice) == boxes
    rec = second_code(app, alice, sk_b)                     # شاهد
    assert_registry_matches_logs(factory, [(rec, NO_WITHDRAWALS)])


@pytest.mark.parametrize("stage", ["locked", "settled"])
def test_a_user_cannot_call_record_settled(factory, alice, bob, mallory, stage):
    app, sk_b, sk_s = locked_deal(factory, bob, alice)
    if stage == "settled":
        settle(app, bob, alice, sk_b, sk_s)
    before = reps(factory, bob, alice)
    for who in (mallory, alice, bob):
        with rejected(R_CALLER, program="Factory"):
            helpers.record_settled_direct(factory, who, app)
    assert reps(factory, bob, alice) == before and None not in before


def test_a_foreign_app_cannot_record_for_a_real_deal(factory, alice, bob, mallory):
    app, sk_b, sk_s = locked_deal(factory, bob, alice)
    rec = settle(app, bob, alice, sk_b, sk_s)
    proxy = helpers.deploy_proxy(mallory)
    helpers.proxy_call(proxy, mallory, factory, "official()byte[]", app)       # شاهد: خود پروکسی کار می‌کند
    with helpers.rejected_inner(R_CALLER):
        helpers.proxy_call(proxy, mallory, factory, helpers.RECORD_SIG, app)
    assert_registry_matches_logs(factory, [(rec, NO_WITHDRAWALS)])             # دوبار شمرده نشد


def test_delete_and_reclaim_leave_the_registry_intact(factory, alice, bob):
    bal0, min0 = snapshot(factory)
    app, sk_b, sk_s = locked_deal(factory, bob, alice)
    rec = settle(app, bob, alice, sk_b, sk_s)
    before = reps(factory, bob, alice)
    helpers.delete_app(app, alice)
    helpers.reclaim(factory, alice, app)
    assert reps(factory, bob, alice) == before
    assert_registry_matches_logs(factory, [(rec, NO_WITHDRAWALS)])
    assert snapshot(factory) == (bal0 + rg.NEW_PAIR_MBR, min0 + rg.NEW_PAIR_MBR)


# ---------------------------------------------------------------- پیام‌ها و مستندات
def test_factory_teal_keeps_registry_message():
    teal = (helpers.ROOT / config.BUILD_DIR / "Factory.approval.teal").read_text(encoding="utf-8")
    assert R_CALLER in teal, f"assert message {R_CALLER!r} missing from Factory TEAL"


def test_readme_states_registry_costs():
    readme = (helpers.ROOT / "README.md").read_text(encoding="utf-8")
    for label, amount in (("هزینه‌ی رجیستری هر کیف پول تازه", rg.REP_MBR), ("هر جفت تازه", rg.PAIR_MBR)):
        pattern = rf"{label}\s*=\s*`{amount / ALGO:.4f}`\s*ALGO"
        assert re.search(pattern, readme), f"README has no line matching registry cost {amount} microAlgo"
