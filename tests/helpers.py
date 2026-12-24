"""
لایه‌ی نازک بین تست‌ها و py-algorand-sdk.

همه‌ی تماس با SDK فقط اینجاست؛ اگر نسخه‌ی SDK API ای را عوض کرده بود، فقط همین فایل اصلاح می‌شود
و تست‌ها دست‌نخورده می‌مانند. هر تراکنش و هر لاگ قرارداد با logging ثبت می‌شود
(برای دیدن: pytest -s --log-cli-level=DEBUG).
"""
import base64
import contextlib
import copy
import os
import urllib.request
import logging
import pathlib
import re
import sys
from dataclasses import dataclass

from algosdk import abi, account, encoding, kmd, logic, transaction
from algosdk.atomic_transaction_composer import (
    AccountTransactionSigner,
    AtomicTransactionComposer,
    TransactionWithSigner,
)
from algosdk.error import AlgodHTTPError
from algosdk.source_map import SourceMap
from algosdk.v2client import algod
from algosdk.v2client.models import SimulateRequest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
import pytest  # noqa: E402
import registry as rg  # noqa: E402
import signing_message as sm  # noqa: E402
import open_registry as orr  # noqa: E402

log = logging.getLogger("lmarket.test")

ALGO = 1_000_000
CREATE_SIG = "create(address,address,uint64,uint64,uint64)void"

# پیام خطایی که algod برای رد شدن منطق برنامه برمی‌گرداند
REJECT_PATTERN = "assert failed|err opcode|logic eval error|rejected by ApprovalProgram"


@dataclass
class Actor:
    name: str
    address: str
    sk: str

    @property
    def signer(self):
        return AccountTransactionSigner(self.sk)


# ------------------------------------------------------------------ اتصال‌ها
def algod_client() -> algod.AlgodClient:
    return algod.AlgodClient(config.ALGOD_TOKEN, config.ALGOD_URL)


def _dispenser() -> Actor:
    """حساب پردار localnet را از KMD پیدا می‌کند (بزرگ‌ترین موجودی در کیف پول پیش‌فرض)."""
    k = kmd.KMDClient(config.KMD_TOKEN, config.KMD_URL)
    wallet = next(w for w in k.list_wallets() if w["name"] == "unencrypted-default-wallet")
    handle = k.init_wallet_handle(wallet["id"], "")
    try:
        addrs = k.list_keys(handle)
        c = algod_client()
        best = max(addrs, key=lambda a: c.account_info(a)["amount"])
        return Actor("dispenser", best, k.export_key(handle, "", best))
    finally:
        k.release_wallet_handle(handle)


_dispenser_cache: Actor | None = None


def dispenser() -> Actor:
    global _dispenser_cache
    if _dispenser_cache is None:
        _dispenser_cache = _dispenser()
        log.debug("dispenser=%s", _dispenser_cache.address)
    return _dispenser_cache


# ------------------------------------------------------------------ حساب‌ها
def send_payment(src: Actor, dst: str, amount: int) -> str:
    c = algod_client()
    txn = transaction.PaymentTxn(src.address, c.suggested_params(), dst, amount)
    txid = c.send_transaction(src.signer.sign_transactions([txn], [0])[0])
    transaction.wait_for_confirmation(c, txid, 4)
    log.debug("pay %s -> %s amount=%d txid=%s", src.name, dst[:8], amount, txid)
    return txid


def new_actor(name: str, funded: int = 12 * ALGO) -> Actor:      # 6g: سازنده MBR رجیستری را هم می‌دهد
    sk, addr = account.generate_account()
    a = Actor(name, addr, sk)
    send_payment(dispenser(), addr, funded)
    return a


def balance(addr: str) -> int:
    return algod_client().account_info(addr)["amount"]


# ------------------------------------------------------------------ برنامه‌ی کامپایل‌شده
def _build_path(suffix: str) -> pathlib.Path:
    return ROOT / config.BUILD_DIR / f"{config.CONTRACT_NAME}.{suffix}.teal"


def build_exists() -> bool:
    return _build_path("approval").exists() and _build_path("clear").exists()


def compile_teal(kind: str) -> bytes:
    """TEAL کامپایل‌شده توسط puyapy را با algod به بایت‌کد تبدیل می‌کند."""
    src = _build_path(kind).read_text(encoding="utf-8")
    return base64.b64decode(algod_client().compile(src)["result"])


# ------------------------------------------------------------------ اجرای فراخوانی‌ها
def _log_app_logs(result) -> None:
    for r in result.abi_results:
        for entry in r.tx_info.get("logs", []):
            raw = base64.b64decode(entry)
            try:
                log.debug("app-log: %s", raw.decode())
            except UnicodeDecodeError:
                log.debug("app-log(bytes): %s", raw.hex())


PAGE_SIZE = 2_048   # سقف حجم برنامه (تأییدی + clear) در هر صفحه؛ بیشتر از آن صفحه‌ی اضافه می‌خواهد (حداکثر ۳)


