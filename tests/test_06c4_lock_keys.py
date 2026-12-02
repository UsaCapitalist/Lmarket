"""
مرحله‌ی 6c4 · R-02/N-02 و R-19: قفل فقط با دو کلید ثبت‌شده، و کلید دو طرف نباید یکی باشد.

قاعده‌ها (RISKS):
- lock فقط وقتی انجام می‌شود که هر دو واریزی به مبلغ توافق‌شده رسیده و هر دو کلید ثبت شده باشند.
- پس از قفل، rotate_key بسته است.
- کلید هیچ طرفی نباید با کلید طرف دیگر یکی باشد.

وضعیت انتظار (پیش از تغییر قرارداد):
- test_deposits_alone_do_not_lock_without_keys: قرمز (امروز واریزی‌های کامل قفل می‌کنند).
- test_lock_happens_when_second_key_arrives: قرمز (امروز قفل پیش از ثبت کلیدها انجام شده).
- test_keys_first_then_deposits_lock: سبز (کنترل؛ ترتیب کلید-سپس-واریزی همیشه قفل می‌شود).
- test_rotate_after_lock_is_rejected: قرمز (امروز rotate پس از قفل پذیرفته می‌شود).
- test_same_key_for_both_parties_is_rejected: قرمز (امروز کلید تکراری پذیرفته می‌شود).
"""
import config
import helpers
from codes import keypair, locked_app_with_keys
from helpers import ALGO, rejected

AGREED = 2 * ALGO
DAY = 86_400
R_ROT = "key rotation closed after lock"
R_DUP = "keys must differ between parties"


def _ready_app(alice, bob):
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY)
    helpers.activate(app, alice, config.APP_FUND)
    return app


def test_deposits_alone_do_not_lock_without_keys(alice, bob):
    app = _ready_app(alice, bob)
    helpers.deposit(app, bob, AGREED)
    helpers.deposit(app, alice, AGREED)
    assert helpers.read_state(app)["locked"] == 0, "lock must wait for both keys (R-02)"


def test_lock_happens_when_second_key_arrives(alice, bob):
    app = _ready_app(alice, bob)
    helpers.deposit(app, bob, AGREED)
    helpers.deposit(app, alice, AGREED)
    _, pk_b = keypair()
    _, pk_s = keypair()
    helpers.register_key(app, bob, pk_b)
    assert helpers.read_state(app)["locked"] == 0, "locked after only one key"
    helpers.register_key(app, alice, pk_s)
    assert helpers.read_state(app)["locked"] == 1


def test_keys_first_then_deposits_lock(alice, bob):
    app = _ready_app(alice, bob)
    _, pk_b = keypair()
    _, pk_s = keypair()
    helpers.register_key(app, bob, pk_b)
    helpers.register_key(app, alice, pk_s)
    helpers.deposit(app, bob, AGREED)
    helpers.deposit(app, alice, AGREED)
    assert helpers.read_state(app)["locked"] == 1


def test_rotate_after_lock_is_rejected(alice, bob):
    app, _sk_b, _sk_s = locked_app_with_keys(alice, bob, AGREED)
    _, new_pk = keypair()
    with rejected(R_ROT):
        helpers.rotate_key(app, bob, new_pk)


def test_same_key_for_both_parties_is_rejected(alice, bob):
    app = _ready_app(alice, bob)
    _, pk = keypair()
    helpers.register_key(app, bob, pk)
    with rejected(R_DUP):
        helpers.register_key(app, alice, pk)
