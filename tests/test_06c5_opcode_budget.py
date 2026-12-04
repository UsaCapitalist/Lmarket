"""
مرحله‌ی 6c5: اندازه‌گیری بودجه‌ی opcode در بدترین مسیر اجرای قرارداد.

چرایی این تست:
- پس از 6c4b، مسیر بحرانیِ باقی‌مانده ثبت کد دوم است؛ همان تراکنش هم امضای Ed25519 را بررسی می‌کند و هم _settle را با دو پرداخت داخلی اجرا می‌کند.
- پیش از این مرحله، ensure_budget در _verify و کارمزد ثابت SUBMIT_FEE وجود داشت، اما مصرف واقعی مسیر کامل با simulate اندازه‌گیری نشده بود.
- هدف تصمیم ثبت‌شده در RISKS، مصرف حداکثر ۸۰٪ بودجه‌ی در دسترس است تا برای تغییرات آینده حاشیه‌ی امن باقی بماند.

رفتار مورد انتظار:
- کد اول واقعاً ثبت می‌شود تا کد دوم مسیر تسویه را فعال کند.
- کد دوم فقط شبیه‌سازی می‌شود؛ شبیه‌سازی نباید وضعیت زنجیره را تغییر دهد.
- بودجه‌ی پایه‌ی یک فراخوانی برنامه ۷۰۰ واحد است؛ app-budget-added بودجه‌ی افزوده‌شده در گروه را نشان می‌دهد.
- مصرف ثبت‌شده باید حداکثر ۸۰٪ مجموع بودجه‌ی پایه و افزوده باشد.
- در پایان، همان کد دوم به‌صورت واقعی ثبت می‌شود تا شاهد موفق مسیر اندازه‌گیری‌شده باشد.

این تست قرارداد را تغییر نمی‌دهد و تست قبلی را بازنویسی نمی‌کند. اگر نسبت مصرف از آستانه بیشتر باشد، شکست تست نتیجه‌ی مورد انتظارِ مرحله‌ی قرمز است و باید پیش از کارخانه درباره‌ی بهینه‌سازی تصمیم گرفت.
"""
from algosdk import abi
from algosdk.atomic_transaction_composer import AtomicTransactionComposer

import helpers
from codes import buyer_code, locked_app_with_keys, seller_code
from helpers import ALGO

AGREED = 2 * ALGO
BASE_APP_BUDGET = 700
MAX_BUDGET_PERCENT = 80


def test_second_code_settlement_uses_at_most_80_percent_of_opcode_budget(alice, bob):
    app, sk_b, sk_s = locked_app_with_keys(alice, bob, AGREED)

    # ثبت کد اول باعث می‌شود فراخوانی بعدی دقیقاً مسیر امضا + تسویه را اجرا کند.
    helpers.submit_code(app, bob, 1, seller_code(app, sk_s))
    before_simulation = helpers.read_state(app)

    simulation = helpers.simulate_submit_code(
        app, alice, 2, buyer_code(app, sk_b)
    )
    groups = simulation.get("txn-groups", [])
    assert len(groups) == 1, "expected exactly one simulated transaction group"

    group = groups[0]
    assert not group.get("failure-message"), (
        f"simulation failed: {group.get('failure-message')}"
    )

    budget_added = group.get("app-budget-added")
    budget_consumed = group.get("app-budget-consumed")
    assert budget_added is not None, "simulation omitted app-budget-added"
    assert budget_consumed is not None, "simulation omitted app-budget-consumed"

    budget_available = BASE_APP_BUDGET + budget_added
    assert budget_consumed > 0, "simulation reported no opcode consumption"
    assert budget_available > 0, "simulation reported no available opcode budget"

    assert budget_consumed * 100 <= budget_available * MAX_BUDGET_PERCENT, (
        "opcode budget margin is below 20 percent: "
        f"consumed={budget_consumed}, available={budget_available}, "
        f"consumption_percent={budget_consumed * 100 / budget_available:.2f}"
    )

    # simulate نباید هیچ فیلدی را ثبت کند یا وثیقه‌ها را آزاد کند.
    assert helpers.read_state(app) == before_simulation

    # شاهد: تراکنش واقعیِ همان کد دوم باید تسویه را کامل کند.
    helpers.submit_code(app, alice, 2, buyer_code(app, sk_b))
    assert helpers.read_state(app)["settled"] == 1
