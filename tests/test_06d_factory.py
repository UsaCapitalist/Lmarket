"""
Stage 6d: verify the factory embeds the exact compiled Lmarket programs.

The embedded approval and clear programs must be byte-for-byte identical to the
programs compiled from the current Lmarket TEAL. This prevents the factory from
creating deals with stale or independently modified source code.
"""
from pathlib import Path

import helpers
from contracts.embedded_lmarket import APPROVAL_PROGRAM, CLEAR_PROGRAM


ROOT = Path(__file__).resolve().parents[1]


def test_factory_embeds_current_lmarket_approval_program():
    assert isinstance(APPROVAL_PROGRAM, bytes), "embedded approval program must be bytes"
    assert APPROVAL_PROGRAM, "embedded approval program must not be empty"
    assert APPROVAL_PROGRAM == helpers.compile_teal("approval"), (
        "factory approval program differs from the current compiled Lmarket program"
    )


def test_factory_embeds_current_lmarket_clear_program():
    assert isinstance(CLEAR_PROGRAM, bytes), "embedded clear program must be bytes"
    assert CLEAR_PROGRAM, "embedded clear program must not be empty"
    assert CLEAR_PROGRAM == helpers.compile_teal("clear"), (
        "factory clear program differs from the current compiled Lmarket program"
    )


def test_factory_contract_build_outputs_exist():
    assert (ROOT / "build" / "Factory.approval.teal").is_file(), (
        "factory approval TEAL missing; run python scripts/build.py"
    )
    assert (ROOT / "build" / "Factory.clear.teal").is_file(), (
        "factory clear TEAL missing; run python scripts/build.py"
    )
