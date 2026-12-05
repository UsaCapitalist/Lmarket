"""Immutable, admin-less factory for Lmarket deal applications (stages 6d-6e)."""
from algopy import (
    ARC4Contract,
    Global,
    OnCompleteAction,
    Txn,
    UInt64,
    arc4,
    gtxn,
    itxn,
    op,
    urange,
)

import config
from contracts.embedded_lmarket import APPROVAL_PROGRAM, CLEAR_PROGRAM


CREATE_SIGNATURE = "create(address,address,address,uint64,uint64,uint64)void"
DEAL_BOX_PREFIX = b"deal:"


class Factory(ARC4Contract):
    @arc4.baremethod(create="require")
    def create(self) -> None:
        """Accept only the bare application-creation transaction."""

    @arc4.abimethod(readonly=True)
    def official(self) -> arc4.DynamicBytes:
        """Return SHA-256(approval) || SHA-256(clear) for the embedded deal programs."""
        return arc4.DynamicBytes(
            op.sha256(APPROVAL_PROGRAM) + op.sha256(CLEAR_PROGRAM)
        )

    @arc4.abimethod
    def create_deal(
        self,
        pay: gtxn.PaymentTransaction,
        buyer: arc4.Address,
        seller: arc4.Address,
        agreed: arc4.UInt64,
        due_secs: arc4.UInt64,
        burn: arc4.UInt64,
    ) -> arc4.UInt64:
        """Create a deal app atomically, backed by the caller's MBR payment."""
        assert Txn.sender == buyer.native or Txn.sender == seller.native, (
            "only buyer or seller may create"
        )
        assert pay.sender == Txn.sender, "payment must come from the caller"
        assert pay.receiver == Global.current_application_address, (
            "payment must go to the factory"
        )
        assert pay.close_remainder_to == Global.zero_address, (
            "payment may not close remainder"
        )
        assert pay.amount >= config.MBR_DEAL, "payment below MBR_DEAL"

        # Omit app_id: with approval/clear programs this is an inner app-creation transaction.
        created = itxn.ApplicationCall(
            on_completion=OnCompleteAction.NoOp,
            approval_program=APPROVAL_PROGRAM,
            clear_state_program=CLEAR_PROGRAM,
            global_num_uint=config.GLOBAL_UINTS,
            global_num_bytes=config.GLOBAL_BYTES,
            local_num_uint=0,
            local_num_bytes=0,
            # PuyaPy requires this inner-create field to be a compile-time literal.
            # Keep synchronized with config.EXTRA_PROGRAM_PAGES and config.MBR_DEAL.
            extra_program_pages=1,
            app_args=(
                arc4.arc4_signature(CREATE_SIGNATURE),
                Txn.sender.bytes,
                buyer.bytes,
                seller.bytes,
                op.itob(agreed.native),
                op.itob(due_secs.native),
                op.itob(burn.native),
            ),
            fee=0,
        ).submit()

        deal_id = created.created_app.id
        box_name = DEAL_BOX_PREFIX + op.itob(deal_id)
        op.Box.put(box_name, Txn.sender.bytes)

        excess = pay.amount - config.MBR_DEAL
        if excess > 0:
            itxn.Payment(
                receiver=Txn.sender,
                amount=excess,
                fee=0,
            ).submit()

        return arc4.UInt64(deal_id)

    @arc4.abimethod
    def reclaim(self, app_id: arc4.UInt64) -> None:
        """Return a deleted deal's creation MBR to the recorded registrant."""
        box_name = DEAL_BOX_PREFIX + op.itob(app_id.native)
        registrant, box_exists = op.Box.get(box_name)
        assert box_exists, "unknown deal"
        assert Txn.sender.bytes == registrant, "only registrant may reclaim"

        deal_creator, app_exists = op.AppParamsGet.app_creator(app_id.native)
        assert not app_exists, "deal still exists"

        # All outer transactions in the group may pool fees for this one inner payment.
        group_fee = UInt64(0)
        for txn_index in urange(Global.group_size):
            group_fee += op.GTxn.fee(txn_index)
        required_fee = Global.min_txn_fee * (Global.group_size + 1)
        assert group_fee >= required_fee, "fee too small"

        box_deleted = op.Box.delete(box_name)
        assert box_deleted, "unknown deal"
        itxn.Payment(
            receiver=Txn.sender,
            amount=config.MBR_DEAL,
            fee=0,
        ).submit()