def extra_pages_needed(approval: bytes, clear: bytes) -> int:
    """تعداد صفحه‌ی اضافه‌ی لازم برای برنامه (هر صفحه‌ی اضافه ۰٫۱ ALGO به حداقل موجودی سازنده می‌افزاید)."""
    pages = -(-(len(approval) + len(clear)) // PAGE_SIZE)
    return max(0, pages - 1)


_factory_cache: dict = {}


def shared_factory() -> int:
    """کارخانه‌ی مشترک نشست تست (یک‌بار ساخته می‌شود؛ اگر localnet ریست شده باشد دوباره ساخته می‌شود)."""
    app_id = _factory_cache.get("id")
    if app_id is not None:
        try:
            algod_client().application_info(app_id)
            return app_id
        except AlgodHTTPError:
            pass
    app_id = deploy_factory(new_actor("factory-deployer"))
    _factory_cache["id"] = app_id
    return app_id


def deploy(creator: Actor, buyer: str, seller: str, agreed: int, due_secs: int, burn: int = 0,
           lock_secs: int | None = None) -> int:
    """معامله را از طریق کارخانه می‌سازد (create_deal با پرداخت MBR_DEAL) و app_id را برمی‌گرداند.
    اگر منطق رد کند AlgodHTTPError می‌دهد؛ ردهای کارخانه با program="Factory" سنجیده می‌شوند."""
    log.debug("deploy by=%s buyer=%s seller=%s agreed=%d due=%d", creator.name, buyer[:8], seller[:8], agreed, due_secs)
    return create_deal(shared_factory(), creator, buyer, seller, agreed, due_secs, burn, lock_secs=lock_secs)


def app_address(app_id: int) -> str:
    return logic.get_application_address(app_id)


def min_balance(addr: str) -> int:
    return algod_client().account_info(addr)["min-balance"]


def activate(app_id: int, creator: Actor, amount: int, receiver: str | None = None, burn: int = 0,
             close_to: str | None = None, fee_payer: Actor | None = None) -> None:
    """
    مرحله‌ی ۲: پرداخت به حساب قرارداد + فراخوانی activate در یک گروه.
    receiver پیش‌فرض آدرس قرارداد است؛ برای آزمودن مقصد اشتباه می‌توان عوض کرد.
    fee_payer: مثل deposit، کارمزد گروه را شخص دیگری می‌دهد (لازم برای close_to: از 6e سازنده‌ی برنامه نیست،
        پس شبکه بستن حسابش را می‌پذیرد و بدون این، کارمزد فراخوانی «overspend» می‌دهد). فقط با burn=0.
    """
    c = algod_client()
    sp = c.suggested_params()
    atc = AtomicTransactionComposer()
    pay_sp = sp
    if fee_payer is not None:
        assert burn == 0, "fee_payer is supported only without burn"
        pooled = copy.copy(sp)
        pooled.flat_fee = True
        pooled.fee = 3 * sp.min_fee
        free = copy.copy(sp)
        free.flat_fee = True
        free.fee = 0
        pay_sp = sp = free
        fee_tx = transaction.PaymentTxn(fee_payer.address, pooled, fee_payer.address, 0)
        atc.add_transaction(TransactionWithSigner(fee_tx, fee_payer.signer))
    pay = transaction.PaymentTxn(creator.address, pay_sp, receiver or app_address(app_id), amount,
                                 close_remainder_to=close_to)
    call_sp = sp
    if burn > 0:
        # تراکنش داخلی سوختن با کارمزد صفر است؛ فراخواننده کارمزد آن را هم می‌پردازد
        call_sp = copy.copy(sp)
        call_sp.flat_fee = True
        call_sp.fee = 2 * sp.min_fee
    atc.add_method_call(
        app_id=app_id,
        method=abi.Method.from_signature("activate(pay)void"),
        sender=creator.address,
        sp=call_sp,
        # سوختن یعنی تراکنش داخلی به آدرس صفر؛ این آدرس باید در فهرست حساب‌های تراکنش باشد (وگرنه «unavailable Account»)
        accounts=[encoding.encode_address(bytes(32))] if burn > 0 else None,
        signer=creator.signer,
        method_args=[TransactionWithSigner(pay, creator.signer)],
    )
    atc.execute(c, 4)


def deposit(app_id: int, who: Actor, amount: int, receiver: str | None = None,
            pay_from: Actor | None = None, close_to: str | None = None,
            fee_payer: Actor | None = None) -> None:
    """
    مرحله‌ی 3a: پرداخت + فراخوانی deposit در یک گروه.
    pay_from: پرداخت‌کننده‌ی دیگر (برای آزمودن این‌که فرستنده‌ی پرداخت باید خود فراخواننده باشد).
    fee_payer: کارمزد هر سه تراکنش را شخص دیگری می‌دهد (تراکنش صفر-مقداری پیش از پرداخت، با کارمزد سه برابر؛
        پرداخت و فراخوانی کارمزد صفر دارند). لازم برای آزمودن close_remainder_to: پرداخت با این فیلد حساب
        فرستنده را خالی می‌کند و بدون این، کارمزد فراخوانیِ بعدی از همان حساب «overspend» می‌دهد و شبکه
        پیش از اجرای قرارداد رد می‌کند (R-21؛ بخش ۳ PROGRESS).
    """
    c = algod_client()
    sp = c.suggested_params()
    payer = pay_from or who
    pay_sp = call_sp = sp
    atc = AtomicTransactionComposer()
    if fee_payer is not None:
        pooled = copy.copy(sp)
        pooled.flat_fee = True
        pooled.fee = 3 * sp.min_fee
        free = copy.copy(sp)
        free.flat_fee = True
        free.fee = 0
        pay_sp = call_sp = free
        fee_tx = transaction.PaymentTxn(fee_payer.address, pooled, fee_payer.address, 0)
        atc.add_transaction(TransactionWithSigner(fee_tx, fee_payer.signer))
    pay = transaction.PaymentTxn(payer.address, pay_sp, receiver or app_address(app_id), amount,
                                 close_remainder_to=close_to)
    atc.add_method_call(
        app_id=app_id,
        method=abi.Method.from_signature("deposit(pay)void"),
        sender=who.address,
        sp=call_sp,
        signer=who.signer,
        method_args=[TransactionWithSigner(pay, payer.signer)],
    )
    atc.execute(c, 4)


def _declare(app_id: int, who: Actor, signature: str) -> None:
    """6h2: اعلام در رجیستری کارخانه هم ثبت می‌شود؛ کارمزد دو برابر حداقل و ارجاع box معامله و rep اعلام‌کننده."""
    c = algod_client()
    st = read_state(app_id)
    factory = st["factory_id"]
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = 2 * sp.min_fee
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=app_id,
        method=abi.Method.from_signature(signature),
        sender=who.address,
        sp=sp,
        signer=who.signer,
        foreign_apps=[factory],
        boxes=[(factory, deal_box_name(app_id)), (factory, rep_box_name(who.address))],
    )
    atc.execute(c, 4)


