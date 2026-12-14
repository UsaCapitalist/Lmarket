"""
مرحله‌ی 6i (R-35): مهلت قفل به انتخاب سازنده. این فایل بخش «بدون زمان‌سفر» را می‌سنجد؛ رد شدن واریز و ثبت کلید
پس از مهلت (که زمان localnet را جلو می‌برد) در test_06i_lock_deadline_timetravel.py است و در اجرای عادی نمی‌آید.

رفتار قبلی: قرارداد مهلت قفل نداشت؛ طرفی که فقط واریز کرده بود می‌توانست ماه‌ها بعد با ثبت کلیدش (یا واریز آخر)
معامله را با شرایط قدیمی قفل کند (R-35).
رفتار جدید: create یک آرگومان تازه‌ی lock_secs می‌گیرد (آخرین آرگومان، هم‌بازه‌ی due_secs: MIN_DUE_SECS تا
MAX_DUE_SECS) و lock_by = created_at + lock_secs در حافظه می‌ماند. پس از lock_by قراردادِ هنوز قفل‌نشده قفل نمی‌شود.
دلیل تغییر انتظار: امضای create/create_deal و MBR_DEAL (یک uint بیشتر) عوض شده؛ پیش‌فرض helperها
(lock_secs = MAX_DUE_SECS) رفتار همه‌ی تست‌های پیشین را بدون تغییر نگه می‌دارد.

روال از ۲۰۲۶-۱۲-۱۳: قرارداد و تست با هم نوشته شده‌اند. این تست‌ها هنوز با لاگ localnet مالک تأیید نشده‌اند.
"""
import pathlib
import re

import pytest

import config
import helpers
from codes import keypair, lock_app, register_keys
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 2 * ALGO
R_LOW = "lock_secs below minimum"
R_HIGH = "lock_secs above maximum"
CONTRACT = pathlib.Path(__file__).resolve().parent.parent / config.CONTRACT_FILE


def make(alice, bob, lock_secs, due=7 * DAY):
    """آلیس فروشنده و سازنده، باب خریدار."""
    return helpers.deploy(alice, bob.address, alice.address, AGREED, due, lock_secs=lock_secs)


# ---------------------------------------------------------------- lock_by در حافظه
@pytest.mark.parametrize("lock_secs", [config.MIN_DUE_SECS, 3 * DAY, config.MAX_DUE_SECS])
def test_lock_by_is_created_at_plus_lock_secs(alice, bob, lock_secs):
    app = make(alice, bob, lock_secs)
    s = helpers.read_state(app)
    assert s["lock_by"] == s["created_at"] + lock_secs, "lock_by must equal created_at + lock_secs"
    assert s["lock_by"] > s["created_at"] > 0


def test_lock_by_never_changes_through_the_whole_flow(alice, bob):
    app = make(alice, bob, 3 * DAY)
    lock_by = helpers.read_state(app)["lock_by"]
    helpers.activate(app, alice, config.APP_FUND)
    assert helpers.read_state(app)["lock_by"] == lock_by, "activate changed lock_by"
    sk_b, sk_s = register_keys(app, alice, bob)
    helpers.deposit(app, bob, AGREED + ALGO)                       # مازاد؛ پس از قفل قابل برداشت است
    assert helpers.read_state(app)["lock_by"] == lock_by, "deposit changed lock_by"
    helpers.deposit(app, alice, AGREED)
    s = helpers.read_state(app)
    assert s["locked"] == 1 and s["lock_by"] == lock_by, "locking changed lock_by"
    helpers.withdraw(app, bob, ALGO)                               # برداشت مازاد پس از قفل
    assert helpers.read_state(app)["lock_by"] == lock_by, "withdraw changed lock_by"


def test_lock_by_is_written_only_in_create():
    """محافظ ساختاری: هیچ متد دیگری نباید lock_by را بنویسد؛ و قاعده‌ی پنجره فقط یک‌جا (در _try_lock) آمده است."""
    src = CONTRACT.read_text(encoding="utf-8")
    assert len(re.findall(r"self\.lock_by\.value\s*=(?!=)", src)) == 1, "lock_by must be assigned exactly once (in create)"
    assert len(re.findall(r'"lock window closed"', src)) == 1, "the window rule must live in one place (_try_lock)"
    assert "lock_secs" in src.split("def create", 1)[1].split("def activate", 1)[0], "create must take lock_secs"


