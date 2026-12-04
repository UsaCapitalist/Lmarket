"""
Factory — immutable, admin-less program container for the Lmarket deal programs.

Stage 6d embeds the exact compiled Lmarket approval and clear programs.
Deal creation and registry behavior are intentionally deferred to stage 6e+.
"""
from algopy import ARC4Contract, arc4, op

from contracts.embedded_lmarket import APPROVAL_PROGRAM, CLEAR_PROGRAM


class Factory(ARC4Contract):
    @arc4.abimethod(readonly=True)
    def official(self) -> arc4.DynamicBytes:
        """Return SHA-256(approval) || SHA-256(clear) for the embedded deal programs."""
        return arc4.DynamicBytes(
            op.sha256(APPROVAL_PROGRAM) + op.sha256(CLEAR_PROGRAM)
        )