def declare_raw(app_id: int, who: Actor, signature: str, fee: int, refs: bool) -> None:
    """اعلام با کارمزد و ارجاع دلخواه (برای آزمون رد شدن اتمی)."""
    c = algod_client()
    factory = read_state(app_id)["factory_id"]
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = fee
    extra = {"foreign_apps": [factory], "boxes": [(factory, deal_box_name(app_id)), (factory, rep_box_name(who.address))]} if refs else {}
    atc = AtomicTransactionComposer()
    atc.add_method_call(app_id=app_id, method=abi.Method.from_signature(signature), sender=who.address, sp=sp,
                        signer=who.signer, **extra)
    atc.execute(c, 4)


def mark_paid(app_id: int, who: Actor) -> None:
    """مرحله‌ی 4a: ثبت پرداخت توسط خریدار (بدون آرگومان)."""
    _declare(app_id, who, "mark_paid()void")


def mark_shipped(app_id: int, who: Actor) -> None:
    """مرحله‌ی 4b: ثبت ارسال توسط فروشنده (بدون آرگومان)."""
    _declare(app_id, who, "mark_shipped()void")


KEY_FEE = 5_000     # 6j: اثبات مالکیت کلید بودجه‌ی اضافی می‌خواهد (مثل VERIFY_FEE)
KEY_SECRETS: dict = {}   # کلید عمومی -> کلید خصوصی؛ هر تولیدکننده‌ی کلید در تست‌ها باید remember_key صدا بزند


def remember_key(signing_key) -> bytes:
    """کلید خصوصی nacl را نگه می‌دارد تا register_key و rotate_key خودشان اثبات مالکیت را امضا کنند؛ کلید عمومی را برمی‌گرداند."""
    pk = bytes(signing_key.verify_key)
    KEY_SECRETS[pk] = signing_key
    return pk


def key_proof(app_id: int, who: Actor, key: bytes, proof: bytes | None = None) -> bytes:
    """امضای اثبات مالکیت (6j). برای کلیدی که کلید خصوصی‌اش شناخته نیست، ۶۴ بایت صفر می‌فرستد
    (برای تست‌های ردشدنی که پیش از بررسی امضا رد می‌شوند)؛ ثبت واقعی چنین کلیدی با «invalid key proof» رد می‌شود."""
    if proof is not None:
        return proof
    sk = KEY_SECRETS.get(bytes(key))
    if sk is None:
        return bytes(64)
    msg = sm.build_key_proof_message(genesis_hash(), app_id, encoding.decode_address(who.address), bytes(key))
    return sk.sign(msg).signature


def _key_call(method: str, app_id: int, who: Actor, key: bytes, proof: bytes | None) -> None:
    c = algod_client()
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = KEY_FEE
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=app_id,
        method=abi.Method.from_signature(method),
        sender=who.address,
        sp=sp,
        signer=who.signer,
        method_args=[key, key_proof(app_id, who, key, proof)],
    )
    atc.execute(c, 4)


def register_key(app_id: int, who: Actor, key: bytes, proof: bytes | None = None) -> None:
    """مرحله‌ی 5a/6j: ثبت کلید عمومی Ed25519 با اثبات مالکیت (آرگومان‌ها: byte[]، byte[])."""
    _key_call("register_key(byte[],byte[])void", app_id, who, key, proof)


def rotate_key(app_id: int, who: Actor, key: bytes, proof: bytes | None = None) -> None:
    """مرحله‌ی 5a2/6j: تعویض کلید عمومی Ed25519 با اثبات مالکیت (آرگومان‌ها: byte[]، byte[])."""
    _key_call("rotate_key(byte[],byte[])void", app_id, who, key, proof)


def genesis_hash() -> bytes:
    """هش ژنسیس شبکه‌ی جاری (۳۲ بایت)؛ بخشی از پیام امضا."""
    return base64.b64decode(algod_client().suggested_params().gh)


def message(app_id: int, who: Actor, role: int) -> bytes:
    """مرحله‌ی 5b: پیام امضای ساخته‌شده توسط قرارداد (فقط‌خواندنی)."""
    c = algod_client()
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=app_id,
        method=abi.Method.from_signature("message(uint8)byte[]"),
        sender=who.address,
        sp=c.suggested_params(),
        signer=who.signer,
        method_args=[role],
    )
    res = atc.execute(c, 4)
    return bytes(res.abi_results[0].return_value)


VERIFY_FEE = 5_000   # بررسی امضا بودجه‌ی اضافی می‌خواهد؛ تراکنش‌های کمکیِ ensure_budget از همین کارمزد پرداخت می‌شوند


def verify_code(app_id: int, who: Actor, role: int, sig: bytes) -> None:
    """مرحله‌ی 5c: بررسی امضای کد تأیید (آرگومان‌ها: uint8 و byte[])؛ کارمزد ثابت VERIFY_FEE."""
    c = algod_client()
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = VERIFY_FEE
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=app_id,
        method=abi.Method.from_signature("verify_code(uint8,byte[])void"),
        sender=who.address,
        sp=sp,
        signer=who.signer,
        method_args=[role, sig],
    )
    atc.execute(c, 4)


SUBMIT_FEE = 16_000   # 6g: به‌اضافه‌ی فراخوانی داخلی record_settled روی کارخانه. ثبت کد: بودجه‌ی اضافی بررسی امضا + (با کد دوم) دو پرداخت داخلی تسویه؛ مازاد به فراخواننده برنمی‌گردد


def _submit(app_id: int, who: Actor, role: int, sig: bytes, registry: bool = True):
    c = algod_client()
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = SUBMIT_FEE
    st = read_state(app_id)
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=app_id,
        method=abi.Method.from_signature("submit_code(uint8,byte[])void"),
        sender=who.address,
        sp=sp,
        signer=who.signer,
        method_args=[role, sig],
        accounts=_counterparty(st, who),
        **(_registry_refs(app_id, st) if registry else {}),
    )
    return atc.execute(c, 4)


def _counterparty(state: dict, who: Actor) -> list:
    """تسویه به هر دو طرف پرداخت می‌کند. فرستنده خودبه‌خود در دسترس است، پس فقط طرف مقابل ارجاع داده می‌شود
    (6h: سقف ۸ ارجاع در هر تراکنش = ۱ حساب + ۱ برنامه + ۶ box)."""
    return [a for a in (state["buyer"], state["seller"]) if a != who.address][:1]


