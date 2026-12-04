"""
کامپایل قرارداد با puyapy و ثبت خودکار هش SHA-256 متن TEAL و بایت‌کد.
اجرا:  python scripts/build.py

هش بایت‌کدِ کامپایل‌شده با algod، اثرانگشت برنامه‌ی اجرایی است؛ هش متن TEAL نیز برای بازتولید ثبت می‌شود.
"""
import base64
import hashlib
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from algosdk.v2client import algod  # noqa: E402


def _update_build_anchors(teal: pathlib.Path) -> tuple[str, str]:
    """هش متن TEAL و بایت‌کد محلی را در BUILD.md ثبت می‌کند."""
    teal_hash = hashlib.sha256(teal.read_bytes()).hexdigest()
    client = algod.AlgodClient(config.ALGOD_TOKEN, config.ALGOD_URL)
    compiled = client.compile(teal.read_text(encoding="utf-8"))
    bytecode_hash = hashlib.sha256(base64.b64decode(compiled["result"])).hexdigest()

    build_md = ROOT / "BUILD.md"
    content = build_md.read_text(encoding="utf-8")
    patterns = (
        (r"(\| approval TEAL \(متن\) sha256 \| `)[0-9a-f]{64}(` \|)", teal_hash),
        (r"(\| approval bytecode sha256 \(لنگر اعتماد، R-03\) \| `)[0-9a-f]{64}(` \|)", bytecode_hash),
    )
    for pattern, digest in patterns:
        content, count = re.subn(pattern, lambda m: m.group(1) + digest + m.group(2), content, count=1)
        if count != 1:
            raise RuntimeError(f"BUILD.md anchor row not found exactly once: {pattern}")
    if content != build_md.read_text(encoding="utf-8"):
        build_md.write_text(content, encoding="utf-8")
        print("[build] BUILD.md anchors updated")
    else:
        print("[build] BUILD.md anchors already current")
    return teal_hash, bytecode_hash


def main() -> int:
    exe = shutil.which("puyapy")
    if not exe:
        print("[build] puyapy not found. Is the virtual environment active? (prompt must start with (.venv); README steps 2 and 4)")
        return 1
    # مسیر مطلق: puyapy مسیر نسبی را نسبت به پوشه‌ی فایل قرارداد حل می‌کند (contracts/build)
    cmd = [exe, "--out-dir", str(ROOT / config.BUILD_DIR), config.CONTRACT_FILE]
    print("[build] running:", " ".join(cmd))
    rc = subprocess.call(cmd, cwd=ROOT)
    if rc != 0:
        print("[build] compile failed. If the error mentions --out-dir, run `puyapy --help` and report the output.")
        return rc
    teal = ROOT / config.BUILD_DIR / f"{config.CONTRACT_NAME}.approval.teal"
    if not teal.exists():
        print("[build] TEAL file not found:", teal)
        print("[build] build dir contents:", sorted(p.name for p in (ROOT / config.BUILD_DIR).glob("*")))
        return 1
    try:
        teal_hash, bytecode_hash = _update_build_anchors(teal)
    except Exception as exc:
        print("[build] anchor update failed; BUILD.md was not changed:", exc)
        return 1
    print("[build] approval TEAL sha256:", teal_hash)
    print("[build] approval bytecode sha256:", bytecode_hash)
    return 0


if __name__ == "__main__":
    sys.exit(main())
