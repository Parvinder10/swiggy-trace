"""Unit tests for synthetic pricing service."""

from services.common.models import CartItem, GeoPoint, RestaurantProfile
from services.pricing.calculator import (
    calculate_order_price,
    compute_coupon_discount_paise,
    compute_delivery_fee_paise,
    compute_surge_fee_paise,
)


def _rest(active_orders: int = 3) -> RestaurantProfile:
    return RestaurantProfile(
        restaurant_id="R-PRICE",
        name="Synthetic Cafe",
        location=GeoPoint(12.9716, 77.5946),
        active_orders=active_orders,
        max_concurrent_orders=10,
    )


def test_coupon_welcome50_applies_with_cap():
    discount = compute_coupon_discount_paise(100000, "WELCOME50")
    assert discount == 10000


def test_coupon_flat75_respects_min_order():
    assert compute_coupon_discount_paise(30000, "FLAT75") == 0
    assert compute_coupon_discount_paise(40000, "FLAT75") == 7500


def test_free_delivery_for_high_value_nearby_cart():
    assert compute_delivery_fee_paise(distance_km=4.0, item_total_paise=50000) == 0
    assert compute_delivery_fee_paise(distance_km=4.0, item_total_paise=25000) == 3100


def test_surge_fee_triggered_by_load_or_rain():
    assert compute_surge_fee_paise(_rest(active_orders=4), is_raining=False) == 0
    assert compute_surge_fee_paise(_rest(active_orders=8), is_raining=False) == 2000
    assert compute_surge_fee_paise(_rest(active_orders=2), is_raining=True) == 2000


def test_calculate_order_price_end_to_end():
    items = [CartItem("I1", "Thali", 25000, 2)]
    breakdown = calculate_order_price(
        items=items,
        restaurant=_rest(active_orders=4),
        customer_loc=GeoPoint(12.9716, 77.5946),
        coupon_code="FLAT75",
    )
    assert breakdown.item_total_paise == 50000
    assert breakdown.discount_paise == 7500
    assert breakdown.delivery_fee_paise == 0
    assert breakdown.tax_paise == 2125
    assert breakdown.final_total_paise == 44625