def simulate_submit_code(app_id: int, who: Actor, role: int, sig: bytes) -> dict:
    """
    اجرای شبیه‌سازی‌شده‌ی submit_code بدون ثبت تراکنش در شبکه؛ برای اندازه‌گیری بودجه‌ی opcode.
    ساخت گروه، کارمزد و فهرست حساب‌ها دقیقاً با مسیر واقعی _submit یکسان است.
    """
    c = algod_client()
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = SUBMIT_FEE
    st = read_state(app_id)
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=app_id,
        method=abi.Method.from_signature("submit_code(uint8,byte[])void"),
        sender=who.address,
        sp=sp,
        signer=who.signer,
        method_args=[role, sig],
        accounts=_counterparty(st, who),
        **_registry_refs(app_id, st),
    )
    # simulate فقط مسیر اجرا و بودجه را می‌سنجد؛ وضعیت زنجیره را تغییر نمی‌دهد.
    return atc.simulate(c).simulate_response


def submit_code(app_id: int, who: Actor, role: int, sig: bytes, registry: bool = True) -> None:
    """مرحله‌ی 5d/6a: ثبت کد تأیید توسط طرف مقابل (آرگومان‌ها: uint8 و byte[])؛ کارمزد ثابت SUBMIT_FEE."""
    _submit(app_id, who, role, sig, registry)


def submit_code_logs(app_id: int, who: Actor, role: int, sig: bytes) -> list:
    """مثل submit_code ولی logهای تراکنش برنامه را (به‌صورت bytes) برمی‌گرداند."""
    res = _submit(app_id, who, role, sig)
    return [base64.b64decode(x) for x in res.abi_results[0].tx_info.get("logs", [])]


WITHDRAW_FEE = 2_000   # کارمزد تراکنش بیرونی + تراکنش داخلی، که فراخواننده می‌پردازد


def withdraw(app_id: int, who: Actor, amount: int) -> None:
    """مرحله‌ی 3a: برداشت از واریزی خود؛ کارمزد ثابت WITHDRAW_FEE است."""
    c = algod_client()
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = WITHDRAW_FEE
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=app_id,
        method=abi.Method.from_signature("withdraw(uint64)void"),
        sender=who.address,
        sp=sp,
        signer=who.signer,
        method_args=[amount],
    )
    atc.execute(c, 4)


def raw_app_txn(sender: Actor, kind: str, app_id: int) -> None:
    """update/delete خام (بدون ABI)؛ برای آزمودن این‌که برنامه تغییرناپذیر است."""
    c = algod_client()
    sp = c.suggested_params()
    if kind == "update":
        prog = compile_teal("clear")  # هر برنامه‌ی معتبر؛ هدف فقط رد شدن است
        txn = transaction.ApplicationUpdateTxn(sender.address, sp, app_id, prog, prog)
    elif kind == "delete":
        txn = transaction.ApplicationDeleteTxn(sender.address, sp, app_id)
    elif kind == "optin":
        txn = transaction.ApplicationOptInTxn(sender.address, sp, app_id)
    else:
        raise ValueError(kind)
    txid = c.send_transaction(sender.signer.sign_transactions([txn], [0])[0])
    transaction.wait_for_confirmation(c, txid, 4)


DELETE_FEE = 3_000   # تراکنش بیرونی + close_open (6h) + پرداخت داخلی بستن حساب، که فراخواننده می‌پردازد


def delete_app(app_id: int, who: Actor) -> list:
    """مرحله‌ی 6b: حذف برنامه (DeleteApplication) با کارمزد کافی برای پرداخت داخلی؛ logها را (bytes) برمی‌گرداند."""
    c = algod_client()
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = DELETE_FEE
    st = read_state(app_id) if app_exists(app_id) else None
    refs = {}
    if st is not None and st["settled"] == 0:          # 6h: پاک‌سازی، boxهای معامله‌ی باز را روی کارخانه می‌بندد
        factory = st["factory_id"]
        names = (deal_box_name(app_id), rep_box_name(st["buyer"]), rep_box_name(st["seller"]),
                 *_open_names(app_id, st))                  # 6h2: close_open شمارنده‌های رهاسازی را در rep می‌نویسد
        refs = {"foreign_apps": [factory], "boxes": [(factory, n) for n in names]}
    txn = transaction.ApplicationDeleteTxn(who.address, sp, app_id, **refs)
    txid = c.send_transaction(who.signer.sign_transactions([txn], [0])[0])
    info = transaction.wait_for_confirmation(c, txid, 4)
    return [base64.b64decode(x) for x in info.get("logs", [])]


# ------------------------------------------------------------------ دلیل رد شدن
def _message_from_teal(lines: list, idx: int):
    """
    puyapy پیام هر assert را کنار همان خط TEAL می‌نویسد، مثلاً `assert // agreed below minimum`.
    خط نگاشت‌شده را (با تحمل خطای ±۱ در شماره‌گذاری) پیدا می‌کنیم و پیام را برمی‌گردانیم.
    """
    for j in (idx, idx - 1, idx + 1):
        if 0 <= j < len(lines):
            code, _, comment = lines[j].partition("//")
            parts = code.split()
            if parts and parts[0] in ("assert", "err") and comment.strip():
                return comment.strip()
    return None


_sourcemap_cache: dict = {}


def failure_reason(exc: Exception, program: str = config.CONTRACT_NAME):
    """پیام assert قرارداد را از روی pc موجود در خطای algod و نقشه‌ی منبع برمی‌گرداند (یا None).
    program: نام قراردادی که assert در آن شکسته (پیش‌فرض Lmarket؛ برای کارخانه "Factory")."""
    text = str(exc)
    # algod نام برنامه را نمی‌گوید، فقط شناسه‌ی برنامه‌ی شکست‌خورده (app=..., pc=...). اگر آن شناسه کارخانه‌ای باشد
    # که همین نشست آزمون ساخته، نقشه‌ی منبع کارخانه به‌کار می‌رود تا pc کارخانه با نقشه‌ی Lmarket خوانده نشود.
    located = re.search(r"app=(\d+), pc=(\d+)", text)
    if located and int(located.group(1)) in _FACTORY_APP_IDS:
        program = FACTORY_NAME
    m = re.search(r"pc=(\d+)", text)
    if not m:
        return None
    if program not in _sourcemap_cache:
        path = ROOT / config.BUILD_DIR / f"{program}.approval.teal"
        src = path.read_text(encoding="utf-8")
        res = algod_client().compile(src, source_map=True)
        _sourcemap_cache[program] = (SourceMap(res["sourcemap"]), src.splitlines())
    sm, lines = _sourcemap_cache[program]
    line = sm.get_line_for_pc(int(m.group(1)))
    if line is None:
        return None
    return _message_from_teal(lines, line)


