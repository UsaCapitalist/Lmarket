"""
مرحله‌ی 6h: «معامله‌ی باز» در boxهای کارخانه (قالب و تصمیم‌ها: tests/open_registry.py).

رفتار مورد انتظار (هر مورد یک قاعده‌ی مالی یا امنیتی است، نه جزئیات پیاده‌سازی):
- create_deal برای هر طرف یک box `open:<wallet><app_id>` می‌سازد و MBR آن را از پرداخت‌کننده می‌گیرد؛ هیچ
  میکرو‌الگویی در کارخانه «گیر» نمی‌کند (هر چه پرداخت شد، قفل MBR است).
- معامله تا تسویه یا پاک‌سازی باز می‌ماند: فعال‌سازی، کلید، واریز، اعلام‌ها، کد اول، و هر تلاش ناموفقِ بستن
  boxها را نمی‌بندد. معامله‌ی قفل‌شده‌ی تسویه‌نشده هرگز بسته نمی‌شود (حذف آن ممنوع است).
- با کد دوم، در همان تراکنش تسویه هر دو box بسته می‌شوند و MBR آن‌ها دقیقاً از «حداقل موجودی» کارخانه کم
  می‌شود. هر چه از کارخانه خارج شود فقط به ثبت‌کننده می‌رسد (نه به طرف دیگر، نه به فراخواننده، نه سوخت).
- پاک‌سازی 6c (delete معامله‌ی هرگز قفل‌نشده و بدون واریزی) هم دو box را می‌بندد؛ حذف ردشده چیزی را نمی‌بندد.
- boxهای معامله‌های دیگر (همان جفت یا کیف پول دیگر) هرگز تغییر نمی‌کنند؛ شمارش فقط از روی نام boxهاست.
- معامله‌ی رهاشده آمار «تسویه‌شده»ی رجیستری (rep/pair) را تغییر نمی‌دهد؛ فقط فیلدهای تازه‌ی 6h
  (open_registry.OPEN_STAGE_FIELDS) می‌توانند عوض شوند.
- در هر مسیرِ بستن (تسویه، پاک‌سازی، delete، reclaim) پول پایدار است: فقط MBR دائمی رجیستری در کارخانه می‌ماند.

قرمز معتبر پیش از پیاده‌سازی: box باز پس از create_deal وجود ندارد («open box missing»/assert مقایسه‌ی None).
overspend، خطای import یا اتصال، و «unavailable Account» قرمز معتبر نیست.
محافظ‌ها (پیش از پیاده‌سازی هم سبز، تا پس از آن سبز بمانند): تست‌های «nothing stranded»، «every closing path»،
و تست‌های خالص.

تست‌ها فقط از helpers می‌خوانند. تغییرِ لازم در helpers برای 6h (قدم برگشت کنترل‌شده، با مالک پیاده‌ساز):
ارجاع boxهای باز (و در صورت نیاز rep/pair) در `_registry_refs` و `delete_app`، و MBR باز در `expected_mbr_deal`.
"""
import pytest

import config
import helpers
import open_registry as orr
import registry as rg
from codes import buyer_code, keypair, lock_app, message_for, register_keys, seller_code, sign
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 2 * ALGO
R_CALLER = "caller must be the deal"
R_CREATOR = "only creator may delete"
R_DEPOSITS = "deposits must be withdrawn first"
R_UNSETTLED = "delete requires settlement"
R_STILL = "deal still exists"
R_REGISTRANT = "only registrant may reclaim"
R_SIGNATURE = "invalid signature"


@pytest.fixture
def factory():
    return helpers.deploy_factory(helpers.new_actor("deployer"))


def rich(name):
    return helpers.new_actor(name, funded=60 * ALGO)


def make(factory, creator, buyer, seller, agreed=AGREED, burn=0):
    return helpers.create_deal(factory, creator, buyer.address, seller.address, agreed, 7 * DAY, burn=burn)


def lock_existing(app, creator, buyer, seller, agreed=AGREED):
    helpers.activate(app, creator, config.APP_FUND)
    return lock_app(app, seller, buyer, agreed)            # (sk_b, sk_s)


def locked_deal(factory, buyer, seller, agreed=AGREED, creator=None):
    app = make(factory, creator or seller, buyer, seller, agreed)
    sk_b, sk_s = lock_existing(app, creator or seller, buyer, seller, agreed)
    return app, sk_b, sk_s


