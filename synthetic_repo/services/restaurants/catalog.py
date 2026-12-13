"""Synthetic restaurant catalog, availability, and kitchen capacity logic."""

from typing import Dict, List

from services.common.models import CartItem, RestaurantProfile

SURGE_LOAD_THRESHOLD = 0.80


def get_kitchen_load_ratio(restaurant: RestaurantProfile) -> float:
    """Compute current kitchen utilization ratio in [0.0, 2.0]."""
    if restaurant.max_concurrent_orders <= 0:
        return 1.0
    return round(restaurant.active_orders / restaurant.max_concurrent_orders, 4)


def is_restaurant_accepting_orders(restaurant: RestaurantProfile) -> bool:
    """Return True if restaurant is open and below hard capacity cutoff (110%)."""
    if not restaurant.is_open:
        return False
    return get_kitchen_load_ratio(restaurant) < 1.10


def estimate_prep_time_minutes(restaurant: RestaurantProfile, items: List[CartItem]) -> int:
    """Estimate kitchen preparation time based on item complexity and active load."""
    if not items:
        return restaurant.base_prep_minutes

    max_item_prep = max(item.prep_minutes for item in items)
    total_qty = sum(item.quantity for item in items)
    load_ratio = get_kitchen_load_ratio(restaurant)

    prep = max(restaurant.base_prep_minutes, max_item_prep)
    if total_qty > 4:
        prep += (total_qty - 4) * 2
    if load_ratio >= SURGE_LOAD_THRESHOLD:
        prep += 8
    return int(prep)


def validate_cart_items(items: List[CartItem], menu_stock: Dict[str, bool]) -> List[str]:
    """Validate cart items are non-empty, positive quantity, and in stock."""
    errors: List[str] = []
    if not items:
        errors.append("Cart cannot be empty")
        return errors

    for item in items:
        if item.quantity <= 0:
            errors.append(f"Invalid quantity for {item.item_id}")
        if item.unit_price_paise < 0:
            errors.append(f"Negative unit price for {item.item_id}")
        if not menu_stock.get(item.item_id, False):
            errors.append(f"Item out of stock: {item.item_id}")
    return errors