@contextlib.contextmanager
def rejected(expected_reason: str, program: str = config.CONTRACT_NAME):
    """بلاک باید با همین پیام assert رد شود؛ پذیرفته شدن یا رد شدن به دلیل دیگر، تست را می‌شکند.
    program: قراردادی که assert در آن انتظار می‌رود (پیش‌فرض Lmarket؛ برای کارخانه "Factory")."""
    try:
        yield
    except AlgodHTTPError as e:
        reason = failure_reason(e) if program == config.CONTRACT_NAME else failure_reason(e, program)
        assert reason is not None and reason == expected_reason, (
            f"rejected for the wrong reason: got {reason!r}, expected {expected_reason!r}; raw error: {e}")
        log.debug("rejected as expected: %s", reason)
    else:
        pytest.fail(f"call was accepted but should have been rejected ({expected_reason!r})")


# ------------------------------------------------------------------ خواندن وضعیت
# فیلدهای حساب (آدرس)؛ بقیه‌ی مقدارهای ۳۲بایتی (کلیدهای Ed25519) بایت خام می‌مانند (R-26)
ADDRESS_FIELDS = frozenset({"creator", "buyer", "seller", "locked_by", "settled_by"})


def read_state(app_id: int) -> dict:
    """حافظه‌ی سراسری قرارداد؛ مقدارهای ۳۲بایتی به آدرس تبدیل می‌شوند."""
    out = {}
    params = algod_client().application_info(app_id)["params"]
    for kv in params.get("global-state", []):
        key = base64.b64decode(kv["key"]).decode()
        v = kv["value"]
        if v["type"] == 2:
            out[key] = v.get("uint", 0)
        else:
            raw = base64.b64decode(v["bytes"])
            out[key] = encoding.encode_address(raw) if key in ADDRESS_FIELDS else raw
    log.debug("state app=%d %s", app_id, out)
    return out


def withdraw_logs(app_id: int, who: Actor, amount: int) -> list:
    """مرحله‌ی 5f: مثل withdraw ولی logهای تراکنش برنامه را (به‌صورت bytes) برمی‌گرداند."""
    c = algod_client()
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = WITHDRAW_FEE
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=app_id,
        method=abi.Method.from_signature("withdraw(uint64)void"),
        sender=who.address,
        sp=sp,
        signer=who.signer,
        method_args=[amount],
    )
    res = atc.execute(c, 4)
    return [base64.b64decode(x) for x in res.abi_results[0].tx_info.get("logs", [])]

# ------------------------------------------------------------------ مرحله‌ی 6e: ساخت معامله از طریق کارخانه
FACTORY_NAME = "Factory"
_FACTORY_APP_IDS: set = set()   # شناسه‌ی کارخانه‌هایی که این نشست ساخته؛ برای انتخاب نقشه‌ی منبع در failure_reason
FACTORY_FUND = 2 * ALGO          # موجودی اولیه‌ی حساب کارخانه (فقط برای حداقل موجودی خودش؛ مدیری برای برداشت نیست)
CREATE_DEAL_SIG = "create_deal(pay,address,address,uint64,uint64,uint64,uint64)uint64"   # 6i: آرگومان آخر lock_secs
CREATE_DEAL_FEE = 3_000          # کارمزد ثابت فراخوانی: تراکنش بیرونی + ساخت داخلی + بازگشت داخلی مازاد (فراخواننده می‌پردازد)
DEAL_BOX_PREFIX = b"deal:"


DIRECT_CREATE_SIG = "create(address,address,address,uint64,uint64,uint64,uint64)void"   # 6i: آرگومان آخر lock_secs


def deploy_direct(creator: Actor, buyer: str, seller: str, agreed: int, due_secs: int, burn: int = 0,
                  lock_secs: int | None = None) -> int:
    """ساخت مستقیم Lmarket بدون کارخانه، با امضای هفت‌آرگومانی فعلی. فقط برای آزمودن این‌که ساخت مستقیم رد می‌شود."""
    c = algod_client()
    approval, clear = compile_teal("approval"), compile_teal("clear")
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=0,
        method=abi.Method.from_signature(DIRECT_CREATE_SIG),
        sender=creator.address,
        sp=c.suggested_params(),
        signer=creator.signer,
        method_args=[creator.address, buyer, seller, agreed, due_secs, burn,
                     config.MAX_DUE_SECS if lock_secs is None else lock_secs],
        on_complete=transaction.OnComplete.NoOpOC,
        approval_program=approval,
        clear_program=clear,
        global_schema=transaction.StateSchema(config.GLOBAL_UINTS, config.GLOBAL_BYTES),
        local_schema=transaction.StateSchema(0, 0),
        extra_pages=extra_pages_needed(approval, clear),
    )
    result = atc.execute(c, 4)
    return c.pending_transaction_info(result.tx_ids[0])["application-index"]


def deploy_factory(deployer: Actor) -> int:
    """کارخانه را می‌سازد و برای حداقل موجودی خودش پول می‌ریزد؛ app_id را برمی‌گرداند."""
    c = algod_client()
    path = lambda kind: ROOT / config.BUILD_DIR / f"{FACTORY_NAME}.{kind}.teal"  # noqa: E731
    approval = base64.b64decode(c.compile(path("approval").read_text(encoding="utf-8"))["result"])
    clear = base64.b64decode(c.compile(path("clear").read_text(encoding="utf-8"))["result"])
    # ساخت خام (بدون ABI): کارخانه باید ساخت bare بپذیرد (در 6e اضافه می‌شود)
    txn = transaction.ApplicationCreateTxn(
        deployer.address, c.suggested_params(), transaction.OnComplete.NoOpOC, approval, clear,
        transaction.StateSchema(0, 0), transaction.StateSchema(0, 0),
        extra_pages=extra_pages_needed(approval, clear),
    )
    txid = c.send_transaction(deployer.signer.sign_transactions([txn], [0])[0])
    app_id = transaction.wait_for_confirmation(c, txid, 4)["application-index"]
    send_payment(deployer, app_address(app_id), FACTORY_FUND)
    _FACTORY_APP_IDS.add(app_id)
    log.debug("factory deployed app_id=%d", app_id)
    return app_id


