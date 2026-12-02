"""
مرحله‌ی 6a: تسویه‌ی خودکار با ثبت کد دوم، و رکورد نهایی (حافظه‌ی سراسری + log).
هر رد‌شدن پیام assert مورد انتظار را می‌سنجد، یک شاهد موفق دارد، و ثابت می‌کند حالت دست‌نخورده ماند.
مبلغ‌ها با موجودی قابل‌خرج آلیس (سازنده) هماهنگ‌اند: حداقل موجودی هر قرارداد بزرگ است (حدود ۱٫۵ ALGO).
"""
import pytest
from algosdk import encoding

import config
import helpers
import records
from codes import buyer_code, locked_app_with_keys, seller_code
from helpers import ALGO, rejected

AGREED = 2 * ALGO

R_SETTLED = "already settled"
R_TWICE = "code already submitted"
R_EXCEEDS_FREE = "withdraw exceeds free balance"
R_EXCEEDS_DEP = "withdraw exceeds deposit"


def app_balance(app):
    return helpers.balance(helpers.app_address(app))


def settle_by_seller(app, alice, bob, sk_b, sk_s):
    """کد فروشنده را خریدار و سپس کد خریدار را فروشنده ثبت می‌کند (کد دوم = تسویه)."""
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))


# ---------------------------------------------------------------- یک کد کافی نیست
def test_first_code_does_not_settle_and_collateral_stays_locked(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    s = helpers.read_state(app)
    assert s["settled"] == 0 and s["settled_by"] == encoding.encode_address(bytes(32))
    assert s["buyer_dep"] == s["seller_dep"] == AGREED
    assert app_balance(app) == config.APP_FUND + 2 * AGREED
    for who in (bob, alice):                                  # وثیقه هنوز قفل است
        with rejected(R_EXCEEDS_FREE):
            helpers.withdraw(app, who, 1)
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))     # شاهد: کد دوم تسویه می‌کند
    assert helpers.read_state(app)["settled"] == 1


# ---------------------------------------------------------------- تسویه
def test_second_code_returns_all_deposits_in_the_same_transaction(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    a_before, b_before = helpers.balance(alice.address), helpers.balance(bob.address)
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))
    s = helpers.read_state(app)
    assert s["settled"] == 1 and s["buyer_dep"] == 0 and s["seller_dep"] == 0
    assert s["buyer_refund"] == s["seller_refund"] == AGREED
    assert app_balance(app) == config.APP_FUND                # فقط موجودی حساب قرارداد می‌ماند
    assert helpers.balance(bob.address) - b_before == AGREED  # خریدار چیزی نپرداخت و وثیقه‌اش را گرفت
    assert helpers.balance(alice.address) - a_before == AGREED - helpers.SUBMIT_FEE   # فراخواننده کارمزد داد


