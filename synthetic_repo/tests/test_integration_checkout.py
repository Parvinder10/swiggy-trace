"""Cross-service integration tests for synthetic Swiggy-inspired microservices."""

import pytest

from services.common.models import (
    CartItem,
    GeoPoint,
    OrderStatus,
    PaymentMethod,
    RestaurantProfile,
)
from services.orders.orchestrator import OrderPlacementError, cancel_order, place_order
from services.payments.gateway import PaymentGateway


def test_rainy_surge_checkout_and_cod_guardrail():
    rest = RestaurantProfile(
        restaurant_id="REST-INT-1",
        name="Synthetic Monsoon Kitchen",
        location=GeoPoint(12.9716, 77.5946),
        active_orders=9,
        max_concurrent_orders=10,
        base_prep_minutes=15,
    )
    items = [CartItem("B1", "Family Bucket", 80000, 2, prep_minutes=20)]
    gw = PaymentGateway()

    with pytest.raises(OrderPlacementError, match="COD_LIMIT_EXCEEDED"):
        place_order(
            order_id="ORD-INT-1",
            user_id="USR-INT",
            restaurant=rest,
            customer_loc=GeoPoint(12.9800, 77.6000),
            items=items,
            menu_stock={"B1": True},
            available_riders={"R1": GeoPoint(12.9720, 77.5950)},
            payment_method=PaymentMethod.COD,
            gateway=gw,
            is_raining=True,
        )


def test_full_checkout_surge_eta_and_settlement_fee():
    rest = RestaurantProfile(
        restaurant_id="REST-INT-2",
        name="Synthetic Express Bowl",
        location=GeoPoint(12.9716, 77.5946),
        active_orders=8,
        max_concurrent_orders=10,
        base_prep_minutes=12,
    )
    items = [CartItem("M1", "Rice Bowl", 30000, 2, prep_minutes=12)]
    gw = PaymentGateway()

    order = place_order(
        order_id="ORD-INT-2",
        user_id="USR-INT-2",
        restaurant=rest,
        customer_loc=GeoPoint(12.9900, 77.6100),
        items=items,
        menu_stock={"M1": True},
        available_riders={"R2": GeoPoint(12.9725, 77.5955)},
        payment_method=PaymentMethod.UPI,
        gateway=gw,
        coupon_code="SAVE20",
        is_raining=True,
    )
    assert order.status == OrderStatus.CONFIRMED
    assert order.pricing.surge_fee_paise == 2000
    assert order.pricing.discount_paise == 12000
    assert order.eta_minutes >= 28
    assert gw.compute_settlement_fee_paise(order.pricing.final_total_paise) > 0


def test_delivered_order_cannot_be_cancelled():
    rest = RestaurantProfile(
        restaurant_id="REST-INT-3",
        name="Synthetic Diner",
        location=GeoPoint(12.9716, 77.5946),
        active_orders=2,
        max_concurrent_orders=10,
    )
    gw = PaymentGateway()
    order = place_order(
        order_id="ORD-INT-3",
        user_id="USR-INT-3",
        restaurant=rest,
        customer_loc=GeoPoint(12.9750, 77.5960),
        items=[CartItem("D1", "Wrap", 22000, 1)],
        menu_stock={"D1": True},
        available_riders={"R3": GeoPoint(12.9720, 77.5950)},
        payment_method=PaymentMethod.UPI,
        gateway=gw,
    )
    order.status = OrderStatus.DELIVERED
    with pytest.raises(OrderPlacementError, match="DELIVERED"):
        cancel_order(order, gw)