def expected_mbr_deal() -> int:
    """حداقل موجودی دقیقی که ساخت یک معامله روی حساب کارخانه قفل می‌کند (برنامه + schema + صفحه‌ی اضافه + box).
    فرمول از قواعد algod است (۰٫۱ ALGO پایه، ۰٫۱ برای هر صفحه‌ی اضافه، ۰٫۰۲۸۵ برای هر uint، ۰٫۰۵ برای هر بایت،
    box: ۲٬۵۰۰ + ۴۰۰ × (طول نام + طول مقدار)) و با اندازه‌گیری R-08 همخوان است (۱٫۴۳۳۵ ALGO بدون box)."""
    approval, clear = compile_teal("approval"), compile_teal("clear")
    program = 100_000 * (1 + extra_pages_needed(approval, clear))
    schema = 28_500 * config.GLOBAL_UINTS + 50_000 * config.GLOBAL_BYTES
    box = 2_500 + 400 * (len(DEAL_BOX_PREFIX) + 8 + 32)
    return program + schema + box + 2 * orr.OPEN_MBR      # 6h: دو box «معامله‌ی باز»


def next_app_id() -> int:
    """شناسه‌ی برنامه‌ای که گروه بعدی [پرداخت، create_deal] می‌سازد: شمارنده‌ی تراکنش آخرین بلوک + ۳
    (پرداخت = +۱، فراخوانی = +۲، ساخت داخلی = +۳). برای ارجاع box پیش از اجرا لازم است."""
    c = algod_client()
    return c.block_info(c.status()["last-round"])["block"]["tc"] + 3


def deal_box_name(app_id: int) -> bytes:
    return DEAL_BOX_PREFIX + app_id.to_bytes(8, "big")


def _simulated_app_id(atc: AtomicTransactionComposer) -> int | None:
    """
    شناسه‌ی برنامه‌ای که گروه می‌سازد، از simulate با allow_unnamed_resources (ارجاع box حدسی مهم نیست).
    هر شکست (از جمله رد شدن مورد انتظار تست) None می‌دهد تا ارسال واقعی همان خطای همیشگی را بدهد.
    """
    try:
        req = SimulateRequest(txn_groups=[], allow_unnamed_resources=True)
        res = atc.simulate(algod_client(), req).simulate_response
        for item in res["txn-groups"][0]["txn-results"]:
            for inner in item["txn-result"].get("inner-txns", []):
                if inner.get("application-index"):
                    return int(inner["application-index"])
    except Exception as err:  # noqa: BLE001 - فقط برای بازگشت به حدس
        log.debug("create_deal: simulate could not tell the app id (%s)", type(err).__name__)
    return None


def create_deal(*args, **kwargs) -> int:
    """
    6h4: حدس next_app_id ممکن است با تراکنش‌های هم‌زمان یا بلوک عقب‌مانده غلط شود. فقط برای همین خطا
    (ارجاع box نامعتبر) تا سه بار دوباره حدس می‌زند؛ هر خطای دیگر، از جمله ردهای مورد انتظار تست‌ها، فوراً
    بالا می‌رود. منطق قرارداد و مقدارهای مورد انتظار تست‌ها تغییر نمی‌کند.
    """
    for attempt in range(3):
        try:
            return _create_deal_once(*args, **kwargs)
        except AlgodHTTPError as err:
            if "invalid Box reference" not in str(err) or attempt == 2:
                raise
            log.debug("create_deal: app id guess was stale, retrying (%d)", attempt + 1)


def _create_deal_once(factory_id: int, who: Actor, buyer: str, seller: str, agreed: int, due_secs: int, burn: int = 0,
                      pay_amount: int | None = None, receiver: str | None = None, pay_from: Actor | None = None,
                      close_to: str | None = None, lock_secs: int | None = None) -> int:
    """
    مرحله‌ی 6e: پرداخت به کارخانه + create_deal در یک گروه؛ app_id معامله را برمی‌گرداند.
    pay_amount پیش‌فرض expected_mbr_deal() است؛ receiver، pay_from و close_to برای آزمودن پرداخت نادرست.
    close_to: پرداخت حساب فرستنده را می‌بندد؛ پس کل کارمزد گروه روی خود پرداخت جمع می‌شود (fee pooling) و
    کارمزد فراخوانی صفر است، وگرنه گروه پیش از رسیدن به شرط قرارداد با overspend رد می‌شود.
    6i: lock_secs (مهلت قفل) پیش‌فرض config.MAX_DUE_SECS است تا رفتار همه‌ی تست‌های پیشین عوض نشود.
    """
    c = algod_client()
    sp = c.suggested_params()
    amount = expected_mbr_deal() + registry_mbr_due(factory_id, buyer, seller) if pay_amount is None else pay_amount
    payer = pay_from or who
    call_sp = copy.copy(sp)
    call_sp.flat_fee = True
    call_sp.fee = CREATE_DEAL_FEE
    pay_sp = sp
    if close_to is not None:
        pay_sp = copy.copy(sp)
        pay_sp.flat_fee = True
        pay_sp.fee = sp.min_fee + CREATE_DEAL_FEE
        call_sp.fee = 0
    def build(guess: int) -> AtomicTransactionComposer:
        atc = AtomicTransactionComposer()
        pay = transaction.PaymentTxn(payer.address, pay_sp, receiver or app_address(factory_id), amount,
                                     close_remainder_to=close_to)
        atc.add_method_call(
            app_id=factory_id,
            method=abi.Method.from_signature(CREATE_DEAL_SIG),
            sender=who.address,
            sp=call_sp,
            signer=who.signer,
            method_args=[TransactionWithSigner(pay, payer.signer), buyer, seller, agreed, due_secs, burn,
                         config.MAX_DUE_SECS if lock_secs is None else lock_secs],
            boxes=[(0, deal_box_name(guess)), (0, rep_box_name(buyer)), (0, rep_box_name(seller)),
                   (0, pair_box_name(buyer, seller)),
                   (0, open_box_name(buyer, guess)), (0, open_box_name(seller, guess))],
        )
        return atc

    guess = next_app_id()                                         # یک بار؛ هر سه ارجاع box باید یک شناسه داشته باشند
    discovered = _simulated_app_id(build(guess))                  # 6k: شناسه‌ی واقعی از simulate؛ شکست ⇒ همان حدس
    atc = build(discovered if discovered is not None else guess)
    result = atc.execute(c, 4)
    app_id = result.abi_results[0].return_value
    log.debug("create_deal by=%s factory=%d app_id=%d", who.name, factory_id, app_id)
    return app_id