def second_code(app, seller, sk_b):
    helpers.submit_code_logs(app, seller, 2, buyer_code(app, sk_b))


def settle(app, buyer, seller, sk_b, sk_s):
    helpers.submit_code(app, buyer, 1, seller_code(app, sk_s))
    second_code(app, seller, sk_b)


def snapshot(factory):
    fa = helpers.app_address(factory)
    return helpers.balance(fa), helpers.min_balance(fa)


def app_balance(app):
    return helpers.balance(helpers.app_address(app))


def assert_open(factory, app, buyer, seller):
    assert helpers.read_open(factory, buyer.address, app) == orr.expected(app, orr.ROLE_BUYER), "open box missing (buyer)"
    assert helpers.read_open(factory, seller.address, app) == orr.expected(app, orr.ROLE_SELLER), "open box missing (seller)"
    assert app in helpers.open_deals(factory, buyer.address)
    assert app in helpers.open_deals(factory, seller.address)


def assert_closed(factory, app, buyer, seller):
    assert helpers.read_open(factory, buyer.address, app) is None, "buyer open box still present"
    assert helpers.read_open(factory, seller.address, app) is None, "seller open box still present"
    assert app not in helpers.open_deals(factory, buyer.address)
    assert app not in helpers.open_deals(factory, seller.address)


def rep_without_stage_fields(factory, wallet):
    rep = helpers.read_rep(factory, wallet.address)
    return None if rep is None else {k: v for k, v in rep.items() if k not in orr.OPEN_STAGE_FIELDS}


# ---------------------------------------------------------------- ساخت
@pytest.mark.parametrize("creator_role", ["seller", "buyer"])
def test_create_deal_opens_exactly_one_box_per_party(factory, alice, bob, creator_role):
    creator = alice if creator_role == "seller" else bob
    app = make(factory, creator, bob, alice)
    assert_open(factory, app, bob, alice)
    assert helpers.open_deals(factory, bob.address) == [app]
    assert helpers.open_deals(factory, alice.address) == [app]
    names = [n for n in helpers.list_box_names(factory) if n.startswith(orr.OPEN_PREFIX)]
    assert sorted(names) == sorted([helpers.open_box_name(bob.address, app), helpers.open_box_name(alice.address, app)])


def test_open_boxes_are_paid_for_and_nothing_is_stranded(factory, alice, bob):
    bal0, min0 = snapshot(factory)
    app = make(factory, alice, bob, alice)
    bal1, min1 = snapshot(factory)
    assert bal1 - bal0 == min1 - min0 > 0, "every paid microalgo must be locked as minimum balance"
    assert_open(factory, app, bob, alice)


# ---------------------------------------------------------------- تا تسویه باز می‌ماند
def test_open_boxes_survive_every_step_before_the_second_code(factory, alice, bob):
    app = make(factory, alice, bob, alice)
    assert_open(factory, app, bob, alice)
    helpers.activate(app, alice, config.APP_FUND)
    assert_open(factory, app, bob, alice)
    sk_b, sk_s = register_keys(app, alice, bob)
    assert_open(factory, app, bob, alice)
    helpers.deposit(app, bob, AGREED)                        # واریز یک‌طرفه هنوز قفل نیست
    assert_open(factory, app, bob, alice)
    helpers.deposit(app, alice, AGREED)
    assert helpers.read_state(app)["locked"] == 1
    assert_open(factory, app, bob, alice)
    helpers.mark_paid(app, bob)
    assert_open(factory, app, bob, alice)
    helpers.mark_shipped(app, alice)
    assert_open(factory, app, bob, alice)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    assert helpers.read_state(app)["settled"] == 0
    assert_open(factory, app, bob, alice)


def test_a_forged_second_code_changes_nothing(factory, alice, bob):
    app, sk_b, sk_s = locked_deal(factory, bob, alice)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    state, snap = helpers.read_state(app), snapshot(factory)
    sk_wrong, _ = keypair()
    for forged in (bytes(64), sign(sk_wrong, message_for(app, 2))):
        with rejected(R_SIGNATURE):
            helpers.submit_code(app, alice, 2, forged)
    assert helpers.read_state(app) == state and snapshot(factory) == snap
    assert app_balance(app) == config.APP_FUND + 2 * AGREED, "collateral must stay locked"
    assert_open(factory, app, bob, alice)
    second_code(app, alice, sk_b)                            # شاهد: کد درست تسویه می‌کند
    assert_closed(factory, app, bob, alice)


