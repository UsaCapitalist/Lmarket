"""
مرحله‌ی 6c3 · R-04: نسخه‌های دقیق قفل‌شده و BUILD.md.

constraints.txt باید برای هر بسته‌ی requirements.txt یک خط `نام==نسخه` داشته باشد،
و BUILD.md باید نسخه‌ی پایتون، puyapy، algorand-python، py-algorand-sdk و algod را ثبت کند.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _names(path: pathlib.Path) -> list[str]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(re.split(r"[<>=!~\[ ]", line, 1)[0].lower())
    return out


def test_constraints_file_exists():
    assert (ROOT / "constraints.txt").is_file(), "constraints.txt is missing (R-04)"


def test_every_requirement_is_pinned_exactly():
    pinned = {}
    for line in (ROOT / "constraints.txt").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*([A-Za-z0-9_.\-]+)==(\S+)\s*(#.*)?$", line)
        if m:
            pinned[m.group(1).lower()] = m.group(2)
    missing = [n for n in _names(ROOT / "requirements.txt") if n not in pinned]
    assert not missing, f"not pinned with == in constraints.txt: {missing}"


def test_build_md_records_toolchain():
    build = ROOT / "BUILD.md"
    assert build.is_file(), "BUILD.md is missing (R-04)"
    text = build.read_text(encoding="utf-8").lower()
    for needle in ("python", "puyapy", "algorand-python", "py-algorand-sdk", "algod"):
        assert needle in text, f"BUILD.md does not record {needle!r}"