def read_deal_box(factory_id: int, app_id: int) -> bytes:
    """مقدار box معامله در کارخانه (آدرس ثبت‌کننده، ۳۲ بایت)."""
    res = algod_client().application_box_by_name(factory_id, deal_box_name(app_id))
    return base64.b64decode(res["value"])


def address_bytes(addr: str) -> bytes:
    """آدرس را به ۳۲ بایت خام تبدیل می‌کند (برای مقایسه با مقدار box)."""
    return encoding.decode_address(addr)


def app_creator(app_id: int) -> str:
    return algod_client().application_info(app_id)["params"]["creator"]


# ------------------------------------------------------------------ مرحله‌ی 6f: بازپس‌گیری MBR معامله‌ی حذف‌شده
RECLAIM_SIG = "reclaim(uint64)void"
RECLAIM_FEE = 2_000              # تراکنش بیرونی + پرداخت داخلی (کارمزد داخلی صفر؛ فراخواننده می‌پردازد)


def reclaim(factory_id: int, who: Actor, app_id: int, fee: int | None = None) -> None:
    """فراخوانی reclaim روی کارخانه؛ box معامله و خود برنامه‌ی معامله (برای app_params_get) ارجاع داده می‌شوند.
    fee پیش‌فرض RECLAIM_FEE است؛ مقدار کمتر برای آزمودن این‌که کارخانه کارمزد داخلی را نمی‌پردازد."""
    c = algod_client()
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = RECLAIM_FEE if fee is None else fee
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=factory_id,
        method=abi.Method.from_signature(RECLAIM_SIG),
        sender=who.address,
        sp=sp,
        signer=who.signer,
        method_args=[app_id],
        foreign_apps=[app_id],
        boxes=[(0, deal_box_name(app_id))],
    )
    atc.execute(c, 4)


def deal_box_exists(factory_id: int, app_id: int) -> bool:
    """آیا box معامله هنوز روی کارخانه هست؟ فقط خطای 404 «نیست» حساب می‌شود."""
    try:
        read_deal_box(factory_id, app_id)
    except AlgodHTTPError as e:
        if e.code != 404:
            raise
        return False
    return True


def app_exists(app_id: int) -> bool:
    try:
        algod_client().application_info(app_id)
    except AlgodHTTPError as e:
        if e.code != 404:
            raise
        return False
    return True


# ------------------------------------------------------------------ مرحله‌ی 6g: رجیستری اعتبار
RECORD_SIG = "record_settled(uint64)void"


def rep_box_name(addr: str) -> bytes:
    return rg.rep_name(address_bytes(addr))


def pair_box_name(a: str, b: str) -> bytes:
    return rg.pair_name(address_bytes(a), address_bytes(b))


def read_box(app_id: int, name: bytes) -> bytes | None:
    """مقدار box یا None اگر وجود ندارد (فقط خطای 404)."""
    try:
        res = algod_client().application_box_by_name(app_id, name)
    except AlgodHTTPError as e:
        if e.code != 404:
            raise
        return None
    return base64.b64decode(res["value"])


def read_rep(factory_id: int, addr: str) -> dict | None:
    raw = read_box(factory_id, rep_box_name(addr))
    return None if raw is None else rg.decode_rep(raw)


def read_pair(factory_id: int, a: str, b: str) -> dict | None:
    raw = read_box(factory_id, pair_box_name(a, b))
    return None if raw is None else rg.decode_pair(raw)


def registry_mbr_due(factory_id: int, buyer: str, seller: str) -> int:
    """MBR boxهای رجیستری که هنوز ساخته نشده‌اند و create_deal باید همراه MBR_DEAL بگیرد."""
    due = sum(rg.REP_MBR for a in {buyer, seller} if read_box(factory_id, rep_box_name(a)) is None)
    if buyer != seller and read_box(factory_id, pair_box_name(buyer, seller)) is None:
        due += rg.PAIR_MBR
    return due


def _open_names(app_id: int, state: dict) -> tuple:
    return open_box_name(state["buyer"], app_id), open_box_name(state["seller"], app_id)


def _registry_refs(app_id: int, state: dict) -> dict:
    """ارجاع‌هایی که تسویه برای نوشتن رجیستری لازم دارد: برنامه‌ی کارخانه و ۴ box آن."""
    factory = state["factory_id"]
    names = (deal_box_name(app_id), rep_box_name(state["buyer"]), rep_box_name(state["seller"]),
             pair_box_name(state["buyer"], state["seller"]), *_open_names(app_id, state))
    return {"foreign_apps": [factory], "boxes": [(factory, n) for n in names]}


def record_settled_direct(factory_id: int, who: Actor, app_id: int) -> None:
    """فراخوانی مستقیم record_settled توسط یک کاربر (باید رد شود)."""
    c = algod_client()
    st = read_state(app_id)
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = 4 * sp.min_fee
    names = (deal_box_name(app_id), rep_box_name(st["buyer"]), rep_box_name(st["seller"]),
             pair_box_name(st["buyer"], st["seller"]))
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=factory_id, method=abi.Method.from_signature(RECORD_SIG), sender=who.address, sp=sp,
        signer=who.signer, method_args=[app_id], foreign_apps=[app_id], boxes=[(0, n) for n in names],
    )
    atc.execute(c, 4)


