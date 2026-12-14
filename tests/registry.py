"""
مرحله‌ی 6g: قالب خالص رجیستری اعتبار و «بازسازی» آن از روی logهای قرارداد (بدون زنجیره و بدون SDK).

box هر کیف پول: نام `rep:` + آدرس خام ۳۲ بایتی؛ مقدار ۵۵ عدد ۸بایتی big-endian (۴۴۰ بایت):
  سرآیند (۵): version=1، counterparties، top_pair_volume، first_settled_at، last_settled_at
  سپس ۲۲ عدد برای نقش خریدار و همان ۲۲ عدد برای نقش فروشنده (ترتیب: ROLE)،
  و در انتها (6h2، 6h3) ۴ عدد برای خریدار و ۴ عدد برای فروشنده (ترتیب: EXTRA، شماره‌ی ۴۹ تا ۵۶).
box هر جفت: نام `pair:` + sha256(آدرس کوچک‌تر || آدرس بزرگ‌تر)؛ مقدار settled_n(8) | volume(8). جهت‌دار نیست.

replay() همان جمع‌بندی را فقط از EVENT:settled_v1 و EVENT:withdrawn_v1 می‌سازد. box خلاصه‌ی logهاست، نه
جایگزین آن‌ها: هر عدد box باید از logها به‌طور مستقل بازساختنی باشد.

معنای فیلدهای هر نقش (زمان‌ها به ثانیه، فقط معامله‌های تسویه‌شده):
  settled_n, volume, largest      تعداد، حجم (agreed) و بزرگ‌ترین معامله
  deal_burn, own_burn             سوخت معامله‌ها؛ سوختی که خود این کیف پول (سازنده) پرداخته
  declared_n, declare_delay_*     اعلام خودش (خریدار: paid، فروشنده: shipped) و فاصله‌ی آن از قفل
  code_delay_*                    فاصله‌ی ثبت کد خودش از قفل (خریدار: buyer_code_at، فروشنده: seller_code_at)
  reply_n, reply_delay_*          فقط وقتی طرف مقابل پیش از (یا هم‌زمان با) آن کد اعلام کرده: فاصله‌ی کد از اعلام او
  settle_time_*, due_sum, late_n  زمان کل از قفل تا تسویه، جمع مهلت‌ها، تعداد تسویه‌ی دیرتر از مهلت
  lock_completed_n, lock_wait_sum دفعاتی که قفل را این کیف پول کامل کرد و فاصله‌ی اولین واریز تا قفل
  key_rotation_n, withdraw_n      تعویض کلید و همه‌ی برداشت‌های خودش
  prelock_withdraw_n              برداشت‌های خودش پیش از قفل

فیلدهای افزوده‌ی 6h2 (همه‌ی معامله‌ها، نه فقط تسویه‌شده‌ها):
  declared_all_n                  هر اعلام paid/shipped این نقش در هر معامله، همان لحظه‌ی اعلام نوشته می‌شود؛
                                  اعلام تأییدنشده = declared_all_n − declared_n
  abandoned_created_n             معامله‌ی هرگز قفل‌نشده‌ای که این کیف پول سازنده‌اش بوده و حذف کرده (6h3، R-36)
  abandoned_joined_n              معامله‌ی هرگز قفل‌نشده‌ای که این کیف پول در آن واریز کرده و طرف مقابل سازنده بوده (6h3، R-31)

محدودیت صادقانه: زمان کد، زمان «ثبت» آن توسط طرف مقابل است. ثبت‌کننده می‌تواند آن را عقب بیندازد، پس
code_delay و reply_delay به‌تنهایی تقصیر امضاکننده را ثابت نمی‌کنند.
"""
import hashlib

VERSION = 1
HEADER = ("version", "counterparties", "top_pair_volume", "first_settled_at", "last_settled_at")
ROLE = (
    "settled_n", "volume", "largest", "deal_burn", "own_burn",
    "declared_n", "declare_delay_sum", "declare_delay_max",
    "code_delay_sum", "code_delay_max",
    "reply_n", "reply_delay_sum", "reply_delay_max",
    "settle_time_sum", "settle_time_max", "due_sum", "late_n",
    "lock_completed_n", "lock_wait_sum",
    "key_rotation_n", "withdraw_n", "prelock_withdraw_n",
)
EXTRA = ("declared_all_n", "abandoned_created_n", "abandoned_joined_n", "abandoned_withdraw_n")
ROLES = ("buyer", "seller")
FIELDS = (HEADER + tuple(f"{r}.{f}" for r in ROLES for f in ROLE)
          + tuple(f"{r}.{f}" for r in ROLES for f in EXTRA))
REP_SIZE = 8 * len(FIELDS)
PAIR_FIELDS = ("settled_n", "volume")
PAIR_SIZE = 8 * len(PAIR_FIELDS)
REP_PREFIX = b"rep:"
PAIR_PREFIX = b"pair:"


def box_mbr(name_len: int, size: int) -> int:
    return 2_500 + 400 * (name_len + size)


REP_MBR = box_mbr(len(REP_PREFIX) + 32, REP_SIZE)        # 199_300 µALGO (6h3)
PAIR_MBR = box_mbr(len(PAIR_PREFIX) + 32, PAIR_SIZE)     # 23_700 µALGO
NEW_PAIR_MBR = 2 * REP_MBR + PAIR_MBR                    # اولین معامله‌ی دو کیف پول تازه: 422_300


