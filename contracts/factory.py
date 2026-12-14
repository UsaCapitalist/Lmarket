"""Immutable, admin-less factory for Lmarket deal applications (stages 6d-6h)."""
from algopy import (
    ARC4Contract,
    Bytes,
    Global,
    OnCompleteAction,
    Txn,
    UInt64,
    arc4,
    gtxn,
    itxn,
    op,
    subroutine,
    urange,
)

import config
from contracts.embedded_lmarket import APPROVAL_PROGRAM, CLEAR_PROGRAM


CREATE_SIGNATURE = "create(address,address,address,uint64,uint64,uint64,uint64)void"
DEAL_BOX_PREFIX = b"deal:"
REP_BOX_PREFIX = b"rep:"
PAIR_BOX_PREFIX = b"pair:"
OPEN_BOX_PREFIX = b"open:"
OPEN_VERSION = 1
OPEN_ROLE_BUYER = 1
OPEN_ROLE_SELLER = 2
REP_BOX_SIZE = 456
PAIR_BOX_SIZE = 16
REP_MBR = 199_300
PAIR_MBR = 23_700
# 6h2/6h3: چهار شمارنده‌ی افزوده به ازای هر نقش، پس از دو بلوک ۲۲تایی (u64 شماره‌ی ۴۹ تا ۵۶).
EXTRA_BUYER = 49
EXTRA_SELLER = 53   # هر بلوک ۴تایی: declared_all_n، abandoned_created_n، abandoned_joined_n، abandoned_withdraw_n (6h3، R-36)


@subroutine
def _read_u64(data: Bytes, index: UInt64) -> UInt64:
    return op.extract_uint64(data, index * UInt64(8))


@subroutine
def _write_u64(data: Bytes, index: UInt64, value: UInt64) -> Bytes:
    return op.replace(data, index * UInt64(8), op.itob(value))


@subroutine
def _add_u64(data: Bytes, index: UInt64, amount: UInt64) -> Bytes:
    return _write_u64(data, index, _read_u64(data, index) + amount)


@subroutine
def _max_u64(data: Bytes, index: UInt64, value: UInt64) -> Bytes:
    current = _read_u64(data, index)
    if value > current:
        return _write_u64(data, index, value)
    return data


@subroutine
def _empty_rep() -> Bytes:
    return op.replace(op.bzero(UInt64(REP_BOX_SIZE)), UInt64(0), op.itob(UInt64(1)))


@subroutine
def _address_less(left: Bytes, right: Bytes) -> bool:
    left0 = op.extract_uint64(left, UInt64(0))
    right0 = op.extract_uint64(right, UInt64(0))
    if left0 != right0:
        return left0 < right0
    left1 = op.extract_uint64(left, UInt64(8))
    right1 = op.extract_uint64(right, UInt64(8))
    if left1 != right1:
        return left1 < right1
    left2 = op.extract_uint64(left, UInt64(16))
    right2 = op.extract_uint64(right, UInt64(16))
    if left2 != right2:
        return left2 < right2
    return op.extract_uint64(left, UInt64(24)) < op.extract_uint64(right, UInt64(24))


@subroutine
def _deal_uint(app_id: UInt64, key: Bytes) -> UInt64:
    value, exists = op.AppGlobal.get_ex_uint64(app_id, key)
    assert exists, "caller must be the deal"
    return value


@subroutine
def _deal_bytes(app_id: UInt64, key: Bytes) -> Bytes:
    value, exists = op.AppGlobal.get_ex_bytes(app_id, key)
    assert exists, "caller must be the deal"
    return value


@subroutine
def _open_name(wallet: Bytes, app_id: UInt64) -> Bytes:
    return OPEN_BOX_PREFIX + wallet + op.itob(app_id)


@subroutine
def _open_value(app_id: UInt64, role: UInt64) -> Bytes:
    return op.itob(UInt64(OPEN_VERSION)) + op.itob(app_id) + op.itob(role)


