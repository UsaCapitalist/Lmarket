"""
مرحله‌ی 5g: سوختن به‌اندازه‌ی انتخاب سازنده (burn).
سازنده هنگام ساخت burn را تعیین می‌کند (پیش‌فرض ۰)؛ در activate مقدار آن به آدرس صفر می‌رود.
هر رد‌شدن پیام assert مورد انتظار را می‌سنجد، یک شاهد موفق دارد، و ثابت می‌کند حالت دست‌نخورده ماند.
"""
from algosdk import encoding

import config
import helpers
from codes import keypair
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 1 * ALGO
BURN = 3 * config.MIN_BURN                       # ۰٫۳ ALGO
U64_MAX = 2**64 - 1

R_BURN_MIN = "burn below minimum"
R_ACT_AMOUNT = "activation payment must equal APP_FUND plus burn"
R_CREATOR = "only creator may activate"

ZERO = encoding.encode_address(bytes(32))


def zero_balance() -> int:
    return helpers.balance(ZERO)


def new_app(creator, buyer, seller, burn=0):
    return helpers.deploy(creator, buyer.address, seller.address, AGREED, 7 * DAY, burn=burn)


# ---------------------------------------------------------------- پیش‌فرض صفر
def test_default_burn_is_zero_and_activation_burns_nothing(alice, bob):
    app = new_app(alice, bob, alice)                          # deploy بدون burn = پیش‌فرض ۰
    assert helpers.read_state(app)["burn"] == 0
    before = zero_balance()
    helpers.activate(app, alice, config.APP_FUND)             # رفتار قدیمی: دقیقاً APP_FUND
    assert helpers.read_state(app)["activated"] == 1
    assert zero_balance() == before
    assert helpers.balance(helpers.app_address(app)) == config.APP_FUND


# ---------------------------------------------------------------- ساخت
def test_burn_below_minimum_is_rejected_at_create(alice, bob):
    with rejected(R_BURN_MIN):
        new_app(alice, bob, alice, burn=1)
    with rejected(R_BURN_MIN):
        new_app(alice, bob, alice, burn=config.MIN_BURN - 1)
    app = new_app(alice, bob, alice, burn=config.MIN_BURN)    # شاهد: دقیقاً حداقل پذیرفته می‌شود
    assert helpers.read_state(app)["burn"] == config.MIN_BURN


def test_burn_is_stored_and_nothing_is_burned_before_activation(alice, bob):
    before = zero_balance()
    app = new_app(alice, bob, alice, burn=BURN)
    s = helpers.read_state(app)
    assert s["burn"] == BURN
    assert s["activated"] == 0
    assert zero_balance() == before                           # هنوز چیزی نسوخته است
    assert helpers.balance(helpers.app_address(app)) == 0


def test_huge_burn_can_be_declared_but_never_activated_and_does_not_overflow(alice, bob):
    app = new_app(alice, bob, alice, burn=U64_MAX)            # ساخت آزاد است؛ سقفی نیست
    assert helpers.read_state(app)["burn"] == U64_MAX
    with rejected(R_ACT_AMOUNT):                              # بدون سرریز و با پیام روشن رد می‌شود
        helpers.activate(app, alice, config.APP_FUND)
    assert helpers.read_state(app)["activated"] == 0
    ok = new_app(alice, bob, alice, burn=BURN)                # شاهد: سازوکار فعال‌سازی سالم است
    helpers.activate(ok, alice, config.APP_FUND + BURN, burn=BURN)
    assert helpers.read_state(ok)["activated"] == 1


# ---------------------------------------------------------------- فعال‌سازی
def test_activation_requires_exactly_fund_plus_burn(alice, bob):
    app = new_app(alice, bob, alice, burn=BURN)
    for wrong in (config.APP_FUND,                            # بدون burn
                  config.APP_FUND + BURN - 1,
                  config.APP_FUND + BURN + 1,
                  BURN):                                      # کمتر از APP_FUND (جمع‌نشدن)
        with rejected(R_ACT_AMOUNT):
            helpers.activate(app, alice, wrong, burn=BURN)
        assert helpers.read_state(app)["activated"] == 0
    helpers.activate(app, alice, config.APP_FUND + BURN, burn=BURN)   # شاهد
    assert helpers.read_state(app)["activated"] == 1


def test_zero_burn_contract_rejects_extra_payment(alice, bob):
    app = new_app(alice, bob, alice)
    with rejected(R_ACT_AMOUNT):
        helpers.activate(app, alice, config.APP_FUND + 1)
    assert helpers.read_state(app)["activated"] == 0
    helpers.activate(app, alice, config.APP_FUND)             # شاهد
    assert helpers.read_state(app)["activated"] == 1


def test_activation_burns_exactly_the_amount_and_keeps_fund(alice, bob):
    app = new_app(alice, bob, alice, burn=BURN)
    z_before = zero_balance()
    a_before = helpers.balance(alice.address)
    helpers.activate(app, alice, config.APP_FUND + BURN, burn=BURN)
    min_fee = helpers.algod_client().suggested_params().min_fee
    assert zero_balance() - z_before == BURN                  # دقیقاً burn به آدرس صفر رفت
    assert helpers.balance(helpers.app_address(app)) == config.APP_FUND   # حساب قرارداد فقط APP_FUND دارد
    # سازنده: APP_FUND + burn + کارمزد سه تراکنش (پرداخت، فراخوانی، داخلی)
    assert a_before - helpers.balance(alice.address) == config.APP_FUND + BURN + 3 * min_fee


def test_buyer_as_creator_pays_the_burn(alice, bob):
    app = new_app(bob, bob, alice, burn=BURN)                 # خریدار می‌سازد
    assert helpers.read_state(app)["creator"] == bob.address
    with rejected(R_CREATOR):                                 # فروشنده نمی‌تواند به‌جای او فعال کند
        helpers.activate(app, alice, config.APP_FUND + BURN, burn=BURN)
    z_before, a_before, b_before = zero_balance(), helpers.balance(alice.address), helpers.balance(bob.address)
    helpers.activate(app, bob, config.APP_FUND + BURN, burn=BURN)     # شاهد
    assert zero_balance() - z_before == BURN
    assert helpers.balance(alice.address) == a_before         # طرف مقابل هیچ نپرداخت
    assert b_before - helpers.balance(bob.address) >= config.APP_FUND + BURN


def test_burn_does_not_change_deposits_or_locking(alice, bob):
    app = new_app(alice, bob, alice, burn=BURN)
    helpers.activate(app, alice, config.APP_FUND + BURN, burn=BURN)
    s = helpers.read_state(app)
    assert s["buyer_dep"] == 0 and s["seller_dep"] == 0       # سوختن واریزی ثبت نمی‌کند
    helpers.register_key(app, bob, keypair()[1])       # R-02: کلیدها پیش از واریزی‌ها
    helpers.register_key(app, alice, keypair()[1])
    helpers.deposit(app, bob, AGREED)
    helpers.deposit(app, alice, AGREED)
    s = helpers.read_state(app)
    assert s["locked"] == 1 and s["burn"] == BURN
    assert helpers.balance(helpers.app_address(app)) == config.APP_FUND + 2 * AGREED
