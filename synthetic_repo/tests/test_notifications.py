"""Unit tests for synthetic notifications service."""

from services.common.models import OrderStatus
from services.notifications.dispatcher import (
    build_order_notification,
    build_payment_notification,
    compute_retry_backoff_seconds,
    format_rupees,
)


def test_format_rupees():
    assert format_rupees(44625) == "INR 446.25"


def test_build_order_confirmed_notification():
    payload = build_order_notification("ORD-9", "U9", OrderStatus.CONFIRMED, 28, 32000)
    assert payload["channel"] == "PUSH_SMS"
    assert "ORD-9 confirmed" in payload["message"]
    assert "INR 320.00" in payload["message"]
    assert "28 mins" in payload["message"]


def test_build_payment_notification_refund():
    payload = build_payment_notification("ORD-9", "U9", "TXN-9", 32000, "REFUNDED")
    assert payload["event_type"] == "REFUNDED"
    assert "TXN-9" in payload["message"]


def test_retry_backoff_is_bounded():
    assert compute_retry_backoff_seconds(1) == 2
    assert compute_retry_backoff_seconds(3) == 8
    assert compute_retry_backoff_seconds(10) == 8
