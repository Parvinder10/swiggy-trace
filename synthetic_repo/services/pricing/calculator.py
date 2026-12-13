"""Synthetic pricing, promo coupon, surge, delivery fee, and GST calculator."""

from typing import Dict, List, Optional

from services.common.models import CartItem, GeoPoint, PriceBreakdown, RestaurantProfile
from services.delivery.dispatch import haversine_distance_km
from services.restaurants.catalog import SURGE_LOAD_THRESHOLD, get_kitchen_load_ratio

GST_RATE = 0.05
BASE_DELIVERY_FEE_PAISE = 2500
FREE_DELIVERY_THRESHOLD_PAISE = 49900
SURGE_FEE_PAISE = 2000

COUPON_CATALOG: Dict[str, Dict[str, int]] = {
    "WELCOME50": {"percent": 15, "max_discount_paise": 10000, "min_order_paise": 19900},
    "FLAT75": {"flat_paise": 7500, "min_order_paise": 39900},
    "SAVE20": {"percent": 20, "max_discount_paise": 12000, "min_order_paise": 29900},
}


def compute_item_total_paise(items: List[CartItem]) -> int:
    """Sum unit_price_paise * quantity across all cart items."""
    return sum(item.unit_price_paise * item.quantity for item in items)


def compute_coupon_discount_paise(
    item_total_paise: int, coupon_code: Optional[str]
) -> int:
    """Compute coupon discount in paise subject to minimum order and cap."""
    if not coupon_code:
        return 0
    rule = COUPON_CATALOG.get(coupon_code.upper())
    if not rule:
        return 0
    if item_total_paise < rule.get("min_order_paise", 0):
        return 0

    if "flat_paise" in rule:
        return min(rule["flat_paise"], item_total_paise)

    percent = rule.get("percent", 0)
    raw_discount = (item_total_paise * percent) // 100
    cap = rule.get("max_discount_paise", raw_discount)
    return min(raw_discount, cap, item_total_paise)


def compute_delivery_fee_paise(distance_km: float, item_total_paise: int) -> int:
    """Compute distance-tiered delivery fee with free-delivery threshold."""
    if item_total_paise >= FREE_DELIVERY_THRESHOLD_PAISE and distance_km <= 5.0:
        return 0
    extra_km = max(0.0, distance_km - 3.0)
    extra_fee = int(round(extra_km * 600))
    return BASE_DELIVERY_FEE_PAISE + extra_fee


def compute_surge_fee_paise(restaurant: RestaurantProfile, is_raining: bool = False) -> int:
    """Apply surge fee when kitchen load exceeds threshold or during rain."""
    load_ratio = get_kitchen_load_ratio(restaurant)
    if is_raining or load_ratio >= SURGE_LOAD_THRESHOLD:
        return SURGE_FEE_PAISE
    return 0


def calculate_order_price(
    items: List[CartItem],
    restaurant: RestaurantProfile,
    customer_loc: GeoPoint,
    coupon_code: Optional[str] = None,
    is_raining: bool = False,
) -> PriceBreakdown:
    """Compute complete order price breakdown in paise."""
    item_total = compute_item_total_paise(items)
    discount = compute_coupon_discount_paise(item_total, coupon_code)
    taxable_subtotal = max(0, item_total - discount)

    distance_km = haversine_distance_km(restaurant.location, customer_loc)
    delivery_fee = compute_delivery_fee_paise(distance_km, item_total)
    surge_fee = compute_surge_fee_paise(restaurant, is_raining=is_raining)
    tax = int(round((taxable_subtotal + delivery_fee + surge_fee) * GST_RATE))
    final_total = taxable_subtotal + delivery_fee + surge_fee + tax

    applied = coupon_code.upper() if discount > 0 and coupon_code else None
    return PriceBreakdown(
        item_total_paise=item_total,
        discount_paise=discount,
        delivery_fee_paise=delivery_fee,
        surge_fee_paise=surge_fee,
        tax_paise=tax,
        final_total_paise=final_total,
        applied_coupon=applied,
    )