def test_a_second_code_without_references_leaves_the_deal_fully_open(factory, alice, bob):
    app, sk_b, sk_s = locked_deal(factory, bob, alice)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    state, snap = helpers.read_state(app), snapshot(factory)
    with pytest.raises(helpers.AlgodHTTPError, match="unavailable|invalid Box reference"):
        helpers.submit_code(app, alice, 2, buyer_code(app, sk_b), registry=False)
    assert helpers.read_state(app) == state and snapshot(factory) == snap
    assert app_balance(app) == config.APP_FUND + 2 * AGREED
    assert_open(factory, app, bob, alice)
    second_code(app, alice, sk_b)                            # شاهد
    assert_closed(factory, app, bob, alice)


# ---------------------------------------------------------------- تسویه
@pytest.mark.parametrize("creator_role", ["seller", "buyer"])
def test_settlement_closes_both_boxes_and_pays_any_refund_only_to_the_registrant(factory, alice, bob, creator_role):
    seller, buyer = alice, bob
    creator = seller if creator_role == "seller" else buyer
    other = buyer if creator is seller else seller
    app, sk_b, sk_s = locked_deal(factory, buyer, seller, creator=creator)
    helpers.submit_code(app, buyer, 1, seller_code(app, sk_s))
    assert_open(factory, app, buyer, seller)

    (f_bal0, f_min0), c0, o0 = snapshot(factory), helpers.balance(creator.address), helpers.balance(other.address)
    second_code(app, seller, sk_b)                           # فروشنده کد دوم (کد خریدار) را ثبت می‌کند
    (f_bal1, f_min1), c1, o1 = snapshot(factory), helpers.balance(creator.address), helpers.balance(other.address)

    assert_closed(factory, app, buyer, seller)
    assert f_min0 - f_min1 == 2 * orr.OPEN_MBR, "settlement must release exactly the two open boxes' minimum balance"
    refund = f_bal0 - f_bal1
    assert refund in (0, 2 * orr.OPEN_MBR), "factory may refund the open MBR in full now or keep it for reclaim, nothing else"
    # وثیقه‌ی خود هر طرف برمی‌گردد؛ فروشنده کارمزد ثبت کد را می‌دهد
    def fee_paid(who):                                      # فقط فروشنده کد دوم را می‌فرستد و کارمزد آن را می‌دهد
        return helpers.SUBMIT_FEE if who.address == seller.address else 0

    assert o1 - o0 == AGREED - fee_paid(other), "the non-registrant must receive exactly his collateral and no registry refund"
    assert c1 - c0 == AGREED - fee_paid(creator) + refund, "everything the factory releases goes to the registrant"


def test_settlement_does_not_touch_other_deals_of_the_same_pair(factory):
    a, b = rich("a"), rich("b")
    app1, sk_b1, sk_s1 = locked_deal(factory, b, a)
    app2 = make(factory, a, b, a)
    app3 = make(factory, b, b, a)                            # همان جفت، سازنده‌ی دیگر
    assert helpers.open_deals(factory, a.address) == sorted([app1, app2, app3])
    values = {app: [helpers.read_open(factory, w.address, app) for w in (b, a)] for app in (app2, app3)}
    settle(app1, b, a, sk_b1, sk_s1)
    assert_closed(factory, app1, b, a)
    for app in (app2, app3):
        assert [helpers.read_open(factory, w.address, app) for w in (b, a)] == values[app], "unrelated deal changed"
    assert helpers.open_deals(factory, a.address) == sorted([app2, app3])
    assert helpers.open_deals(factory, b.address) == sorted([app2, app3])


