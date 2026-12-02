"""
مرحله‌ی 6c3 · R-20: قاعده‌ی «وجوه اضافی» باید در README مستند باشد.

وضعیت: قرمز تا وقتی README این قاعده را نداشته باشد.
قاعده: اگر شخص ثالثی پس از تسویه مبلغی به آدرس قرارداد بفرستد، آن مبلغ هنگام حذف (delete)
به سازنده برمی‌گردد و طرف مقابل چیزی دریافت نمی‌کند. README باید این قاعده را در یک خط
مشخص با برچسب «R-20» بیاورد تا توسعه‌دهنده‌ی بعدی آن را پیدا کند.
"""
import pathlib
import re

README = pathlib.Path(__file__).resolve().parent.parent / "README.md"
RULE_LINE = re.compile(r"^.*R-20.*وجوه اضافی.*$|^.*وجوه اضافی.*R-20.*$", re.MULTILINE)


def test_readme_documents_stray_funds_rule():
    text = README.read_text(encoding="utf-8")
    m = RULE_LINE.search(text)
    assert m is not None, (
        "README.md has no line that documents the stray-funds rule (R-20): "
        "expected one line containing both 'R-20' and 'وجوه اضافی'"
    )
    print(f"R-20 README line: {m.group(0).strip()!r}")
