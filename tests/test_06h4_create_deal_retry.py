"""
مرحله‌ی 6h4: پایداری حدس شناسه‌ی برنامه در helpers.create_deal (بدهی تست؛ قرارداد تغییر نمی‌کند).
بدون زنجیره: فقط منطق تلاش مجدد با جایگزینی _create_deal_once.
"""
import pytest
from algosdk.error import AlgodHTTPError

import helpers


def box_error():
    return AlgodHTTPError("logic eval error: invalid Box reference 0x6465616c3a0000000000000a85", 400)


def patch(monkeypatch, outcomes):
    calls = []

    def fake(*a, **k):
        calls.append(1)
        out = outcomes[len(calls) - 1]
        if isinstance(out, Exception):
            raise out
        return out

    monkeypatch.setattr(helpers, "_create_deal_once", fake)
    return calls


def test_a_stale_guess_is_retried_and_then_succeeds(monkeypatch):
    calls = patch(monkeypatch, [box_error(), box_error(), 777])
    assert helpers.create_deal() == 777 and len(calls) == 3


def test_it_gives_up_after_three_attempts(monkeypatch):
    calls = patch(monkeypatch, [box_error()] * 3)
    with pytest.raises(AlgodHTTPError, match="invalid Box reference"):
        helpers.create_deal()
    assert len(calls) == 3


def test_any_other_rejection_is_never_retried(monkeypatch):
    calls = patch(monkeypatch, [AlgodHTTPError("logic eval error: assert failed: bad payment", 400), 1])
    with pytest.raises(AlgodHTTPError, match="bad payment"):
        helpers.create_deal()
    assert len(calls) == 1, "an expected contract rejection must surface immediately"


def test_the_retry_uses_the_app_id_named_in_the_error(monkeypatch):
    seen = []

    def fake(*a, **k):
        seen.append(k.get("app_id_hint"))
        if len(seen) == 1:
            raise box_error()
        return 5

    monkeypatch.setattr(helpers, "_create_deal_once", fake)
    assert helpers.create_deal() == 5
    assert seen == [None, 0x0a85], "the second attempt must use the id from the error (2693)"
