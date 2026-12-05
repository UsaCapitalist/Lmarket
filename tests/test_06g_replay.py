"""
مرحله‌ی 6g: درستی خودِ «مرجع» (tests/registry.py) با بردارهای ثابتِ دستی؛ بدون زنجیره.

تست‌های زنجیره‌ای box را با replay() مقایسه می‌کنند، پس خود replay باید جداگانه با عدد دستی سنجیده شود.
این فایل پیش از پیاده‌سازی قرارداد هم سبز است (مرجع را می‌سنجد، نه قرارداد را).
"""
import registry as rg


def record(**changes):
    rec = dict(
        buyer="B", seller="S", creator="S", locked_by="S", agreed=100, burn=7, due_secs=3_600,
        first_dep_at=900, locked_at=1_000, paid_at=1_010, shipped_at=1_030, seller_code_at=1_025,
        buyer_code_at=1_090, settled_at=1_090, buyer_key_n=1, seller_key_n=0, buyer_wd_n=3, seller_wd_n=0,
    )
    rec.update(changes)
    return rec


NONE = {"buyer": 0, "seller": 0}


def test_layout_and_box_costs():
    assert len(rg.ROLE) == 22 and rg.REP_SIZE == 392 and rg.PAIR_SIZE == 16
    assert (rg.REP_MBR, rg.PAIR_MBR, rg.NEW_PAIR_MBR) == (173_700, 23_700, 371_100)
    assert len(set(rg.FIELDS)) == len(rg.FIELDS)
    a, b = bytes([1]) * 32, bytes([2]) * 32
    assert rg.pair_name(a, b) == rg.pair_name(b, a) and len(rg.pair_name(a, b)) == 37   # سقف نام box: ۶۴ بایت
    raw = (1).to_bytes(8, "big") + bytes(rg.REP_SIZE - 8)
    assert rg.decode_rep(raw) == rg.empty_rep()


def test_single_deal_by_hand():
    reps, pairs = rg.replay([(record(), {"buyer": 2, "seller": 0})])
    b, s = reps["B"], reps["S"]
    expected_buyer = dict(
        settled_n=1, volume=100, largest=100, deal_burn=7, own_burn=0, declared_n=1, declare_delay_sum=10,
        declare_delay_max=10, code_delay_sum=90, code_delay_max=90, reply_n=1, reply_delay_sum=60,
        reply_delay_max=60, settle_time_sum=90, settle_time_max=90, due_sum=3_600, late_n=0,
        lock_completed_n=0, lock_wait_sum=0, key_rotation_n=1, withdraw_n=3, prelock_withdraw_n=2)
    expected_seller = dict(
        settled_n=1, volume=100, largest=100, deal_burn=7, own_burn=7, declared_n=1, declare_delay_sum=30,
        declare_delay_max=30, code_delay_sum=25, code_delay_max=25, reply_n=1, reply_delay_sum=15,
        reply_delay_max=15, settle_time_sum=90, settle_time_max=90, due_sum=3_600, late_n=0,
        lock_completed_n=1, lock_wait_sum=100, key_rotation_n=0, withdraw_n=0, prelock_withdraw_n=0)
    assert {f: b[f"buyer.{f}"] for f in rg.ROLE} == expected_buyer
    assert {f: s[f"seller.{f}"] for f in rg.ROLE} == expected_seller
    assert all(b[f"seller.{f}"] == 0 and s[f"buyer.{f}"] == 0 for f in rg.ROLE)
    assert [b[f] for f in rg.HEADER] == [1, 1, 100, 1_090, 1_090]
    assert pairs[frozenset("BS")] == {"settled_n": 1, "volume": 100}


def test_late_and_code_before_declaration():
    rec = record(paid_at=1_050, shipped_at=0, seller_code_at=1_040, buyer_code_at=4_601, settled_at=4_601)
    reps, _ = rg.replay([(rec, NONE)])
    assert reps["B"]["buyer.late_n"] == reps["S"]["seller.late_n"] == 1          # 3601 > 3600
    assert reps["S"]["seller.reply_n"] == 0                                      # اعلام خریدار پس از کد بود
    assert reps["B"]["buyer.reply_n"] == 0 and reps["S"]["seller.declared_n"] == 0
    on_time, _ = rg.replay([(record(buyer_code_at=4_600, settled_at=4_600), NONE)])
    assert on_time["B"]["buyer.late_n"] == 0                                     # دقیقاً سر مهلت دیر نیست


def test_diversity_and_concentration():
    deals = [
        (record(agreed=100), NONE),
        (record(agreed=500, seller="C", creator="C", locked_by="B", settled_at=2_000), NONE),
        (record(agreed=450, buyer="S", seller="B", locked_by="B", settled_at=3_000), NONE),
    ]
    reps, pairs = rg.replay(deals)
    b = reps["B"]
    assert b["counterparties"] == 2 and b["top_pair_volume"] == 550              # B-S در دو جهت: 100 + 450
    assert b["buyer.volume"] == 600 and b["buyer.largest"] == 500 and b["seller.volume"] == 450
    assert (b["first_settled_at"], b["last_settled_at"]) == (1_090, 3_000)
    assert reps["C"]["counterparties"] == 1 and reps["C"]["top_pair_volume"] == 500
    assert pairs[frozenset("BS")] == {"settled_n": 2, "volume": 550}


def test_prelock_counts_ignore_locked_withdrawals():
    logs = [{"who": "B", "locked": 0}, {"who": "B", "locked": 1}, {"who": "S", "locked": 0}]
    assert rg.prelock_counts(logs) == {"buyer": 1, "seller": 1}
