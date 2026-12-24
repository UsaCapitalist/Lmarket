"""
مرحله‌ی 6j (R-33): ثبت و تعویض کلید فقط با امضای اثبات مالکیت.

پیام امضاشده: "LMARKET-KEY-V1" | genesis_hash | app_id | آدرس فرستنده | کلید (۱۱۸ بایت؛ tests/signing_message.py).
اثبات به معامله و فرستنده بسته است. هر رد باید پیام دقیق بدهد و هیچ حالتی را عوض نکند.
روال از ۲۰۲۶-۱۲-۱۳: قرارداد و تست با هم؛ این فایل رفتار و مقاومت را می‌سنجد.
"""
import pytest
from algosdk import encoding
from nacl.signing import SigningKey

import config
import helpers
import signing_message as sm
from helpers import ALGO, rejected

DAY = 86_400
R_LEN = "proof must be 64 bytes"
R_BAD = "invalid key proof"


def active_app(alice, bob):
    app = helpers.deploy(alice, bob.address, alice.address, 2 * ALGO, 7 * DAY)
    helpers.activate(app, alice, config.APP_FUND)
    return app


def fresh():
    sk = SigningKey.generate()
    return sk, helpers.remember_key(sk)


def proof(sk, app, who, key):
    msg = sm.build_key_proof_message(helpers.genesis_hash(), app, encoding.decode_address(who.address), key)
    return sk.sign(msg).signature


def untouched(app):
    s = helpers.read_state(app)
    return s["buyer_key_at"] == 0 and s["seller_key_at"] == 0 and s["locked"] == 0


# ---------------------------------------------------------------- پیام مرجع (بدون زنجیره)
def test_proof_message_layout_is_fixed():
    msg = sm.build_key_proof_message(b"G" * 32, 7, b"S" * 32, b"K" * 32)
    assert len(msg) == sm.KEY_PROOF_MESSAGE_LEN == 118
    assert msg == b"LMARKET-KEY-V1" + b"G" * 32 + (7).to_bytes(8, "big") + b"S" * 32 + b"K" * 32
    assert not msg.startswith(sm.DOMAIN + b"\x01") and not msg.startswith(sm.DOMAIN + b"\x02"), \
        "key proof must not share a domain with confirmation codes"


# ---------------------------------------------------------------- ثبت کلید
def test_a_valid_proof_registers_the_key(alice, bob):
    app = active_app(alice, bob)
    sk, pk = fresh()
    helpers.register_key(app, bob, pk, proof(sk, app, bob, pk))
    s = helpers.read_state(app)
    assert s["buyer_key"] == pk and s["buyer_key_at"] > 0


@pytest.mark.parametrize("size", [0, 63, 65, 128])
def test_a_proof_of_the_wrong_length_is_rejected(alice, bob, size):
    app = active_app(alice, bob)
    _, pk = fresh()
    with rejected(R_LEN):
        helpers.register_key(app, bob, pk, bytes(size))
    assert untouched(app)


def test_a_proof_signed_by_another_key_is_rejected(alice, bob):
    app = active_app(alice, bob)
    _, pk = fresh()
    other_sk, _ = fresh()
    with rejected(R_BAD):
        helpers.register_key(app, bob, pk, proof(other_sk, app, bob, pk))
    assert untouched(app)


def test_a_key_without_a_private_key_cannot_be_registered(alice, bob):
    """اشتباه رابط: ۳۲ بایت دلخواه (یا کلید ناقص) بدون کلید خصوصی ثبت نمی‌شود."""
    app = active_app(alice, bob)
    for junk in (bytes(32), b"\xff" * 32):
        with rejected(R_BAD):
            helpers.register_key(app, bob, junk, bytes(64))
    assert untouched(app)


def test_a_proof_for_another_key_is_rejected(alice, bob):
    app = active_app(alice, bob)
    sk, pk = fresh()
    _, other_pk = fresh()
    with rejected(R_BAD):
        helpers.register_key(app, bob, other_pk, proof(sk, app, bob, pk))
    assert untouched(app)


def test_a_proof_cannot_be_replayed_in_another_deal(alice, bob):
    first, second = active_app(alice, bob), active_app(alice, bob)
    sk, pk = fresh()
    helpers.register_key(first, bob, pk, proof(sk, first, bob, pk))
    with rejected(R_BAD):
        helpers.register_key(second, bob, pk, proof(sk, first, bob, pk))
    assert untouched(second)


def test_a_proof_cannot_be_used_by_another_sender(alice, bob):
    """امضای یک طرف را طرف دیگر یا هر کس دیگر نمی‌تواند به نام خود ثبت کند."""
    app = active_app(alice, bob)
    sk, pk = fresh()
    with rejected(R_BAD):
        helpers.register_key(app, alice, pk, proof(sk, app, bob, pk))
    assert untouched(app)


def test_state_checks_still_come_before_the_proof(alice, bob, mallory):
    app = active_app(alice, bob)
    _, pk = fresh()
    with rejected("only buyer or seller may register key"):
        helpers.register_key(app, mallory, pk, bytes(64))
    helpers.register_key(app, bob, *(lambda s: (s[1], proof(s[0], app, bob, s[1])))(fresh()))
    with rejected("key already registered"):
        helpers.register_key(app, bob, pk, bytes(64))


# ---------------------------------------------------------------- تعویض کلید
def test_rotation_needs_a_valid_proof_and_keeps_the_old_key_on_failure(alice, bob):
    app = active_app(alice, bob)
    sk, pk = fresh()
    helpers.register_key(app, bob, pk, proof(sk, app, bob, pk))
    new_sk, new_pk = fresh()
    with rejected(R_LEN):
        helpers.rotate_key(app, bob, new_pk, bytes(10))
    with rejected(R_BAD):
        helpers.rotate_key(app, bob, new_pk, proof(sk, app, bob, new_pk))      # امضای کلید قدیمی، نه جدید
    s = helpers.read_state(app)
    assert s["buyer_key"] == pk and s["buyer_key_n"] == 0, "a rejected rotation changed the key"
    helpers.rotate_key(app, bob, new_pk, proof(new_sk, app, bob, new_pk))
    s = helpers.read_state(app)
    assert s["buyer_key"] == new_pk and s["buyer_key_n"] == 1


def test_a_full_deal_still_locks_with_proofs(alice, bob):
    app = active_app(alice, bob)
    sk_b, pk_b = fresh()
    sk_s, pk_s = fresh()
    helpers.register_key(app, bob, pk_b, proof(sk_b, app, bob, pk_b))
    helpers.register_key(app, alice, pk_s, proof(sk_s, app, alice, pk_s))
    helpers.deposit(app, bob, 2 * ALGO)
    helpers.deposit(app, alice, 2 * ALGO)
    assert helpers.read_state(app)["locked"] == 1
