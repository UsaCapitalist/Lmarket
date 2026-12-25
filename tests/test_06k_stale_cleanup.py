"""
مرحله‌ی 6k (R-38): بستن معامله‌ی قفل‌نشده‌ی دارای واریزی. بخش بدون زمان‌سفر: پیش از lock_by قاعده‌ی پیشین
(«deposits must be withdrawn first») سر جایش است. رفتار پس از lock_by در test_06k_stale_cleanup_timetravel.py.
آلیس سازنده و فروشنده، باب خریدار.
"""
import config
import helpers
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 2 * ALGO
R_DEPOSITS = "deposits must be withdrawn first"


def test_a_deposit_still_blocks_cleanup_before_the_deadline(alice, bob):
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY)
    helpers.activate(app, alice, config.APP_FUND)
    helpers.deposit(app, bob, 1)                                          # یک µALGO
    before = helpers.read_state(app)
    with rejected(R_DEPOSITS):
        helpers.delete_app(app, alice, fee=helpers.DELETE_STALE_FEE)
    assert helpers.read_state(app) == before and helpers.app_exists(app)
    helpers.withdraw(app, bob, 1)                                         # شاهد: بدون واریزی پاک‌سازی باز است
    helpers.delete_app(app, alice)
    assert not helpers.app_exists(app)
