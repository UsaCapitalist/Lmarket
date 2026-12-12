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
| approval TEAL (متن) sha256 | `9ee06bf1ac4e60292ba9581a48e611f10e0bf61d6db621508106c9bab18d4b1f` | همه‌ی جدول بالا |
| approval bytecode sha256 (لنگر اعتماد، R-03) | `48a03f6aa62a13f26356e3fb698a712a703b8c5ad863effd7ff48b2a56be0cd5` | همه‌ی جدول بالا؛ از `algod.compile` روی localnet مالک |

**آخرین Build موفق مالک (۲۰۲۶-۱۲-۰۹):** روی شاخه‌ی `stage-6g-registry-record` و commit `05d51a6`، مالک روی Windows با AlgoKit localnet `python scripts/build.py` را اجرا کرد؛ Lmarket و Factory هر دو کامپایل شدند. `scripts/build.py` نوشت `approval TEAL sha256: 9ee06bf1…4b1f` و `approval bytecode sha256: 48a03f6a…0cd5`؛ هر دو مقدار در جدول بالا ثبت شده‌اند. هش متن TEAL با کامپایل مستقل PuyaPy 5.10.1 روی همین سورس (بدون algod) هم دقیقاً همین درآمد؛ هش bytecode فقط از `algod.compile` مالک می‌آید. از `05d51a6` تا ادغام `6g` فقط تست و سند تغییر کرده‌اند (`contracts/` و `config.py` دست‌نخورده).

**آخرین آزمون مالک:** مرحله‌ی `6f` (commit `4af8fbf`، ۲۰۲۶-۱۲-۰۵): **۲۷۳ passed، ۶ warnings**. مرحله‌ی `6g`: آخرین اجرای کامل ثبت‌شده (commit `c78b83d`، ۲۰۲۶-۱۲-۰۹) **۲۹۶ passed، ۱ failed** بود و تنها شکست `tests/test_08x_hash.py` (لنگر قدیمی در BUILD.md) پس از ثبت لنگر Build در `9a40470` رفع شد؛ مالک پس از آن همه‌ی آزمون‌ها را سبز گزارش کرد. شش هشدار deprecation در `tests/test_06c2_pay_type.py` هستند و شکست نیستند.

## روال اجرای استاندارد و خطاهای رایج

**ترتیب (ویندوز، `(.venv)` فعال، localnet روشن).** خروجی `pytest` از بافر ترمینال بزرگ‌تر است؛ همه‌چیز را در یک فایل بریزید و همان فایل را بفرستید:

```powershell
algokit localnet status
git stash; git pull --ff-only; git log -1 --oneline > "$HOME\Desktop\run.txt"
python scripts/build.py *>> "$HOME\Desktop\run.txt"
pytest -q *>> "$HOME\Desktop\run.txt"
```

خط اول `run.txt` باید commit مورد انتظار را نشان دهد. آزمون زمان‌سفر جدا اجرا می‌شود و بلافاصله پس از آن `algokit localnet reset` لازم است.

**تله‌هایی که در عمل نتیجه‌ی گمراه‌کننده دادند (۲۰۲۶-۱۲):**

| نشانه | علت واقعی | پیشگیری |
|---|---|---|
| ده‌ها شکست با `assert failed pc=…` روی خواندن یک کلید تازه‌ی state، یا `got None` در `rejected` | Build یا checkout کهنه: `git pull` شکست خورده بود (تغییر محلی `BUILD.md`) و بایت‌کد قدیمی جاسازی شده بود | پیش از Build، `git log -1 --oneline` را ببینید. خطای `git pull` را نادیده نگیرید. هش bytecode در خروجی Build باید پس از هر تغییر قرارداد عوض شود |
| `test_08x_hash.py` با «recorded … compiled …» می‌شکند | `build.py` لنگر را فقط روی فایل محلی می‌نویسد و `git stash` آن را کنار می‌گذارد | بعد از Build، `BUILD.md` را همراه تغییر قرارداد commit کنید (مرحله‌ی 5 همین سند) |
| `git pull` با «local changes to BUILD.md» متوقف می‌شود | Build قبلی `BUILD.md` را عوض کرده و commit نشده | `git stash` پیش از `git pull --ff-only`؛ سپس دوباره Build |
| Build با `WinError 10061` می‌ایستد | localnet روشن نیست | `algokit localnet status`؛ در صورت شک `algokit localnet reset` |
| `dynamic cost budget exceeded` در تراکنش داخلی | هر فراخوانی داخلی تازه بودجه‌ی opcode مشترک را می‌خورد | پس از افزودن هر فراخوانی داخلی، `test_06c5_opcode_budget.py` را اجرا کنید و `ensure_budget` را پیش از آن فراخوانی بگذارید (6g: ۳۰۰۰) |
| تست زمانی با `assert (x - x) > 0` می‌شکند | `Global.latest_timestamp` زمان آخرین بلوک **ثبت‌شده** است و دو بلوک پشت‌سرهم یک ثانیه می‌شوند | پیش از **اولین** رویداد هر اندازه‌گیری سخت‌گیرانه‌ی زمانی هم `time.sleep(2)` بگذارید، نه فقط بین رویدادها |
| `rejected(...)` با `got None` در رد شدن از Factory | pc کارخانه با نقشه‌ی منبع Lmarket خوانده شد | `helpers.failure_reason` حالا از `app=<شناسه>` کارخانه‌ی همین نشست را تشخیص می‌دهد؛ برای رد درونی از `rejected_inner` یا `program="Factory"` استفاده کنید |

**قواعد این روال:** (۱) برای رفع قرمز، مقدار مورد انتظار یا assert تست را نرم نکنید؛ فقط وقتی تست خودش غلط است (مثلاً نبود وقفه) و با توجیه در همان commit. (۲) هر فیلد تازه‌ی `GlobalState` در `create()` مقداردهی شود. (۳) پس از هر تغییر `contracts/lmarket.py` دوباره Build کنید؛ Factory بایت‌کد معامله را جاسازی می‌کند و بدون Build تازه، معامله‌های قدیمی می‌سازد.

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
