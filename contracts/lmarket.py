"""
Lmarket — سفته‌ی دیجیتال روی Algorand (PuyaPy)

===== مرحله‌ی ۱: ساخت قرارداد و اعتبارسنجی ورودی‌ها =====
در این مرحله فقط این‌ها وجود دارد:
  * متد create: طرفین، مبلغ توافقی و مهلت را ثبت می‌کند.
  * هیچ متد update/opt-in وجود ندارد (delete از مرحله‌ی 6b و فقط پس از تسویه).
واریز، قفل، کد تأیید و تسویه در مراحل بعد اضافه می‌شوند.

===== مرحله‌ی 4c: زمان وقوع رویدادها =====
برای اعتبارسنجی در لایه‌های بالاتر، زمان هر رویداد مهم (فعال‌سازی، قفل، پرداخت، ارسال) در حافظه‌ی
قرارداد ثبت می‌شود. زمان‌ها فقط ثبت‌اند و هیچ منطق مالی به آن‌ها وابسته نیست. پرچم‌های قبلی
(activated, locked, paid, shipped) بدون تغییر می‌مانند. زمان از Global.latest_timestamp می‌آید
(ثانیه؛ تقریبی و در حد چند ثانیه دقیق، مناسب مقیاس ساعت و روز، نه ساعت دقیق).

===== مرحله‌ی 5a: ثبت کلید عمومی Ed25519 =====
هر طرف (خریدار یا فروشنده) پس از فعال‌سازی، یک‌بار کلید عمومی خودش (۳۲ بایت) را همراه زمان ثبت می‌کند.
فقط ثبت است: هنوز هیچ امضایی بررسی نمی‌شود (5b و 5c) و تعویض کلید در 5a2 می‌آید.
کلید پیش از ثبت اصلاً در حافظه نیست؛ «ثبت‌شده بودن» را فیلد *_key_at (۰ = ثبت نشده) نشان می‌دهد.

===== مرحله‌ی 5a2: تعویض کلید =====
هر طرف می‌تواند کلید ثبت‌شده‌ی خودش را با کلید تازه عوض کند (کلید قبلی منسوخ می‌شود). *_key_at زمان
کلید فعلی و *_key_n تعداد تعویض‌هاست (برای اعتبارسنجی). محدودیت تعداد وجود ندارد و تعویض فقط
اعلام است. قفل‌شدن کلید پس از ثبت کدی که با آن امضا شده، همراه ثبت کد (5d) می‌آید.

===== مرحله‌ی 5b: ساخت پیام امضا =====
متد فقط‌خواندنی message(role) پیامی را برمی‌گرداند که هر طرف برای کد تأیید امضا می‌کند. قالب و دلیل هر فیلد
در tests/signing_message.py آمده است؛ همه‌ی مقدارها از حافظه‌ی خود قرارداد (نه ورودی کاربر) می‌آیند.
فقط پس از قفل تعریف‌شده است.

===== مرحله‌ی 5c: بررسی امضای کد تأیید =====
متد verify_code(role, sig) فقط درستی امضا را می‌سنجد (ed25519verify_bare روی همان پیام 5b با کلید ثبت‌شده‌ی
امضاکننده: نقش ۱ = کلید فروشنده، نقش ۲ = کلید خریدار) و اگر نادرست باشد رد می‌شود. هیچ حالتی تغییر
نمی‌کند و هیچ پولی جابه‌جا نمی‌شود؛ ثبت کد در 5d می‌آید. ساخت پیام در یک تابع مشترک است تا پیام
بررسی‌شده همیشه با خروجی message() یکی باشد. بودجه‌ی اجرا (۱۹۰۰ واحد برای بررسی امضا) با
ensure_budget تأمین می‌شود و کارمزد تراکنش‌های کمکی را فراخواننده می‌پردازد (گروه‌اعتبار).

===== مرحله‌ی 5d: ثبت کد تأیید =====
متد submit_code(role, sig) کد امضاشده‌ی یک طرف را، توسط طرف مقابل، ثبت می‌کند: خریدار کد فروشنده (نقش ۱) و
فروشنده کد خریدار (نقش ۲) را. امضا با همان بررسی 5c سنجیده می‌شود. هر نقش فقط یک‌بار ثبت می‌شود و فقط
زمان ثبت می‌ماند (خود امضا نه). ترتیب نسبت به mark_paid و mark_shipped آزاد است. پس از ثبت کد، کلید امضاکننده
قفل می‌شود (rotate_key رد می‌شود). با ثبت کد دوم تسویه‌ی خودکار انجام می‌شود (6a).

===== مرحله‌ی 5f: رکورد ساختاریافته‌ی برداشت =====
هر withdraw موفق علاوه بر log قبلی، یک رکورد با قالب ثابت log می‌کند (EVENT:withdrawn_v1 + برداشت‌کننده + مبلغ
+ زمان + قفل‌بودن + واریزی طرف مقابل + واریزی باقی‌مانده). برای اعتبارسنجی است: برداشت پس از واریز کامل طرف
مقابل و پیش از قفل نشانه‌ی معطل‌کردن است. هیچ قاعده‌ی مالی عوض نمی‌شود.

===== مرحله‌ی 5e: ثبت طرفِ تکمیل‌کننده‌ی قفل =====
در لحظه‌ی قفل، فرستنده‌ی واریزی که قفل را کامل کرد در locked_by ثبت می‌شود (خریدار یا فروشنده). فقط ثبت است و
هیچ قاعده‌ی مالی به آن وابسته نیست؛ برای اعتبارسنجی می‌گوید کدام طرف زمان قفل را به تأخیر انداخته است.

===== مرحله‌ی 6a: تسویه‌ی خودکار و رکورد نهایی =====
در همان تراکنشی که کد دوم ثبت می‌شود (هر دو کد ثبت‌شده)، قرارداد خودش تسویه می‌کند: کل واریزی هر طرف
(وثیقه‌ی agreed و هر مازاد) به صاحبش برمی‌گردد و رکورد نهایی در حافظه‌ی سراسری و log می‌ماند. متد جداگانه‌ی
تسویه و متد حذف وجود ندارد: قرارداد تسویه‌شده تا ابد با همه‌ی حافظه‌اش روی زنجیره می‌ماند و از هر نود
معمولی خواندنی است (بدون نیاز به ایندکسر). اگر یکی از دو کد ثبت نشود، وثیقه‌ها تا ابد قفل می‌مانند
(طراحی آگاهانه: بدون داور و بدون مدیر). پس از تسویه deposit بسته است.

===== مرحله‌ی 6b: حذف برنامه پس از تسویه =====
فقط سازنده و فقط پس از تسویه (settled = 1) می‌تواند برنامه را حذف کند؛ کل موجودی حساب قرارداد (APP_FUND و هر
پرداخت پراکنده‌ی مستقیم) با close_remainder_to به سازنده برمی‌گردد. وثیقه‌ها از پیش در تسویه بازگردانده شده‌اند
(واریزی‌ها صفرند)، پس این حذف به پول طرفین دست نمی‌زند. حافظه‌ی سراسری با حذف پاک می‌شود؛ رکورد ماندگار همان
log نسخه‌دار EVENT:settled_v1 در تراکنش تسویه است. کارمزد دو تراکنش (بیرونی + داخلی) را فراخواننده می‌دهد.
update و opt-in همچنان وجود ندارند.

===== مرحله‌ی 6c: پاک‌سازی قراردادِ هرگز قفل‌نشده =====
سازنده می‌تواند قراردادی را که هرگز قفل نشده و واریزی ندارد (هر دو واریزی صفر؛ هر طرف پیش از قفل می‌تواند واریزی
خودش را بردارد) حذف کند، چه فعال‌شده باشد چه نه. با burn > 0 هم مجاز است: مقدار سوخته برنمی‌گردد و فقط موجودی
حساب قرارداد به سازنده برمی‌گردد. قرارداد قفل‌شده‌ی تسویه‌نشده هرگز حذف نمی‌شود (رد با «delete requires settlement»).
قرارداد پاک‌شده رکورد نهایی ندارد (هرگز قفل نشد).

===== مرحله‌ی 6i (R-35): مهلت قفل =====
سازنده هنگام ساخت lock_secs را می‌دهد (در همان بازه‌ی due_secs: یک ساعت تا ۳۶۵ روز) و lock_by = created_at + lock_secs
ثبت می‌شود. قراردادِ هنوز قفل‌نشده پس از lock_by واریز و ثبت کلید را با «lock window closed» رد می‌کند؛ پس طرفی که
فقط واریز کرده نمی‌تواند ماه‌ها بعد با ثبت کلیدش معامله را با شرایط قدیمی قفل کند. برداشت و پاک‌سازی سازنده باز
می‌مانند و قراردادِ از پیش قفل‌شده تأثیری نمی‌پذیرد. پیام امضا و EVENT:settled_v1 تغییر نمی‌کنند.

قاعده‌ها (از توافق پروژه):
  * بدون مدیر و بدون امکان به‌روزرسانی.
  * فقط خریدار یا فروشنده می‌تواند قرارداد بسازد.
  * مهلت (due_secs) فقط اطلاع‌رسانی است و هرگز وجهی را آزاد نمی‌کند.
"""

