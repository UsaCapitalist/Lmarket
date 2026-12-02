"""
مرحله‌ی 6c2 · R-07: به‌جای تراکنش `pay`، تراکنش دیگری (`axfer`) در گروه `activate` و `deposit` گذاشته می‌شود.

انتظار: قرارداد باید رد کند و حالتش تغییر نکند. اگر رد نکند، تست قرمز است و راه‌حل
`assert pay.type_enum == TransactionType.Payment` در `activate` و `deposit` است (RISKS R-07).

دو نکته درباره‌ی این تست:
- روی ASA لازم است گیرنده opt-in کرده باشد؛ پس تراکنش `axfer` اینجا opt-in خودِ فراخواننده است
  (مقدار صفر، گیرنده = فرستنده). آنچه آزموده می‌شود «نوع تراکنش در جایگاه پرداخت» است، نه ارسال دارایی به قرارداد.
- پیام رد `transaction type is pay` است: روتر تولیدشده‌ی puyapy نوع تراکنش را خودش چک می‌کند؛ پس
  `assert pay.type_enum == ...` در قرارداد لازم نیست (R-07 بدون تغییر قرارداد بسته شد). هر پیام دیگری یا
  `None` تست را می‌شکند و پیام واقعی در خروجی چاپ می‌شود.
"""
import helpers
from algosdk import abi, transaction
from algosdk.error import AlgodHTTPError
from helpers import ALGO

import config

DAY = 86_400

# پیام چک نوعِ تولیدشده توسط puyapy (مشاهده‌شده روی localnet مالک، ۲۰۲۶-۱۲-۰۱)
ACCEPTED_REASONS = ("transaction type is pay",)


def _make_asset(creator) -> int:
    c = helpers.algod_client()
    tx = transaction.AssetConfigTxn(
        creator.address, c.suggested_params(), total=1_000, decimals=0, default_frozen=False,
        manager=creator.address, unit_name="PHX", asset_name="phantom", strict_empty_address_check=False)
    txid = c.send_transaction(tx.sign(creator.sk))
    return transaction.wait_for_confirmation(c, txid, 4)["asset-index"]


def _call_with_axfer(app_id: int, caller, method_sig: str, asset_id: int):
    """گروه [axfer, app call]. جایگاه آرگومان `pay` را یک axfer پر می‌کند (بدون کنترل نوع در SDK)."""
    c = helpers.algod_client()
    sp = c.suggested_params()
    axfer = transaction.AssetTransferTxn(caller.address, sp, caller.address, 0, asset_id)
    call = transaction.ApplicationNoOpTxn(
        caller.address, sp, app_id, app_args=[abi.Method.from_signature(method_sig).get_selector()])
    transaction.assign_group_id([axfer, call])
    c.send_transactions([axfer.sign(caller.sk), call.sign(caller.sk)])


def _assert_rejected_as_wrong_type(exc: AlgodHTTPError):
    reason = helpers.failure_reason(exc)
    assert reason in ACCEPTED_REASONS, (
        f"rejected for an unexpected reason: got {reason!r}, expected one of {ACCEPTED_REASONS}; raw error: {exc}")
    print(f"R-07 rejection reason: {reason!r}")


def test_activate_rejects_axfer_in_pay_slot(alice, bob):
    app = helpers.deploy(alice, bob.address, alice.address, 5 * ALGO, 7 * DAY)
    asset = _make_asset(alice)
    try:
        _call_with_axfer(app, alice, "activate(pay)void", asset)
    except AlgodHTTPError as e:
        _assert_rejected_as_wrong_type(e)
    else:
        raise AssertionError("activate accepted an axfer in the pay slot (R-07 confirmed)")
    assert helpers.read_state(app).get("activated", 0) == 0
    # شاهد: همان قرارداد با پرداخت واقعی فعال می‌شود
    helpers.activate(app, alice, config.APP_FUND)
    assert helpers.read_state(app)["activated"] == 1


def test_deposit_rejects_axfer_in_pay_slot(alice, bob):
    app = helpers.deploy(alice, bob.address, alice.address, 5 * ALGO, 7 * DAY)
    helpers.activate(app, alice, config.APP_FUND)
    asset = _make_asset(alice)
    try:
        _call_with_axfer(app, bob, "deposit(pay)void", asset)
    except AlgodHTTPError as e:
        _assert_rejected_as_wrong_type(e)
    else:
        raise AssertionError("deposit accepted an axfer in the pay slot (R-07 confirmed)")
    assert helpers.read_state(app).get("buyer_dep", 0) == 0
    # شاهد: واریز واقعی همان طرف پذیرفته می‌شود
    helpers.deposit(app, bob, 1 * ALGO)
    assert helpers.read_state(app)["buyer_dep"] == 1 * ALGO
