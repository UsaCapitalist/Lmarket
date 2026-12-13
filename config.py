"""
تنظیمات پروژه (بدون متغیر محیطی؛ همه‌چیز همین‌جا).

مقادیر پیش‌فرض مربوط به localnet الگوکیت است. برای testnet این فایل را کپی و ویرایش کنید،
ولی هرگز mnemonic یا کلید خصوصی را اینجا ننویسید.
"""

# سطح لاگ تست‌ها: "DEBUG" | "INFO" | "WARNING" | "ERROR"
LOG_LEVEL = "DEBUG"

# localnet پیش‌فرض algokit
ALGOD_URL = "http://localhost:4001"
ALGOD_TOKEN = "a" * 64
KMD_URL = "http://localhost:4002"
KMD_TOKEN = "a" * 64

# خروجی کامپایل
BUILD_DIR = "build"
CONTRACT_FILE = "contracts/lmarket.py"
CONTRACT_NAME = "Lmarket"            # نام کلاس قرارداد؛ نام فایل‌های TEAL از آن می‌آید

# اندازه‌ی حافظه‌ی سراسری قرارداد؛ هر اسلات موجودی حداقلِ سازنده را بالا می‌برد (۰٫۰۲۸۵ ALGO برای هر uint،
# ۰٫۰۵ ALGO برای هر بایت). مقدارها دقیقاً به‌اندازه‌ی نیاز نیستند: با هر مرحله که فیلد اضافه می‌کند باید بالا بروند
# (اگر کم باشند ساخت قرارداد رد می‌شود و تست‌ها قرمز می‌شوند). در مرحله‌ی 8a با عدد دقیق جایگزین می‌شود.
# اکنون 33 uint و 7 بایت در استفاده است؛ 6g دو شمارنده‌ی برداشت پیش از قفل افزوده است.
GLOBAL_UINTS = 34
GLOBAL_BYTES = 7

# ----- مقادیر قرارداد: باید دقیقاً با ثابت‌های بالای contracts/lmarket.py یکی باشند.
# تست test_00_smoke.py::test_constants_match این یکی‌بودن را بررسی می‌کند.
MIN_AGREED = 100_000                 # microAlgo (۰٫۱ ALGO)
MIN_DUE_SECS = 3_600                 # یک ساعت
MAX_DUE_SECS = 31_536_000            # ۳۶۵ روز
MIN_BURN = 100_000                   # microAlgo؛ سوختن صفر است یا دست‌کم این مقدار
APP_FUND = 1_200_000                 # microAlgo؛ باید با حداقل موجودی حساب قرارداد (min-balance) بالاتر یا برابر باشد؛ تست stage 2 بررسی می‌کند

# ----- مرحله‌ی 6e: MBR قفل‌شده در کارخانه برای هر معامله (برنامه + schema + boxها)
EXTRA_PROGRAM_PAGES = 1
MBR_DEAL = 1_599_700                 # 0.2 ALGO برنامه + 34 uint + 7 bytes + box deal:<app_id> + دو box open: (6h)
