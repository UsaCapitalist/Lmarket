# Lmarket · سفته‌ی دیجیتال / Digital Promissory Note

[فارسی](#فارسی) · [English](#english)

---

<a id="فارسی"></a>

## فارسی

**ال مارکت** یک پروتکل معامله‌ی شخص به شخص روی Algorand است. دو طرفی که به هم اعتماد شخصی ندارند، هر کدام وثیقه‌ای به **مبلغ برابر** قفل می‌کنند. پرداخت و تحویل کالا بیرون از زنجیره انجام می‌شود و وثیقه‌ها فقط پس از ثبت **هر دو کد تأیید** آزاد می‌شوند.

> **وضعیت پروژه:** قرارداد هنوز نهایی و حسابرسی نشده است. مرحله‌ی `6h2` (ثبت اعلام‌ها و معامله‌ی رهاشده در رجیستری) تکمیل شد. اجرای کامل مالک روی `stage-6h2-registry-abandoned` (۲۰۲۶-۱۲-۱۳): **۳۵۰ passed، ۱ deselected (زمان‌سفر)، ۶ warnings** (لاگ هش commit ندارد؛ شمار با `e9db327` می‌خواند). چند مورد باز پیش از استقرار در `docs/RISKS.md` ثبت شده است (R-31 تا R-37). برای ادامه‌ی کار: `docs/PROGRESS.md` بخش ۴. فهرست کامل مرحله‌ها و شواهد در `docs/PROGRESS.md` است؛ جدول این فایل خلاصه است. هر شناسه‌ی مرحله با نام شاخه (`stage-<شناسه>-…`)، فایل تست (`test_<شناسه>_….py`) و عنوان commit (`Stage <شناسه>:`) یکی است.

### ایده‌ی اصلی

- قرارداد هوشمند نیرویی فیزیکی ندارد. امنیت از **انگیزه‌ی اقتصادی** می‌آید: اگر طرفی کار خود را نکند، وثیقه‌ی خودش قفل می‌ماند.
- قرارداد ارزش کالا، قیمت یا عادلانه بودن معامله را نمی‌سنجد. مبلغ توافقی را سازنده تعیین می‌کند و طرف مقابل با واریز همان مبلغ آن را می‌پذیرد.
- هیچ‌کس با ادعای تنهای خود وثیقه‌ی طرف مقابل را برنمی‌دارد. قرارداد مقصر را تشخیص نمی‌دهد.
- **مدیر، به‌روزرسانی و کلید ناشر وجود ندارد.** برنامه‌ی قرارداد پس از انتشار تغییرناپذیر است. هر کسی می‌تواند با خواندن برنامه‌ی تأییدشده روی زنجیره، درستیِ آن را بررسی کند.

### جریان معامله

| مرحله | خریدار (Bob) | فروشنده (Alice) |
|---|---|---|
| ۱. ساخت و فعال‌سازی | قرارداد را می‌سازد یا فعال می‌کند | قرارداد را می‌سازد یا فعال می‌کند |
| ۲. ثبت کلیدها | کلید عمومی Ed25519 خود را ثبت می‌کند | کلید عمومی Ed25519 خود را ثبت می‌کند |
| ۳. واریز وثیقه | مبلغ توافقی را واریز می‌کند | مبلغ توافقی را واریز می‌کند |
| ۴. قفل | فقط پس از تکمیل هر دو واریزی و ثبت هر دو کلید، هر دو وثیقه قفل می‌شوند | |
| ۵. پرداخت و ارسال (بیرون از زنجیره) | وجه را پرداخت می‌کند و ثبت می‌زند | کالا را می‌فرستد و ثبت می‌زند |
| ۶. تأیید دریافت وجه | کد فروشنده را وارد می‌کند | کد تأیید دریافت وجه را می‌سازد |
| ۷. تأیید دریافت کالا | کد تأیید دریافت کالا را می‌سازد | کد خریدار را وارد می‌کند |
| ۸. تسویه | با ثبت هر دو کد، وثیقه‌ها به صاحبانشان برمی‌گردد | |

ترتیب ثبت کلیدها و واریز وثیقه‌ها اجباری نیست؛ هرکدام از این دو رویداد که آخرین شرط لازم را کامل کند، قفل را فعال می‌کند.

- اگر یک طرف تأیید نکند، وثیقه‌ی هر دو طرف قفل می‌ماند. **پس از قفل مهلت خودکار وجود ندارد و این عمدی است.** معامله‌ی هرگز قفل‌نشده پس از `lock_by` را سازنده می‌بندد و هر واریزی به صاحبش برمی‌گردد (`6k`).
- مهلت اعلام‌شده فقط نشانه‌ی اعتبار است؛ هیچ وجهی را آزاد نمی‌کند.

### ساختار مخزن

```
lmarket/
├── README.md              # همین فایل (فهرست کامل مرحله‌ها در بخش «مرحله‌ها»)
├── LICENSE                # Apache-2.0
├── .gitignore
├── requirements.txt       # puyapy، algorand-python، py-algorand-sdk، pytest
├── constraints.txt        # نسخه‌های قفل‌شده‌ی ابزار (R-04)
├── BUILD.md               # ساخت، هش‌های ثبت‌شده و روال اجرای استاندارد
├── pytest.ini             # فقط tests/ جمع‌آوری می‌شود
├── config.py              # همه‌ی تنظیمات (بدون متغیر محیطی)
├── contracts/lmarket.py   # قرارداد معامله (PuyaPy؛ مرحله‌به‌مرحله؛ هنوز نهایی نیست)
├── contracts/factory.py   # کارخانه‌ی بی‌مدیر، رجیستری اعتبار و reclaim (6d تا 6h)
├── scripts/build.py       # کامپایل با puyapy و ثبت خودکار هش TEAL و بایت‌کد
├── tests/                 # test_<شناسه>_….py، helpers.py، registry.py (مرجع مستقل رجیستری)، signing_message.py (روی localnet)
├── docs/PROGRESS.md       # مرجع وضعیت و پلن: گذشته، الان، مرحله‌ی بعد، روال کار، طرح کارخانه
├── docs/RISKS.md          # یافته‌های بررسی‌های مستقل و وضعیت رفع (برای تقویت تست‌ها)
├── index.html             # رابط نمایشی؛ هنوز به زنجیره وصل نیست (مرحله‌ی 9)
├── build/                 # خروجی puyapy؛ در git نیست
└── legacy/simulator/      # شبیه‌ساز قدیمی پایتون (فقط آرشیو)
```

---

## هزینه‌ی قرارداد (MBR)

- حداقل موجودی قرارداد (MBR) = `1.6282` ALGO برای ساخت معامله، شامل دو box «معامله‌ی باز» (6h) (روی حساب کارخانه؛ پرداخت‌کننده همراه `create_deal` می‌پردازد و مازاد برمی‌گردد).
- حساب خود قرارداد فقط پایه‌ی `0.1` ALGO دارد؛ مبلغ `APP_FUND` (مقدار در `config.py`) به حساب قرارداد واریز می‌شود.
- هزینه‌ی رجیستری هر کیف پول تازه = `0.1993` ALGO؛ هر جفت تازه = `0.0237` ALGO. بنابراین معامله‌ی اول بین دو کیف پول تازه، علاوه بر `MBR_DEAL`، `0.4223` ALGO برای سه box رجیستری تأمین می‌کند.
- **معامله‌ی باز (`6h`):** هنگام ساخت، برای خریدار و فروشنده یک `box open:<wallet><app_id>` روی کارخانه ساخته می‌شود و با تسویه یا پاک‌سازی معامله‌ی هرگز‌قفل‌نشده حذف می‌شود؛ پس معامله‌های باز هر کیف پول از نام boxها قابل شمارش است. MBR آن‌ها (`0.0602` ALGO) داخل `MBR_DEAL` است و با `reclaim` برمی‌گردد. کارمزد `delete` معامله‌ی تسویه‌نشده `0.003` ALGO است.
- پس از حذف قرارداد (`delete`)، همان کسی که معامله را ساخته با `reclaim(app_id)` روی کارخانه دقیقاً `MBR_DEAL` را پس می‌گیرد (یک‌بار؛ کارمزد با فراخواننده است). boxهای رجیستری حذف نمی‌شوند و سابقه‌ی اعتبار باقی می‌ماند.
- عددهای MBR با اندازه‌گیری روی localnet بررسی می‌شوند (`tests/test_06c4_mbr_doc.py` و تست‌های مرحله‌ی 6g).

## وضعیت پروژه (برای ادامه‌ی کار، حتی با مدل یا توسعه‌دهنده‌ی دیگر)

**آخرین وضعیت ثبت‌شده:** اجرای کامل مالک روی `stage-6k-stale-cleanup` (۲۰۲۶-۱۲-۲۴، commit `1a8f1b5`): **۴۱۳ passed، ۹ deselected (زمان‌سفر)، ۶ warnings**؛ ۹ تست زمان‌سفر جداگانه **۹ passed** و سپس localnet ریست شد. هش bytecode معامله `7d256650…06dc` (ثبت‌شده در `BUILD.md`). شش هشدار از نوع `DeprecationWarning` در `tests/test_06c2_pay_type.py` هستند.

**نسخه‌هایی که با آن‌ها کار کرده است:** AlgoKit 2.10.2، puyapy 5.10.1، algorand-python 4.0.0، py-algorand-sdk 2.12.0، pytest 9.2.0، Python **3.12** داخل venv (پایتون سراسری ۳٫۱۵ است و نباید برای پروژه استفاده شود)، algod 5.1.1 روی localnet.

### مرحله‌ها

| شناسه | محتوا | وضعیت | تست‌ها |
|---|---|---|---|
| `0` | سلامت ابزارها (algod، حساب‌ها، کامپایل TEAL) | تکمیل‌شده؛ تست موفق | 8 |
| `1` | `create` و اعتبارسنجی ورودی‌ها، تغییرناپذیری برنامه | تکمیل‌شده؛ تست موفق | 16 |
| `2` | `activate` با پرداخت `APP_FUND` | تکمیل‌شده؛ تست موفق | 8 |
| `3a` | `deposit` و `withdraw` پیش از قفل، دیدن واریزی طرف مقابل | تکمیل‌شده؛ تست موفق | 14 |
| `3b` | قفل دقیقِ `agreed` از هر طرف؛ مازاد آزاد و قابل برداشت | تکمیل‌شده؛ تست موفق | 12 |
| `4a` | `mark_paid` (خریدار؛ فقط اعلام) | تکمیل‌شده؛ تست موفق | 10 |
| `4b` | `mark_shipped` (فروشنده؛ فقط اعلام) | تکمیل‌شده؛ تست موفق | 11 |
| `4c` | زمان رویدادها: `activated_at`، `locked_at`، `paid_at`، `shipped_at` | تکمیل‌شده؛ تست موفق | 7 |
| `5a` | `register_key`: کلید عمومی Ed25519 هر طرف، یک‌بار و با زمان | تکمیل‌شده؛ تست موفق | 10 |
| `5a2` | `rotate_key`: تعویض کلید با زمان و شمارنده (فقط چون پس از 5a اضافه شد این نام را دارد) | تکمیل‌شده؛ تست موفق | 11 |
| `5b` | `message(role)`: پیام امضای ۱۵۵ بایتی با قالب ثابت و بردار تست | تکمیل‌شده؛ تست موفق | 9 |
| `5c` | `verify_code`: بررسی امضا با `ed25519verify_bare` (چیزی ثبت نمی‌کند) | تکمیل‌شده؛ تست موفق | 11 |
| `5d` | `submit_code`: ثبت کد هر طرف با زمان، یک‌بار برای هر نقش؛ پس از ثبت، کلید امضاکننده قفل می‌شود | تکمیل‌شده؛ تست موفق | 12 |
| `5e` | ثبت اینکه کدام طرف قفل را کامل کرد (`locked_by`) برای اعتبارسنجی | تکمیل‌شده؛ تست موفق | 8 |
| `5f` | log ساختاریافته‌ی `withdraw` (مبلغ، زمان، وضعیت قفل و واریزی طرف مقابل) | تکمیل‌شده؛ تست موفق | 8 |
| `5g` | سوختن به‌اندازه‌ی انتخاب سازنده (`burn`، پیش‌فرض صفر): سازنده هنگام ساخت مقدار را تعیین و هنگام فعال‌سازی می‌پردازد؛ هر چه بیشتر، ارزش قرارداد در اعتبار بیشتر | تکمیل‌شده؛ تست موفق | 9 |
| `6a` | `settle`: پس از ثبت هر دو کد، بازگشت وثیقه‌ها و ثبت رکورد نهایی نسخه‌دار در log | تکمیل‌شده؛ تست موفق | 12 |
| `6b` | `delete`: فقط پس از تسویه و فقط توسط سازنده؛ کل موجودی حساب قرارداد (`APP_FUND`) به سازنده برمی‌گردد؛ اختیاری | تکمیل‌شده؛ تست موفق | 9 |
| `6c` | پاک‌سازی قراردادِ هرگز قفل‌نشده و بدون واریزی (`delete` توسط سازنده؛ حتی با `burn > 0`؛ سوخته برنمی‌گردد) | تکمیل‌شده؛ تست موفق | 11 |
| `6c2` | سخت‌سازی بر اساس RISKS (بدون تغییر رفتار مگر پیام‌ها): R-01، R-06، R-17، R-18، R-21، R-24، R-25، R-07، R-04، R-03 انجام؛ مرحله‌ی `6c2` کامل | تکمیل‌شده؛ تست موفق | 17 |
| `6c3` | N-01 (schema در `create`)، R-20 (وجوه اضافی)، R-22 (بدون box و دارایی) و R-26 (نوع کلیدها در `read_state`) انجام | تکمیل‌شده؛ تست موفق | 8 |
| `6c4a` | R-19: کلید خریدار و فروشنده نباید یکی باشد | تکمیل‌شده؛ تست موفق | 3 |
| `6c4b` | قدم برگشت کنترل‌شده: قفل فقط با دو کلید ثبت‌شده (R-02/N-02) و رد تعویض کلید پس از قفل | تکمیل‌شده؛ تست موفق | 4 |
| `6c5` | اندازه‌گیری بودجه‌ی opcode با simulate در مسیر کد دوم و تسویه (آستانه ≤ ۸۰٪) | تکمیل‌شده؛ تست موفق | 1 |
| `6d` | اسکلت کارخانه‌ی بی‌مدیر، جاسازی دقیق بایت‌کد approval/clear و ساخت دوگذره (طرح: `docs/PROGRESS.md` بخش ۱۰) | تکمیل‌شده؛ تست موفق | 3 |
| `6e` | `create_deal`: ساخت معامله فقط از طریق کارخانه؛ `create` معامله `creator` و `factory_id` می‌گیرد؛ `helpers.deploy` از کارخانه می‌گذرد (قدم برگشت کنترل‌شده) | تکمیل‌شده؛ Build و مجموعه‌ی تست موفق | ۱۶ مورد؛ مجموعه‌ی کامل ۲۵۷ passed |
| `6f` | `reclaim`: بازگشت حداقل موجودی ساخت معامله از کارخانه پس از حذف برنامه | تکمیل‌شده؛ تست موفق | ۱۶؛ مجموعه‌ی کامل ۲۷۳ passed |
| `6g` | رجیستری: `box` خلاصه‌ی اعتبار هر کیف پول و هر جفت در کارخانه، به‌روز از `record_settled` در همان تراکنش تسویه | تکمیل‌شده؛ تست موفق (PR #12) | ۲۴ (۱۹ زنجیره‌ای + ۵ خالص)؛ ۱ زمان‌سفر جدا؛ مجموعه‌ی کامل ۲۹۷ |
| `6h` | رجیستری: `box` معامله‌ی باز برای هر طرف؛ حذف در تسویه و پاک‌سازی | تکمیل‌شده؛ تست موفق (PR #13) | ۲۹؛ مجموعه‌ی کامل ۳۲۶ |
| `6h2` | ثبت سابقه‌ی معامله‌ی رهاشده: اعلام بی‌تأیید و برداشت پیش از قفل | تکمیل‌شده؛ تست موفق؛ R-31 باز | مجموعه‌ی کامل ۳۵۰ |
| `6h3` | «رهاشده»: شمارنده‌ی جدای سازنده و طرف مقابل؛ طرف بی‌کنش نشان نمی‌خورد (R-31، R-36) | ادغام‌شده |  |
| `6h4` | پایداری حدس شناسه‌ی برنامه در `create_deal` (فقط helper تست) | ادغام‌شده به دستور مالک (۲۰۲۶-۱۲-۱۴)؛ لاگ کامل localnet مالک منتظر | ۳ (بدون زنجیره) |
| `6i` | مهلت قفل به انتخاب سازنده: آرگومان آخر `lock_secs`، `lock_by` در state؛ پس از مهلت قراردادِ قفل‌نشده واریز و ثبت کلید را رد می‌کند (R-35) | انجام و ادغام‌شده | ۱۹ عادی + ۴ زمان‌سفر |
| `6j` | اثبات مالکیت کلید هنگام ثبت (R-33) | انجام و ادغام‌شده |  |
| `6k` | بستن معامله‌ی قفل‌نشده‌ی دارای واریزی پس از `lock_by` با بازپرداخت به صاحبان (R-38) | انجام و ادغام‌شده (۴۱۳ passed) |  |
| `7a` | تست خصمانه: کد جعلی و کد قرارداد دیگر، سرتاسری | انجام و ادغام‌شده (۴۱۲ passed) |  |
| `7b` | تست خصمانه: پیش‌پرداخت به آدرس قرارداد | انجام و ادغام‌شده (۴۱۲ passed) |  |
| `7c` | تست خصمانه: رقابت دو تراکنش در یک بلوک (گروه) | انجام و ادغام‌شده (۴۱۲ passed) |  |
| `7d` | تست خصمانه: سوءاستفاده از `settle` و `delete` (زودهنگام، تکراری، بیگانه) | پوشش پیشین در `06b` |  |
| `7e` | تست خصمانه: حمله به کارخانه و رجیستری (فراخوان بیگانه، `reclaim` زودهنگام یا تکراری، پرداخت اشتباه) | پوشش پیشین در `06d`..`06g`؛ یک تست هدیه در `7b` |  |
| `7f` | تست خصمانه: پرداخت‌های خصمانه، از جمله `axfer` به‌جای `pay` (R-07 کامل) | پوشش پیشین در `06c2` |  |
| `7g` | تست خصمانه: رفتار پس از تسویه | انجام و ادغام‌شده (۴۱۲ passed) |  |
| `8a` | عدد دقیق `GLOBAL_UINTS` و `GLOBAL_BYTES` (و اندازه‌ی کارخانه) در `config.py` | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `8b` | README نهایی: هش TEAL، هشدار «حسابرسی‌نشده»، تکلیف کلید ناشر قدیمی | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `8c` | استقرار روی TestNet (اول کارخانه، بعد معامله‌ها از طریق آن) و ثبت شناسه‌ی رسمی (بدون ذخیره‌ی کلید در فایل) | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `8d` | بازتولید: ضمیمه‌ی TEAL و بایت‌کد هر ریلیز، تست هش بایت‌کد (R-13؛ تست R-03 در `6c2` ادغام شد) | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `9a` | رابط: خواندن وضعیت از زنجیره و تطبیق «سازنده‌ی برنامه = کارخانه‌ی رسمی» | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `9b` | رابط: کلیدها و امضا (ساخت پیام جاوااسکریپت = بردار تست 5b) | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `9c` | رابط: تراکنش‌ها (ساخت، فعال‌سازی، واریز، برداشت، اعلام‌ها، کدها، تسویه) | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `9d` | رابط: هشدارها و تأیید سه‌بار، گزارش قابل‌صدور از زنجیره و حافظه‌ی محلی | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `9f` | رابط: سخت‌سازی CSP و بازنشانی کلید ناشر (R-27، R-30) | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `10a` | راهنمای TestNet برای فروشنده (هر دو حالت: ثبت‌کننده و پذیرنده)، فارسی کامل | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `10b` | راهنمای TestNet برای خریدار (هر دو حالت)، فارسی کامل | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `11a` | ابزار خواندن اعتبار: اول از box رجیستری، سپس از log (indexer)؛ تطبیق کارخانه‌ی رسمی، معیارها | برنامه‌ریزی‌شده؛ تست‌نشده |  |
| `11b` | رجیستری box (تصمیم گرفته شد: ادغام در `6g` و `6h`) | ادغام‌شده |  |
| `12a` | CI و پاک‌سازی مخزن (R-14، R-23) | برنامه‌ریزی‌شده؛ تست‌نشده |  |

هر مرحله فقط چند خط به قرارداد اضافه می‌کند و تست خودش را دارد. مرحله‌ی بعد فقط وقتی شروع می‌شود که تست‌های قبلی سبز باشند.

**مسیر جاری:** استیج‌های ۶ (تا `6k`) و ۷ کامل و ادغام شدند (۴۱۳ آزمون عادی و ۹ آزمون زمان‌سفر سبز). مرحله‌ی بعد `8` (اعداد دقیق، README نهایی، استقرار، بازتولید) و سپس `9`. برای ادامه‌ی کار از وسط: `docs/PROGRESS.md` بخش ۴، «از همین‌جا ادامه دهید». پیش از هر اجرا «روال اجرای استاندارد» در `BUILD.md` را ببینید.

### قواعد طراحی (از توافق پروژه)

- بدون مدیر، بدون به‌روزرسانی، بدون کلید ناشر. تأیید صحت برنامه با هش TEAL کامپایل‌شده است، نه سورس پایتون.
  از `6e` به بعد صحت یعنی «برنامه را کارخانه‌ی رسمی ساخته است»؛ هش TEAL کارخانه همچنان با کامپایل‌شده تطبیق داده می‌شود.
- پیش از قفل، هر طرف هر لحظه واریزی خود را برمی‌دارد. قفل فقط وقتی انجام می‌شود که واریزی هر دو طرف به مبلغ توافقی رسیده و کلید عمومی هر دو طرف ثبت شده باشد (`buyer_key_at != 0` و `seller_key_at != 0`). در آن لحظه **دقیقاً همان مبلغ** از هر طرف قفل می‌شود؛ مازاد آزاد و قابل برداشت می‌ماند. ثبت کلید دوم یا تکمیل واریزی دوم می‌تواند شرط نهایی قفل را کامل کند.
- هیچ وثیقه‌ای پیش از ثبت **هر دو** کد تأیید آزاد نمی‌شود. مهلت (`due_secs`) فقط اطلاع‌رسانی است و هرگز وجهی را آزاد نمی‌کند.
- کد تأیید باید امضای Ed25519 طرف مقابل باشد، روی پیامی که به شناسه‌ی قرارداد گره خورده است تا در قرارداد دیگر قابل بازاستفاده نباشد.
- قرارداد بی‌طرف می‌ماند و حق دخالت ندارد. اعتبار (قراردادهای باز، مدت، سن کیف پول) به بازار سپرده می‌شود و رابط فقط هشدار می‌دهد.

- **وجوه اضافی (R-20):** هر مبلغی که پس از تسویه توسط شخص ثالث به آدرس قرارداد فرستاده شود، هنگام `delete` به سازنده برمی‌گردد؛ خریدار و فروشنده چیزی دریافت نمی‌کنند (تست: `tests/test_06c3_r20_stray_funds_behavior.py`).

- **حساب معامله بدون box و بدون دارایی (R-22):** حساب خودِ معامله هیچ box و هیچ دارایی (ASA) نگه نمی‌دارد، پس `close_remainder_to` همیشه بسته می‌شود. boxهای رجیستری (`6g`) روی حساب **کارخانه** هستند، نه معامله. هر کدی که روی حساب معامله box یا دارایی اضافه کند باید پیش از ادغام این قاعده و تست حذف را به‌روز کند (تست محافظ: `tests/test_06c3_r22_guard.py`).

- **کلید دو طرف متفاوت (R-19):** کلید خریدار و فروشنده نمی‌توانند یکی باشند؛ `register_key` و `rotate_key` کلیدِ برابر با کلید طرف مقابل را با `keys must differ between parties` رد می‌کنند (تست: `tests/test_06c4a_distinct_keys.py`).

### قواعد کار روی کد

- **هیچ کدی نباید متن فارسی چاپ یا log کند.** همه‌ی خروجی‌های زمان اجرا، از جمله `print`، log و پیام assert تست، فقط انگلیسی باشند. کامنت‌ها و docstringهای فارسی استقبال می‌شوند و در صورت نیاز باید چرایی، چگونگی و روش کار را توضیح دهند؛ مستندات می‌توانند فارسی یا انگلیسی باشند.
- تنظیمات فقط در `config.py` است، نه متغیر محیطی. ثابت‌های بالای `contracts/lmarket.py` باید با `config.py` یکی باشند (تست `test_constants_match` بررسی می‌کند).
- تماس با py-algorand-sdk فقط در `tests/helpers.py` است تا تغییر نسخه‌ی SDK فقط یک فایل را درگیر کند.
- هر تست رد‌شدن دو چیز را ثابت می‌کند: رد شد، و به همان پیام assert مورد انتظار رد شد (`helpers.rejected`). هر رد‌شدن یک «شاهد موفق» با ورودی درست هم دارد.
- پیام‌های assert قرارداد انگلیسی‌اند و باید در TEAL به‌صورت کامنت بمانند (تست `test_teal_keeps_assert_messages`).
- بعد از هر تغییر قرارداد: `python scripts/build.py` و سپس `pytest`. اسکریپت هر دو هش را خودکار در `BUILD.md` ثبت می‌کند؛ ویرایش دستی لازم نیست.
- روال کامل هر مرحله و رفع باگ بر پایه‌ی تست (تست قرمز، اصلاح، تست سبز با لاگ مالک): `docs/PROGRESS.md` بخش ۲.

### مشکلات شناخته‌شده و کارهای باز

- حافظه‌ی سراسری اکنون **۳۴ uint و ۷ بایت** دارد (شمارش از `contracts/lmarket.py`؛ دو شمارنده‌ی برداشت پیش از قفل در `6g` و فیلد `lock_by` در `6i` اضافه شدند) و `config.py` برای یک اسلات حاشیه `GLOBAL_UINTS = 35` و `GLOBAL_BYTES = 7` می‌گوید. هر مرحله‌ای که فیلد اضافه کند باید این دو عدد را بالا ببرد و **هر فیلد تازه‌ی `GlobalState` را در `create()` مقداردهی کند** (وگرنه خواندنش assert می‌شکند)؛ تست تطابق `tests/test_06c2_global_schema.py` (R-24، بسته‌شده در `6c2`) اعداد را می‌سنجد، و در `8a` اعداد دقیق جایگزین می‌شوند، چون هر اسلات اضافه موجودی حداقلِ سازنده را بالا می‌برد. برنامه‌ی تأییدی بزرگ‌تر از یک صفحه‌ی ۲۰۴۸ بایتی است (حدود ۳۴۱۶ بایت پس از `6i`، اندازه‌گیری با puyapy؛ سقف دو صفحه ۴۰۹۶ بایت است) و `deploy` در تست‌ها صفحه‌ی اضافه (`extra_pages`) می‌گیرد؛ هر صفحه‌ی اضافه ۰٫۱ ALGO به حداقل موجودی سازنده می‌افزاید.
- یافته‌های بررسی‌های مستقل و وضعیت رفع آن‌ها: `docs/RISKS.md`. آیتم‌های برچسب «قبل از 6d» پیش از ساخت کارخانه بسته می‌شوند.
- هنوز **تست پیش‌پرداخت به آدرس قرارداد** (قبل از ساخته شدن) و تست رقابت در یک بلوک وجود ندارد؛ در مرحله‌ی ۷ می‌آیند.
- `index.html` هنوز به زنجیره وصل نیست و به `release.json` و `algosim` قدیمی وابسته است. باید بازنویسی شود و هش TEAL را از زنجیره بخواند.
- این مخزن حسابرسی امنیتی نشده است. استفاده روی mainnet بدون حسابرسی مستقل ممنوع است.
- کلید خصوصی ناشر قدیمی در تاریخچه‌ی git هنوز موجود است؛ آن را افشاشده فرض کنید (بخش «امنیت و تاریخچه‌ی مخزن»).
- commit `822ed8e` هنوز ایمیل `claude@anthropic.com` دارد (فقط یک نکته‌ی ظاهری در تاریخچه).

### اجرای سریع برای بررسی وضعیت فعلی (ویندوز، با `(.venv)` فعال و localnet روشن)

خروجی `pytest` بلندتر از بافر ترمینال است؛ همه‌چیز را در یک فایل بریزید و همان فایل را بفرستید:

```powershell
git stash; git pull --ff-only; git log -1 --oneline > "$HOME\Desktop\run.txt"
python scripts/build.py *>> "$HOME\Desktop\run.txt"
pytest -q *>> "$HOME\Desktop\run.txt"
```

خط اول `run.txt` باید commit مورد انتظار باشد. تله‌هایی که نتیجه را گمراه می‌کنند: `BUILD.md`، بخش «روال اجرای استاندارد».

---

## راهنمای گام‌به‌گام: از ۰ تا ۱۰۰ (کامپایل، deploy و دیباگ)

> **یادداشت صداقت:** این دستورها بر پایه‌ی مستندات رسمی AlgoKit و PuyaPy نوشته شده‌اند، اما هنوز روی ماشین توسعه‌دهنده تأیید نشده‌اند. اگر یک گام خطا داد، **خروجی کامل ترمینال** را همراه با شماره‌ی گام ذخیره کنید. همین گزارش بهترین ورودی برای اصلاح راهنماست.

### بخش الف: آماده‌سازی (۰ تا ۳۰)

**گام ۰ · پیش‌نیازها را بررسی کنید**

- Docker Desktop نصب و **در حال اجرا** باشد (localnet به آن نیاز دارد).
- Python ۳.۱۲ نصب باشد: `python3 --version` (ویندوز: `py -3.12 --version`). **Python ۳.۱۳ یا ۳.۱۵ را برای این پروژه استفاده نکنید** مگر اینکه PuyaPy آن را رسماً پشتیبانی کند.
- در ویندوز: `algokit doctor` ممکن است Node.js و Poetry را گزارش کند. برای این پروژه لازم نیستند و می‌توان آن‌ها را نادیده گرفت.
- Git نصب باشد: `git --version`

**گام ۱ · مخزن را دریافت کنید**

```bash
git clone https://github.com/UsaCapitalist/Lmarket.git
cd Lmarket
git checkout decentralized
```

**گام ۲ · محیط پایتون مجازی بسازید**

```bash
# macOS / Linux
python3.12 -m venv .venv
source .venv/bin/activate
# ویندوز (PowerShell): حتماً نسخه‌ی ۳.۱۲ را انتخاب کنید؛ python پیش‌فرض ممکن است ۳.۱۵ باشد
py -3.12 -m venv .venv
# اگر activate خطای «running scripts is disabled» داد (فقط برای همین پنجره):
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\activate
python -m pip install --upgrade pip
```

**گام ۳ · AlgoKit CLI را نصب کنید**

```bash
python -m pip install --user pipx
python -m pipx ensurepath
# ترمینال را ببندید و دوباره باز کنید، سپس:
pipx install algokit
algokit --version
algokit doctor
```

`algokit doctor` باید Docker، Python و Git را تأیید کند. اگر یکی ناموفق بود، همان را اصلاح کنید.

**گام ۴ · پکیج‌های پروژه را نصب کنید**

```bash
pip install -r requirements.txt
puyapy --version
```

**گام ۵ · localnet را راه‌اندازی کنید** (اولین بار چند دقیقه طول می‌کشد)

```bash
algokit localnet start
algokit localnet status
```

`status` باید algod، indexer و KMD را در حال اجرا نشان دهد. آدرس پیش‌فرض algod: `http://localhost:4001`.

### بخش ب: کامپایل (۳۰ تا ۵۰)

**گام ۶ · کامپایل قرارداد**

```bash
python scripts/build.py
# معادل دستی: puyapy --out-dir build contracts/lmarket.py
```

خروجی باید شامل این‌ها باشد:

- `*.approval.teal` و `*.clear.teal`: برنامه‌ی TEAL که روی زنجیره اجرا می‌شود.
- `*.arc56.json`: توصیف ABI قرارداد.
- `*.puya.map`: نقشه‌ی منبع (برای دیباگ).

**مهم:** بعد از `activate` باید ابتدای خط فرمان `(.venv)` دیده شود. بدون آن `pytest` و `puyapy` پیدا نمی‌شوند.

**گام ۷ · ثبت خودکار هش برنامه**

هش بایت‌کد **کامپایل‌شده** (نه سورس پایتون و نه صرفاً متن TEAL) مبنای شناسایی برنامه است. اجرای `python scripts/build.py` پس از Build، هش متن TEAL و هش بایت‌کد را با `algod` محلی محاسبه و در `BUILD.md` ثبت می‌کند. مقدارها را دستی محاسبه یا ویرایش نکنید.

**گام ۸ · خطاهای کامپایل را بخوانید**

- خطای `puyapy` معمولاً به خط و ستون اشاره دارد. آن خط را در `contracts/lmarket.py` ببینید.
- اگر خطا درباره‌ی نوع داده بود (مثلاً `UInt64` و `int`)، عبارت را با `UInt64(...)` یا `arc4.UInt64` تبدیل کنید.
- کامپایل موفق به معنای درستی منطق نیست؛ آن را در بخش تست بررسی کنید.

### بخش ج: deploy روی localnet (۵۰ تا ۷۰)

**گام ۹ · حساب‌های آزمایشی بسازید**

localnet یک حساب دارای موجودی به نام `dispenser` دارد. با `algokit localnet dispenser` یا از طریق `algokit-utils` می‌توانید حساب‌های `alice` (فروشنده)، `bob` (خریدار) و `mallory` (مهاجم) را با موجودی بسازید. **این کلیدها فقط برای localnet هستند و هرگز نباید روی testnet یا mainnet استفاده شوند.**

**گام ۱۰ · اسکریپت deploy را اجرا کنید**

```bash
python scripts/deploy_localnet.py
```

اسکریپت باید این‌ها را چاپ کند: شناسه‌ی برنامه (App ID)، آدرس حساب قرارداد، و هش تأییدشده. هر مرحله با پیشوند `[deploy]` لاگ می‌شود.

**گام ۱۱ · تراکنش‌ها را در زنجیره ببینید**

```bash
algokit goal app read --app-id <APP_ID> --global   # وضعیت سراسری (localnet)
```

یا در مرورگر: `http://localhost:8980` (indexer). شناسه‌ی تراکنش را در آن جست‌وجو کنید.

### بخش د: تست (۷۰ تا ۸۵)

**گام ۱۲ · تست‌های قرارداد را اجرا کنید**

```bash
pytest -q tests/test_00_smoke.py   # ابتدا سلامت ابزارها
pytest -q tests/                  # سپس همه‌ی مراحل
```

تست‌ها باید این موارد را پوشش دهند: مسیر موفق، برداشت پیش از قفل، برداشت از وثیقه‌ی قفل‌شده، کد جعلی، کد قرارداد دیگر، پیش‌پرداخت بیرونی به آدرس قرارداد، حذف قرارداد، و رقابت دو تراکنش در یک بلوک.

**گام ۱۳ · یک تست خاص را اجرا کنید**

```bash
pytest -q tests/test_01_create.py -s --log-cli-level=DEBUG
```

پرچم `-s` لاگ‌های `print` و `log` را نشان می‌دهد.

### بخش هـ: دیباگ (۸۵ تا ۱۰۰)

**گام ۱۴ · لاگ‌های قرارداد را بخوانید**

قرارداد با `log(...)` رویداد ثبت می‌کند. هر خط با نام رویداد شروع می‌شود، پس می‌توانید فیلتر کنید:

```bash
algokit goal clerk dryrun ...        # شبیه‌سازی یک تراکنش بدون ثبت آن
algokit goal app read --app-id <ID>  # وضعیت فعلی
```

رویدادهای مهم: `EVENT:deposit`، `EVENT:locked`، `EVENT:code_verify`، `EVENT:settled`، `EVENT:delete_attempt`.

**گام ۱۵ · خطای `assert` را تفسیر کنید**

هر `assert` یک پیام دارد. آن پیام را در خروجی تراکنش رد‌شده پیدا کنید. اگر به شکل `logic eval error: assert failed` بود، پیام فارسی بالاتر همان دلیل است.

**گام ۱۶ · dry-run را برای خطایابی استفاده کنید**

قبل از ارسال واقعی، تراکنش را با dry-run امتحان کنید. این کار خطاهای منطقی را بدون هزینه نشان می‌دهد و از ارسال تراکنش ناقص جلوگیری می‌کند.

**گام ۱۷ · گزارش باگ بدهید**

برای گزارش، این موارد را بفرستید:

1. شماره‌ی گامی که خطا داد.
2. خروجی کامل ترمینال (بدون کلید خصوصی یا mnemonic).
3. `git rev-parse HEAD` و خروجی `algokit --version`.
4. هش برنامه‌ی کامپایل‌شده از گام ۷.

### بخش و: testnet (۱۰۰ و فراتر)

**گام ۱۸ · testnet را آماده کنید** *(فقط پس از موفقیت کامل localnet)*

- یک حساب testnet بسازید و با faucet موجودی بگیرید.
- **کلید خصوصی یا mnemonic را هرگز در مخزن یا فایل‌های تحت git ننویسید.** از KMD محلی یا کیف پول استفاده کنید.
- اسکریپت deploy را با `--network testnet` اجرا کنید (پس از افزودن این گزینه در مرحله‌ی بعد).

**گام ۱۹ · قبل از mainnet**

این قرارداد **حسابرسی نشده است.** پیش از هر استفاده روی mainnet باید حسابرسی امنیتی مستقل انجام شود.

---

## امنیت و تاریخچه‌ی مخزن

- **کلید خصوصی ناشر** پیش‌تر در `publisher_key.json` در این مخزن بود. این شاخه آن را از درخت فایل حذف کرده، اما **تاریخچه‌ی git هنوز آن را دارد.** چون مخزن عمومی است، آن کلید باید **فرض شود افشا شده است.** این کلید دیگر استفاده نمی‌شود، ولی اگر جایی به آن اعتماد شده باشد، باید باطل شود.
- برای پاک‌سازی تاریخچه از `git filter-repo` استفاده کنید و سپس کلید را باطل نگه دارید. این کار تاریخچه‌ی مشترک را تغییر می‌دهد و باید با همکاران هماهنگ شود.
- نسخه‌های `release.json` قبلی با کلید ناشر امضا شده بودند و در معماری جدید معتبر نیستند.

## مشکلات شناخته‌شده‌ی شبیه‌ساز قبلی

شبیه‌ساز در `legacy/simulator/` آرشیو شده است. مشکلات گزارش‌شده (KeyError در `PROGRAMS`، هش سورس پایتون، توقف `block_loop`، رقابت بررسی اعتبار طرف مقابل، پیش‌پرداخت به آدرس قرارداد و …) در معماری زنجیره‌ای از بین می‌روند یا باید در رابط بازبینی شوند. رابط `index.html` هنوز به زنجیره وصل نیست و این بخش‌ها در آن جداگانه پیگیری می‌شوند.

## محدودیت‌ها و هشدار

این نرم‌افزار **بدون هیچ ضمانتی** ارائه می‌شود. قرارداد حسابرسی نشده است. کاربر مسئول تصمیم‌ها و ریسک‌های مالی خود است. این مخزن مشاوره‌ی مالی یا حقوقی نیست. **هیچ‌گاه کلید خصوصی یا mnemonic واقعی را در مخزن قرار ندهید.**

## مجوز

Apache License 2.0. فایل `LICENSE` را ببینید.

---

<a id="english"></a>

## English

**Lmarket** is a peer-to-peer trade protocol on Algorand. Two parties who do not trust each other each lock an **equal** amount of collateral. Payment and delivery happen off-chain, and collateral is released only after **both confirmation codes** are recorded.

> **Project status:** the PuyaPy contracts are built stage by stage; they are **not final and not audited**. Stage `6h2` (declarations and abandoned deals in the registry) is complete. Owner's full run on `stage-6h2-registry-abandoned` (2026-12-13): **350 passed, 1 deselected, 6 warnings** (the log has no commit hash; the count matches `e9db327`). Open items to resolve before deployment are recorded in `docs/RISKS.md` (R-31 to R-37). To resume work, start at `docs/PROGRESS.md` section 4. The full stage list is in `docs/PROGRESS.md` (the source of truth; the table here is a summary). Each stage ID equals the branch name (`stage-<id>-…`), the test file (`test_<id>_….py`) and the commit title (`Stage <id>:`).

### Core ideas

- A smart contract has no physical power, so security comes from **economic incentives**. If a party does not fulfil its side, its own collateral stays locked.
- The contract does not judge the value, price, or fairness of a deal. The creator sets the agreed amount and the counterparty accepts it by depositing the same amount.
- No one can claim the other's collateral on their own word. The contract does not assign blame.
- **No admin, no upgrade path, no publisher key.** The approved program is immutable after deployment, and anyone can check its hash on-chain.

### Trade flow

| Step | Buyer (Bob) | Seller (Alice) |
|---|---|---|
| 1. Create and activate | Creates or activates the contract | Creates or activates the contract |
| 2. Register keys | Registers their Ed25519 public key | Registers their Ed25519 public key |
| 3. Deposit collateral | Deposits the agreed amount | Deposits the agreed amount |
| 4. Lock | Both collaterals lock only after both deposits reach the amount and both keys are registered | |
| 5. Pay and ship (off-chain) | Pays and records it | Ships and records it |
| 6. Confirm payment | Enters the seller's code | Generates the payment code |
| 7. Confirm delivery | Generates the delivery code | Enters the buyer's code |
| 8. Settlement | Both collaterals return once both codes are recorded | |

Key registration and deposits do not have a required order; whichever event satisfies the final lock condition triggers the lock.

- If one party does not confirm, both collaterals stay locked. **There is no automatic timeout, by design.**
- A stated deadline is a reputation signal only; it never releases funds.

### Repository layout

```
lmarket/
├── README.md              # this file (full stage list under "Stages")
├── LICENSE                # Apache-2.0
├── .gitignore
├── requirements.txt       # puyapy, algorand-python, py-algorand-sdk, pytest
├── constraints.txt        # pinned tool versions (R-04)
├── BUILD.md               # build, recorded hashes and the standard run procedure
├── pytest.ini             # only tests/ is collected
├── config.py              # all settings (no environment variables)
├── contracts/lmarket.py   # deal contract (PuyaPy; built stage by stage; not final)
├── contracts/factory.py   # admin-less factory, reputation registry and reclaim (6d to 6h)
├── scripts/build.py       # compile with puyapy and refresh TEAL and bytecode hash anchors
├── tests/                 # test_<id>_….py, helpers.py, registry.py (independent registry reference), signing_message.py (on localnet)
├── docs/PROGRESS.md       # source of truth: past, present, next stage, workflow, factory design
├── docs/RISKS.md          # independent-review findings and fix status (to strengthen the tests)
├── index.html             # demo UI; not yet connected to the chain (stage 9)
├── build/                 # puyapy output; not committed
└── legacy/simulator/      # archived Python simulator
```

---

## Project status (for continuing with another model or developer)

**Last recorded owner verification:** Owner's full run on `stage-6k-stale-cleanup` (2026-12-24, commit `1a8f1b5`): **413 passed, 9 deselected (time travel), 6 warnings**; the 9 time-travel tests run separately: **9 passed**, then localnet was reset. The deal's bytecode hash is `7d256650…06dc` (recorded in `BUILD.md`). The six warnings are deprecations in `tests/test_06c2_pay_type.py`.

**Versions it worked with:** AlgoKit 2.10.2, puyapy 5.10.1, algorand-python 4.0.0, py-algorand-sdk 2.12.0, pytest 9.2.0, Python **3.12** inside the venv (the global Python is 3.15 and must not be used for this project), algod 5.1.1 on localnet.

### Stages

| ID | Content | Status | Tests |
|---|---|---|---|
| `0` | Tooling health (algod, accounts, TEAL compile) | complete; tests passed | 8 |
| `1` | `create`, input validation, immutable program | complete; tests passed | 16 |
| `2` | `activate` with the `APP_FUND` payment | complete; tests passed | 8 |
| `3a` | `deposit` and `withdraw` before lock, counterparty deposit visible | complete; tests passed | 14 |
| `3b` | Exact `agreed` lock per party; surplus stays free and withdrawable | complete; tests passed | 12 |
| `4a` | `mark_paid` (buyer; declaration only) | complete; tests passed | 10 |
| `4b` | `mark_shipped` (seller; declaration only) | complete; tests passed | 11 |
| `4c` | Event times: `activated_at`, `locked_at`, `paid_at`, `shipped_at` | complete; tests passed | 7 |
| `5a` | `register_key`: each party's Ed25519 public key, once, with time | complete; tests passed | 10 |
| `5a2` | `rotate_key`: replace a key, with time and counter (named 5a2 only because it was inserted after 5a) | complete; tests passed | 11 |
| `5b` | `message(role)`: 155-byte signing message, fixed layout and test vector | complete; tests passed | 9 |
| `5c` | `verify_code`: `ed25519verify_bare` check (records nothing) | complete; tests passed | 11 |
| `5d` | `submit_code`: record each party's code with time, once per role; the signer's key freezes afterwards | complete; tests passed | 12 |
| `5e` | Record which party completed the lock (`locked_by`) for reputation | complete; tests passed | 8 |
| `5f` | Structured `withdraw` log (amount, time, lock state, counterparty deposit) | complete; tests passed | 8 |
| `5g` | Creator-chosen burn (`burn`, default 0): set at creation, paid at activation; the more burned, the more the contract counts in reputation | complete; tests passed | 9 |
| `6a` | `settle`: after both codes, return collateral and log a versioned final record | complete; tests passed | 12 |
| `6b` | `delete`: only after settlement and only by the creator; the whole account balance (`APP_FUND`) returns to the creator; optional | complete; tests passed | 9 |
| `6c` | Clean-up of a contract that never locked and holds no deposits (`delete` by the creator; allowed even with `burn > 0`; burn is not returned) | complete; tests passed | 11 |
| `6c2` | Hardening from RISKS (no behaviour change except messages): R-01, R-06, R-17, R-18, R-21, R-24, R-25, R-07, R-04, R-03 done; stage `6c2` complete | complete; tests passed | 17 |
| `6c3` | N-01 (`create` schema), R-20 (stray funds), R-22 (no box or asset) and R-26 (key types in `read_state`) done | complete; tests passed | 8 |
| `6c4a` | R-19: buyer and seller keys must differ | complete; tests passed | 3 |
| `6c4b` | Controlled step back: lock only with both keys registered (R-02/N-02); key rotation is rejected after lock | complete; tests passed | 4 |
| `6c5` | Opcode budget measurement with simulate on the second-code settlement path (threshold ≤ 80%) | complete; tests passed |  |
| `6d` | Factory (admin-less) with exact deal approval/clear bytecode embedded; two-pass build (design: `docs/PROGRESS.md` section 10) | complete; tests passed | 3 |
| `6e` | `create_deal`: deals are created only through the factory; deal `create` takes `creator` and stores `factory_id`; `helpers.deploy` goes through the factory (controlled step back) | complete; build and full suite passed | 16 focused cases; full suite 257 passed |
| `6f` | `reclaim`: give the deal's creation minimum balance back from the factory after the app is deleted | complete; tests passed | 16 cases; full suite 273 passed |
| `6g` | Registry: per-wallet and per-pair reputation summary in Factory `box`es, updated by `record_settled` inside the settlement transaction | complete; tests pass (PR #12) | 24 (19 on-chain + 5 pure); 1 time-travel case run separately; full suite 297 |
| `6h` | Registry: open-deal `box` per party; removed on settle and clean-up | complete; tests pass (PR #13) | 29; full suite 326 |
| `6h2` | Record abandoned deals: unconfirmed declarations and pre-lock withdrawals | complete; tests pass; R-31 open | full suite 350 |
| `6h3` | Abandoned deals: separate creator and joined-counterparty counters; an idle counterparty is not marked (R-31, R-36) | merged | 76 passed on the related files |
| `6h4` | Test debt: `create_deal` helper guesses the app id once and retries only on `invalid Box reference` (test helper only) | merged on the owner's instruction; full localnet log pending | 3 (no chain) |
| `6i` | Lock deadline chosen by the creator: last argument `lock_secs`, `lock_by` in state; after it an unlocked deal rejects deposits and key registration (R-35) | done and merged; owner's log | 19 normal + 4 time-travel |
| `6j` | Proof of key ownership at registration and rotation (R-33) | done and merged |  |
| `6k` | Closing a never-locked deal that holds deposits after `lock_by`, refunding each owner (R-38) | done and merged (413 passed) |  |
| `7a` | Adversarial: forged code and code from another contract, end to end | done and merged (412 passed) |  |
| `7b` | Adversarial: pre-funding the contract address | done and merged (412 passed) |  |
| `7c` | Adversarial: two transactions racing in one block (group) | done and merged (412 passed) |  |
| `7d` | Adversarial: abusing `settle` and `delete` (early, repeated, outsider) | covered by earlier tests |  |
| `7e` | Adversarial: attacks on factory and registry (foreign caller, early or repeated `reclaim`, wrong payment) | covered by earlier tests; one new donation test in 7b |  |
| `7f` | Adversarial: hostile payments, including `axfer` instead of `pay` (R-07 in full) | covered by earlier tests |  |
| `7g` | Adversarial: behaviour after settlement | done and merged (412 passed) |  |
| `8a` | Exact `GLOBAL_UINTS` and `GLOBAL_BYTES` (and factory size) in `config.py` | planned; tests not run |  |
| `8b` | Final README: TEAL hash, "unaudited" warning, old publisher key | planned; tests not run |  |
| `8c` | TestNet deployment (factory first, then deals through it) and recording the official id (no key stored in files) | planned; tests not run |  |
| `8d` | Reproducibility: TEAL and bytecode attached to each release, bytecode-hash test (R-13; R-03 test already merged in `6c2`) | planned; tests not run |  |
| `9a` | UI: read state from chain and check "app creator = official factory" | planned; tests not run |  |
| `9b` | UI: keys and signing (JavaScript message = 5b test vector) | planned; tests not run |  |
| `9c` | UI: transactions (create, activate, deposit, withdraw, declarations, codes, settle) | planned; tests not run |  |
| `9d` | UI: warnings with 3 confirmations, exportable log from chain and local cache | planned; tests not run |  |
| `9f` | UI: CSP hardening and publisher-key rotation (R-27, R-30) | planned; tests not run |  |
| `10a` | TestNet guide for the seller (both cases: registering and accepting), full Persian | planned; tests not run |  |
| `10b` | TestNet guide for the buyer (both cases), full Persian | planned; tests not run |  |
| `11a` | Reputation reader: registry box first, then log (indexer); official-factory check, metrics | planned; tests not run |  |
| `11b` | Box registry (decided: merged into `6g` and `6h`) | merged |  |
| `12a` | CI and repository clean-up (R-14, R-23) | planned; tests not run |  |

Each stage adds a few lines to the contract and its own tests. The next stage starts only when the previous tests are green.

**Current path:** Stages 6 (through `6k`) and 7 are complete and merged (413 regular and 9 time-travel tests green). Next is `8` (exact numbers, final README, deployment, reproduction), then `9`. Order and gate of each step: `docs/PROGRESS.md` section 5. Before any run, read «Standard run procedure» in `BUILD.md`.

### Design rules (from the project agreement)

- No admin, no upgrade, no publisher key. Integrity is checked by the hash of the compiled TEAL, not the Python source.
  From `6e` on, authenticity means "the app was created by the official factory"; the factory's own TEAL hash is still matched against the compiled output.
- Before lock, each party can withdraw at any time. Lock occurs only when both deposits have reached the agreed amount and both public keys are registered (`buyer_key_at != 0` and `seller_key_at != 0`). At that point **exactly the agreed amount** is locked from each side; the surplus stays free and withdrawable. Either the second completed deposit or the second key registration may satisfy the final lock condition.
- No collateral is released before **both** confirmation codes are recorded. The deadline (`due_secs`) is informational and never releases funds.
- A confirmation code must be the counterparty's Ed25519 signature over a message bound to the app id, so it cannot be replayed in another contract.
- The contract stays neutral and has no right to intervene. Reputation (open contracts, duration, wallet age) is left to the market; the UI only warns.

- **Stray funds (R-20):** any amount sent by a third party to the contract address after settlement returns to the creator on `delete`; the buyer and seller receive nothing (test: `tests/test_06c3_r20_stray_funds_behavior.py`).

- **No box and no asset in the deal account (R-22):** the deal account holds no box and no asset (ASA), so `close_remainder_to` always closes the account. The registry boxes (`6g`) live on the **Factory** account, not on a deal. Any code that adds a box or an asset to a deal account must update this rule and the delete test before merging (guard test: `tests/test_06c3_r22_guard.py`).

- **Distinct keys (R-19):** the buyer and seller keys may not be equal; `register_key` and `rotate_key` reject a key equal to the other party's key with `keys must differ between parties` (test: `tests/test_06c4a_distinct_keys.py`).

### Working rules for the code

- **No code may print or log Persian text.** All runtime output, including `print`, logs, and test assertion messages, must be English only. Persian comments and docstrings are encouraged and should explain why, how, and the method where useful; project documentation may be Persian or English.
- Settings live only in `config.py`, not environment variables. The constants at the top of `contracts/lmarket.py` must match `config.py` (`test_constants_match` checks this).
- All py-algorand-sdk calls live in `tests/helpers.py`, so an SDK version change touches one file.
- Each rejection test proves two things: it was rejected, and for the expected assert message (`helpers.rejected`). Each rejection also has a passing "witness" with valid input.
- Contract assert messages are English and must survive in the TEAL as comments (`test_teal_keeps_assert_messages`).
- After every contract change: run `python scripts/build.py`, then `pytest`. The script automatically records both hashes in `BUILD.md`; no manual edit is needed.
- Full per-stage workflow and test-first bug fixing (red test, fix, green test with the owner's log): `docs/PROGRESS.md` section 2.

### Known issues and open work

- The global state currently uses **34 uints and 7 byte slices** after the two stage-6g pre-lock-withdrawal counters and the stage-6i `lock_by` field; `config.py` allocates `GLOBAL_UINTS = 35` and `GLOBAL_BYTES = 7` (one spare uint). Every stage that adds fields must raise these numbers (if too small, contract creation fails) and **must initialize every new `GlobalState` field in `create()`** (reading an unset one asserts). The match test `tests/test_06c2_global_schema.py` (R-24, closed in `6c2`) checks the allocation, and stage 8a replaces the numbers with exact values, because every extra slot raises the creator's minimum balance. The approval program exceeds one 2048-byte page (about 3416 bytes after `6i`, measured with puyapy; the two-page cap is 4096 bytes), so the test `deploy` helper calculates `extra_pages`; each extra page adds 0.1 ALGO to the creator's minimum balance.
- Findings of independent reviews and their fix status: `docs/RISKS.md`. Items labelled "before 6d" are closed before the factory is built.
- There is still **no test for pre-funding the contract address** (before it exists) and no same-block race test; both arrive in stage 7.
- `index.html` is not connected to the chain and still depends on the old `release.json` and `algosim`. It must be rewritten to read the TEAL hash from the chain.
- This repository has not been security audited. Do not use it on mainnet without an independent audit.
- The old publisher private key is still in git history; treat it as compromised (see "Security and repository history").
- Commit `822ed8e` still carries the email `claude@anthropic.com` (cosmetic only).

### Quick check of the current state (Windows, `(.venv)` active, localnet running)

`pytest` output is longer than the terminal buffer; redirect everything to one file and send that file:

```powershell
git stash; git pull --ff-only; git log -1 --oneline > "$HOME\Desktop\run.txt"
python scripts/build.py *>> "$HOME\Desktop\run.txt"
pytest -q *>> "$HOME\Desktop\run.txt"
```

The first line of `run.txt` must be the expected commit. Pitfalls that make a run misleading: `BUILD.md`, «Standard run procedure».

---

## Step-by-step guide: 0 to 100 (compile, deploy, debug)

> **Honesty note:** these commands follow the official AlgoKit and PuyaPy documentation but have not yet been verified on a development machine. If a step fails, save the **full terminal output** together with the step number. That report is the best input for fixing this guide.

### Part A: setup (0–30)

**Step 0 · Check prerequisites**
- Docker Desktop is installed and **running** (localnet requires it).
- Python 3.12 is installed: `python3 --version` (Windows: `py -3.12 --version`). **Do not use Python 3.13 or 3.15 for this project** unless PuyaPy officially supports it.
- On Windows, `algokit doctor` may report Node.js and Poetry as missing. This project does not need them and you can ignore those lines.
- Git is installed: `git --version`

**Step 1 · Get the repository**
```bash
git clone https://github.com/UsaCapitalist/Lmarket.git
cd Lmarket
git checkout decentralized
```

**Step 2 · Create a virtual environment**
```bash
# macOS / Linux
python3.12 -m venv .venv
source .venv/bin/activate
# Windows (PowerShell): you must pick 3.12 explicitly; the default python may be 3.15
py -3.12 -m venv .venv
# if activate says "running scripts is disabled" (this window only):
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\activate
python -m pip install --upgrade pip
```

**Step 3 · Install AlgoKit CLI**
```bash
python -m pip install --user pipx
python -m pipx ensurepath
# close and reopen the terminal, then:
pipx install algokit
algokit --version
algokit doctor
```
`algokit doctor` should confirm Docker, Python and Git. Fix whichever check fails.

**Step 4 · Install project packages**
```bash
pip install -r requirements.txt
puyapy --version
```

**Step 5 · Start localnet** (the first run takes several minutes)
```bash
algokit localnet start
algokit localnet status
```
`status` should show algod, indexer and KMD running. Default algod URL: `http://localhost:4001`.

### Part B: compile (30–50)

**Step 6 · Compile the contract**
```bash
python scripts/build.py
# معادل دستی: puyapy --out-dir build contracts/lmarket.py
```
Expected output: `*.approval.teal` and `*.clear.teal` (the TEAL programs), `*.arc56.json` (ABI description) and `*.puya.map` (source maps).

**Important:** after `activate` the prompt must start with `(.venv)`. Without it `pytest` and `puyapy` are not found.

**Step 7 · Automatically record the program hashes**
The compiled bytecode hash—not the Python source hash or merely the TEAL text hash—is the program fingerprint. Running `python scripts/build.py` compiles the TEAL with the local `algod` and automatically records both the TEAL-text and bytecode hashes in `BUILD.md`. Do not calculate or edit these values manually.

**Step 8 · Read compile errors**
- `puyapy` errors point to a file, line and column. Look at that line in `contracts/lmarket.py`.
- For type errors (e.g. `UInt64` vs `int`), wrap the value in `UInt64(...)` or use `arc4.UInt64`.
- A successful compile does not prove the logic is correct; that is what the tests are for.

### Part C: deploy to localnet (50–70)

**Step 9 · Create test accounts**
Localnet has a funded `dispenser` account. Use `algokit localnet dispenser` or `algokit-utils` to create `alice` (seller), `bob` (buyer) and `mallory` (attacker) with balances. **These keys are for localnet only and must never be used on testnet or mainnet.**

**Step 10 · Run the deploy script**
```bash
python scripts/deploy_localnet.py
```
It should print the App ID, the application address and the approval-program hash. Each step logs with a `[deploy]` prefix.

**Step 11 · Inspect the chain**
```bash
algokit goal app read --app-id <APP_ID> --global
```
Or open the indexer at `http://localhost:8980` and search for the transaction ID.

### Part D: test (70–85)

**Step 12 · Run the contract tests**
```bash
pytest -q tests/test_00_smoke.py   # tool health first
pytest -q tests/                  # then every stage
```
Tests must cover: the happy path; withdrawing before lock; withdrawing from locked collateral; forged codes; a code from another contract; an off-chain payment sent to the contract address; deleting a contract; and two transactions competing in the same block.

**Step 13 · Run one test with output**
```bash
pytest -q tests/test_01_create.py -s --log-cli-level=DEBUG
```
The `-s` flag shows `print` and `log` output.

### Part E: debug (85–100)

**Step 14 · Read contract logs**
The contract emits `log(...)` events, each starting with an event name, so you can filter for them. Important events: `EVENT:deposit`, `EVENT:locked`, `EVENT:code_verify`, `EVENT:settled`, `EVENT:delete_attempt`.

**Step 15 · Interpret an `assert` failure**
Each `assert` carries a message. Find it in the rejected transaction's output. A line like `logic eval error: assert failed` is followed by the message, which names the cause.

**Step 16 · Use dry-run before real submission**
Simulate a transaction before sending it. This shows logic errors without committing anything to the chain.

**Step 17 · File a bug report**
Include: the step number, the full terminal output (never a private key or mnemonic), `git rev-parse HEAD`, `algokit --version`, and the program hash from Step 7.

### Part F: testnet (100 and beyond)

**Step 18 · Prepare testnet** *(only after localnet passes fully)*
- Create a testnet account and fund it from the faucet.
- **Never write a private key or mnemonic into the repository or any git-tracked file.** Use KMD or a wallet.
- Run the deploy script with `--network testnet` (once that option is added in the next step).

**Step 19 · Before mainnet**
This contract **has not been audited.** Before any mainnet use, an independent security audit is required.

---

## Security and repository history

- **The publisher private key** was previously committed as `publisher_key.json`. This branch removes it from the tree, but **git history still contains it.** Because the repository is public, treat that key as **compromised**. It is no longer used, but anything that trusted it must be revoked.
- To purge history, use `git filter-repo`, then keep the key revoked. This rewrites shared history and must be coordinated with collaborators.
- Earlier `release.json` files were signed with that key and are invalid under the new design.

## Known issues in the old simulator

The simulator is archived in `legacy/simulator/`. Its reported issues (the `PROGRAMS` KeyError, the source-based program hash, the unguarded `block_loop`, the counterparty-check race, pre-funding of the contract address, and others) either disappear with on-chain execution or must be fixed in the UI. `index.html` is not yet connected to the chain, and these items are tracked separately.

## Disclaimer

This software is provided **as is**, without warranty of any kind. The contract has not been audited. You are responsible for your own financial decisions and risks. Nothing in this repository is financial or legal advice. **Never commit a real private key or mnemonic.**

## License

Apache License 2.0. See `LICENSE`.
