"""
مرحله‌ی 7a (تست خصمانه): کد جعلی، جابه‌جاشده و با کلید کهنه، سرتاسری.
بدون تغییر قرارداد. هر رد‌شدن پیام assert مورد انتظار را می‌سنجد، یک شاهد موفق دارد و ثابت می‌کند حالت
دست‌نخورده ماند. آلیس فروشنده و باب خریدار است. نقش ۱ = کد فروشنده (خریدار ثبت می‌کند)، نقش ۲ = کد خریدار.
"""
import config
import helpers
from codes import buyer_code, keypair, locked_app_with_keys, message_for, seller_code, sign
from helpers import ALGO, rejected

AGREED = 2 * ALGO
DAY = 86_400

R_SIG = "invalid signature"


def untouched(app):
    s = helpers.read_state(app)
    assert s["seller_code_at"] == 0 and s["buyer_code_at"] == 0 and s["settled"] == 0


def test_a_signature_for_the_other_role_is_rejected(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    with rejected(R_SIG):
        helpers.submit_code(app, bob, 1, sign(sk_s, message_for(app, 2)))     # کلید درست، پیام نقش دیگر
    with rejected(R_SIG):
        helpers.submit_code(app, alice, 2, sign(sk_b, message_for(app, 1)))
    untouched(app)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))                  # شاهد
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))
    assert helpers.read_state(app)["settled"] == 1


def test_an_all_zero_signature_is_rejected(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    with rejected(R_SIG):
        helpers.submit_code(app, bob, 1, bytes(64))
    with rejected(R_SIG):
        helpers.submit_code(app, alice, 2, bytes(64))
    untouched(app)
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))                  # شاهد


def test_the_old_key_stops_working_after_a_rotation_before_the_lock(alice, bob):
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY)
    helpers.activate(app, alice, config.APP_FUND)
    sk_b1, pk_b1 = keypair()
    sk_s, pk_s = keypair()
    sk_b2, pk_b2 = keypair()
    helpers.register_key(app, bob, pk_b1)
    helpers.register_key(app, alice, pk_s)
    helpers.rotate_key(app, bob, pk_b2)                                       # خریدار پیش از قفل کلید را عوض می‌کند
    helpers.deposit(app, bob, AGREED)
    helpers.deposit(app, alice, AGREED)
    assert helpers.read_state(app)["locked"] == 1
    with rejected(R_SIG):
        helpers.submit_code(app, alice, 2, sign(sk_b1, message_for(app, 2)))  # کلید کهنه
    assert helpers.read_state(app)["buyer_code_at"] == 0
    helpers.submit_code(app, alice, 2, sign(sk_b2, message_for(app, 2)))      # شاهد: کلید تازه
    assert helpers.read_state(app)["buyer_code_at"] != 0
