"""Synthetic payment authorization, COD guardrails, idempotency, and refunds."""

from dataclasses import dataclass
from typing import Dict

from services.common.models import PaymentMethod, PriceBreakdown
from services.notifications.dispatcher import build_payment_notification

MAX_COD_AMOUNT_PAISE = 150000
PLATFORM_SETTLEMENT_FEE_BPS = 180


@dataclass
class PaymentResult:
    success: bool
    txn_id: str
    captured_paise: int
    method: PaymentMethod
    reason: str = "OK"
    notification: Dict[str, str] | None = None


class PaymentGateway:
    """In-memory synthetic payment processor with idempotency registry."""

    def __init__(self) -> None:
        self._idempotency_store: Dict[str, PaymentResult] = {}
        self._refunded_txns: Dict[str, int] = {}

    def is_cod_eligible(self, amount_paise: int) -> bool:
        """Allow Cash on Delivery only for positive amounts within COD cap."""
        return 0 < amount_paise <= MAX_COD_AMOUNT_PAISE

    def compute_settlement_fee_paise(self, captured_paise: int) -> int:
        """Calculate gateway settlement fee in paise (180 bps = 1.8%)."""
        return (captured_paise * PLATFORM_SETTLEMENT_FEE_BPS) // 10000

    def authorize_and_capture(
        self,
        order_id: str,
        user_id: str,
        pricing: PriceBreakdown,
        method: PaymentMethod,
        idempotency_key: str,
    ) -> PaymentResult:
        """Authorize and capture order total idempotently."""
        if idempotency_key in self._idempotency_store:
            return self._idempotency_store[idempotency_key]

        amount = pricing.final_total_paise
        if amount <= 0:
            result = PaymentResult(
                success=False,
                txn_id="",
                captured_paise=0,
                method=method,
                reason="INVALID_AMOUNT",
            )
            self._idempotency_store[idempotency_key] = result
            return result

        if method == PaymentMethod.COD and not self.is_cod_eligible(amount):
            result = PaymentResult(
                success=False,
                txn_id="",
                captured_paise=0,
                method=method,
                reason="COD_LIMIT_EXCEEDED",
            )
            self._idempotency_store[idempotency_key] = result
            return result

        txn_id = f"TXN-{order_id}-{method.value}"
        notif = build_payment_notification(
            order_id=order_id,
            user_id=user_id,
            txn_id=txn_id,
            amount_paise=amount,
            event_type="CAPTURED",
        )
        result = PaymentResult(
            success=True,
            txn_id=txn_id,
            captured_paise=amount,
            method=method,
            reason="CAPTURED",
            notification=notif,
        )
        self._idempotency_store[idempotency_key] = result
        return result

    def refund_payment(
        self, order_id: str, user_id: str, txn_id: str, amount_paise: int
    ) -> PaymentResult:
        """Issue full or partial refund once per transaction."""
        if not txn_id or amount_paise <= 0:
            return PaymentResult(
                success=False,
                txn_id=txn_id,
                captured_paise=0,
                method=PaymentMethod.UPI,
                reason="INVALID_REFUND_REQUEST",
            )
        if txn_id in self._refunded_txns:
            return PaymentResult(
                success=False,
                txn_id=txn_id,
                captured_paise=self._refunded_txns[txn_id],
                method=PaymentMethod.UPI,
                reason="ALREADY_REFUNDED",
            )

        self._refunded_txns[txn_id] = amount_paise
        notif = build_payment_notification(
            order_id=order_id,
            user_id=user_id,
            txn_id=txn_id,
            amount_paise=amount_paise,
            event_type="REFUNDED",
        )
        return PaymentResult(
            success=True,
            txn_id=txn_id,
            captured_paise=amount_paise,
            method=PaymentMethod.UPI,
            reason="REFUNDED",
            notification=notif,
        )