def rep_name(addr: bytes) -> bytes:
    assert len(addr) == 32
    return REP_PREFIX + addr


def pair_name(a: bytes, b: bytes) -> bytes:
    assert len(a) == len(b) == 32
    return PAIR_PREFIX + hashlib.sha256(min(a, b) + max(a, b)).digest()


def empty_rep() -> dict:
    rep = dict.fromkeys(FIELDS, 0)
    rep["version"] = VERSION
    return rep


def _decode(raw: bytes, names: tuple) -> dict:
    assert len(raw) == 8 * len(names), f"box size {len(raw)} != {8 * len(names)}"
    return {n: int.from_bytes(raw[8 * i:8 * i + 8], "big") for i, n in enumerate(names)}


def decode_rep(raw: bytes) -> dict:
    return _decode(raw, FIELDS)


def decode_pair(raw: bytes) -> dict:
    return _decode(raw, PAIR_FIELDS)


def prelock_counts(withdraw_records: list) -> dict:
    """شمار برداشت‌های پیش از قفل هر نقش از رکوردهای withdrawn_v1 یک معامله."""
    return {
        role: sum(1 for w in withdraw_records if w["who"] == tag and w["locked"] == 0)
        for role, tag in (("buyer", "B"), ("seller", "S"))
    }


def _add(rep: dict, role: str, field: str, value: int) -> None:
    rep[f"{role}.{field}"] += value


def _delay(rep: dict, role: str, name: str, value: int) -> None:
    _add(rep, role, f"{name}_sum", value)
    rep[f"{role}.{name}_max"] = max(rep[f"{role}.{name}_max"], value)


def replay(deals: list, declared: tuple = (), abandoned: tuple = ()):
    """deals: فهرست (رکورد settled_v1، خروجی prelock_counts) به ترتیب تسویه.
    declared: اعلام‌های معامله‌های تسویه‌نشده، به شکل (آدرس، "buyer"|"seller") (6h2).
    abandoned: معامله‌های هرگز قفل‌نشده‌ی حذف‌شده، به شکل dict با buyer، seller، creator، buyer_dep_n، seller_dep_n، buyer_wd_n، seller_wd_n (6h2، 6h3).
    خروجی: (آدرس ← rep، frozenset دو آدرس ← pair)."""
    reps, pairs = {}, {}
    for wallet, role in declared:
        _add(reps.setdefault(wallet, empty_rep()), role, "declared_all_n", 1)
    for rec in abandoned:
        for role in ROLES:
            rep = reps.setdefault(rec[role], empty_rep())
            if rec["creator"] == rec[role]:                                      # 6h3 (R-36)
                _add(rep, role, "abandoned_created_n", 1)
            elif rec[f"{role}_dep_n"] > 0:                                       # 6h3 (R-31): طرف بی‌کنش نشان نمی‌خورد
                _add(rep, role, "abandoned_joined_n", 1)
            _add(rep, role, "abandoned_withdraw_n", rec[f"{role}_wd_n"])
    for rec, prelock in deals:
        locked = rec["locked_at"]
        pair = pairs.setdefault(frozenset((rec["buyer"], rec["seller"])), dict.fromkeys(PAIR_FIELDS, 0))
        pair["settled_n"] += 1
        pair["volume"] += rec["agreed"]
        for role, other in (("buyer", "seller"), ("seller", "buyer")):
            wallet = rec[role]
            rep = reps.setdefault(wallet, empty_rep())
            if pair["settled_n"] == 1:
                rep["counterparties"] += 1
            rep["top_pair_volume"] = max(rep["top_pair_volume"], pair["volume"])
            rep["first_settled_at"] = rep["first_settled_at"] or rec["settled_at"]
            rep["last_settled_at"] = rec["settled_at"]

            declared = {"buyer": rec["paid_at"], "seller": rec["shipped_at"]}
            code_at = rec[f"{role}_code_at"]
            total = rec["settled_at"] - locked
            _add(rep, role, "settled_n", 1)
            _add(rep, role, "volume", rec["agreed"])
            rep[f"{role}.largest"] = max(rep[f"{role}.largest"], rec["agreed"])
            _add(rep, role, "deal_burn", rec["burn"])
            if rec["creator"] == wallet:
                _add(rep, role, "own_burn", rec["burn"])
            if declared[role]:
                _add(rep, role, "declared_all_n", 1)
                _add(rep, role, "declared_n", 1)
                _delay(rep, role, "declare_delay", declared[role] - locked)
            _delay(rep, role, "code_delay", code_at - locked)
            if declared[other] and declared[other] <= code_at:
                _add(rep, role, "reply_n", 1)
                _delay(rep, role, "reply_delay", code_at - declared[other])
            _delay(rep, role, "settle_time", total)
            _add(rep, role, "due_sum", rec["due_secs"])
            _add(rep, role, "late_n", int(total > rec["due_secs"]))
            if rec["locked_by"] == wallet:
                _add(rep, role, "lock_completed_n", 1)
                _add(rep, role, "lock_wait_sum", locked - rec["first_dep_at"])
            _add(rep, role, "key_rotation_n", rec[f"{role}_key_n"])
            _add(rep, role, "withdraw_n", rec[f"{role}_wd_n"])
            _add(rep, role, "prelock_withdraw_n", prelock[role])
    return reps, pairs
