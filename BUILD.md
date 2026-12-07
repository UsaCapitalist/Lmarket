# ساخت و بازتولید (BUILD)

این سند مرجع یگانه‌ی نسخه‌های ابزار و هش‌های تولیدشده است (R-03، R-04). `scripts/build.py` ابتدا Lmarket را کامپایل می‌کند، بایت‌کد approval/clear را با algod می‌سازد، ماژول ثابت‌های جاسازی‌شده را تولید می‌کند و سپس Factory را کامپایل می‌کند. هش‌های لنگر Lmarket فقط پس از موفقیت هر دو گذر در همین فایل به‌روز می‌شوند.

## ابزارهای قفل‌شده

| ابزار | نسخه | منبع |
|---|---|---|
| Python | 3.12.10 | `python --version` (ویندوز) |
| puyapy | 5.10.1 | `constraints.txt` |
| algorand-python | 4.0.0 | `constraints.txt` |
| py-algorand-sdk | 2.12.0 | `constraints.txt` |
| pytest | 9.2.0 | `constraints.txt` |
| algokit (CLI) | 2.10.2 | `algokit --version` |
| algod | 5.1.1 (build 1, commit `0cb826e3`) | `GET http://localhost:4001/versions` |
| شبکه | `dockernet-v1` (AlgoKit localnet) | `genesis_id` در همان پاسخ |

## نصب

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -c constraints.txt -r requirements.txt
```

## ساخت و هش

```powershell
python scripts/build.py
```

پس از کامپایل Lmarket، اسکریپت بایت‌کد هر دو برنامه‌ی approval و clear را با `algod` محلی می‌سازد و در `contracts/embedded_lmarket.py` به‌صورت ثابت‌های `bytes` تولید می‌کند؛ سپس Factory را با همان بایت‌ها کامپایل می‌کند. خروجی‌های `build/Factory.approval.teal` و `build/Factory.clear.teal` باید ایجاد شوند. هش بایت‌کد هر دو برنامه‌ی Lmarket در خروجی ترمینال چاپ می‌شود؛ دو لنگر approval در همین سند ثبت می‌شوند.

## هش‌های ثبت‌شده

| آیتم | مقدار | نسخه‌ها |
|---|---|---|
| approval TEAL (متن) sha256 | `1c013d016c42f1d72f9e096d6c9c41f7dc88c36ee39aa2e054c337bb41abfe17` | همه‌ی جدول بالا |
| approval bytecode sha256 (لنگر اعتماد، R-03) | `1fbdbf2505765254e1abbe27b335da86123420d9ef3da0c98cadc01db60610fd` | همه‌ی جدول بالا؛ از `algod.compile` روی localnet مالک |

**آخرین Build موفق مالک (۲۰۲۶-۱۲-۰۵):** روی شاخه‌ی `stage-6f-reclaim` و commit `c7d4b6e`، مالک با Windows و AlgoKit localnet دستور `python scripts/build.py` را با موفقیت اجرا کرد؛ Lmarket و Factory هر دو کامپایل شدند و هیچ هشدار کامپایل Factory باقی نماند. هش approval بایت‌کد Lmarket بدون تغییر ماند: `1fbdbf2505765254e1abbe27b335da86123420d9ef3da0c98cadc01db60610fd`. بین این Build و commit آزمون‌شده‌ی `4b7f647` هیچ فایل قرارداد یا ورودی Build تغییر نکرد.

**آخرین آزمون مالک روی commit `4af8fbf` (۲۰۲۶-۱۲-۰۵):** `pytest -q tests/test_06f_reclaim.py`: **۱۶ passed**؛ مجموعه‌ی کامل `pytest -q`: **۲۷۳ passed، ۶ warnings** در ۱۵۵۱٫۹۸ ثانیه. شش هشدار deprecation در `tests/test_06c2_pay_type.py` هستند. مرحله‌ی `6f` در PR #11 ادغام شد.

**تلاش Build مرحله‌ی 6g روی commit اولیه‌ی `a53e185` (۲۰۲۶-۱۲-۰۷):** PuyaPy مرحله‌ی اول را اجرا کرد و TEAL مربوط به Lmarket را نوشت؛ سپس `scripts/build.py` در مرحله‌ی اتصال به algod برای تولید bytecode جاسازی‌شده با `WinError 10061` روی `http://localhost:4001` متوقف شد. در نتیجه فایل جاسازی‌شده و TEAL کارخانه از سورس مرحله‌ی 6g تولید نشدند. پس از این تلاش، کد قراردادها در شاخه تغییر کرده است؛ Build فعلی همچنان **تأییدنشده** است. هش‌ها در این سند عمداً دستی تغییر داده نشده‌اند و فقط Build کامل موفق باید آن‌ها را به‌روز کند.

