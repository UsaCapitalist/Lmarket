"""
ابزار مشترک تست‌های پس از قفل: کلید و امضا و پیام مرجع کد تأیید، و قرارداد قفل‌شده با کلیدهای ثبت‌شده.
(تست‌های 5d نسخه‌ی خودشان را دارند و دست‌نخورده‌اند.)
"""
from algosdk import encoding
from nacl.signing import SigningKey

import config
import helpers
import signing_message as sm

DAY = 86_400


def keypair():
    sk = SigningKey.generate()
    return sk, helpers.remember_key(sk)


def sign(sk, msg: bytes) -> bytes:
    return sk.sign(msg).signature


def message_for(app, role):
    """پیام مرجع از روی حافظه‌ی قرارداد (با تابع خالص، مستقل از متد message)."""
    s = helpers.read_state(app)
    return sm.build_message(
        role, helpers.genesis_hash(), app,
        encoding.decode_address(s["buyer"]), encoding.decode_address(s["seller"]),
        s["agreed"], s["due_secs"], s["created_at"], s["activated_at"], s["locked_at"],
    )


def register_keys(app, alice, bob):
    """ثبت کلیدهای هر دو طرف پیش از تکمیل توالی قفل؛ کلیدهای خصوصی را برمی‌گرداند."""
    sk_b, pk_b = keypair()
    sk_s, pk_s = keypair()
    helpers.register_key(app, bob, pk_b)
    helpers.register_key(app, alice, pk_s)
    return sk_b, sk_s


def lock_app(app, alice, bob, agreed):
    """
    قفل‌کردن یک قرارداد فعال‌شده: اول کلید هر دو طرف، سپس واریزی هر دو.
    آلیس فروشنده و باب خریدار است؛ کلیدهای خصوصی (خریدار، فروشنده) برگردانده می‌شوند.
    """
    sk_b, sk_s = register_keys(app, alice, bob)
    helpers.deposit(app, bob, agreed)
    helpers.deposit(app, alice, agreed)
    assert helpers.read_state(app)["locked"] == 1
    return sk_b, sk_s


def locked_app_with_given_keys(alice, bob, agreed, pk_s, pk_b):
    """
    قرارداد قفل‌شده با کلیدهای داده‌شده (برای تست «کد قرارداد دیگر»: کلیدها یکی، شناسه‌ی قرارداد فرق دارد).
    ترتیب: هر دو کلید، سپس هر دو واریزی (R-02).
    """
    app = helpers.deploy(alice, bob.address, alice.address, agreed, 7 * DAY)
    helpers.activate(app, alice, config.APP_FUND)
    helpers.register_key(app, alice, pk_s)
    helpers.register_key(app, bob, pk_b)
    helpers.deposit(app, bob, agreed)
    helpers.deposit(app, alice, agreed)
    assert helpers.read_state(app)["locked"] == 1
    return app


def locked_app_with_keys(alice, bob, agreed):
    """آلیس فروشنده و سازنده، باب خریدار؛ قفل‌شده (هر طرف دقیقاً agreed) و هر دو کلید ثبت‌شده."""
    app = helpers.deploy(alice, bob.address, alice.address, agreed, 7 * DAY)
    helpers.activate(app, alice, config.APP_FUND)
    sk_b, sk_s = register_keys(app, alice, bob)
    helpers.deposit(app, bob, agreed)
    helpers.deposit(app, alice, agreed)
    assert helpers.read_state(app)["locked"] == 1
    return app, sk_b, sk_s


def seller_code(app, sk_s):
    return sign(sk_s, message_for(app, 1))     # فروشنده: «وجه رسید»؛ توسط خریدار ثبت می‌شود


def buyer_code(app, sk_b):
    return sign(sk_b, message_for(app, 2))     # خریدار: «کالا رسید»؛ توسط فروشنده ثبت می‌شود