def record_declared_direct(factory_id: int, who: Actor, app_id: int, role: int) -> None:
    """فراخوانی مستقیم record_declared توسط یک کاربر (باید رد شود)."""
    c = algod_client()
    st = read_state(app_id)
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = 4 * sp.min_fee
    names = (deal_box_name(app_id), rep_box_name(st["buyer"]), rep_box_name(st["seller"]))
    atc = AtomicTransactionComposer()
    atc.add_method_call(
        app_id=factory_id, method=abi.Method.from_signature("record_declared(uint64,uint64)void"), sender=who.address,
        sp=sp, signer=who.signer, method_args=[app_id, role], foreign_apps=[app_id], boxes=[(0, n) for n in names],
    )
    atc.execute(c, 4)


# برنامه‌ی بیگانه‌ی ساده: دو آرگومان خود را با یک تراکنش داخلی به برنامه‌ی Applications[1] می‌فرستد
PROXY_TEAL = """#pragma version 10
txn ApplicationID
bz done
itxn_begin
int appl
itxn_field TypeEnum
txna Applications 1
itxn_field ApplicationID
txna ApplicationArgs 0
itxn_field ApplicationArgs
txna ApplicationArgs 1
itxn_field ApplicationArgs
int 0
itxn_field Fee
itxn_submit
done:
int 1
"""


def deploy_proxy(deployer: Actor) -> int:
    c = algod_client()
    approval = base64.b64decode(c.compile(PROXY_TEAL)["result"])
    clear = base64.b64decode(c.compile("#pragma version 10\nint 1")["result"])
    txn = transaction.ApplicationCreateTxn(
        deployer.address, c.suggested_params(), transaction.OnComplete.NoOpOC, approval, clear,
        transaction.StateSchema(0, 0), transaction.StateSchema(0, 0))
    txid = c.send_transaction(deployer.signer.sign_transactions([txn], [0])[0])
    app_id = transaction.wait_for_confirmation(c, txid, 4)["application-index"]
    send_payment(deployer, app_address(app_id), 100_000)
    return app_id


def proxy_call(proxy_id: int, who: Actor, factory_id: int, signature: str, app_id: int) -> None:
    """برنامه‌ی بیگانه متد signature کارخانه را با آرگومان app_id صدا می‌زند."""
    c = algod_client()
    st = read_state(app_id)
    sp = c.suggested_params()
    sp.flat_fee = True
    sp.fee = 4 * sp.min_fee
    names = (deal_box_name(app_id), rep_box_name(st["buyer"]), rep_box_name(st["seller"]),
             pair_box_name(st["buyer"], st["seller"]))
    txn = transaction.ApplicationNoOpTxn(
        who.address, sp, proxy_id,
        app_args=[abi.Method.from_signature(signature).get_selector(), app_id.to_bytes(8, "big")],
        foreign_apps=[factory_id, app_id], boxes=[(factory_id, n) for n in names])
    txid = c.send_transaction(who.signer.sign_transactions([txn], [0])[0])
    transaction.wait_for_confirmation(c, txid, 4)


@contextlib.contextmanager
def rejected_inner(expected_reason: str, program: str = FACTORY_NAME):
    """رد شدن در تراکنش داخلی: خطای algod چند pc دارد (برنامه‌ی درونی و بیرونی)؛ همه سنجیده می‌شوند."""
    try:
        yield
    except AlgodHTTPError as e:
        reasons = [failure_reason(Exception(f"pc={pc}"), program) for pc in re.findall(r"pc=(\d+)", str(e))]
        assert expected_reason in reasons, (
            f"rejected for the wrong reason: got {reasons!r}, expected {expected_reason!r}; raw error: {e}")
    else:
        pytest.fail(f"call was accepted but should have been rejected ({expected_reason!r})")


def set_timestamp_offset(seconds: int) -> None:
    """فقط localnet در حالت dev: فاصله‌ی زمانی هر بلوک تازه (۰ = ساعت واقعی)."""
    req = urllib.request.Request(
        f"{config.ALGOD_URL}/v2/devmode/blocks/offset/{seconds}", data=b"", method="POST",
        headers={"X-Algo-API-Token": config.ALGOD_TOKEN})
    with urllib.request.urlopen(req, timeout=30) as res:
        assert res.status == 200, f"could not set timestamp offset: HTTP {res.status}"
    if seconds:
        # 6k: Global.latest_timestamp زمان بلوک «پیشین» است؛ پس یک بلوک خالی با زمان تازه می‌سازیم تا
        # فراخوانی بعدی همان زمان را ببیند (بدون آن، اثر offset یک بلوک دیرتر دیده می‌شد).
        d = dispenser()
        c = algod_client()
        txn = transaction.PaymentTxn(d.address, c.suggested_params(), d.address, 0, note=os.urandom(8))
        txid = c.send_transaction(d.signer.sign_transactions([txn], [0])[0])
        transaction.wait_for_confirmation(c, txid, 4)


# ------------------------------------------------------------------ مرحله‌ی 6h: معامله‌ی باز (فقط خواندن)
def list_box_names(app_id: int) -> list:
    """نام همه‌ی boxهای یک برنامه (خام)؛ شمارش معامله‌ی باز فقط از روی همین نام‌هاست."""
    res = algod_client().application_boxes(app_id)
    return [base64.b64decode(b["name"]) for b in res.get("boxes", [])]


def open_box_name(addr: str, app_id: int) -> bytes:
    return orr.open_name(address_bytes(addr), app_id)


def read_open(factory_id: int, addr: str, app_id: int) -> dict | None:
    """مقدار box معامله‌ی باز یک کیف پول یا None اگر نیست."""
    raw = read_box(factory_id, open_box_name(addr, app_id))
    return None if raw is None else orr.decode(raw)


def open_deals(factory_id: int, addr: str) -> list:
    """app_idهای باز یک کیف پول (مرتب)، فقط از روی نام boxهای کارخانه."""
    return orr.open_ids(list_box_names(factory_id), address_bytes(addr))


__all__ = ["ALGO", "Actor", "AlgodHTTPError", "REJECT_PATTERN", "rejected"]
