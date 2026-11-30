"""
مرحله‌ی 6c: پاک‌سازی قراردادِ هرگز قفل‌نشده و بدون واریزی، فقط توسط سازنده (حتی با burn > 0).
هر رد‌شدن پیام assert مورد انتظار را می‌سنجد، یک شاهد موفق دارد، و ثابت می‌کند حالت دست‌نخورده ماند.
آلیس سازنده و فروشنده است و باب خریدار.
"""
import config
import helpers
from codes import locked_app_with_keys
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 2 * ALGO

R_CREATOR = "only creator may delete"
R_DEPOSITS = "deposits must be withdrawn first"
R_UNSETTLED = "delete requires settlement"


def app_balance(app):
    return helpers.balance(helpers.app_address(app))


def app_exists(app) -> bool:
    try:
        helpers.algod_client().application_info(app)
    except helpers.AlgodHTTPError:
        return False
    return True


def fresh(alice, bob, activated=True, burn=0):
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY, burn=burn)
    if activated:
        helpers.activate(app, alice, config.APP_FUND + burn, burn=burn)
    return app


# ---------------------------------------------------------------- مسیر موفق
def test_creator_can_clean_up_an_unactivated_contract(alice, bob):
    app = fresh(alice, bob, activated=False)
    assert app_balance(app) == 0                               # هنوز پولی به آن نیامده
    helpers.delete_app(app, alice)
    assert not app_exists(app)


def test_creator_can_clean_up_an_activated_empty_contract(alice, bob):
    app = fresh(alice, bob)
    a_before, held = helpers.balance(alice.address), app_balance(app)
    assert held == config.APP_FUND
    helpers.delete_app(app, alice)
    assert not app_exists(app)
    assert helpers.balance(helpers.app_address(app)) == 0
    assert helpers.balance(alice.address) - a_before == held - helpers.DELETE_FEE


def test_cleanup_is_allowed_with_burn_and_burn_is_not_returned(alice, bob):
    burn = config.MIN_BURN
    app = fresh(alice, bob, burn=burn)
    assert helpers.read_state(app)["burn"] == burn
    a_before, held = helpers.balance(alice.address), app_balance(app)
    assert held == config.APP_FUND                             # burn هنگام فعال‌سازی سوخته شده
    helpers.delete_app(app, alice)
    assert not app_exists(app)
    assert helpers.balance(alice.address) - a_before == held - helpers.DELETE_FEE   # فقط APP_FUND برگشت


def test_cleanup_works_after_all_deposits_were_withdrawn(alice, bob):
    app = fresh(alice, bob)
    helpers.deposit(app, bob, 1 * ALGO)
    helpers.deposit(app, alice, ALGO // 2)
    helpers.withdraw(app, bob, 1 * ALGO)
    helpers.withdraw(app, alice, ALGO // 2)
    assert app_balance(app) == config.APP_FUND
    helpers.delete_app(app, alice)                             # شمارنده‌ها صفر نیستند ولی واریزی‌ها صفرند
    assert not app_exists(app)


def test_stray_direct_payment_returns_to_creator(alice, bob):
    app = fresh(alice, bob)
    helpers.send_payment(bob, helpers.app_address(app), 300_000)
    a_before, held = helpers.balance(alice.address), app_balance(app)
    assert held == config.APP_FUND + 300_000
    helpers.delete_app(app, alice)
    assert helpers.balance(alice.address) - a_before == held - helpers.DELETE_FEE


def test_cleanup_logs_events(alice, bob):
    logs = helpers.delete_app(fresh(alice, bob), alice)
    assert b"EVENT:cleanup" in logs and b"EVENT:deleted" in logs


# ---------------------------------------------------------------- رد‌شدن‌ها
def test_non_creator_cannot_clean_up(alice, bob):
    app = fresh(alice, bob)
    before = helpers.read_state(app)
    with rejected(R_CREATOR):
        helpers.delete_app(app, bob)
    assert helpers.read_state(app) == before and app_balance(app) == config.APP_FUND
    helpers.delete_app(app, alice)                             # شاهد
    assert not app_exists(app)


def test_non_creator_cannot_clean_up_an_unactivated_contract(alice, bob):
    app = fresh(alice, bob, activated=False)
    with rejected(R_CREATOR):
        helpers.delete_app(app, bob)
    assert app_exists(app)
    helpers.delete_app(app, alice)                             # شاهد
    assert not app_exists(app)


def test_cleanup_is_rejected_while_buyer_deposit_remains(alice, bob):
    app = fresh(alice, bob)
    helpers.deposit(app, bob, 1 * ALGO)
    before = helpers.read_state(app)
    with rejected(R_DEPOSITS):
        helpers.delete_app(app, alice)
    assert helpers.read_state(app) == before
    assert app_balance(app) == config.APP_FUND + 1 * ALGO
    helpers.withdraw(app, bob, 1 * ALGO)                       # شاهد: پس از برداشت مجاز می‌شود
    helpers.delete_app(app, alice)
    assert not app_exists(app)


def test_cleanup_is_rejected_while_seller_deposit_remains(alice, bob):
    app = fresh(alice, bob)
    helpers.deposit(app, alice, 1 * ALGO)
    before = helpers.read_state(app)
    with rejected(R_DEPOSITS):
        helpers.delete_app(app, alice)
    assert helpers.read_state(app) == before
    helpers.withdraw(app, alice, 1 * ALGO)
    helpers.delete_app(app, alice)
    assert not app_exists(app)


def test_locked_unsettled_contract_can_never_be_deleted(alice, bob):
    app, _, _ = locked_app_with_keys(alice, bob, AGREED)
    before = helpers.read_state(app)
    for who in (alice, bob):
        with rejected(R_UNSETTLED if who is alice else R_CREATOR):
            helpers.delete_app(app, who)
    assert helpers.read_state(app) == before
    assert app_balance(app) == config.APP_FUND + 2 * AGREED
