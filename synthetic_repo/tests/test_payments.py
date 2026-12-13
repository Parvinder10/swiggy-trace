"""Unit tests for synthetic payments service."""

from services.common.models import PaymentMethod, PriceBreakdown
from services.payments.gateway import PaymentGateway


def _pricing(total: int) -> PriceBreakdown:
    return PriceBreakdown(
        item_total_paise=total,
        discount_paise=0,
        delivery_fee_paise=0,
        surge_fee_paise=0,
        tax_paise=0,
        final_total_paise=total,
    )


def test_authorize_and_capture_upi_idempotent():
    gw = PaymentGateway()
    p1 = gw.authorize_and_capture("ORD-1", "U1", _pricing(35000), PaymentMethod.UPI, "k1")
    p2 = gw.authorize_and_capture("ORD-1", "U1", _pricing(99999), PaymentMethod.UPI, "k1")
    assert p1.success is True
    assert p2.captured_paise == 35000
    assert p1.notification is not None
    assert p1.notification["event_type"] == "CAPTURED"


def test_cod_rejected_above_threshold():
    gw = PaymentGateway()
    res = gw.authorize_and_capture("ORD-2", "U2", _pricing(200000), PaymentMethod.COD, "k2")
    assert res.success is False
    assert res.reason == "COD_LIMIT_EXCEEDED"


def test_zero_amount_rejected():
    gw = PaymentGateway()
    res = gw.authorize_and_capture("ORD-3", "U3", _pricing(0), PaymentMethod.CARD, "k3")
    assert res.success is False
    assert res.reason == "INVALID_AMOUNT"


def test_settlement_fee_calculation():
    gw = PaymentGateway()
    assert gw.compute_settlement_fee_paise(100000) == 1800


def test_refund_once_only():
    gw = PaymentGateway()
    r1 = gw.refund_payment("ORD-4", "U4", "TXN-1", 40000)
    r2 = gw.refund_payment("ORD-4", "U4", "TXN-1", 40000)
    assert r1.success is True
    assert r2.success is False
    assert r2.reason == "ALREADY_REFUNDED"
