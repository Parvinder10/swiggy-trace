"""Unit tests for synthetic restaurants service."""

from services.common.models import CartItem, GeoPoint, RestaurantProfile
from services.restaurants.catalog import (
    estimate_prep_time_minutes,
    get_kitchen_load_ratio,
    is_restaurant_accepting_orders,
    validate_cart_items,
)


def _sample_restaurant(active_orders: int = 4, is_open: bool = True) -> RestaurantProfile:
    return RestaurantProfile(
        restaurant_id="REST-1",
        name="Synthetic Biryani House",
        location=GeoPoint(12.9716, 77.5946),
        active_orders=active_orders,
        max_concurrent_orders=10,
        base_prep_minutes=12,
        is_open=is_open,
    )


def test_kitchen_load_ratio_calculation():
    rest = _sample_restaurant(active_orders=8)
    assert get_kitchen_load_ratio(rest) == 0.8


def test_restaurant_rejects_when_closed():
    rest = _sample_restaurant(active_orders=2, is_open=False)
    assert is_restaurant_accepting_orders(rest) is False


def test_restaurant_rejects_above_capacity_cutoff():
    rest = _sample_restaurant(active_orders=11)
    assert is_restaurant_accepting_orders(rest) is False


def test_prep_time_adds_surge_penalty():
    normal = _sample_restaurant(active_orders=5)
    busy = _sample_restaurant(active_orders=9)
    items = [CartItem("I1", "Dosa", 12000, 2, prep_minutes=14)]
    assert estimate_prep_time_minutes(normal, items) == 14
    assert estimate_prep_time_minutes(busy, items) == 22


def test_validate_cart_catches_out_of_stock_and_invalid_qty():
    items = [
        CartItem("I1", "Idli", 8000, 0),
        CartItem("I2", "Vada", 6000, 1),
    ]
    errors = validate_cart_items(items, {"I1": True, "I2": False})
    assert len(errors) == 2