from algopy import (
    Account,
    ARC4Contract,
    Bytes,
    Global,
    GlobalState,
    OpUpFeeSource,
    Txn,
    UInt64,
    arc4,
    ensure_budget,
    gtxn,
    itxn,
    log,
    op,
    subroutine,
)

# ثابت‌ها: باید با config.py یکی باشند (تست test_constants_match بررسی می‌کند).
MIN_AGREED = 100_000        # microAlgo
MIN_DUE_SECS = 3_600
MAX_DUE_SECS = 31_536_000
APP_FUND = 1_200_000        # microAlgo؛ پرداخت فعال‌سازی برای حداقل موجودی حساب قرارداد
MIN_BURN = 100_000          # microAlgo؛ سوختن یا صفر است یا دست‌کم این مقدار (آدرس صفر حداقل موجودی دارد)


class Lmarket(ARC4Contract):
    def __init__(self) -> None:
        # هویت طرف‌ها
        self.creator = GlobalState(Account)
        self.factory_id = GlobalState(UInt64)
        self.buyer = GlobalState(Account)
        self.seller = GlobalState(Account)
        # مبلغ توافقی و زمان‌بندی
        self.agreed = GlobalState(UInt64)
        self.due_secs = GlobalState(UInt64)
        self.created_at = GlobalState(UInt64)
        # ۰ = هنوز فعال نشده، ۱ = فعال شده (پرداخت APP_FUND ثبت شده)
        self.activated = GlobalState(UInt64)
        # واریزی هر طرف (microAlgo)؛ برای هر دو طرف قابل خواندن است
        self.buyer_dep = GlobalState(UInt64)
        self.seller_dep = GlobalState(UInt64)
        # ۰ = قفل نشده، ۱ = از هر طرف دقیقاً agreed قفل شده (یک‌طرفه؛ برگشت ندارد)
        self.locked = GlobalState(UInt64)
        # ۱ = خریدار پرداخت بیرون‌زنجیره را ثبت کرده (فقط اطلاع‌رسانی؛ هیچ وجهی را آزاد نمی‌کند)
        self.paid = GlobalState(UInt64)
        # ۱ = فروشنده ارسال را ثبت کرده (فقط اطلاع‌رسانی؛ مستقل از paid و بدون آزادسازی وجه)
        self.shipped = GlobalState(UInt64)
        # زمان وقوع هر رویداد (ثانیه‌ی یونیکس)؛ ۰ = هنوز رخ نداده. فقط ثبت‌اند و منطقی به آن‌ها وابسته نیست.
        self.activated_at = GlobalState(UInt64)
        self.locked_at = GlobalState(UInt64)
        self.paid_at = GlobalState(UInt64)
        self.shipped_at = GlobalState(UInt64)
        # کلید عمومی Ed25519 هر طرف (۳۲ بایت) و زمان ثبت آن؛ *_key_at = ۰ یعنی هنوز ثبت نشده
        # (خود کلید تا پیش از ثبت در حافظه وجود ندارد)
        self.buyer_key = GlobalState(Bytes)
        self.seller_key = GlobalState(Bytes)
        self.buyer_key_at = GlobalState(UInt64)
        self.seller_key_at = GlobalState(UInt64)
        # تعداد دفعاتی که هر طرف کلیدش را عوض کرده (ثبت اول حساب نمی‌شود)
        self.buyer_key_n = GlobalState(UInt64)
        self.seller_key_n = GlobalState(UInt64)
        # زمان ثبت کد هر طرف (۰ = هنوز ثبت نشده): seller_code_at = کد فروشنده (نقش ۱)، buyer_code_at = کد خریدار (نقش ۲)
        self.seller_code_at = GlobalState(UInt64)
        self.buyer_code_at = GlobalState(UInt64)
        # طرفی که با واریزش قفل را کامل کرد (برای اعتبارسنجی: چه کسی طرف مقابل را در انتظار نگه داشت)؛
        # تا پیش از قفل در حافظه وجود ندارد
        self.locked_by = GlobalState(Account)
        # مبلغی که سازنده هنگام ساخت برای سوختن تعیین کرده (microAlgo)؛ ۰ = بدون سوختن.
        # فقط وقتی سوخته شده که activated = 1 باشد (سوختن در activate انجام می‌شود).
        self.burn = GlobalState(UInt64)
        # ----- 6a: رکورد نهایی و رفتار طرفین (همه در حافظه‌ی سراسری، قابل‌خواندن از هر نود)
        # ۰ = تسویه نشده، ۱ = تسویه شده (همه‌ی واریزی‌ها برگشته)؛ پس از آن هیچ‌چیز عوض نمی‌شود
        self.settled = GlobalState(UInt64)
        self.settled_at = GlobalState(UInt64)
        # نسخه‌ی قالب رکورد نهایی (اکنون ۱)؛ خواننده‌ی اعتبار بر اساس آن فیلدها را تفسیر می‌کند
        self.record_version = GlobalState(UInt64)
        # مبلغ برگشتی به هر طرف در تسویه (microAlgo)؛ تا پیش از تسویه ۰ و پس از آن واریزی‌ها ۰ می‌شوند
        self.buyer_refund = GlobalState(UInt64)
        self.seller_refund = GlobalState(UInt64)
        # تعداد واریزها و برداشت‌های هر طرف و زمان اولین واریز (رفتار طرفین)
        self.buyer_dep_n = GlobalState(UInt64)
        self.seller_dep_n = GlobalState(UInt64)
        self.buyer_wd_n = GlobalState(UInt64)
        self.seller_wd_n = GlobalState(UInt64)
        # تعداد برداشت‌های پیش از قفل؛ برای تفکیک رفتار پیش از قفل در رجیستری 6g.
        self.buyer_prelock_wd_n = GlobalState(UInt64)
        self.seller_prelock_wd_n = GlobalState(UInt64)
        self.first_dep_at = GlobalState(UInt64)
        # فرستنده‌ی کد دوم (کسی که تسویه را رقم زد)؛ تا پیش از تسویه در حافظه نیست
        self.settled_by = GlobalState(Account)
        # 6i (R-35): آخرین لحظه‌ای که قفل ممکن است = created_at + lock_secs (انتخاب سازنده). پس از آن، قراردادِ
        # قفل‌نشده دیگر واریز و ثبت کلید نمی‌پذیرد؛ برداشت و پاک‌سازی سازنده باز می‌مانند. فقط در create نوشته می‌شود.
        self.lock_by = GlobalState(UInt64)

    @arc4.abimethod(create="require")
    def create(
        self,
        creator: arc4.Address,
        buyer: arc4.Address,
        seller: arc4.Address,
        agreed: arc4.UInt64,
        due_secs: arc4.UInt64,
        burn: arc4.UInt64,
        lock_secs: arc4.UInt64,
    ) -> None:
        log("EVENT:create_attempt")

        assert Global.caller_application_id != UInt64(0), "must be created by factory"
        assert buyer.native != seller.native, "buyer and seller must differ"
        assert buyer.native != Global.zero_address, "buyer may not be zero address"
        assert seller.native != Global.zero_address, "seller may not be zero address"
        assert buyer.native != Global.current_application_address, "buyer may not be contract"
        assert seller.native != Global.current_application_address, "seller may not be contract"
        assert (
            creator.native == buyer.native or creator.native == seller.native
        ), "only buyer or seller may create"
        assert agreed.native >= MIN_AGREED, "agreed below minimum"
        assert due_secs.native >= MIN_DUE_SECS, "due_secs below minimum"
        assert due_secs.native <= MAX_DUE_SECS, "due_secs above maximum"
        # 6i: مهلت قفل هم‌بازه‌ی due_secs است (حداقل یک ساعت، حداکثر ۳۶۵ روز)
        assert lock_secs.native >= MIN_DUE_SECS, "lock_secs below minimum"
        assert lock_secs.native <= MAX_DUE_SECS, "lock_secs above maximum"
        assert burn.native == UInt64(0) or burn.native >= MIN_BURN, "burn below minimum"

        self.creator.value = creator.native
        self.factory_id.value = Global.caller_application_id
        self.buyer.value = buyer.native
        self.seller.value = seller.native
        self.agreed.value = agreed.native
        self.due_secs.value = due_secs.native
        self.burn.value = burn.native
        self.created_at.value = Global.latest_timestamp
        self.lock_by.value = Global.latest_timestamp + lock_secs.native    # سرریز ممکن نیست: lock_secs ≤ ۳۶۵ روز
        self.activated.value = UInt64(0)
        # N-01: همه‌ی فیلدهای بایتی همین لحظه مقداردهی می‌شوند تا schema کم در create رد شود
        self.buyer_key.value = Bytes()
        self.seller_key.value = Bytes()
        self.locked_by.value = Global.zero_address
        self.settled_by.value = Global.zero_address
        self.buyer_dep.value = UInt64(0)
        self.seller_dep.value = UInt64(0)
        self.locked.value = UInt64(0)
        self.paid.value = UInt64(0)
        self.shipped.value = UInt64(0)
        self.activated_at.value = UInt64(0)
        self.locked_at.value = UInt64(0)
        self.paid_at.value = UInt64(0)
        self.shipped_at.value = UInt64(0)
        self.buyer_key_at.value = UInt64(0)
        self.seller_key_at.value = UInt64(0)
        self.buyer_key_n.value = UInt64(0)
        self.seller_key_n.value = UInt64(0)
        self.seller_code_at.value = UInt64(0)
        self.buyer_code_at.value = UInt64(0)
        self.settled.value = UInt64(0)
        self.settled_at.value = UInt64(0)
        self.record_version.value = UInt64(0)
        self.buyer_refund.value = UInt64(0)
        self.seller_refund.value = UInt64(0)
        self.buyer_dep_n.value = UInt64(0)
        self.seller_dep_n.value = UInt64(0)
        self.buyer_wd_n.value = UInt64(0)
        self.seller_wd_n.value = UInt64(0)
        self.buyer_prelock_wd_n.value = UInt64(0)
        self.seller_prelock_wd_n.value = UInt64(0)
        self.first_dep_at.value = UInt64(0)

        log("EVENT:created")

    @arc4.abimethod
    def activate(self, pay: gtxn.PaymentTransaction) -> None:
        """
        فعال‌سازی: سازنده با پرداختی به‌اندازه‌ی دقیق APP_FUND + burn به حساب قرارداد،
        حداقل موجودی لازم برای نگه‌داری حالت سراسری را تأمین می‌کند. فقط یک‌بار.
        اگر burn > 0 باشد، همان مقدار در همین تراکنش به آدرس صفر فرستاده می‌شود (سوختن)؛
        کارمزد تراکنش داخلی صفر است و فراخواننده کارمزد دو تراکنش را می‌پردازد.
        """
        log("EVENT:activate_attempt")

        assert self.activated.value == UInt64(0), "already activated"
        assert Txn.sender == self.creator.value, "only creator may activate"
        assert pay.sender == self.creator.value, "payment sender must be creator"
        assert pay.receiver == Global.current_application_address, "payment must go to the contract"
        assert pay.close_remainder_to == Global.zero_address, "payment may not close remainder"
        # دو assert جدا تا جمع APP_FUND + burn هرگز سرریز نکند (burn می‌تواند هر مقدار uint64 باشد)
        assert pay.amount >= APP_FUND, "activation payment must equal APP_FUND plus burn"
        assert pay.amount - APP_FUND == self.burn.value, "activation payment must equal APP_FUND plus burn"

        self.activated.value = UInt64(1)
        self.activated_at.value = Global.latest_timestamp

        if self.burn.value > UInt64(0):
            itxn.Payment(receiver=Global.zero_address, amount=self.burn.value, fee=0).submit()
            log("EVENT:burned")

        log("EVENT:activated")

    @arc4.abimethod
    def deposit(self, pay: gtxn.PaymentTransaction) -> None:
        """
        واریز: خریدار یا فروشنده مبلغی به حساب قرارداد می‌فرستد و به واریزی خودش اضافه می‌شود.
        (مرحله‌ی 3a: هنوز قفلی وجود ندارد؛ قفل در 3b می‌آید.)
        """
        log("EVENT:deposit_attempt")

        assert self.activated.value == UInt64(1), "contract not activated"
        assert self.settled.value == UInt64(0), "already settled"
        assert (
            Txn.sender == self.buyer.value or Txn.sender == self.seller.value
        ), "only buyer or seller may deposit"
        assert pay.sender == Txn.sender, "deposit payment sender must be the caller"
        assert pay.receiver == Global.current_application_address, "deposit must go to the contract"
        assert pay.close_remainder_to == Global.zero_address, "payment may not close remainder"
        assert pay.amount > UInt64(0), "deposit must be positive"

        if Txn.sender == self.buyer.value:
            self.buyer_dep.value += pay.amount
            self.buyer_dep_n.value += UInt64(1)
        else:
            self.seller_dep.value += pay.amount
            self.seller_dep_n.value += UInt64(1)
        if self.first_dep_at.value == UInt64(0):
            self.first_dep_at.value = Global.latest_timestamp

        self._try_lock()

        log("EVENT:deposited")

    @arc4.abimethod
    def withdraw(self, amount: arc4.UInt64) -> None:
        """
        برداشت: هر طرف فقط از واریزی خودش و فقط به آدرس خودش برمی‌دارد؛ پس از قفل فقط از مازاد.
        کارمزد تراکنش داخلی صفر است و فراخواننده کارمزد دو تراکنش را می‌پردازد.
        """
        log("EVENT:withdraw_attempt")

        assert (
            Txn.sender == self.buyer.value or Txn.sender == self.seller.value
        ), "only buyer or seller may withdraw"
        assert amount.native > UInt64(0), "withdraw must be positive"
        assert self.activated.value == UInt64(1), "contract not activated"
        assert self.settled.value == UInt64(0), "already settled"

        if Txn.sender == self.buyer.value:
            dep = self.buyer_dep.value
        else:
            dep = self.seller_dep.value
        assert amount.native <= dep, "withdraw exceeds deposit"
        # پس از قفل، فقط مازاد بر agreed آزاد است (dep >= agreed از لحظه‌ی قفل همیشه برقرار است)
        if self.locked.value == UInt64(1):
            assert dep >= self.agreed.value, "deposit below agreed"
            assert amount.native <= dep - self.agreed.value, "withdraw exceeds free balance"

        # ابتدا حالت به‌روز می‌شود، سپس پول فرستاده می‌شود
        if Txn.sender == self.buyer.value:
            self.buyer_dep.value = dep - amount.native
            self.buyer_wd_n.value += UInt64(1)
            if self.locked.value == UInt64(0):
                self.buyer_prelock_wd_n.value += UInt64(1)
            who = Bytes(b"B")
            other_dep = self.seller_dep.value
        else:
            self.seller_dep.value = dep - amount.native
            self.seller_wd_n.value += UInt64(1)
            if self.locked.value == UInt64(0):
                self.seller_prelock_wd_n.value += UInt64(1)
            who = Bytes(b"S")
            other_dep = self.buyer_dep.value

        # رکورد ساختاریافته‌ی برداشت (5f) برای اعتبارسنجی؛ قالب ثابت، پس از پیشوند ۱۸بایتی:
        # برداشت‌کننده(1: B خریدار / S فروشنده) | مبلغ(8) | زمان(8) | قفل‌بودن(1) | واریزی طرف مقابل(8) | واریزی باقی‌مانده‌ی خودش(8)
        log(
            Bytes(b"EVENT:withdrawn_v1"),
            who,
            op.itob(amount.native),
            op.itob(Global.latest_timestamp),
            op.extract(op.itob(self.locked.value), UInt64(7), UInt64(1)),
            op.itob(other_dep),
            op.itob(dep - amount.native),
        )

        itxn.Payment(receiver=Txn.sender, amount=amount.native, fee=0).submit()

        log("EVENT:withdrawn")

    @arc4.abimethod
    def mark_paid(self) -> None:
        """
        ثبت پرداخت: فقط خریدار، فقط پس از قفل و فقط یک‌بار.
        این ثبت صرفاً اعلام است؛ هیچ پولی جابه‌جا و هیچ وثیقه‌ای آزاد نمی‌شود.
        """
        log("EVENT:mark_paid_attempt")

        assert Txn.sender == self.buyer.value, "only buyer may mark paid"
        assert self.settled.value == UInt64(0), "already settled"
        assert self.locked.value == UInt64(1), "mark paid requires lock"
        assert self.paid.value == UInt64(0), "already marked paid"

        self.paid.value = UInt64(1)
        self.paid_at.value = Global.latest_timestamp

        # 6h2: اعلام را همان لحظه در رجیستری ثبت می‌کنیم (معامله‌ی قفل‌شده‌ی تسویه‌نشده هرگز به delete نمی‌رسد).
        # ارجاع‌ها از تراکنش بیرونی به ارث می‌رسند؛ کارمزد تراکنش بیرونی باید دو برابر حداقل باشد.
        itxn.ApplicationCall(
            app_id=self.factory_id.value,
            app_args=(
                arc4.arc4_signature("record_declared(uint64,uint64)void"),
                op.itob(Global.current_application_id.id),
                op.itob(UInt64(1)),
            ),
            apps=(Global.current_application_id,),
            fee=0,
        ).submit()

        log("EVENT:paid")

    @arc4.abimethod
    def mark_shipped(self) -> None:
        """
        ثبت ارسال: فقط فروشنده، فقط پس از قفل و فقط یک‌بار.
        ترتیب آن نسبت به mark_paid اجباری نیست (بیرون از زنجیره هر ترتیبی ممکن است).
        صرفاً اعلام است؛ هیچ پولی جابه‌جا و هیچ وثیقه‌ای آزاد نمی‌شود.
        """
        log("EVENT:mark_shipped_attempt")

        assert Txn.sender == self.seller.value, "only seller may mark shipped"
        assert self.settled.value == UInt64(0), "already settled"
        assert self.locked.value == UInt64(1), "mark shipped requires lock"
        assert self.shipped.value == UInt64(0), "already marked shipped"

        self.shipped.value = UInt64(1)
        self.shipped_at.value = Global.latest_timestamp

        # 6h2: اعلام را همان لحظه در رجیستری ثبت می‌کنیم (معامله‌ی قفل‌شده‌ی تسویه‌نشده هرگز به delete نمی‌رسد).
        # ارجاع‌ها از تراکنش بیرونی به ارث می‌رسند؛ کارمزد تراکنش بیرونی باید دو برابر حداقل باشد.
        itxn.ApplicationCall(
            app_id=self.factory_id.value,
            app_args=(
                arc4.arc4_signature("record_declared(uint64,uint64)void"),
                op.itob(Global.current_application_id.id),
                op.itob(UInt64(2)),
            ),
            apps=(Global.current_application_id,),
            fee=0,
        ).submit()

        log("EVENT:shipped")

    @arc4.abimethod
    def register_key(self, key: arc4.DynamicBytes, proof: arc4.DynamicBytes) -> None:
        """
        ثبت کلید عمومی Ed25519: هر طرف فقط برای خودش، فقط پس از فعال‌سازی و فقط یک‌بار.
        6j (R-33): کلید فقط با امضای اثبات مالکیت پذیرفته می‌شود (_check_key_proof)؛ هیچ پولی جابه‌جا نمی‌شود.
        کارمزد باید بودجه‌ی اضافی را بپوشاند (مثل verify_code).
        """
        log("EVENT:register_key_attempt")

        assert self.activated.value == UInt64(1), "contract not activated"
        assert self.settled.value == UInt64(0), "already settled"
        assert (
            Txn.sender == self.buyer.value or Txn.sender == self.seller.value
        ), "only buyer or seller may register key"
        assert key.native.length == UInt64(32), "key must be 32 bytes"
        assert proof.native.length == UInt64(64), "proof must be 64 bytes"

        if Txn.sender == self.buyer.value:
            assert self.buyer_key_at.value == UInt64(0), "key already registered"
            assert self.seller_key.value != key.native, "keys must differ between parties"
            self.buyer_key.value = key.native
            self.buyer_key_at.value = Global.latest_timestamp
        else:
            assert self.seller_key_at.value == UInt64(0), "key already registered"
            assert self.buyer_key.value != key.native, "keys must differ between parties"
            self.seller_key.value = key.native
            self.seller_key_at.value = Global.latest_timestamp

        self._check_key_proof(key.native, proof.native)    # 6j (R-33): ناموفق باشد، کل تراکنش برمی‌گردد
        self._try_lock()

        log("EVENT:key_registered")

    @arc4.abimethod
    def rotate_key(self, key: arc4.DynamicBytes, proof: arc4.DynamicBytes) -> None:
        """
        تعویض کلید: هر طرف فقط کلید خودش را، فقط پس از ثبت اول، و فقط با کلیدی متفاوت از کلید فعلی.
        کلید قبلی منسوخ می‌شود؛ زمان کلید فعلی به‌روز و شمارنده‌ی تعویض یکی زیاد می‌شود.
        """
        log("EVENT:rotate_key_attempt")

        assert self.settled.value == UInt64(0), "already settled"
        assert (
            Txn.sender == self.buyer.value or Txn.sender == self.seller.value
        ), "only buyer or seller may rotate key"
        assert self.locked.value == UInt64(0), "key rotation closed after lock"
        assert key.native.length == UInt64(32), "key must be 32 bytes"
        assert proof.native.length == UInt64(64), "proof must be 64 bytes"

        if Txn.sender == self.buyer.value:
            assert self.buyer_key_at.value != UInt64(0), "key not registered"
            assert self.buyer_code_at.value == UInt64(0), "key frozen after code"
            assert self.buyer_key.value != key.native, "new key must differ"
            assert self.seller_key.value != key.native, "keys must differ between parties"
            self.buyer_key.value = key.native
            self.buyer_key_at.value = Global.latest_timestamp
            self.buyer_key_n.value += UInt64(1)
        else:
            assert self.seller_key_at.value != UInt64(0), "key not registered"
            assert self.seller_code_at.value == UInt64(0), "key frozen after code"
            assert self.seller_key.value != key.native, "new key must differ"
            assert self.buyer_key.value != key.native, "keys must differ between parties"
            self.seller_key.value = key.native
            self.seller_key_at.value = Global.latest_timestamp
            self.seller_key_n.value += UInt64(1)

        self._check_key_proof(key.native, proof.native)    # 6j (R-33)
        log("EVENT:key_rotated")

    @arc4.abimethod(readonly=True)
    def message(self, role: arc4.UInt8) -> arc4.DynamicBytes:
        """
        پیام امضا برای کد تأیید (طول ثابت ۱۵۵ بایت؛ قالب در tests/signing_message.py).
        نقش: ۱ = فروشنده دریافت وجه را تأیید می‌کند، ۲ = خریدار دریافت کالا را تأیید می‌کند.
        همه‌ی مقدارها از حافظه‌ی قرارداد می‌آیند و فقط پس از قفل تعریف می‌شود؛ هیچ حالتی تغییر نمی‌کند.
        """
        assert self.locked.value == UInt64(1), "message requires lock"
        assert role.native == UInt64(1) or role.native == UInt64(2), "invalid role"

        return arc4.DynamicBytes(self._build_message(role.native))

    @subroutine
    def _try_lock(self) -> None:
        # R-02: قفل فقط وقتی هر دو واریزی به مبلغ توافقی رسیده و هر دو کلید ثبت شده باشد؛
        # از deposit و register_key صدا زده می‌شود، پس ترتیب رسیدن شرط‌ها مهم نیست.
        # مازاد آزاد می‌ماند (قفل یک پرچم است، نه جابه‌جایی پول)
        # 6i (R-35): قراردادِ هنوز قفل‌نشده پس از lock_by دیگر قفل نمی‌شود؛ چون deposit و register_key این تابع را
        # صدا می‌زنند، همان دو با «lock window closed» رد می‌شوند و کل تراکنش برمی‌گردد (واریز ثبت نمی‌شود).
        # قراردادِ از پیش قفل‌شده تحت تأثیر نیست: بسته‌شدن پنجره تسویه‌ی آن را متوقف نمی‌کند.
        assert (
            self.locked.value == UInt64(1) or Global.latest_timestamp <= self.lock_by.value
        ), "lock window closed"
        if (
            self.locked.value == UInt64(0)
            and self.buyer_dep.value >= self.agreed.value
            and self.seller_dep.value >= self.agreed.value
            and self.buyer_key_at.value != UInt64(0)
            and self.seller_key_at.value != UInt64(0)
        ):
            self.locked.value = UInt64(1)
            self.locked_at.value = Global.latest_timestamp
            self.locked_by.value = Txn.sender
            log("EVENT:locked")

    @subroutine
    def _check_key_proof(self, key: Bytes, proof: Bytes) -> None:
        """6j (R-33): اثبات داشتن کلید خصوصی. پیام: "LMARKET-KEY-V1" | genesis_hash | app_id | فرستنده | کلید
        (قالب در tests/signing_message.py). پیام به معامله و فرستنده بسته است، پس در معامله‌ای دیگر یا از طرف
        دیگری قابل استفاده نیست و با پیام کد تأیید ("LMARKET-V1") هم‌دامنه نیست."""
        ensure_budget(UInt64(2500), OpUpFeeSource.GroupCredit)
        msg = (
            Bytes(b"LMARKET-KEY-V1")
            + Global.genesis_hash
            + op.itob(Global.current_application_id.id)
            + Txn.sender.bytes
            + key
        )
        assert op.ed25519verify_bare(msg, proof, key), "invalid key proof"

    @subroutine
    def _build_message(self, role: UInt64) -> Bytes:
        """پیام امضا (قالب در tests/signing_message.py)؛ تنها منبع ساخت پیام، برای message() و بررسی امضا."""
        return (
            Bytes(b"LMARKET-V1")
            + op.extract(op.itob(role), UInt64(7), UInt64(1))
            + Global.genesis_hash
            + op.itob(Global.current_application_id.id)
            + self.buyer.value.bytes
            + self.seller.value.bytes
            + op.itob(self.agreed.value)
            + op.itob(self.due_secs.value)
            + op.itob(self.created_at.value)
            + op.itob(self.activated_at.value)
            + op.itob(self.locked_at.value)
        )

    @subroutine
    def _verify(self, role: UInt64, sig: Bytes) -> None:
        """درستی امضای کد تأیید را می‌سنجد؛ نقش ۱ با کلید فروشنده و نقش ۲ با کلید خریدار."""
        ensure_budget(UInt64(2500), OpUpFeeSource.GroupCredit)

        assert self.locked.value == UInt64(1), "message requires lock"
        assert role == UInt64(1) or role == UInt64(2), "invalid role"

        if role == UInt64(1):
            assert self.seller_key_at.value != UInt64(0), "signer key not registered"
            key = self.seller_key.value
        else:
            assert self.buyer_key_at.value != UInt64(0), "signer key not registered"
            key = self.buyer_key.value
        assert sig.length == UInt64(64), "signature must be 64 bytes"

        assert op.ed25519verify_bare(self._build_message(role), sig, key), "invalid signature"

    @subroutine
    def _settle(self) -> None:
        """
        تسویه (6a): فقط از submit_code و فقط وقتی هر دو کد ثبت شده‌اند. ابتدا حالت و رکورد نهایی نوشته می‌شود،
        سپس کل واریزی هر طرف به خودش برمی‌گردد (کارمزد تراکنش‌های داخلی صفر؛ فراخواننده می‌پردازد).
        قالب رکورد log، پس از پیشوند EVENT:settled_v1 (همه‌ی عددها ۸بایتی big-endian):
        نسخه(1) | app_id | خریدار(32) | فروشنده(32) | سازنده(32) | تکمیل‌کننده‌ی قفل(32) | فرستنده‌ی کد دوم(32) |
        agreed | burn | due_secs | created_at | activated_at | first_dep_at | locked_at | paid_at | shipped_at |
        seller_code_at | buyer_code_at | settled_at | buyer_refund | seller_refund |
        buyer_key_n | seller_key_n | buyer_dep_n | seller_dep_n | buyer_wd_n | seller_wd_n
        """
        buyer_refund = self.buyer_dep.value
        seller_refund = self.seller_dep.value

        self.settled.value = UInt64(1)
        self.settled_at.value = Global.latest_timestamp
        self.settled_by.value = Txn.sender
        self.record_version.value = UInt64(1)
        self.buyer_refund.value = buyer_refund
        self.seller_refund.value = seller_refund
        self.buyer_dep.value = UInt64(0)
        self.seller_dep.value = UInt64(0)

        log(
            Bytes(b"EVENT:settled_v1"),
            op.extract(op.itob(UInt64(1)), UInt64(7), UInt64(1)),
            op.itob(Global.current_application_id.id),
            self.buyer.value.bytes,
            self.seller.value.bytes,
            self.creator.value.bytes,
            self.locked_by.value.bytes,
            self.settled_by.value.bytes,
            op.itob(self.agreed.value),
            op.itob(self.burn.value),
            op.itob(self.due_secs.value),
            op.itob(self.created_at.value),
            op.itob(self.activated_at.value),
            op.itob(self.first_dep_at.value),
            op.itob(self.locked_at.value),
            op.itob(self.paid_at.value),
            op.itob(self.shipped_at.value),
            op.itob(self.seller_code_at.value),
            op.itob(self.buyer_code_at.value),
            op.itob(self.settled_at.value),
            op.itob(buyer_refund),
            op.itob(seller_refund),
            op.itob(self.buyer_key_n.value),
            op.itob(self.seller_key_n.value),
            op.itob(self.buyer_dep_n.value),
            op.itob(self.seller_dep_n.value),
            op.itob(self.buyer_wd_n.value),
            op.itob(self.seller_wd_n.value),
        )

        # 6g: ثبت خلاصه‌ی نهایی در رجیستری کارخانه، اتمی با تسویه و از همان برنامه‌ی معامله.
        # همه‌ی app/box referenceها از تراکنش بیرونی submit_code به ارث می‌رسند.
        # record_settled روی کارخانه حدود ۱۳۰۰ واحد opcode مصرف می‌کند (بیشینه‌ی مسیر ایستا ۱۲۷۷ + مسیریاب)؛
        # بودجه‌ی ۲۵۰۰ ابتدای _verify پس از بررسی امضا (۱۹۰۰) و ساخت رکورد کافی نیست (آزمون آزمایشی: شکست
        # «dynamic cost budget exceeded» با هزینه‌ی محلی ۱۱۶۸). پس پیش از فراخوانی، بودجه تا ۳۰۰۰ تکمیل می‌شود؛
        # کارمزد این تراکنش‌های کمکی هم از گروه‌اعتبار SUBMIT_FEE می‌آید.
        ensure_budget(UInt64(3000), OpUpFeeSource.GroupCredit)
        itxn.ApplicationCall(
            app_id=self.factory_id.value,
            app_args=(
                arc4.arc4_signature("record_settled(uint64)void"),
                op.itob(Global.current_application_id.id),
            ),
            apps=(Global.current_application_id,),
            fee=0,
        ).submit()

        itxn.Payment(receiver=self.buyer.value, amount=buyer_refund, fee=0).submit()
        itxn.Payment(receiver=self.seller.value, amount=seller_refund, fee=0).submit()

        log("EVENT:settled")

    @arc4.abimethod
    def verify_code(self, role: arc4.UInt8, sig: arc4.DynamicBytes) -> None:
        """
        بررسی امضای کد تأیید (5c): فقط می‌سنجد و رد یا قبول می‌کند؛ حالتی را تغییر نمی‌دهد.
        هر کسی می‌تواند فراخوانی کند (برای پیش‌بررسی در رابط). کارمزد باید بودجه‌ی اضافی را بپوشاند.
        """
        log("EVENT:verify_code_attempt")

        self._verify(role.native, sig.native)

        log("EVENT:code_verified")

    @arc4.abimethod
    def submit_code(self, role: arc4.UInt8, sig: arc4.DynamicBytes) -> None:
        """
        ثبت کد تأیید (5d): طرف مقابل کد امضاشده را می‌فرستد؛ خریدار کد فروشنده (نقش ۱) و فروشنده کد خریدار (نقش ۲).
        فقط یک‌بار برای هر نقش و فقط زمان ثبت می‌شود (خود امضا نه). با ثبت کد دوم، تسویه‌ی خودکار در همین
        تراکنش انجام می‌شود (6a). کارمزد باید بودجه‌ی اضافی و دو پرداخت داخلی را بپوشاند.
        """
        log("EVENT:submit_code_attempt")

        assert role.native == UInt64(1) or role.native == UInt64(2), "invalid role"
        if role.native == UInt64(1):
            assert Txn.sender == self.buyer.value, "only buyer may submit seller code"
            assert self.seller_code_at.value == UInt64(0), "code already submitted"
        else:
            assert Txn.sender == self.seller.value, "only seller may submit buyer code"
            assert self.buyer_code_at.value == UInt64(0), "code already submitted"

        self._verify(role.native, sig.native)

        if role.native == UInt64(1):
            self.seller_code_at.value = Global.latest_timestamp
        else:
            self.buyer_code_at.value = Global.latest_timestamp

        log("EVENT:code_recorded")

        if self.seller_code_at.value != UInt64(0) and self.buyer_code_at.value != UInt64(0):
            self._settle()

    @arc4.baremethod(allow_actions=["DeleteApplication"])
    def delete(self) -> None:
        """
        حذف (6b و 6c): فقط سازنده. دو حالت مجاز است:
          * پس از تسویه (6b)؛
          * پاک‌سازی قراردادِ هرگز قفل‌نشده و بدون واریزی (6c)، یا (6k) با واریزی پس از گذشتن lock_by؛
            در این حالت هر واریزی با تراکنش داخلی به صاحبش برمی‌گردد، چه فعال‌شده باشد چه نه، و حتی با burn > 0
            (مقدار سوخته برنمی‌گردد؛ فقط موجودی حساب قرارداد به سازنده برمی‌گردد).
        قرارداد قفل‌شده‌ی تسویه‌نشده هرگز حذف نمی‌شود. کل موجودی حساب قرارداد به سازنده می‌رسد.
        6h: حذف معامله‌ی تسویه‌نشده boxهای «معامله‌ی باز» را روی کارخانه می‌بندد (close_open)؛ معامله‌ی
        تسویه‌شده آن‌ها را هنگام تسویه بسته است.
        کارمزد باید تراکنش بیرونی و تراکنش‌های داخلی (close_open و پرداخت) را بپوشاند؛ کارمزد داخلی‌ها صفر است.
        """
        log("EVENT:delete_attempt")

        assert Txn.sender == self.creator.value, "only creator may delete"
        if self.settled.value == UInt64(0):
            assert self.locked.value == UInt64(0), "delete requires settlement"
            if self.buyer_dep.value > UInt64(0) or self.seller_dep.value > UInt64(0):
                # 6k (R-38): معامله‌ی قفل‌نشده پس از lock_by دیگر هرگز قفل نمی‌شود (واریز و ثبت کلید بسته است)؛
                # پس سازنده می‌تواند آن را ببندد و هر واریزی به صاحبش برگردد. پیش از lock_by همان قاعده‌ی پیشین.
                assert Global.latest_timestamp > self.lock_by.value, "deposits must be withdrawn first"
                if self.buyer_dep.value > UInt64(0):
                    itxn.Payment(receiver=self.buyer.value, amount=self.buyer_dep.value, fee=0).submit()
                if self.seller_dep.value > UInt64(0):
                    itxn.Payment(receiver=self.seller.value, amount=self.seller_dep.value, fee=0).submit()
                log("EVENT:stale_refund")
            log("EVENT:cleanup")
            itxn.ApplicationCall(
                app_id=self.factory_id.value,
                app_args=(
                    arc4.arc4_signature("close_open(uint64)void"),
                    op.itob(Global.current_application_id.id),
                ),
                apps=(Global.current_application_id,),
                fee=0,
            ).submit()

        # حساب قرارداد فعال‌نشده روی شبکه هنوز وجود ندارد و `.balance` (acct_params_get + assert) روی آن می‌شکند.
        # opcode «balance» برای حساب ناموجود صفر برمی‌گرداند؛ پس فقط وقتی موجودی هست پرداخت داخلی می‌زنیم.
        if op.balance(Global.current_application_address) > UInt64(0):
            itxn.Payment(
                receiver=self.creator.value,
                amount=0,
                close_remainder_to=self.creator.value,
                fee=0,
            ).submit()

        log("EVENT:deleted")