def test_rich_deal_with_burn_withdrawals_and_key_rotation_closes_cleanly(factory, alice, bob):
    burn = config.MIN_BURN
    app = helpers.create_deal(factory, alice, bob.address, alice.address, AGREED, 7 * DAY, burn=burn)
    helpers.activate(app, alice, config.APP_FUND + burn, burn=burn)
    sk_b, pk_b = keypair()
    sk_s, pk_s = keypair()
    helpers.register_key(app, bob, pk_b)
    helpers.register_key(app, alice, pk_s)
    helpers.deposit(app, bob, AGREED)
    helpers.withdraw(app, bob, AGREED)                       # برداشت پیش از قفل
    sk_b, pk_b = keypair()
    helpers.rotate_key(app, bob, pk_b)                       # تعویض کلید پیش از قفل
    helpers.deposit(app, bob, AGREED)
    helpers.deposit(app, alice, AGREED)
    assert helpers.read_state(app)["locked"] == 1
    assert_open(factory, app, bob, alice)
    settle(app, bob, alice, sk_b, sk_s)
    assert_closed(factory, app, bob, alice)
    rep = helpers.read_rep(factory, bob.address)
    assert rep["buyer.prelock_withdraw_n"] == 1 and rep["buyer.key_rotation_n"] == 1 and rep["buyer.settled_n"] == 1


# ---------------------------------------------------------------- شمارش و جدایی
def test_open_lists_are_per_wallet_and_follow_the_deal_through_settlement_and_cleanup(factory):
    a, b, c = rich("a"), rich("b"), rich("c")
    app1 = make(factory, a, b, a)                            # b خریدار، a فروشنده
    app2 = make(factory, a, c, a)                            # c خریدار، a فروشنده
    app3 = make(factory, c, a, c)                            # a خریدار، c فروشنده
    assert helpers.open_deals(factory, a.address) == sorted([app1, app2, app3])
    assert helpers.open_deals(factory, b.address) == [app1]
    assert helpers.open_deals(factory, c.address) == sorted([app2, app3])

    sk_b, sk_s = lock_existing(app1, a, b, a)
    settle(app1, b, a, sk_b, sk_s)
    assert helpers.open_deals(factory, a.address) == sorted([app2, app3])
    assert helpers.open_deals(factory, b.address) == []
    assert helpers.open_deals(factory, c.address) == sorted([app2, app3])

    helpers.delete_app(app2, a)                              # پاک‌سازی 6c: هرگز فعال نشده
    assert helpers.open_deals(factory, a.address) == [app3]
    assert helpers.open_deals(factory, c.address) == [app3]
    assert_open(factory, app3, a, c)


