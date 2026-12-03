# ساخت و بازتولید (BUILD)

این سند نسخه‌های دقیقی را ثبت می‌کند که هش‌های ثبت‌شده در `docs/PROGRESS.md` و `README.md` با آن‌ها ساخته شده‌اند (R-03، R-04).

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

خط `approval TEAL sha256` هش **متن** TEAL است. هش بایت‌کد مونتاژشده در مرحله‌ی R-03 به این سند اضافه می‌شود.

## هش‌های ثبت‌شده

| آیتم | مقدار | نسخه‌ها |
|---|---|---|
| approval TEAL (متن) sha256 | `1b03b8e45fd54b08d5d1dd6e4eb2ffd45252dc4b056ff02cb564b8f61a7d867b` | همه‌ی جدول بالا |
| approval bytecode sha256 (لنگر اعتماد، R-03) | `79f114632568b46b31eb446f5accf4e8c45baad81cefd1542fd0d5a6abd1f792` | همه‌ی جدول بالا؛ از `algod.compile` روی localnet مالک |

## محدودیت‌ها

- `constraints.txt` فقط بسته‌های مستقیم را پین می‌کند. وابستگی‌های غیرمستقیم (`pip freeze`) هنوز ثبت نشده‌اند.
- نسخه‌ی algod مربوط به AlgoKit localnet روی ویندوز است؛ روی سیستم‌های دیگر ممکن است هش متن TEAL یکسان بماند، ولی هش بایت‌کد (R-03) به نسخه‌ی algod وابسته است.

## روند تغییر قرارداد (هر بار که `contracts/lmarket.py` عوض شد)

هش لنگر اعتماد **باید** با هر تغییری در بایت‌کد تأیید و به‌روز شود. تست `tests/test_08x_hash.py` عمداً قرمز می‌شود تا این به‌روزرسانی فراموش نشود. لنگر را **خودکار** به‌روز نکنید، چون آن‌وقت تست بی‌معنی می‌شود.

1. تغییر قرارداد و تست‌های مربوط را بنویسید (قرمز، سپس سبز).
2. ساخت:
   ```powershell
   python scripts/build.py
   ```
   خط `approval TEAL sha256` را یادداشت کنید (هش متن).
3. هش بایت‌کد از algod:
   ```powershell
   python -c "import base64,hashlib,config; from algosdk.v2client import algod; c=algod.AlgodClient(config.ALGOD_TOKEN, config.ALGOD_URL); t=open('build/Lmarket.approval.teal',encoding='utf-8').read(); r=c.compile(t); print('bytecode sha256:', hashlib.sha256(base64.b64decode(r['result'])).hexdigest())"
   ```
4. در جدول «هش‌های ثبت‌شده» همین فایل، ردیف `approval bytecode sha256` و ردیف `approval TEAL (متن)` را با مقادیر تازه جایگزین کنید. با تأیید مالک، این کار را انجام دهید.
5. تست‌ها:
   ```powershell
   pytest -q tests/test_08x_hash.py
   pytest -q
   ```
   انتظار: هر دو سبز، و تعداد تست‌ها در README و PROGRESS به‌روز شود.
6. commit و push، سپس ادغام در `decentralized` با تأیید مالک.

**نکته:** هش بایت‌کد به نسخه‌ی algod وابسته است (جدول بالا). اگر algod عوض شود، ممکن است هش بایت‌کد تغییر کند حتی بدون تغییر قرارداد. در آن صورت ابتدا نسخه‌ی algod را در جدول به‌روز کنید.
