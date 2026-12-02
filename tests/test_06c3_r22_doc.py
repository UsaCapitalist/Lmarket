"""
مرحله‌ی 6c3 · R-22: قاعده‌ی «حساب قرارداد بدون box و بدون دارایی» باید در README مستند باشد.

وضعیت: قرمز تا وقتی README این قاعده را نداشته باشد.
قاعده: امروز قرارداد هیچ box و هیچ دارایی (ASA) نگه نمی‌دارد، پس close_remainder_to همیشه بسته می‌شود.
هر کدی که در 6g/6h box یا دارایی اضافه کند، باید پیش از ادغام این قاعده و تست حذف را به‌روز کند.
"""
import pathlib
import re

README = pathlib.Path(__file__).resolve().parent.parent / "README.md"
RULE_LINE = re.compile(r"^.*R-22.*box.*$", re.MULTILINE)


def test_readme_documents_no_box_or_asset_rule():
    text = README.read_text(encoding="utf-8")
    m = RULE_LINE.search(text)
    assert m is not None, (
        "README.md has no line that documents the no-box-no-asset rule (R-22): "
        "expected one line containing both 'R-22' and 'box'"
    )
    print(f"R-22 README line: {m.group(0).strip()!r}")
