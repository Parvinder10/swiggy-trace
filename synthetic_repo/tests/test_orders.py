"""Unit tests for synthetic orders orchestrator."""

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


def _setup_order_inputs(active_orders: int = 3):
    rest = RestaurantProfile(
        restaurant_id="REST-10",
        name="Synthetic Spice",
        location=GeoPoint(12.9716, 77.5946),
        active_orders=active_orders,
        max_concurrent_orders=10,
    )
    items = [CartItem("ITEM-1", "Masala Dosa", 15000, 2, prep_minutes=12)]
    stock = {"ITEM-1": True}
    riders = {"RIDER-7": GeoPoint(12.9730, 77.5960)}
    cust = GeoPoint(12.9800, 77.6000)
    return rest, cust, items, stock, riders


def test_place_order_succeeds():
    rest, cust, items, stock, riders = _setup_order_inputs()
    gw = PaymentGateway()
    order = place_order(
        order_id="ORD-100",
        user_id="USR-1",
        restaurant=rest,
        customer_loc=cust,
        items=items,
        menu_stock=stock,
        available_riders=riders,
        payment_method=PaymentMethod.UPI,
        gateway=gw,
        coupon_code="WELCOME50",
    )
    assert order.status == OrderStatus.CONFIRMED
    assert order.rider_id == "RIDER-7"
    assert order.pricing.discount_paise == 4500
    assert len(order.notes) == 1


def test_place_order_rejects_excessive_distance():
    rest, _, items, stock, riders = _setup_order_inputs()
    far_cust = GeoPoint(13.2500, 77.9500)
    gw = PaymentGateway()
    with pytest.raises(OrderPlacementError, match="exceeds service radius"):
        place_order(
            order_id="ORD-101",
            user_id="USR-1",
            restaurant=rest,
            customer_loc=far_cust,
            items=items,
            menu_stock=stock,
            available_riders=riders,
            payment_method=PaymentMethod.UPI,
            gateway=gw,
        )


def test_cancel_order_triggers_refund():
    rest, cust, items, stock, riders = _setup_order_inputs()
    gw = PaymentGateway()
    order = place_order(
        order_id="ORD-102",
        user_id="USR-2",
        restaurant=rest,
        customer_loc=cust,
        items=items,
        menu_stock=stock,
        available_riders=riders,
        payment_method=PaymentMethod.CARD,
        gateway=gw,
    )
    cancelled = cancel_order(order, gw)
    assert cancelled.status == OrderStatus.CANCELLED
    assert any("cancelled" in n.lower() for n in cancelled.notes)