# ---------------------------------------------------------------- مرز بازه‌ی lock_secs
@pytest.mark.parametrize("lock_secs,reason", [
    (0, R_LOW),
    (config.MIN_DUE_SECS - 1, R_LOW),
    (config.MAX_DUE_SECS + 1, R_HIGH),
    (2 ** 63, R_HIGH),
])
def test_lock_secs_outside_the_range_is_rejected(alice, bob, lock_secs, reason):
    make(alice, bob, config.MIN_DUE_SECS)                          # شاهد: مرز پایین پذیرفته می‌شود
    with rejected(reason):
        make(alice, bob, lock_secs)


@pytest.mark.parametrize("lock_secs", [config.MIN_DUE_SECS, config.MIN_DUE_SECS + 1,
                                       config.MAX_DUE_SECS - 1, config.MAX_DUE_SECS])
def test_lock_secs_range_boundaries_are_accepted(alice, bob, lock_secs):
    app = make(alice, bob, lock_secs)
    assert helpers.read_state(app)["lock_by"] - helpers.read_state(app)["created_at"] == lock_secs


def test_lock_secs_is_independent_of_due_secs(alice, bob):
    """مهلت قفل می‌تواند کوتاه‌تر یا بلندتر از due_secs باشد؛ دو مقدار به هم گره نخورده‌اند."""
    short_lock = make(alice, bob, config.MIN_DUE_SECS, due=config.MAX_DUE_SECS)
    long_lock = make(alice, bob, config.MAX_DUE_SECS, due=config.MIN_DUE_SECS)
    s1, s2 = helpers.read_state(short_lock), helpers.read_state(long_lock)
    assert s1["due_secs"] == config.MAX_DUE_SECS and s1["lock_by"] - s1["created_at"] == config.MIN_DUE_SECS
    assert s2["due_secs"] == config.MIN_DUE_SECS and s2["lock_by"] - s2["created_at"] == config.MAX_DUE_SECS


def test_direct_create_is_still_rejected_with_the_new_signature(alice, bob):
    """ساخت مستقیم (بدون کارخانه) با امضای هفت‌آرگومانی هنوز با «must be created by factory» رد می‌شود."""
    with rejected("must be created by factory"):
        helpers.deploy_direct(alice, bob.address, alice.address, AGREED, 7 * DAY)


# ---------------------------------------------------------------- قفل در پنجره مثل قبل کار می‌کند
@pytest.mark.parametrize("lock_secs", [config.MIN_DUE_SECS, config.MAX_DUE_SECS])
def test_locking_inside_the_window_works_keys_first(alice, bob, lock_secs):
    app = make(alice, bob, lock_secs)
    helpers.activate(app, alice, config.APP_FUND)
    lock_app(app, alice, bob, AGREED)                              # خود lock_app قفل‌بودن را assert می‌کند
    s = helpers.read_state(app)
    assert s["locked"] == 1 and s["locked_at"] <= s["lock_by"], "lock must fall inside the window"


def test_locking_inside_the_window_works_deposits_first(alice, bob):
    """ترتیب برعکس: واریز هر دو، سپس کلید آخر قفل را کامل می‌کند (همان مسیر R-35)."""
    app = make(alice, bob, config.MIN_DUE_SECS)
    helpers.activate(app, alice, config.APP_FUND)
    helpers.deposit(app, bob, AGREED)
    helpers.deposit(app, alice, AGREED)
    _, pk_b = keypair()
    _, pk_s = keypair()
    helpers.register_key(app, bob, pk_b)
    assert helpers.read_state(app)["locked"] == 0, "must not lock before the second key"
    helpers.register_key(app, alice, pk_s)
    s = helpers.read_state(app)
    assert s["locked"] == 1 and s["locked_at"] <= s["lock_by"]


def test_withdraw_and_cleanup_are_open_inside_the_window(alice, bob):
    """پیش از قفل هر طرف واریزی‌اش را برمی‌دارد و سازنده معامله‌ی بی‌واریزی را پاک می‌کند."""
    app = make(alice, bob, config.MIN_DUE_SECS)
    helpers.activate(app, alice, config.APP_FUND)
    helpers.deposit(app, bob, AGREED)
    helpers.withdraw(app, bob, AGREED)
    helpers.delete_app(app, alice)
    assert not helpers.app_exists(app)
