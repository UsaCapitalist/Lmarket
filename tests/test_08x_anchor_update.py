"""
R-03 · آزمون رفتار تازه‌ی scripts/build.py در به‌روزرسانی خودکار لنگر.

دلیل افزودن: پیش‌تر Build فقط هش متن TEAL را چاپ می‌کرد و به‌روزرسانی BUILD.md دستی بود.
اکنون Build باید پس از کامپایل موفق algod هر دو هش را ثبت کند؛ در صورت شکست اتصال/کامپایل،
BUILD.md نباید تغییر کند. این تست با algod ساختگی رفتار فایل‌نویسی را مستقل از localnet می‌سنجد.
"""
import base64
import hashlib
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUILD_SCRIPT = ROOT / "scripts" / "build.py"


def _load_build_module():
    spec = importlib.util.spec_from_file_location("lmarket_build_script", BUILD_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _build_document():
    return """# Build anchors

| آیتم | مقدار | نسخه‌ها |
|---|---|---|
| approval TEAL (متن) sha256 | `0000000000000000000000000000000000000000000000000000000000000000` | tools |
| approval bytecode sha256 (لنگر اعتماد، R-03) | `1111111111111111111111111111111111111111111111111111111111111111` | tools |
"""


def test_build_updates_both_hash_anchors_and_is_idempotent(tmp_path, monkeypatch):
    build = _load_build_module()
    monkeypatch.setattr(build, "ROOT", tmp_path)

    teal = tmp_path / "Lmarket.approval.teal"
    teal.write_text("#pragma version 10\nint 1\n", encoding="utf-8")
    build_md = tmp_path / "BUILD.md"
    build_md.write_text(_build_document(), encoding="utf-8")

    bytecode = b"compiled approval bytecode"

    class FakeAlgod:
        def __init__(self, *_args):
            pass

        def compile(self, _source):
            return {"result": base64.b64encode(bytecode).decode("ascii")}

    monkeypatch.setattr(build.algod, "AlgodClient", FakeAlgod)

    teal_hash, bytecode_hash = build._update_build_anchors(teal)
    updated = build_md.read_text(encoding="utf-8")

    assert teal_hash == hashlib.sha256(teal.read_bytes()).hexdigest()
    assert bytecode_hash == hashlib.sha256(bytecode).hexdigest()
    assert teal_hash in updated
    assert bytecode_hash in updated

    build._update_build_anchors(teal)
    assert build_md.read_text(encoding="utf-8") == updated


def test_failed_algod_compile_does_not_change_build_document(tmp_path, monkeypatch):
    build = _load_build_module()
    monkeypatch.setattr(build, "ROOT", tmp_path)

    teal = tmp_path / "Lmarket.approval.teal"
    teal.write_text("#pragma version 10\nint 1\n", encoding="utf-8")
    build_md = tmp_path / "BUILD.md"
    build_md.write_text(_build_document(), encoding="utf-8")
    before = build_md.read_bytes()

    class FailingAlgod:
        def __init__(self, *_args):
            pass

        def compile(self, _source):
            raise RuntimeError("local algod unavailable")

    monkeypatch.setattr(build.algod, "AlgodClient", FailingAlgod)

    with pytest.raises(RuntimeError, match="local algod unavailable"):
        build._update_build_anchors(teal)

    assert build_md.read_bytes() == before
