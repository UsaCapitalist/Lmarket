"""
مرحله‌ی 6c4a · R-19: کلید خریدار و فروشنده نباید یکی باشد.

اگر هر دو طرف یک کلید داشته باشند، «دو تأیید» در خودِ معامله فرو می‌ریزد (یک نفر هر دو کد را می‌سازد).
قاعده: register_key و rotate_key کلیدی را که برابر کلید فعلی طرف مقابل است با پیام
`keys must differ between parties` رد می‌کنند.

وضعیت انتظار (پیش از تغییر قرارداد):
- test_register_same_key_for_both_parties_is_rejected: قرمز (امروز کلید تکراری پذیرفته می‌شود).
- test_rotate_to_the_other_partys_key_is_rejected: قرمز (امروز پذیرفته می‌شود).
- test_distinct_keys_are_accepted: سبز (کنترل).
"""
import config
import helpers
from codes import keypair
from helpers import ALGO, rejected

DAY = 86_400
AGREED = 2 * ALGO
R_DUP = "keys must differ between parties"


def _ready_app(alice, bob):
    """آلیس فروشنده و سازنده، باب خریدار؛ فعال‌شده."""
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY)
    helpers.activate(app, alice, config.APP_FUND)
    return app


def test_register_same_key_for_both_parties_is_rejected(alice, bob):
    app = _ready_app(alice, bob)
    _, pk = keypair()
    helpers.register_key(app, bob, pk)
    with rejected(R_DUP):
        helpers.register_key(app, alice, pk)
    assert helpers.read_state(app)["seller_key_at"] == 0        # ثبت ناموفق چیزی ننوشت
    helpers.register_key(app, alice, keypair()[1])               # شاهد: کلید متفاوت پذیرفته می‌شود
    assert helpers.read_state(app)["seller_key_at"] != 0


def test_rotate_to_the_other_partys_key_is_rejected(alice, bob):
    app = _ready_app(alice, bob)
    _, pk_b = keypair()
    _, pk_s = keypair()
    helpers.register_key(app, bob, pk_b)
    helpers.register_key(app, alice, pk_s)
    with rejected(R_DUP):
        helpers.rotate_key(app, bob, pk_s)                       # خریدار می‌خواهد کلید فروشنده را بگیرد
    assert helpers.read_state(app)["buyer_key"] == pk_b          # کلید خریدار دست‌نخورده
    with rejected(R_DUP):
        helpers.rotate_key(app, alice, pk_b)                     # و برعکس
    helpers.rotate_key(app, bob, keypair()[1])                   # شاهد: کلید تازه پذیرفته می‌شود


def test_distinct_keys_are_accepted(alice, bob):
    app = _ready_app(alice, bob)
    _, pk_b = keypair()
    _, pk_s = keypair()
    helpers.register_key(app, bob, pk_b)
    helpers.register_key(app, alice, pk_s)
    s = helpers.read_state(app)
    assert s["buyer_key"] == pk_b and s["seller_key"] == pk_s
