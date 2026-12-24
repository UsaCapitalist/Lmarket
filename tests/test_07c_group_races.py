"""
مرحله‌ی 7c (تست خصمانه): رقابت چند فراخوانی در یک گروه اتمی (یک بلوک).
بدون تغییر قرارداد. هر گروه یا کامل اجرا می‌شود یا هیچ‌چیز تغییر نمی‌کند. آلیس فروشنده، باب خریدار.
"""
import copy

import pytest
from algosdk import abi, transaction
from algosdk.atomic_transaction_composer import AtomicTransactionComposer, TransactionWithSigner

import config
import helpers
from codes import buyer_code, locked_app_with_keys, register_keys, seller_code
from helpers import ALGO, rejected

AGREED = 2 * ALGO
DAY = 86_400

R_FREE = "withdraw exceeds free balance"
R_DEP = "withdraw exceeds deposit"


def fresh(alice, bob):
    app = helpers.deploy(alice, bob.address, alice.address, AGREED, 7 * DAY)
    helpers.activate(app, alice, config.APP_FUND)
    register_keys(app, alice, bob)
    return app


def add_deposit(atc, app, who, amount, sp):
    pay = transaction.PaymentTxn(who.address, sp, helpers.app_address(app), amount)
    atc.add_method_call(app_id=app, method=abi.Method.from_signature("deposit(pay)void"), sender=who.address,
                        sp=sp, signer=who.signer, method_args=[TransactionWithSigner(pay, who.signer)])


def add_withdraw(atc, app, who, amount, sp, note):
    fsp = copy.copy(sp)
    fsp.flat_fee = True
    fsp.fee = helpers.WITHDRAW_FEE
    atc.add_method_call(app_id=app, method=abi.Method.from_signature("withdraw(uint64)void"), sender=who.address,
                        sp=fsp, signer=who.signer, method_args=[amount], note=note)


def test_both_final_deposits_in_one_group_lock_once(alice, bob):
    app = fresh(alice, bob)
    c = helpers.algod_client()
    sp = c.suggested_params()
    atc = AtomicTransactionComposer()
    add_deposit(atc, app, bob, AGREED, sp)
    add_deposit(atc, app, alice, AGREED, sp)
    atc.execute(c, 4)
    s = helpers.read_state(app)
    assert s["locked"] == 1 and s["buyer_dep"] == s["seller_dep"] == AGREED
    assert s["locked_by"] == alice.address, "the last call of the group completes the lock"
    assert helpers.balance(helpers.app_address(app)) == config.APP_FUND + 2 * AGREED


def test_a_withdraw_in_the_same_group_as_the_locking_deposit_fails_the_whole_group(alice, bob):
    app = fresh(alice, bob)
    helpers.deposit(app, bob, AGREED)
    c = helpers.algod_client()
    sp = c.suggested_params()
    atc = AtomicTransactionComposer()
    add_deposit(atc, app, alice, AGREED, sp)                                  # قفل را کامل می‌کند
    add_withdraw(atc, app, alice, 1, sp, b"1")                                # همان لحظه نباید چیزی آزاد باشد
    a0 = helpers.balance(alice.address)
    with rejected(R_FREE):
        atc.execute(c, 4)
    s = helpers.read_state(app)
    assert s["locked"] == 0 and s["seller_dep"] == 0, "a failed group must leave no trace"
    assert helpers.balance(alice.address) == a0
    helpers.deposit(app, alice, AGREED)                                       # شاهد: به‌تنهایی قفل می‌شود
    assert helpers.read_state(app)["locked"] == 1


def test_two_withdraws_in_one_group_cannot_exceed_the_deposit(alice, bob):
    app = fresh(alice, bob)
    helpers.deposit(app, bob, AGREED)
    part = AGREED * 6 // 10
    c = helpers.algod_client()
    sp = c.suggested_params()
    bad = AtomicTransactionComposer()
    add_withdraw(bad, app, bob, part, sp, b"1")
    add_withdraw(bad, app, bob, part, sp, b"2")
    b0 = helpers.balance(bob.address)
    with rejected(R_DEP):
        bad.execute(c, 4)
    assert helpers.read_state(app)["buyer_dep"] == AGREED and helpers.balance(bob.address) == b0
    ok = AtomicTransactionComposer()                                          # شاهد: مجموع دقیقاً برابر واریزی
    add_withdraw(ok, app, bob, AGREED // 2, sp, b"3")
    add_withdraw(ok, app, bob, AGREED - AGREED // 2, sp, b"4")
    ok.execute(c, 4)
    assert helpers.read_state(app)["buyer_dep"] == 0


@pytest.mark.parametrize("buyer_first", [False, True])
def test_both_codes_in_one_group_settle_exactly_once(alice, bob, buyer_first):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)
    c = helpers.algod_client()
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = helpers.SUBMIT_FEE
    st = helpers.read_state(app)
    calls = [(bob, 1, seller_code(app, sk_s)), (alice, 2, buyer_code(app, sk_b))]
    if buyer_first:
        calls.reverse()
    atc = AtomicTransactionComposer()
    for who, role, sig in calls:
        atc.add_method_call(app_id=app, method=abi.Method.from_signature("submit_code(uint8,byte[])void"),
                            sender=who.address, sp=sp, signer=who.signer, method_args=[role, sig],
                            accounts=helpers._counterparty(st, who), **helpers._registry_refs(app, st))
    atc.execute(c, 4)
    s = helpers.read_state(app)
    assert s["settled"] == 1
    assert s["settled_by"] == calls[-1][0].address, "the last submitter in the group settles"
    assert helpers.balance(helpers.app_address(app)) == config.APP_FUND, "all deposits returned, once"
