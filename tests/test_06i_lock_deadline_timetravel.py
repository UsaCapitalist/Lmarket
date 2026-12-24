"""
مرحله‌ی 6i (R-35): رفتار پس از lock_by. کمترین مهلت قفل یک ساعت است، پس مثل 6g زمان localnet (فقط حالت dev)
جلو برده می‌شود. پس از آن زمان بلوک‌ها از ساعت واقعی جلوتر می‌ماند و تست‌های زمان‌دار دیگر را خراب می‌کند؛ بنابراین
این فایل در اجرای عادی انتخاب نمی‌شود (pytest.ini) و جداگانه اجرا می‌شود، سپس localnet ریست می‌شود
(docs/PROGRESS.md بخش ۲، «روش ۳»).

سناریوی R-35: طرفی که فقط واریز کرده، پس از مهلت با تکمیل شرط آخر (واریز یا ثبت کلید) قفل را نمی‌تواند ایجاد کند.
هر رد شدن شاهد موفق دارد: معامله‌ی همزاد با lock_secs بلند که پس از همان جلو رفتن زمان هنوز قفل می‌شود، تا ثابت شود
رد شدن به‌خاطر مهلت است نه خودِ جابه‌جایی زمان. هر رد شدن حالت قرارداد را بی‌تغییر می‌گذارد و برداشت و پاک‌سازی
سازنده باز می‌ماند. معامله‌ی از پیش قفل‌شده با بسته‌شدن پنجره تسویه‌ی خود را از دست نمی‌دهد.
"""
import pytest

import config
import helpers
from codes import buyer_code, keypair, lock_app, seller_code
from helpers import ALGO, rejected

pytestmark = pytest.mark.timetravel

DAY = 86_400
AGREED = 2 * ALGO
R_CLOSED = "lock window closed"
LATE = config.MIN_DUE_SECS + 600          # از مهلت‌ِ یک‌ساعته‌ی کوتاه‌ترین lock_secs گذشته؛ از MAX_DUE_SECS خیلی کمتر


def make(alice, bob, lock_secs):
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY, lock_secs=lock_secs)
    helpers.activate(app, alice, config.APP_FUND)
    return app


def travel(seconds):
    helpers.set_timestamp_offset(seconds)


@pytest.mark.parametrize("last_step", ["deposit", "key"])
def test_the_lock_completing_step_is_rejected_after_the_deadline(alice, bob, last_step):
    short = make(alice, bob, config.MIN_DUE_SECS)          # مهلتش تمام می‌شود
    long_ = make(alice, bob, config.MAX_DUE_SECS)          # شاهد: همان توالی، مهلتش نمی‌گذرد
    _, pk_b = keypair()
    _, pk_s = keypair()
    for app in (short, long_):
        helpers.register_key(app, bob, pk_b)
        if last_step == "deposit":
            helpers.register_key(app, alice, pk_s)
        helpers.deposit(app, bob, AGREED)
        if last_step == "key":
            helpers.deposit(app, alice, AGREED)

    def finish(app):
        if last_step == "deposit":
            helpers.deposit(app, alice, AGREED)
        else:
            helpers.register_key(app, alice, pk_s)

    before = helpers.read_state(short)
    try:
        travel(LATE)
        with rejected(R_CLOSED):
            finish(short)
        finish(long_)                                       # شاهد: مهلت بلند هنوز باز است
    finally:
        travel(0)

    after = helpers.read_state(short)
    assert after == before, "a rejected late step must leave the contract state unchanged"
    assert after["locked"] == 0 and helpers.read_state(long_)["locked"] == 1


def test_withdraw_and_creator_cleanup_stay_open_after_the_deadline(alice, bob):
    app = make(alice, bob, config.MIN_DUE_SECS)
    _, pk_b = keypair()
    helpers.register_key(app, bob, pk_b)
    helpers.deposit(app, bob, AGREED)
    try:
        travel(LATE)
        _, pk_s = keypair()
        with rejected(R_CLOSED):
            helpers.deposit(app, alice, AGREED)             # بسته‌شدن پنجره: واریز تازه پذیرفته نمی‌شود
        with rejected(R_CLOSED):
            helpers.register_key(app, alice, pk_s)
        helpers.withdraw(app, bob, AGREED)                  # برداشت باز می‌ماند
        helpers.delete_app(app, alice)                      # پاک‌سازی سازنده باز می‌ماند
    finally:
        travel(0)
    assert not helpers.app_exists(app)


def test_an_already_locked_deal_still_settles_after_the_deadline(alice, bob):
    app = make(alice, bob, config.MIN_DUE_SECS)
    sk_b, sk_s = lock_app(app, alice, bob, AGREED)          # قفل در پنجره
    s = helpers.read_state(app)
    assert s["locked"] == 1 and s["locked_at"] <= s["lock_by"]
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    code = buyer_code(app, sk_b)
    try:
        travel(LATE)
        logs = helpers.submit_code_logs(app, alice, 2, code)
    finally:
        travel(0)
    assert logs, "settlement must still run after lock_by"
    assert helpers.read_state(app)["settled"] == 1