@subroutine
def _close_open(buyer: Bytes, seller: Bytes, app_id: UInt64) -> None:
    buyer_deleted = op.Box.delete(_open_name(buyer, app_id))
    seller_deleted = op.Box.delete(_open_name(seller, app_id))
    assert buyer_deleted and seller_deleted, "open box missing"


@subroutine
def _mark_abandoned(rep: Bytes, base: UInt64, is_creator: bool, dep_n: UInt64, wd_n: UInt64) -> Bytes:
    """6h3 (R-31، R-36): سازنده همیشه «ساخته‌شده» می‌گیرد؛ طرف مقابل فقط اگر خودش واریز کرده باشد «پیوسته».
    طرف بی‌کنش هیچ‌کدام را نمی‌گیرد. برداشت‌های همان معامله در هر حال ثبت می‌شود."""
    if is_creator:
        rep = _add_u64(rep, base + UInt64(1), UInt64(1))
    elif dep_n > UInt64(0):
        rep = _add_u64(rep, base + UInt64(2), UInt64(1))
    return _add_u64(rep, base + UInt64(3), wd_n)


@subroutine
def _load_rep(wallet: Bytes) -> Bytes:
    rep, exists = op.Box.get(REP_BOX_PREFIX + wallet)
    assert exists, "registry box missing"
    assert rep.length == UInt64(REP_BOX_SIZE), "invalid registry box"
    return rep


@subroutine
def _update_rep_header(
    rep: Bytes, pair_count: UInt64, pair_volume: UInt64, settled_at: UInt64
) -> Bytes:
    if pair_count == UInt64(0):
        rep = _add_u64(rep, UInt64(1), UInt64(1))
    rep = _max_u64(rep, UInt64(2), pair_volume)
    if _read_u64(rep, UInt64(3)) == UInt64(0):
        rep = _write_u64(rep, UInt64(3), settled_at)
    return _write_u64(rep, UInt64(4), settled_at)


