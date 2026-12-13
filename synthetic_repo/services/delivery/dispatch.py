"""Synthetic delivery distance, rider dispatch, and ETA estimation."""

import math
from typing import Dict, List, Optional

from services.common.models import CartItem, GeoPoint, RestaurantProfile
from services.restaurants.catalog import estimate_prep_time_minutes

MAX_DELIVERY_RADIUS_KM = 12.0
BASE_SPEED_KMPH = 22.0


def haversine_distance_km(origin: GeoPoint, destination: GeoPoint) -> float:
    """Calculate great-circle distance in kilometers between two coordinates."""
    earth_radius_km = 6371.0
    lat1, lon1 = math.radians(origin.lat), math.radians(origin.lon)
    lat2, lon2 = math.radians(destination.lat), math.radians(destination.lon)

    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(earth_radius_km * c, 2)


def is_within_serviceable_radius(distance_km: float) -> bool:
    """Check whether delivery distance is within maximum serviceable radius."""
    return 0.0 <= distance_km <= MAX_DELIVERY_RADIUS_KM


def estimate_travel_minutes(distance_km: float, rain_factor: float = 1.0) -> int:
    """Estimate rider travel time in minutes with optional weather factor."""
    effective_speed = max(8.0, BASE_SPEED_KMPH / max(1.0, rain_factor))
    minutes = (distance_km / effective_speed) * 60.0
    return max(5, int(math.ceil(minutes)))


def assign_nearest_rider(
    restaurant_loc: GeoPoint, available_riders: Dict[str, GeoPoint]
) -> Optional[str]:
    """Select the closest available rider within 6 km of the restaurant."""
    best_rider: Optional[str] = None
    best_dist = float("inf")
    for rider_id, rider_loc in available_riders.items():
        dist = haversine_distance_km(restaurant_loc, rider_loc)
        if dist <= 6.0 and dist < best_dist:
            best_dist = dist
            best_rider = rider_id
    return best_rider


def estimate_total_eta_minutes(
    restaurant: RestaurantProfile,
    customer_loc: GeoPoint,
    items: List[CartItem],
    rain_factor: float = 1.0,
) -> int:
    """Combine restaurant prep time and travel time into end-to-end ETA."""
    prep_mins = estimate_prep_time_minutes(restaurant, items)
    distance_km = haversine_distance_km(restaurant.location, customer_loc)
    travel_mins = estimate_travel_minutes(distance_km, rain_factor=rain_factor)
    handoff_buffer = 4
    return prep_mins + travel_mins + handoff_buffer
