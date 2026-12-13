"""Unit tests for synthetic delivery service."""

from services.common.models import CartItem, GeoPoint, RestaurantProfile
from services.delivery.dispatch import (
    assign_nearest_rider,
    estimate_total_eta_minutes,
    estimate_travel_minutes,
    haversine_distance_km,
    is_within_serviceable_radius,
)


def test_haversine_distance_zero_for_same_point():
    pt = GeoPoint(12.9716, 77.5946)
    assert haversine_distance_km(pt, pt) == 0.0


def test_haversine_distance_reasonable_city_hop():
    rest = GeoPoint(12.9716, 77.5946)
    cust = GeoPoint(12.9352, 77.6245)
    dist = haversine_distance_km(rest, cust)
    assert 4.5 <= dist <= 5.8


def test_serviceable_radius_bounds():
    assert is_within_serviceable_radius(11.9) is True
    assert is_within_serviceable_radius(15.0) is False


def test_travel_minutes_increases_in_rain():
    clear = estimate_travel_minutes(6.0, rain_factor=1.0)
    rainy = estimate_travel_minutes(6.0, rain_factor=1.5)
    assert rainy > clear


def test_assign_nearest_rider_picks_closest_within_range():
    rest = GeoPoint(12.9716, 77.5946)
    riders = {
        "R-FAR": GeoPoint(13.1000, 77.7000),
        "R-NEAR": GeoPoint(12.9750, 77.5980),
        "R-MID": GeoPoint(12.9900, 77.6100),
    }
    assert assign_nearest_rider(rest, riders) == "R-NEAR"


def test_estimate_total_eta_combines_prep_and_travel():
    rest = RestaurantProfile(
        restaurant_id="R1",
        name="Tandoor Synthetic",
        location=GeoPoint(12.9716, 77.5946),
        active_orders=3,
        max_concurrent_orders=10,
        base_prep_minutes=15,
    )
    eta = estimate_total_eta_minutes(
        rest,
        GeoPoint(12.9716, 77.5946),
        [CartItem("I1", "Paneer", 25000, 1, prep_minutes=15)],
    )
    assert eta == 24
