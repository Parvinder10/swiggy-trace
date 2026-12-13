"""Synthetic order checkout orchestration and lifecycle transitions."""

from typing import Dict, List, Optional

from services.common.models import (
    CartItem,
    GeoPoint,
    OrderRecord,
    OrderStatus,
    PaymentMethod,
    RestaurantProfile,
)
from services.delivery.dispatch import (
    assign_nearest_rider,
    estimate_total_eta_minutes,
    haversine_distance_km,
    is_within_serviceable_radius,
)
from services.notifications.dispatcher import build_order_notification
from services.payments.gateway import PaymentGateway
from services.pricing.calculator import calculate_order_price
from services.restaurants.catalog import is_restaurant_accepting_orders, validate_cart_items


class OrderPlacementError(ValueError):
    """Raised when an order fails pre-checkout or payment validation."""


def place_order(
    order_id: str,
    user_id: str,
    restaurant: RestaurantProfile,
    customer_loc: GeoPoint,
    items: List[CartItem],
    menu_stock: Dict[str, bool],
    available_riders: Dict[str, GeoPoint],
    payment_method: PaymentMethod,
    gateway: PaymentGateway,
    coupon_code: Optional[str] = None,
    is_raining: bool = False,
) -> OrderRecord:
    """Validate cart, compute pricing & ETA, authorize payment, and confirm order."""
    if not is_restaurant_accepting_orders(restaurant):
        raise OrderPlacementError("Restaurant is closed or at capacity")

    cart_errors = validate_cart_items(items, menu_stock)
    if cart_errors:
        raise OrderPlacementError("; ".join(cart_errors))

    distance_km = haversine_distance_km(restaurant.location, customer_loc)
    if not is_within_serviceable_radius(distance_km):
        raise OrderPlacementError(f"Delivery distance {distance_km} km exceeds service radius")

    pricing = calculate_order_price(
        items=items,
        restaurant=restaurant,
        customer_loc=customer_loc,
        coupon_code=coupon_code,
        is_raining=is_raining,
    )

    payment = gateway.authorize_and_capture(
        order_id=order_id,
        user_id=user_id,
        pricing=pricing,
        method=payment_method,
        idempotency_key=f"idem-{order_id}",
    )
    if not payment.success:
        raise OrderPlacementError(f"Payment failed: {payment.reason}")

    rider_id = assign_nearest_rider(restaurant.location, available_riders)
    eta = estimate_total_eta_minutes(
        restaurant=restaurant,
        customer_loc=customer_loc,
        items=items,
        rain_factor=1.3 if is_raining else 1.0,
    )

    notif = build_order_notification(
        order_id=order_id,
        user_id=user_id,
        status=OrderStatus.CONFIRMED,
        eta_minutes=eta,
        final_total_paise=pricing.final_total_paise,
    )

    return OrderRecord(
        order_id=order_id,
        user_id=user_id,
        restaurant_id=restaurant.restaurant_id,
        items=items,
        status=OrderStatus.CONFIRMED,
        pricing=pricing,
        payment_method=payment_method,
        eta_minutes=eta,
        rider_id=rider_id,
        payment_txn_id=payment.txn_id,
        notes=[notif["message"]],
    )


def cancel_order(order: OrderRecord, gateway: PaymentGateway) -> OrderRecord:
    """Cancel an un-delivered order and trigger payment refund when captured."""
    if order.status in (OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED):
        raise OrderPlacementError(f"Cannot cancel order in {order.status.value} state")
    if order.status == OrderStatus.CANCELLED:
        return order

    if order.payment_txn_id and order.payment_method != PaymentMethod.COD:
        refund = gateway.refund_payment(
            order_id=order.order_id,
            user_id=order.user_id,
            txn_id=order.payment_txn_id,
            amount_paise=order.pricing.final_total_paise,
        )
        if not refund.success:
            raise OrderPlacementError(f"Refund failed: {refund.reason}")

    order.status = OrderStatus.CANCELLED
    notif = build_order_notification(
        order_id=order.order_id,
        user_id=order.user_id,
        status=OrderStatus.CANCELLED,
        eta_minutes=order.eta_minutes,
        final_total_paise=order.pricing.final_total_paise,
    )
    order.notes.append(notif["message"])
    return order