**تلاش دوم Build مرحله‌ی 6g روی commit `3ee8b79` (۲۰۲۶-۱۲-۰۷):** اتصال LocalNet این بار برقرار بود و کامپایل Lmarket موفق شد؛ هش bytecode در خروجی `f93231b990792cd6d1e06d385012fd429f3746ad87e51811199f8cff19b825ae` بود. کامپایل Factory به‌دلیل ۲۲ خطای نوع متوقف شد: کلیدهای `bytes` معمولی به توابعی با پارامتر `Bytes` داده شده بودند. این ۲۲ فراخوانی در commit `3c16ad0` با `Bytes(b"...")` اصلاح شده‌اند؛ کامپایل مجدد و تولید هش نهایی Factory/Lmarket هنوز از سوی مالک تأیید نشده است. هش‌های لنگر این سند تغییر نکرده‌اند.

## محدودیت‌ها

- `constraints.txt` فقط بسته‌های مستقیم را پین می‌کند. وابستگی‌های غیرمستقیم (`pip freeze`) هنوز ثبت نشده‌اند.
- نسخه‌ی algod مربوط به AlgoKit localnet روی ویندوز است؛ روی سیستم‌های دیگر ممکن است هش متن TEAL یکسان بماند، ولی هش بایت‌کد (R-03) به نسخه‌ی algod وابسته است.

## روند تغییر قرارداد و لنگر هش

با هر اجرای `python scripts/build.py`، اسکریپت ابتدا Lmarket را می‌سازد، سپس بایت‌کد هر دو برنامه را تولید و در ماژول جاسازی می‌نویسد، و در پایان Factory را کامپایل می‌کند. هش‌های لنگر فقط پس از تولید موفق خروجی‌های Factory به‌روزرسانی می‌شوند. اگر اتصال یا کامپایل algod یا ساخت Factory شکست بخورد، فایل `BUILD.md` تغییر نمی‌کند و Build با کد خطا متوقف می‌شود. `contracts/embedded_lmarket.py` فایل تولیدی است؛ آن را دستی ویرایش نکنید.

1. تغییر قرارداد و تست‌های مربوط را بنویسید؛ تغییر تست باید دلیل فنی و رفتار مورد انتظارش را در توضیح ابتدای فایل تست ثبت کند.
2. localnet را اجرا و سپس بسازید:
   ```powershell
   python scripts/build.py
   ```
3. خروجی دو هش را ببینید. مقادیر تازه هم‌زمان در جدول «هش‌های ثبت‌شده» همین سند نوشته می‌شوند؛ ویرایش دستی هش‌ها ممنوع است.
4. تست لنگر و سپس مجموعه‌ی کامل تست‌ها:
   ```powershell
   pytest -q tests/test_08x_hash.py
   pytest -q
   ```
5. تغییرات `BUILD.md` را همراه تغییر قرارداد و تست‌ها commit کنید.

**محدودیت و معنای لنگر:** هش بایت‌کد به نسخه‌ی algod وابسته است؛ تغییر نسخه‌ی algod ممکن است بدون تغییر قرارداد هش را عوض کند. بنابراین جدول نسخه‌های ابزار باید هم‌زمان بررسی شود. چون Build هش را خودکار ثبت می‌کند، این تست به‌تنهایی دیگر تأیید مستقل مالکیت/اصالت لنگر نیست؛ بازبینی تغییر هش در diff و تثبیت نسخه‌های ابزار همچنان لازم است.
