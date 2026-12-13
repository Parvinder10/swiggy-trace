"""Shared synthetic domain models for the demo microservices repository."""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class OrderStatus(str, Enum):
    CREATED = "CREATED"
    CONFIRMED = "CONFIRMED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class PaymentMethod(str, Enum):
    UPI = "UPI"
    CARD = "CARD"
    COD = "COD"
    WALLET = "WALLET"


@dataclass
class GeoPoint:
    lat: float
    lon: float


@dataclass
class CartItem:
    item_id: str
    name: str
    unit_price_paise: int
    quantity: int
    prep_minutes: int = 10
    is_veg: bool = True


@dataclass
class RestaurantProfile:
    restaurant_id: str
    name: str
    location: GeoPoint
    active_orders: int
    max_concurrent_orders: int
    base_prep_minutes: int = 12
    is_open: bool = True
    rating: float = 4.3


@dataclass
class PriceBreakdown:
    item_total_paise: int
    discount_paise: int
    delivery_fee_paise: int
    surge_fee_paise: int
    tax_paise: int
    final_total_paise: int
    applied_coupon: Optional[str] = None


@dataclass
class OrderRecord:
    order_id: str
    user_id: str
    restaurant_id: str
    items: List[CartItem]
    status: OrderStatus
    pricing: PriceBreakdown
    payment_method: PaymentMethod
    eta_minutes: int
    rider_id: Optional[str] = None
    payment_txn_id: Optional[str] = None
    notes: List[str] = field(default_factory=list)