# ---------------------------------------------------------------- پاک‌سازی 6c
def cleanup_setup(factory, alice, bob, state):
    burn = config.MIN_BURN if state == "burn" else 0
    app = make(factory, alice, bob, alice, burn=burn)        # مقدار سوخت هنگام ساخت تعیین می‌شود
    if state in ("activated", "burn", "withdrawn"):
        helpers.activate(app, alice, config.APP_FUND + burn, burn=burn)
    if state == "withdrawn":
        helpers.deposit(app, bob, ALGO)
        helpers.deposit(app, alice, ALGO // 2)
        helpers.withdraw(app, bob, ALGO)
        helpers.withdraw(app, alice, ALGO // 2)
    return app


@pytest.mark.parametrize("state", ["unactivated", "activated", "withdrawn"])
def test_cleanup_closes_both_boxes_and_pays_the_creator_only(factory, alice, bob, state):
    app = cleanup_setup(factory, alice, bob, state)
    assert_open(factory, app, bob, alice)
    held = app_balance(app)
    (f_bal0, f_min0), a0, b0 = snapshot(factory), helpers.balance(alice.address), helpers.balance(bob.address)
    helpers.delete_app(app, alice)
    (f_bal1, f_min1), a1, b1 = snapshot(factory), helpers.balance(alice.address), helpers.balance(bob.address)

    assert not helpers.app_exists(app)
    assert_closed(factory, app, bob, alice)
    # حذف برنامه، MBR خود برنامه را هم روی کارخانه (سازنده‌ی آن) آزاد می‌کند؛ فقط box معامله تا reclaim می‌ماند
    deal_box_mbr = orr.box_mbr(len(helpers.DEAL_BOX_PREFIX) + 8, 32)
    assert f_min0 - f_min1 == helpers.expected_mbr_deal() - deal_box_mbr
    refund = f_bal0 - f_bal1
    assert refund in (0, 2 * orr.OPEN_MBR)
    assert a1 - a0 == held - helpers.DELETE_FEE + refund, "creator gets the deal balance plus any registry refund"
    assert b1 == b0, "the counterparty must receive nothing from a clean-up"


def test_cleanup_with_burn_closes_boxes_and_burn_stays_burnt(factory, alice, bob):
    app = cleanup_setup(factory, alice, bob, "burn")
    assert_open(factory, app, bob, alice)
    held = app_balance(app)
    assert held == config.APP_FUND, "burn must already be gone"
    (f_bal0, _), a0 = snapshot(factory), helpers.balance(alice.address)
    helpers.delete_app(app, alice)
    (f_bal1, _), a1 = snapshot(factory), helpers.balance(alice.address)
    assert_closed(factory, app, bob, alice)
    assert a1 - a0 == held - helpers.DELETE_FEE + (f_bal0 - f_bal1)


def test_rejected_cleanup_closes_nothing_and_the_deal_can_still_finish(factory, alice, bob, mallory):
    app = cleanup_setup(factory, alice, bob, "activated")
    state, snap = helpers.read_state(app), snapshot(factory)
    for who in (bob, mallory):
        with rejected(R_CREATOR):
            helpers.delete_app(app, who)
        assert helpers.read_state(app) == state and snapshot(factory) == snap
        assert_open(factory, app, bob, alice)
    helpers.deposit(app, bob, ALGO)
    state = helpers.read_state(app)
    with rejected(R_DEPOSITS):
        helpers.delete_app(app, alice)
    assert helpers.read_state(app) == state and snapshot(factory) == snap
    assert_open(factory, app, bob, alice)
    helpers.withdraw(app, bob, ALGO)                         # شاهد: پس از برداشت، پاک‌سازی مجاز و باکس‌ها بسته
    helpers.delete_app(app, alice)
    assert_closed(factory, app, bob, alice)


def test_a_locked_unsettled_deal_stays_open_whatever_anyone_tries(factory, alice, bob, mallory):
    app, sk_b, sk_s = locked_deal(factory, bob, alice)
    helpers.mark_paid(app, bob)
    helpers.mark_shipped(app, alice)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))   # اعلام‌ها و یک کد هست، تسویه نه
    state, snap = helpers.read_state(app), snapshot(factory)
    funds = app_balance(app)
    for who, reason in ((alice, R_UNSETTLED), (bob, R_CREATOR), (mallory, R_CREATOR)):
        with rejected(reason):
            helpers.delete_app(app, who)
        assert_open(factory, app, bob, alice)
    for who in (alice, bob, mallory):
        with rejected(R_CALLER, program="Factory"):
            helpers.record_settled_direct(factory, who, app)
        assert_open(factory, app, bob, alice)
    for who, reason in ((alice, R_STILL), (mallory, R_REGISTRANT)):
        with rejected(reason, program="Factory"):
            helpers.reclaim(factory, who, app)
        assert_open(factory, app, bob, alice)
    assert helpers.read_state(app) == state and snapshot(factory) == snap and app_balance(app) == funds
    second_code(app, alice, sk_b)                            # شاهد: همان معامله هنوز قابل تسویه است
    assert_closed(factory, app, bob, alice)


# ---------------------------------------------------------------- جعل و حمله به کارخانه
def test_nobody_can_close_open_boxes_by_calling_the_factory(factory, alice, bob, mallory):
    app = make(factory, alice, bob, alice)
    snap = snapshot(factory)
    for who in (mallory, alice, bob):
        with rejected(R_CALLER, program="Factory"):
            helpers.record_settled_direct(factory, who, app)
    proxy = helpers.deploy_proxy(mallory)
    helpers.proxy_call(proxy, mallory, factory, "official()byte[]", app)       # شاهد: پروکسی خودش کار می‌کند
    with helpers.rejected_inner(R_CALLER):
        helpers.proxy_call(proxy, mallory, factory, helpers.RECORD_SIG, app)
    assert snapshot(factory) == snap
    assert_open(factory, app, bob, alice)


def test_reclaim_of_a_live_deal_closes_nothing(factory, alice, bob, mallory):
    app = make(factory, alice, bob, alice)
    snap = snapshot(factory)
    with rejected(R_STILL, program="Factory"):
        helpers.reclaim(factory, alice, app)
    with rejected(R_REGISTRANT, program="Factory"):
        helpers.reclaim(factory, mallory, app)
    assert snapshot(factory) == snap and helpers.deal_box_exists(factory, app)
    assert_open(factory, app, bob, alice)


