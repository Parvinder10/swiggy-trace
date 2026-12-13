"""Synthetic notification event builders and bounded retry policy."""

from typing import Dict

from services.common.models import OrderStatus

MAX_RETRY_ATTEMPTS = 3


def format_rupees(paise: int) -> str:
    """Format integer paise amount as INR string."""
    return f"INR {paise / 100:.2f}"


def build_order_notification(
    order_id: str,
    user_id: str,
    status: OrderStatus,
    eta_minutes: int,
    final_total_paise: int,
) -> Dict[str, str]:
    """Construct structured push/SMS notification payload for an order state."""
    amount_str = format_rupees(final_total_paise)
    if status == OrderStatus.CONFIRMED:
        body = f"Order {order_id} confirmed ({amount_str}). Arriving in ~{eta_minutes} mins."
    elif status == OrderStatus.CANCELLED:
        body = f"Order {order_id} was cancelled. Any captured amount ({amount_str}) will be refunded."
    elif status == OrderStatus.DELIVERED:
        body = f"Order {order_id} delivered. Enjoy your meal!"
    else:
        body = f"Order {order_id} status updated to {status.value}."

    return {
        "channel": "PUSH_SMS",
        "recipient": user_id,
        "order_id": order_id,
        "status": status.value,
        "message": body,
    }


def build_payment_notification(
    order_id: str,
    user_id: str,
    txn_id: str,
    amount_paise: int,
    event_type: str,
) -> Dict[str, str]:
    """Construct notification payload for payment capture or refund."""
    amount_str = format_rupees(amount_paise)
    return {
        "channel": "PUSH",
        "recipient": user_id,
        "order_id": order_id,
        "txn_id": txn_id,
        "event_type": event_type,
        "message": f"Payment {event_type.lower()} of {amount_str} for order {order_id} (ref {txn_id}).",
    }


def compute_retry_backoff_seconds(attempt: int) -> int:
    """Return bounded exponential backoff in seconds for notification retries."""
    if attempt < 1:
        return 1
    bounded = min(attempt, MAX_RETRY_ATTEMPTS)
    return 2 ** bounded
