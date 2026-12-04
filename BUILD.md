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
| approval TEAL (متن) sha256 | `ddb3c10dba72c54fffb1e592c6ceed3d7dafe35ce8e2fb3a5cd0585f21fc8a59` | همه‌ی جدول بالا |
| approval bytecode sha256 (لنگر اعتماد، R-03) | `fcfdc9a02c50d1597b9f0620053ea9e9e06e1444252920ee27d30a185fdcb0d2` | همه‌ی جدول بالا؛ از `algod.compile` روی localnet مالک |

**آخرین بازتولید تأییدشده (۲۰۲۶-۱۲-۰۴):** مالک در شاخه‌ی `stage-6d-factory`، commit `87e946e`، `python scripts/build.py` را با موفقیت اجرا کرد؛ Lmarket و Factory هر دو کامپایل شدند و آزمون‌ها تأیید کردند خروجی‌های Factory وجود دارند و متد `official()` هش هر دو برنامه‌ی جاسازی‌شده را بازمی‌گرداند. هش‌های لنگر Lmarket در جدول بالا تغییر نکردند، زیرا `contracts/lmarket.py` تغییر نکرده است. مجموعه‌ی کامل آزمون‌ها: **۲۳۹ passed, ۶ warnings**. این هش‌ها متعلق به برنامه‌ی Lmarket هستند، نه Factory؛ Factory در این مرحله هش مستقل ثبت‌شده‌ای در این سند ندارد. مرحله‌ی `6d` پس از تأیید مالک در PR #8 ادغام شد؛ merge commit: `0181d6e1dfb11b90b2d41bb3770f257f4eb56eb0`.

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
