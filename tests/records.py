"""
رمزگشای خالص رکوردهای log قرارداد (بدون زنجیره). رابط جاوااسکریپت و ابزار اعتبار باید همین قالب را بخوانند.

رکورد برداشت (5f): EVENT:withdrawn_v1(18 بایت ASCII) | برداشت‌کننده(1: B خریدار، S فروشنده) | مبلغ(8) | زمان(8)
                    | قفل‌بودن(1) | واریزی طرف مقابل(8) | واریزی باقی‌مانده‌ی برداشت‌کننده(8)  → ۵۲ بایت

رکورد تسویه (6a): EVENT:settled_v1(16 بایت ASCII) | نسخه(1) | app_id(8) | خریدار(32) | فروشنده(32) | سازنده(32)
                  | تکمیل‌کننده‌ی قفل(32) | فرستنده‌ی کد دوم(32) | سپس ۲۰ عدد ۸بایتی به این ترتیب:
                  agreed, burn, due_secs, created_at, activated_at, first_dep_at, locked_at, paid_at, shipped_at,
                  seller_code_at, buyer_code_at, settled_at, buyer_refund, seller_refund,
                  buyer_key_n, seller_key_n, buyer_dep_n, seller_dep_n, buyer_wd_n, seller_wd_n  → ۳۴۵ بایت
"""

WITHDRAW_PREFIX = b"EVENT:withdrawn_v1"
WITHDRAW_LEN = 52


def decode_withdraw(raw: bytes) -> dict:
    assert raw.startswith(WITHDRAW_PREFIX) and len(raw) == WITHDRAW_LEN, raw.hex()
    b = raw[len(WITHDRAW_PREFIX):]
    n = lambda x: int.from_bytes(x, "big")
    return {
        "who": b[0:1].decode(),
        "amount": n(b[1:9]),
        "time": n(b[9:17]),
        "locked": b[17],
        "other_dep": n(b[18:26]),
        "own_after": n(b[26:34]),
    }


def withdraw_records(logs: list) -> list:
    return [decode_withdraw(x) for x in logs if x.startswith(WITHDRAW_PREFIX)]


SETTLED_PREFIX = b"EVENT:settled_v1"
SETTLED_NUMBERS = (
    "agreed", "burn", "due_secs", "created_at", "activated_at", "first_dep_at", "locked_at", "paid_at",
    "shipped_at", "seller_code_at", "buyer_code_at", "settled_at", "buyer_refund", "seller_refund",
    "buyer_key_n", "seller_key_n", "buyer_dep_n", "seller_dep_n", "buyer_wd_n", "seller_wd_n",
)
SETTLED_LEN = len(SETTLED_PREFIX) + 1 + 8 + 5 * 32 + 8 * len(SETTLED_NUMBERS)   # = 345


def decode_settled(raw: bytes, encode_address) -> dict:
    """encode_address: تابع تبدیل ۳۲ بایت به آدرس (algosdk.encoding.encode_address)."""
    assert raw.startswith(SETTLED_PREFIX) and len(raw) == SETTLED_LEN, (len(raw), raw.hex())
    b = raw[len(SETTLED_PREFIX):]
    n = lambda x: int.from_bytes(x, "big")
    out = {"version": b[0], "app_id": n(b[1:9])}
    pos = 9
    for name in ("buyer", "seller", "creator", "locked_by", "settled_by"):
        out[name] = encode_address(b[pos:pos + 32])
        pos += 32
    for name in SETTLED_NUMBERS:
        out[name] = n(b[pos:pos + 8])
        pos += 8
    assert pos == len(b)
    return out


def settled_records(logs: list, encode_address) -> list:
    return [decode_settled(x, encode_address) for x in logs if x.startswith(SETTLED_PREFIX)]