# ---------------------------------------------------------------- بستن، پول و اعتبار
@pytest.mark.parametrize("path", ["settled", "unactivated", "activated", "withdrawn"])
def test_every_closing_path_returns_all_but_the_permanent_registry(factory, alice, bob, path):
    bal0, min0 = snapshot(factory)
    if path == "settled":
        app, sk_b, sk_s = locked_deal(factory, bob, alice)
        settle(app, bob, alice, sk_b, sk_s)
    else:
        app = cleanup_setup(factory, alice, bob, path)
    helpers.delete_app(app, alice)
    helpers.reclaim(factory, alice, app)
    assert_closed(factory, app, bob, alice)
    assert not helpers.deal_box_exists(factory, app)
    bal1, min1 = snapshot(factory)
    assert (bal1 - bal0, min1 - min0) == (rg.NEW_PAIR_MBR, rg.NEW_PAIR_MBR), "only the permanent registry may stay locked"


def test_an_abandoned_deal_is_never_counted_as_a_settled_one(factory):
    a, b = rich("a"), rich("b")
    app1, sk_b, sk_s = locked_deal(factory, b, a)
    settle(app1, b, a, sk_b, sk_s)
    pair0 = helpers.read_pair(factory, a.address, b.address)
    reps0 = [rep_without_stage_fields(factory, w) for w in (a, b)]
    assert pair0 == {"settled_n": 1, "volume": AGREED}

    # عمداً بدون واریز/برداشت: اینکه برداشتِ معامله‌ی رهاشده در کدام فیلد ثبت شود تصمیم مالک است (open_registry.py)
    app2 = make(factory, a, b, a)
    helpers.activate(app2, a, config.APP_FUND)
    helpers.delete_app(app2, a)
    assert_closed(factory, app2, b, a)
    assert helpers.read_pair(factory, a.address, b.address) == pair0
    assert [rep_without_stage_fields(factory, w) for w in (a, b)] == reps0, "abandoned deal altered settled statistics"


def test_a_cleaned_up_pair_can_open_a_fresh_deal_with_a_new_name(factory, alice, bob):
    old = make(factory, alice, bob, alice)
    helpers.delete_app(old, alice)
    helpers.reclaim(factory, alice, old)
    new = make(factory, alice, bob, alice)
    assert new != old
    assert helpers.open_deals(factory, alice.address) == [new] == helpers.open_deals(factory, bob.address)
    assert_open(factory, new, bob, alice)
    assert_closed(factory, old, bob, alice)


# ---------------------------------------------------------------- قالب خالص (بدون زنجیره)
def test_open_name_has_a_fixed_layout_and_roundtrips():
    addr = bytes(range(32))
    name = orr.open_name(addr, 0x0102030405060708)
    assert name == b"open:" + addr + bytes([1, 2, 3, 4, 5, 6, 7, 8]) and len(name) == orr.NAME_LEN == 45
    assert orr.parse_name(name) == (addr, 0x0102030405060708)


def test_open_mbr_follows_the_algod_box_formula():
    assert orr.SIZE == 24 and orr.OPEN_MBR == 2_500 + 400 * (45 + 24) == 30_100


def test_listing_by_name_ignores_other_prefixes_wallets_and_lookalike_lengths():
    x, y = bytes([1]) * 32, bytes([2]) * 32
    names = [
        orr.open_name(x, 30), orr.open_name(x, 7), orr.open_name(y, 7),
        b"rep:" + x, b"pair:" + x, b"deal:" + (7).to_bytes(8, "big"),
        orr.open_name(x, 99)[:-1],                           # کوتاه‌شده
        orr.open_name(x, 99) + b"\x00",                      # بلندشده
        b"open_" + x + (50).to_bytes(8, "big"),              # پیشوند شبیه
    ]
    assert orr.open_ids(names, x) == [7, 30]
    assert orr.open_ids(names, y) == [7]
    assert orr.open_ids(names, bytes(32)) == []


def test_expected_value_decodes_and_rejects_wrong_sizes():
    raw = b"".join(v.to_bytes(8, "big") for v in (orr.VERSION, 12, orr.ROLE_SELLER))
    assert orr.decode(raw) == orr.expected(12, orr.ROLE_SELLER)
    with pytest.raises(AssertionError):
        orr.decode(raw[:-1])
