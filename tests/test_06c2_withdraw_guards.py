"""
مرحله‌ی 6c2 (R-17 و R-18): گاردهای withdraw.
R-17: برداشت پیش از فعال‌سازی و پس از تسویه باید با پیام درست رد شود، نه با «withdraw exceeds deposit».
R-18: پس از قفل، بررسی dep >= agreed پیش از تفریق اضافه شد. این شرط با ساختار قرارداد همیشه برقرار است
(قفل فقط وقتی انجام می‌شود که واریزی‌ها به مبلغ توافق‌شده رسیده باشد، و برداشت فقط از مازاد است)،
پس مستقیم قابل‌آزمون نیست. مرز مازاد پس از قفل (دقیقاً مازاد برداشت‌شدنی است و یک µA بیشتر رد می‌شود)
همین شرط را پوشش می‌دهد.
"""
import config
import helpers
from codes import buyer_code, keypair, locked_app_with_keys, seller_code
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 5 * ALGO

R_NOT_ACTIVE = "contract not activated"
R_SETTLED = "already settled"
R_EXCEEDS_DEP = "withdraw exceeds deposit"
R_FREE = "withdraw exceeds free balance"


def pending_app(alice, bob):
    """ساخته‌شده و هنوز فعال‌نشده."""
    return helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY)


def active_app(alice, bob):
    app = pending_app(alice, bob)
    helpers.activate(app, alice, config.APP_FUND)
    helpers.register_key(app, bob, keypair()[1])     # R-02: قفل فقط با دو کلید؛ کلیدها پیش از واریزی‌ها
    helpers.register_key(app, alice, keypair()[1])
    return app


# ---------------------------------------------------------------- R-17: پیش از فعال‌سازی
def test_withdraw_before_activation_gets_the_right_reason(alice, bob):
    app = pending_app(alice, bob)
    before = helpers.read_state(app)
    with rejected(R_NOT_ACTIVE):
        helpers.withdraw(app, bob, 1)
    assert helpers.read_state(app) == before


def test_withdraw_after_activation_still_checks_the_deposit(alice, bob):
    app = active_app(alice, bob)                              # شاهد: پس از فعال‌سازی، پیام قبلی سر جایش است
    with rejected(R_EXCEEDS_DEP):
        helpers.withdraw(app, bob, 1)


# ---------------------------------------------------------------- R-17: پس از تسویه
def test_withdraw_after_settlement_gets_the_right_reason_and_changes_nothing(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))
    assert helpers.read_state(app)["settled"] == 1
    before = helpers.read_state(app)
    for who in (bob, alice):
        with rejected(R_SETTLED):
            helpers.withdraw(app, who, 1)
    assert helpers.read_state(app) == before


# ---------------------------------------------------------------- R-18: مرز مازاد پس از قفل
def test_surplus_boundary_after_lock(alice, bob):
    app = active_app(alice, bob)
    helpers.deposit(app, bob, 7 * ALGO)                       # ۲ ALGO مازاد
    helpers.deposit(app, alice, AGREED)                       # قفل می‌شود
    assert helpers.read_state(app)["locked"] == 1
    with rejected(R_FREE):
        helpers.withdraw(app, bob, 2 * ALGO + 1)              # یک µA بیشتر از مازاد
    helpers.withdraw(app, bob, 2 * ALGO)                      # شاهد: دقیقاً مازاد
    s = helpers.read_state(app)
    assert s["buyer_dep"] == AGREED                           # هرگز زیر agreed نمی‌رود
    with rejected(R_FREE):
        helpers.withdraw(app, bob, 1)                         # دیگر مازادی نمانده
    assert helpers.read_state(app)["buyer_dep"] == AGREED
