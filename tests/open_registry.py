"""
مرحله‌ی 6h: قالب خالص «معامله‌ی باز» در boxهای کارخانه (بدون زنجیره و بدون SDK).

مثل tests/registry.py، این فایل مرجع مستقلِ قالب است و تنها جایی است که «تصمیم‌های قالب» نوشته شده‌اند:
تست‌های 6h همه‌چیز را از همین‌جا می‌خوانند، پس اگر مالک جزئیات قالب را عوض کرد، فقط ثابت‌های همین فایل
(و کارخانه) عوض می‌شوند، نه تست‌ها.

box هر طرف از هر معامله: نام `open:` + آدرس خام ۳۲ بایتی + app_id (۸ بایت big-endian) = ۴۵ بایت.
مقدار: ۳ عدد ۸بایتی (۲۴ بایت): version، app_id، role (۱ = خریدار، ۲ = فروشنده).
معنا: «این معامله برای این کیف پول هنوز باز است». box هنگام ساخت معامله پیدا می‌شود و فقط با
تسویه (settle) یا پاک‌سازی 6c (delete معامله‌ی هرگز قفل‌نشده) حذف می‌شود. شمارش معامله‌های باز یک کیف پول =
شمارش نام boxهایی که با `open:<wallet>` شروع می‌شوند (نیازی به خواندن مقدار یا indexer نیست).

تصمیم‌های پیشنهادیِ هنوز تأییدنشده‌ی مالک (PROGRESS.md بخش ۱۰: «محدوده را مالک تأیید کند»):
  ۱. اندازه و فیلدهای مقدار (FIELDS) و نسخه.
  ۲. فیلدهای تازه‌ی box `rep:` برای معامله‌ی رهاشده (OPEN_STAGE_FIELDS؛ پیش‌فرض: هیچ).
  ۳. اینکه MBR boxهای باز هنگام تسویه یا پاک‌سازی همان لحظه به ثبت‌کننده برگردد یا در کارخانه بماند تا
     reclaim آن را بدهد. تست‌ها هر دو را می‌پذیرند ولی «نگه‌داشتن همیشگی» و «پرداخت به غیرِ ثبت‌کننده»
     را رد می‌کنند (پایداریِ پول، نه شکل پیاده‌سازی).
"""
import struct

OPEN_PREFIX = b"open:"
VERSION = 1
ROLE_BUYER = 1
ROLE_SELLER = 2
FIELDS = ("version", "app_id", "role")
SIZE = 8 * len(FIELDS)
NAME_LEN = len(OPEN_PREFIX) + 32 + 8

# نام فیلدهای rep: که 6h (معامله‌ی رهاشده/اعلام بی‌تأیید) به registry.py اضافه می‌کند. تست «پاک‌سازی، آمار
# معامله‌ی تسویه‌شده را تغییر نمی‌دهد» فقط فیلدهای بیرون از این فهرست را با پیش از پاک‌سازی مقایسه می‌کند.
OPEN_STAGE_FIELDS: tuple = tuple(
    f"{role}.{name}" for role in ("buyer", "seller") for name in ("declared_all_n", "abandoned_created_n", "abandoned_joined_n", "abandoned_withdraw_n")
)    # 6h2: این شش فیلد برای معامله‌ی رهاشده یا اعلام‌شده عوض می‌شوند؛ آزمون‌های 6h آن‌ها را نادیده می‌گیرند


def box_mbr(name_len: int, size: int) -> int:
    """حداقل موجودی box در algod: ۲٬۵۰۰ + ۴۰۰ × (طول نام + طول مقدار)."""
    return 2_500 + 400 * (name_len + size)


OPEN_MBR = box_mbr(NAME_LEN, SIZE)       # 30_100 µALGO برای هر box؛ هر معامله دو box دارد


def open_name(addr: bytes, app_id: int) -> bytes:
    assert len(addr) == 32
    return OPEN_PREFIX + addr + app_id.to_bytes(8, "big")


def parse_name(name: bytes):
    """(آدرس خام، app_id) یا None اگر نام قالب «معامله‌ی باز» نیست (طول یا پیشوند نادرست)."""
    if len(name) != NAME_LEN or not name.startswith(OPEN_PREFIX):
        return None
    body = name[len(OPEN_PREFIX):]
    return body[:32], int.from_bytes(body[32:], "big")


def open_ids(names: list, addr: bytes) -> list:
    """app_idهای باز یک کیف پول از روی فهرست نام boxهای کارخانه (مرتب‌شده)."""
    ids = []
    for name in names:
        parsed = parse_name(name)
        if parsed is not None and parsed[0] == addr:
            ids.append(parsed[1])
    return sorted(ids)


def expected(app_id: int, role: int) -> dict:
    return {"version": VERSION, "app_id": app_id, "role": role}


def decode(raw: bytes) -> dict:
    assert len(raw) == SIZE, f"open box size {len(raw)} != {SIZE}"
    return dict(zip(FIELDS, struct.unpack(f">{len(FIELDS)}Q", raw)))