def test_excess_deposits_are_returned_too(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.deposit(app, bob, 1 * ALGO)                       # مازاد پس از قفل
    helpers.deposit(app, alice, ALGO // 2)
    b_before = helpers.balance(bob.address)
    settle_by_seller(app, alice, bob, sk_b, sk_s)
    s = helpers.read_state(app)
    assert s["buyer_refund"] == AGREED + 1 * ALGO and s["seller_refund"] == AGREED + ALGO // 2
    # باب فقط یک‌بار کارمزد ثبت کد را داد (کد فروشنده)؛ بقیه‌ی تغییر موجودی‌اش همان برگشتی است
    assert helpers.balance(bob.address) - b_before == AGREED + 1 * ALGO - helpers.SUBMIT_FEE
    assert app_balance(app) == config.APP_FUND


def test_order_of_codes_is_free_and_settled_by_is_the_last_submitter(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))         # ابتدا کد خریدار (توسط فروشنده)
    assert helpers.read_state(app)["settled"] == 0
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    s = helpers.read_state(app)
    assert s["settled"] == 1
    assert s["settled_by"] == bob.address                     # فرستنده‌ی کد دوم
    assert s["settled_at"] >= max(s["seller_code_at"], s["buyer_code_at"]) > 0


def test_settled_by_is_seller_when_seller_sends_second_code(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    settle_by_seller(app, alice, bob, sk_b, sk_s)
    assert helpers.read_state(app)["settled_by"] == alice.address


# ---------------------------------------------------------------- پس از تسویه
def test_deposit_is_closed_after_settlement(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.deposit(app, bob, 1 * ALGO)                       # شاهد: پیش از تسویه واریز آزاد است
    settle_by_seller(app, alice, bob, sk_b, sk_s)
    before = helpers.read_state(app)
    for who in (bob, alice):
        with rejected(R_SETTLED):
            helpers.deposit(app, who, 1 * ALGO)
    assert helpers.read_state(app) == before
    assert app_balance(app) == config.APP_FUND


def test_withdraw_is_impossible_after_settlement(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.deposit(app, bob, 1 * ALGO)
    helpers.withdraw(app, bob, 1 * ALGO)                      # شاهد: مازاد پیش از تسویه برداشت‌شدنی است
    settle_by_seller(app, alice, bob, sk_b, sk_s)
    for who in (bob, alice):
        # R-17: پیام پیشین «withdraw exceeds deposit» گمراه‌کننده بود؛ گارد تسویه زودتر فعال می‌شود
        with rejected("already settled"):
            helpers.withdraw(app, who, 1)
    assert app_balance(app) == config.APP_FUND


def test_codes_cannot_be_submitted_again_after_settlement(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    sig1, sig2 = seller_code(app, sk_s), buyer_code(app, sk_b)
    helpers.submit_code(app, bob, 1, sig1)
    helpers.submit_code(app, alice, 2, sig2)
    with rejected(R_TWICE):
        helpers.submit_code(app, bob, 1, sig1)
    with rejected(R_TWICE):
        helpers.submit_code(app, alice, 2, sig2)
    assert app_balance(app) == config.APP_FUND


def test_settled_contract_can_never_be_updated(alice, bob):
    # از 6b حذف پس از تسویه مجاز است (فقط سازنده)؛ به‌روزرسانی همچنان برای همه ناممکن است
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    settle_by_seller(app, alice, bob, sk_b, sk_s)
    for who in (alice, bob):
        with pytest.raises(helpers.AlgodHTTPError):
            helpers.raw_app_txn(who, "update", app)
    assert helpers.read_state(app)["settled"] == 1            # حافظه‌ی قرارداد هنوز خواندنی است


# ---------------------------------------------------------------- رکورد نهایی
def test_final_record_fields_in_global_state(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.deposit(app, bob, 1 * ALGO)
    helpers.withdraw(app, bob, 1 * ALGO)                      # یک واریز مازاد و یک برداشت برای شمارنده‌ها
    helpers.mark_paid(app, bob)
    helpers.mark_shipped(app, alice)
    settle_by_seller(app, alice, bob, sk_b, sk_s)
    s = helpers.read_state(app)
    assert s["record_version"] == 1 and s["settled"] == 1
    assert s["burn"] == 0 and s["agreed"] == AGREED
    assert 0 < s["first_dep_at"] <= s["locked_at"] <= s["seller_code_at"] <= s["settled_at"]
    assert s["buyer_dep_n"] == 2 and s["seller_dep_n"] == 1   # باب دوبار واریز کرد، آلیس یک‌بار
    assert s["buyer_wd_n"] == 1 and s["seller_wd_n"] == 0
    assert s["buyer_key_n"] == 0 and s["seller_key_n"] == 0
    assert s["paid_at"] > 0 and s["shipped_at"] > 0


def test_final_record_log_matches_state(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    logs1 = helpers.submit_code_logs(app, alice, 2, buyer_code(app, sk_b))
    recs = records.settled_records(logs1, encoding.encode_address)
    assert len(recs) == 1
    assert len([x for x in logs1 if x.startswith(records.SETTLED_PREFIX)][0]) == records.SETTLED_LEN == 345
    assert b"EVENT:settled" in logs1 and b"EVENT:code_recorded" in logs1
    rec, s = recs[0], helpers.read_state(app)
    assert rec["version"] == 1 and rec["app_id"] == app
    for k in ("buyer", "seller", "creator", "locked_by", "settled_by"):
        assert rec[k] == s[k], k
    for k in records.SETTLED_NUMBERS:
        assert rec[k] == s[k], k


def test_first_code_log_has_no_settlement_record(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    logs = helpers.submit_code_logs(app, bob, 1, seller_code(app, sk_s))
    assert not [x for x in logs if x.startswith(records.SETTLED_PREFIX)]
    assert b"EVENT:code_recorded" in logs
    logs2 = helpers.submit_code_logs(app, alice, 2, buyer_code(app, sk_b))        # شاهد
    assert [x for x in logs2 if x.startswith(records.SETTLED_PREFIX)]