@subroutine
def _update_role(
    rep: Bytes,
    offset: UInt64,
    agreed: UInt64,
    burn: UInt64,
    own_burn: UInt64,
    declared_at: UInt64,
    code_at: UInt64,
    other_declared_at: UInt64,
    locked_at: UInt64,
    settled_at: UInt64,
    due_secs: UInt64,
    lock_completed: bool,
    lock_wait: UInt64,
    key_rotations: UInt64,
    withdrawals: UInt64,
    prelock_withdrawals: UInt64,
) -> Bytes:
    rep = _add_u64(rep, offset, UInt64(1))
    rep = _add_u64(rep, offset + UInt64(1), agreed)
    rep = _max_u64(rep, offset + UInt64(2), agreed)
    rep = _add_u64(rep, offset + UInt64(3), burn)
    rep = _add_u64(rep, offset + UInt64(4), own_burn)

    if declared_at > UInt64(0):
        declare_delay = declared_at - locked_at
        rep = _add_u64(rep, offset + UInt64(5), UInt64(1))
        rep = _add_u64(rep, offset + UInt64(6), declare_delay)
        rep = _max_u64(rep, offset + UInt64(7), declare_delay)

    code_delay = code_at - locked_at
    rep = _add_u64(rep, offset + UInt64(8), code_delay)
    rep = _max_u64(rep, offset + UInt64(9), code_delay)

    if other_declared_at > UInt64(0) and other_declared_at <= code_at:
        reply_delay = code_at - other_declared_at
        rep = _add_u64(rep, offset + UInt64(10), UInt64(1))
        rep = _add_u64(rep, offset + UInt64(11), reply_delay)
        rep = _max_u64(rep, offset + UInt64(12), reply_delay)

    settle_time = settled_at - locked_at
    rep = _add_u64(rep, offset + UInt64(13), settle_time)
    rep = _max_u64(rep, offset + UInt64(14), settle_time)
    rep = _add_u64(rep, offset + UInt64(15), due_secs)
    if settle_time > due_secs:
        rep = _add_u64(rep, offset + UInt64(16), UInt64(1))
    if lock_completed:
        rep = _add_u64(rep, offset + UInt64(17), UInt64(1))
        rep = _add_u64(rep, offset + UInt64(18), lock_wait)
    rep = _add_u64(rep, offset + UInt64(19), key_rotations)
    rep = _add_u64(rep, offset + UInt64(20), withdrawals)
    rep = _add_u64(rep, offset + UInt64(21), prelock_withdrawals)
    return rep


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
        lock_secs: arc4.UInt64,
    ) -> arc4.UInt64:
        """Create a deal app atomically, backed by the caller's MBR payment."""
        assert Txn.sender == buyer.native or Txn.sender == seller.native, (
            "only buyer or seller may create"
        )
        assert buyer.native != seller.native, "buyer and seller must differ"
        assert pay.sender == Txn.sender, "payment must come from the caller"
        assert pay.receiver == Global.current_application_address, (
            "payment must go to the factory"
        )
        assert pay.close_remainder_to == Global.zero_address, (
            "payment may not close remainder"
        )
        buyer_rep_name = REP_BOX_PREFIX + buyer.bytes
        seller_rep_name = REP_BOX_PREFIX + seller.bytes
        if _address_less(buyer.bytes, seller.bytes):
            pair_members = buyer.bytes + seller.bytes
        else:
            pair_members = seller.bytes + buyer.bytes
        pair_box_name = PAIR_BOX_PREFIX + op.sha256(pair_members)

        buyer_rep_data, buyer_rep_exists = op.Box.get(buyer_rep_name)
        seller_rep_data, seller_rep_exists = op.Box.get(seller_rep_name)
        pair_data, pair_exists = op.Box.get(pair_box_name)
        assert not buyer_rep_exists or buyer_rep_data.length == UInt64(REP_BOX_SIZE), "invalid registry box"
        assert not seller_rep_exists or seller_rep_data.length == UInt64(REP_BOX_SIZE), "invalid registry box"
        assert not pair_exists or pair_data.length == UInt64(PAIR_BOX_SIZE), "invalid registry box"

        registry_mbr = UInt64(0)
        if not buyer_rep_exists:
            registry_mbr += UInt64(REP_MBR)
        if not seller_rep_exists:
            registry_mbr += UInt64(REP_MBR)
        if not pair_exists:
            registry_mbr += UInt64(PAIR_MBR)
        required_amount = UInt64(config.MBR_DEAL) + registry_mbr
        assert pay.amount >= required_amount, "payment below MBR_DEAL"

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
                op.itob(lock_secs.native),     # 6i: اعتبارسنجی بازه در create خود معامله انجام می‌شود
            ),
            fee=0,
        ).submit()

        deal_id = created.created_app.id
        box_name = DEAL_BOX_PREFIX + op.itob(deal_id)
        op.Box.put(box_name, Txn.sender.bytes)
        op.Box.put(_open_name(buyer.bytes, deal_id), _open_value(deal_id, UInt64(OPEN_ROLE_BUYER)))
        op.Box.put(_open_name(seller.bytes, deal_id), _open_value(deal_id, UInt64(OPEN_ROLE_SELLER)))
        if not buyer_rep_exists:
            op.Box.put(buyer_rep_name, _empty_rep())
        if not seller_rep_exists:
            op.Box.put(seller_rep_name, _empty_rep())
        if not pair_exists:
            op.Box.put(pair_box_name, op.bzero(UInt64(PAIR_BOX_SIZE)))

        excess = pay.amount - required_amount
        if excess > 0:
            itxn.Payment(
                receiver=Txn.sender,
                amount=excess,
                fee=0,
            ).submit()

        return arc4.UInt64(deal_id)

    @arc4.abimethod
    def record_settled(self, app_id: arc4.UInt64) -> None:
        """Update permanent reputation boxes from the just-settled official deal."""
        deal_address, app_exists = op.AppParamsGet.app_address(app_id.native)
        assert app_exists and Txn.sender == deal_address, "caller must be the deal"

        factory_id = _deal_uint(app_id.native, Bytes(b"factory_id"))
        assert factory_id == Global.current_application_id.id, "caller must be the deal"
        settled = _deal_uint(app_id.native, Bytes(b"settled"))
        assert settled == UInt64(1), "deal not settled"

        deal_box_name = DEAL_BOX_PREFIX + op.itob(app_id.native)
        registrant, deal_box_exists = op.Box.get(deal_box_name)
        assert deal_box_exists, "unknown deal"

        buyer = _deal_bytes(app_id.native, Bytes(b"buyer"))
        seller = _deal_bytes(app_id.native, Bytes(b"seller"))
        creator = _deal_bytes(app_id.native, Bytes(b"creator"))
        assert registrant == creator, "caller must be the deal"
        locked_by = _deal_bytes(app_id.native, Bytes(b"locked_by"))
        agreed = _deal_uint(app_id.native, Bytes(b"agreed"))
        burn = _deal_uint(app_id.native, Bytes(b"burn"))
        due_secs = _deal_uint(app_id.native, Bytes(b"due_secs"))
        first_dep_at = _deal_uint(app_id.native, Bytes(b"first_dep_at"))
        locked_at = _deal_uint(app_id.native, Bytes(b"locked_at"))
        paid_at = _deal_uint(app_id.native, Bytes(b"paid_at"))
        shipped_at = _deal_uint(app_id.native, Bytes(b"shipped_at"))
        seller_code_at = _deal_uint(app_id.native, Bytes(b"seller_code_at"))
        buyer_code_at = _deal_uint(app_id.native, Bytes(b"buyer_code_at"))
        settled_at = _deal_uint(app_id.native, Bytes(b"settled_at"))
        buyer_key_n = _deal_uint(app_id.native, Bytes(b"buyer_key_n"))
        seller_key_n = _deal_uint(app_id.native, Bytes(b"seller_key_n"))
        buyer_wd_n = _deal_uint(app_id.native, Bytes(b"buyer_wd_n"))
        seller_wd_n = _deal_uint(app_id.native, Bytes(b"seller_wd_n"))
        buyer_prelock_wd_n = _deal_uint(app_id.native, Bytes(b"buyer_prelock_wd_n"))
        seller_prelock_wd_n = _deal_uint(app_id.native, Bytes(b"seller_prelock_wd_n"))

        if _address_less(buyer, seller):
            pair_members = buyer + seller
        else:
            pair_members = seller + buyer
        buyer_rep_name = REP_BOX_PREFIX + buyer
        seller_rep_name = REP_BOX_PREFIX + seller
        pair_box_name = PAIR_BOX_PREFIX + op.sha256(pair_members)

        buyer_rep, buyer_rep_exists = op.Box.get(buyer_rep_name)
        seller_rep, seller_rep_exists = op.Box.get(seller_rep_name)
        pair_data, pair_exists = op.Box.get(pair_box_name)
        assert buyer_rep_exists and seller_rep_exists and pair_exists, "registry box missing"
        assert buyer_rep.length == UInt64(REP_BOX_SIZE), "invalid registry box"
        assert seller_rep.length == UInt64(REP_BOX_SIZE), "invalid registry box"
        assert pair_data.length == UInt64(PAIR_BOX_SIZE), "invalid registry box"

        pair_count = _read_u64(pair_data, UInt64(0))
        pair_volume = _read_u64(pair_data, UInt64(1)) + agreed
        pair_data = _write_u64(pair_data, UInt64(0), pair_count + UInt64(1))
        pair_data = _write_u64(pair_data, UInt64(1), pair_volume)

        buyer_rep = _update_rep_header(buyer_rep, pair_count, pair_volume, settled_at)
        seller_rep = _update_rep_header(seller_rep, pair_count, pair_volume, settled_at)

        buyer_lock_completed = locked_by == buyer
        seller_lock_completed = locked_by == seller
        lock_wait = locked_at - first_dep_at
        buyer_own_burn = burn if creator == buyer else UInt64(0)
        seller_own_burn = burn if creator == seller else UInt64(0)

        buyer_rep = _update_role(
            buyer_rep, UInt64(5), agreed, burn, buyer_own_burn,
            paid_at, buyer_code_at, shipped_at, locked_at, settled_at, due_secs,
            buyer_lock_completed, lock_wait, buyer_key_n, buyer_wd_n, buyer_prelock_wd_n,
        )
        seller_rep = _update_role(
            seller_rep, UInt64(27), agreed, burn, seller_own_burn,
            shipped_at, seller_code_at, paid_at, locked_at, settled_at, due_secs,
            seller_lock_completed, lock_wait, seller_key_n, seller_wd_n, seller_prelock_wd_n,
        )

        op.Box.put(buyer_rep_name, buyer_rep)
        op.Box.put(seller_rep_name, seller_rep)
        op.Box.put(pair_box_name, pair_data)
        _close_open(buyer, seller, app_id.native)

    @arc4.abimethod
    def close_open(self, app_id: arc4.UInt64) -> None:
        """Remove the open-deal boxes of a never-locked deal that is being deleted."""
        deal_address, app_exists = op.AppParamsGet.app_address(app_id.native)
        assert app_exists and Txn.sender == deal_address, "caller must be the deal"
        # The deal:<app_id> box proves this factory created the caller.
        _registrant, deal_box_exists = op.Box.get(DEAL_BOX_PREFIX + op.itob(app_id.native))
        assert deal_box_exists, "unknown deal"
        assert _deal_uint(app_id.native, Bytes(b"locked")) == UInt64(0), "deal is locked"

        buyer = _deal_bytes(app_id.native, Bytes(b"buyer"))
        seller = _deal_bytes(app_id.native, Bytes(b"seller"))
        creator = _deal_bytes(app_id.native, Bytes(b"creator"))
        buyer_rep = _load_rep(buyer)
        seller_rep = _load_rep(seller)
        # 6h2/6h3: رها کردن معامله (و برداشت‌های وثیقه در آن) برای هر دو طرف ثبت می‌شود.
        buyer_dep_n = _deal_uint(app_id.native, Bytes(b"buyer_dep_n"))
        seller_dep_n = _deal_uint(app_id.native, Bytes(b"seller_dep_n"))
        buyer_rep = _mark_abandoned(
            buyer_rep, UInt64(EXTRA_BUYER), buyer == creator, buyer_dep_n,
            _deal_uint(app_id.native, Bytes(b"buyer_wd_n")),
        )
        seller_rep = _mark_abandoned(
            seller_rep, UInt64(EXTRA_SELLER), seller == creator, seller_dep_n,
            _deal_uint(app_id.native, Bytes(b"seller_wd_n")),
        )
        op.Box.put(REP_BOX_PREFIX + buyer, buyer_rep)
        op.Box.put(REP_BOX_PREFIX + seller, seller_rep)
        _close_open(buyer, seller, app_id.native)

    @arc4.abimethod
    def record_declared(self, app_id: arc4.UInt64, role: arc4.UInt64) -> None:
        """6h2: ثبت اعلام پرداخت/ارسال (role 1 خریدار، 2 فروشنده) هم‌زمان با خود اعلام."""
        deal_address, app_exists = op.AppParamsGet.app_address(app_id.native)
        assert app_exists and Txn.sender == deal_address, "caller must be the deal"
        factory_id = _deal_uint(app_id.native, Bytes(b"factory_id"))
        assert factory_id == Global.current_application_id.id, "caller must be the deal"
        _registrant, deal_box_exists = op.Box.get(DEAL_BOX_PREFIX + op.itob(app_id.native))
        assert deal_box_exists, "unknown deal"

        if role.native == UInt64(OPEN_ROLE_BUYER):
            assert _deal_uint(app_id.native, Bytes(b"paid")) == UInt64(1), "not declared"
            wallet = _deal_bytes(app_id.native, Bytes(b"buyer"))
            index = UInt64(EXTRA_BUYER)
        else:
            assert role.native == UInt64(OPEN_ROLE_SELLER), "invalid role"
            assert _deal_uint(app_id.native, Bytes(b"shipped")) == UInt64(1), "not declared"
            wallet = _deal_bytes(app_id.native, Bytes(b"seller"))
            index = UInt64(EXTRA_SELLER)
        rep = _add_u64(_load_rep(wallet), index, UInt64(1))
        op.Box.put(REP_BOX_PREFIX + wallet, rep)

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
