"""Curated synthetic change scenarios and reproducible benchmark mutations."""

import difflib
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from swiggy_trace.config import SYNTHETIC_REPO_PATH


@dataclass(frozen=True)
class SyntheticScenario:
    scenario_id: str
    title: str
    service: str
    severity_hint: str
    description: str
    edits: List[Tuple[str, str, str]]  # (rel_path, old_substring, new_substring)


CURATED_SCENARIOS: List[SyntheticScenario] = [
    SyntheticScenario(
        scenario_id="pricing-coupon-threshold",
        title="Pricing: Lower FLAT75 minimum order & change GST rounding",
        service="pricing",
        severity_hint="Cross-service impact on pricing, orders & checkout integration",
        description=(
            "Synthetic change modifying FLAT75 coupon minimum order in pricing/calculator.py and "
            "changing free delivery threshold. Impacts pricing unit tests and end-to-end order checkout."
        ),
        edits=[
            (
                "services/pricing/calculator.py",
                '"FLAT75": {"flat_paise": 7500, "min_order_paise": 39900},',
                '"FLAT75": {"flat_paise": 7500, "min_order_paise": 25000},',
            ),
            (
                "services/pricing/calculator.py",
                "FREE_DELIVERY_THRESHOLD_PAISE = 49900",
                "FREE_DELIVERY_THRESHOLD_PAISE = 59900",
            ),
        ],
    ),
    SyntheticScenario(
        scenario_id="restaurants-surge-threshold",
        title="Restaurants: Tighten kitchen surge threshold from 0.80 to 0.70",
        service="restaurants",
        severity_hint="Multi-hop blast radius across restaurants, delivery ETA, pricing surge & checkout",
        description=(
            "Synthetic change tightening SURGE_LOAD_THRESHOLD from 0.80 to 0.70 and adding "
            "extra prep time. Propagates across restaurants -> delivery -> pricing -> orders."
        ),
        edits=[
            (
                "services/restaurants/catalog.py",
                "SURGE_LOAD_THRESHOLD = 0.80",
                "SURGE_LOAD_THRESHOLD = 0.70",
            ),
            (
                "services/restaurants/catalog.py",
                "    if load_ratio >= SURGE_LOAD_THRESHOLD:\n        prep += 8",
                "    if load_ratio >= SURGE_LOAD_THRESHOLD:\n        prep += 12",
            ),
        ],
    ),
    SyntheticScenario(
        scenario_id="payments-cod-limit",
        title="Payments: Lower COD ceiling and tweak notification text",
        service="payments",
        severity_hint="Impacts payments COD guardrail & order cancellation notifications",
        description=(
            "Synthetic change reducing MAX_COD_AMOUNT_PAISE to 100000 and altering payment "
            "notification formatting."
        ),
        edits=[
            (
                "services/payments/gateway.py",
                "MAX_COD_AMOUNT_PAISE = 150000",
                "MAX_COD_AMOUNT_PAISE = 100000",
            ),
            (
                "services/payments/gateway.py",
                "return (captured_paise * PLATFORM_SETTLEMENT_FEE_BPS) // 10000",
                "return (captured_paise * 250) // 10000",
            ),
        ],
    ),
    SyntheticScenario(
        scenario_id="delivery-safe-refactor",
        title="Delivery: Safe docstring & internal variable clarity refactor",
        service="delivery",
        severity_hint="Low risk internal refactor — should pass all connected tests",
        description=(
            "Synthetic non-breaking change improving internal variable naming and docstring in "
            "delivery/dispatch.py without altering mathematical behavior."
        ),
        edits=[
            (
                "services/delivery/dispatch.py",
                '    """Estimate rider travel time in minutes with optional weather factor."""\n    effective_speed = max(8.0, BASE_SPEED_KMPH / max(1.0, rain_factor))',
                '    """Estimate rider travel time in minutes with bounded weather slowdown."""\n    bounded_rain = max(1.0, rain_factor)\n    effective_speed = max(8.0, BASE_SPEED_KMPH / bounded_rain)',
            ),
        ],
    ),
    SyntheticScenario(
        scenario_id="delivery-fee-regression",
        title="Pricing: Delivery fee per-km surcharge & free-delivery cutoff regression",
        service="pricing",
        severity_hint="Controlled regression in compute_delivery_fee_paise -> pricing & checkout",
        description=(
            "P5 flagship demo scenario: alters compute_delivery_fee_paise in pricing/calculator.py "
            "to charge extra distance fee from 2.0 km at 800 paise/km and shrinks free delivery radius."
        ),
        edits=[
            (
                "services/pricing/calculator.py",
                "    if item_total_paise >= FREE_DELIVERY_THRESHOLD_PAISE and distance_km <= 5.0:\n        return 0\n    extra_km = max(0.0, distance_km - 3.0)\n    extra_fee = int(round(extra_km * 600))",
                "    if item_total_paise >= FREE_DELIVERY_THRESHOLD_PAISE and distance_km <= 3.5:\n        return 0\n    extra_km = max(0.0, distance_km - 2.0)\n    extra_fee = int(round(extra_km * 800))",
            ),
        ],
    ),
    SyntheticScenario(
        scenario_id="notifications-template-change",
        title="Notifications: Alter currency prefix & retry cap",
        service="notifications",
        severity_hint="Impacts notification formatting, retry backoff, and order notes",
        description=(
            "Synthetic change switching INR prefix to Rs. and reducing MAX_RETRY_ATTEMPTS."
        ),
        edits=[
            (
                "services/notifications/dispatcher.py",
                '    return f"INR {paise / 100:.2f}"',
                '    return f"Rs. {paise / 100:.2f}"',
            ),
            (
                "services/notifications/dispatcher.py",
                "MAX_RETRY_ATTEMPTS = 3",
                "MAX_RETRY_ATTEMPTS = 2",
            ),
        ],
    ),
]


# Chronologically ordered synthetic commits for reproducible ML dataset generation.
# Each entry produces a real diff applied in an isolated sandbox and executed via pytest.
BENCHMARK_COMMITS: List[SyntheticScenario] = [
    SyntheticScenario(
        scenario_id="hist-01",
        title="Restaurants safe docstring update",
        service="restaurants",
        severity_hint="safe",
        description="Safe comment/docstring edit in catalog",
        edits=[
            (
                "services/restaurants/catalog.py",
                '    """Compute current kitchen utilization ratio in [0.0, 2.0]."""',
                '    """Compute current kitchen utilization ratio in [0.0, 2.0] (synthetic)."""',
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-02",
        title="Restaurants capacity cutoff tightened",
        service="restaurants",
        severity_hint="breaking",
        description="Tighten capacity cutoff from 1.10 to 0.75",
        edits=[
            (
                "services/restaurants/catalog.py",
                "return get_kitchen_load_ratio(restaurant) < 1.10",
                "return get_kitchen_load_ratio(restaurant) < 0.75",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-03",
        title="Restaurants base prep penalty altered",
        service="restaurants",
        severity_hint="breaking",
        description="Always add +3 mins to prep time",
        edits=[
            (
                "services/restaurants/catalog.py",
                "    return int(prep)",
                "    return int(prep) + 3",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-04",
        title="Delivery safe local rename",
        service="delivery",
        severity_hint="safe",
        description="Safe variable rename in dispatch",
        edits=[
            (
                "services/delivery/dispatch.py",
                "    handoff_buffer = 4\n    return prep_mins + travel_mins + handoff_buffer",
                "    pickup_handoff_buffer = 4\n    return prep_mins + travel_mins + pickup_handoff_buffer",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-05",
        title="Delivery radius shrunk to 4km",
        service="delivery",
        severity_hint="breaking",
        description="Shrink MAX_DELIVERY_RADIUS_KM from 12.0 to 4.0",
        edits=[
            (
                "services/delivery/dispatch.py",
                "MAX_DELIVERY_RADIUS_KM = 12.0",
                "MAX_DELIVERY_RADIUS_KM = 4.0",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-06",
        title="Delivery rider proximity narrowed",
        service="delivery",
        severity_hint="breaking",
        description="Require rider within 0.1 km instead of 6.0 km",
        edits=[
            (
                "services/delivery/dispatch.py",
                "if dist <= 6.0 and dist < best_dist:",
                "if dist <= 0.1 and dist < best_dist:",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-07",
        title="Delivery handoff buffer increased",
        service="delivery",
        severity_hint="breaking",
        description="Increase handoff buffer to 10 minutes",
        edits=[
            (
                "services/delivery/dispatch.py",
                "    handoff_buffer = 4",
                "    handoff_buffer = 10",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-08",
        title="Pricing safe GST comment",
        service="pricing",
        severity_hint="safe",
        description="Add inline comment in pricing calculator",
        edits=[
            (
                "services/pricing/calculator.py",
                "GST_RATE = 0.05",
                "GST_RATE = 0.05  # standard synthetic GST",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-09",
        title="Pricing GST doubled",
        service="pricing",
        severity_hint="breaking",
        description="Increase GST_RATE to 0.12",
        edits=[
            (
                "services/pricing/calculator.py",
                "GST_RATE = 0.05",
                "GST_RATE = 0.12",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-10",
        title="Pricing WELCOME50 cap lowered",
        service="pricing",
        severity_hint="breaking",
        description="Lower WELCOME50 max discount cap",
        edits=[
            (
                "services/pricing/calculator.py",
                '"WELCOME50": {"percent": 15, "max_discount_paise": 10000, "min_order_paise": 19900},',
                '"WELCOME50": {"percent": 10, "max_discount_paise": 2500, "min_order_paise": 19900},',
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-11",
        title="Pricing surge fee raised",
        service="pricing",
        severity_hint="breaking",
        description="Raise SURGE_FEE_PAISE from 2000 to 3500",
        edits=[
            (
                "services/pricing/calculator.py",
                "SURGE_FEE_PAISE = 2000",
                "SURGE_FEE_PAISE = 3500",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-12",
        title="Pricing delivery fee base changed",
        service="pricing",
        severity_hint="breaking",
        description="Change BASE_DELIVERY_FEE_PAISE to 4000",
        edits=[
            (
                "services/pricing/calculator.py",
                "BASE_DELIVERY_FEE_PAISE = 2500",
                "BASE_DELIVERY_FEE_PAISE = 4000",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-13",
        title="Payments safe docstring",
        service="payments",
        severity_hint="safe",
        description="Safe docstring polish in PaymentGateway",
        edits=[
            (
                "services/payments/gateway.py",
                '    """Allow Cash on Delivery only for positive amounts within COD cap."""',
                '    """Allow Cash on Delivery only for positive amounts within configured COD cap."""',
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-14",
        title="Payments settlement fee bps changed",
        service="payments",
        severity_hint="breaking",
        description="Change PLATFORM_SETTLEMENT_FEE_BPS to 220",
        edits=[
            (
                "services/payments/gateway.py",
                "PLATFORM_SETTLEMENT_FEE_BPS = 180",
                "PLATFORM_SETTLEMENT_FEE_BPS = 220",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-15",
        title="Payments COD limit lowered",
        service="payments",
        severity_hint="breaking",
        description="Lower MAX_COD_AMOUNT_PAISE to 20000",
        edits=[
            (
                "services/payments/gateway.py",
                "MAX_COD_AMOUNT_PAISE = 150000",
                "MAX_COD_AMOUNT_PAISE = 20000",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-16",
        title="Payments idempotency check bypassed",
        service="payments",
        severity_hint="breaking",
        description="Skip idempotency store lookup",
        edits=[
            (
                "services/payments/gateway.py",
                "        if idempotency_key in self._idempotency_store:\n            return self._idempotency_store[idempotency_key]",
                "        if False and idempotency_key in self._idempotency_store:\n            return self._idempotency_store[idempotency_key]",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-17",
        title="Notifications safe channel tag comment",
        service="notifications",
        severity_hint="safe",
        description="Safe docstring tweak in dispatcher",
        edits=[
            (
                "services/notifications/dispatcher.py",
                '    """Format integer paise amount as INR string."""',
                '    """Format integer paise amount as human-readable INR string."""',
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-18",
        title="Notifications retry cap lowered",
        service="notifications",
        severity_hint="breaking",
        description="Change MAX_RETRY_ATTEMPTS to 2",
        edits=[
            (
                "services/notifications/dispatcher.py",
                "MAX_RETRY_ATTEMPTS = 3",
                "MAX_RETRY_ATTEMPTS = 2",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-19",
        title="Notifications confirmed message changed",
        service="notifications",
        severity_hint="breaking",
        description="Alter confirmed message text",
        edits=[
            (
                "services/notifications/dispatcher.py",
                'body = f"Order {order_id} confirmed ({amount_str}). Arriving in ~{eta_minutes} mins."',
                'body = f"Order {order_id} placed ({amount_str}). ETA {eta_minutes}m."',
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-20",
        title="Orders safe validation comment",
        service="orders",
        severity_hint="safe",
        description="Safe comment added in place_order",
        edits=[
            (
                "services/orders/orchestrator.py",
                '    """Validate cart, compute pricing & ETA, authorize payment, and confirm order."""',
                '    """Validate cart, compute pricing & ETA, authorize payment, and confirm order (synthetic)."""',
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-21",
        title="Orders rain factor ignored",
        service="orders",
        severity_hint="breaking",
        description="Hardcode rain_factor=1.0 in place_order",
        edits=[
            (
                "services/orders/orchestrator.py",
                "rain_factor=1.3 if is_raining else 1.0,",
                "rain_factor=1.0,",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-22",
        title="Orders cancel blocks confirmed orders",
        service="orders",
        severity_hint="breaking",
        description="Disallow cancelling CONFIRMED orders",
        edits=[
            (
                "services/orders/orchestrator.py",
                "if order.status in (OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED):",
                "if order.status in (OrderStatus.CONFIRMED, OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED):",
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-23",
        title="Pricing SAVE20 cap reduced",
        service="pricing",
        severity_hint="breaking",
        description="Reduce SAVE20 cap from 12000 to 6000",
        edits=[
            (
                "services/pricing/calculator.py",
                '"SAVE20": {"percent": 20, "max_discount_paise": 12000, "min_order_paise": 29900},',
                '"SAVE20": {"percent": 20, "max_discount_paise": 6000, "min_order_paise": 29900},',
            )
        ],
    ),
    SyntheticScenario(
        scenario_id="hist-24",
        title="Restaurants surge load threshold lowered",
        service="restaurants",
        severity_hint="breaking",
        description="Lower SURGE_LOAD_THRESHOLD to 0.50",
        edits=[
            (
                "services/restaurants/catalog.py",
                "SURGE_LOAD_THRESHOLD = 0.80",
                "SURGE_LOAD_THRESHOLD = 0.50",
            )
        ],
    ),
]


def build_unified_diff_for_scenario(
    scenario: SyntheticScenario, repo_root: Path = SYNTHETIC_REPO_PATH
) -> str:
    """Generate an exact unified git diff for a SyntheticScenario against repo_root."""
    grouped_edits: Dict[str, List[Tuple[str, str]]] = {}
    for rel_path, old_sub, new_sub in scenario.edits:
        grouped_edits.setdefault(rel_path, []).append((old_sub, new_sub))

    diff_chunks: List[str] = []
    for rel_path, replacements in grouped_edits.items():
        target = repo_root / rel_path
        original_text = target.read_text(encoding="utf-8")
        updated_text = original_text
        for old_sub, new_sub in replacements:
            if old_sub not in updated_text:
                raise ValueError(f"Scenario {scenario.scenario_id}: pattern not found in {rel_path}")
            updated_text = updated_text.replace(old_sub, new_sub, 1)

        orig_lines = original_text.splitlines(keepends=True)
        upd_lines = updated_text.splitlines(keepends=True)
        diff_lines = list(
            difflib.unified_diff(
                orig_lines,
                upd_lines,
                fromfile=f"a/{rel_path}",
                tofile=f"b/{rel_path}",
                n=3,
            )
        )
        if diff_lines:
            diff_chunks.append(f"diff --git a/{rel_path} b/{rel_path}\n" + "".join(diff_lines))

    return "\n".join(diff_chunks)


def list_curated_scenarios(repo_root: Path = SYNTHETIC_REPO_PATH) -> List[dict]:
    """Return metadata + generated diff for all curated demo scenarios."""
    out = []
    for sc in CURATED_SCENARIOS:
        out.append(
            {
                "scenario_id": sc.scenario_id,
                "title": sc.title,
                "service": sc.service,
                "severity_hint": sc.severity_hint,
                "description": sc.description,
                "raw_diff": build_unified_diff_for_scenario(sc, repo_root),
            }
        )
    return out


def get_scenario_by_id(scenario_id: str, repo_root: Path = SYNTHETIC_REPO_PATH) -> dict | None:
    """Look up a curated scenario by ID."""
    for sc in CURATED_SCENARIOS:
        if sc.scenario_id == scenario_id:
            return {
                "scenario_id": sc.scenario_id,
                "title": sc.title,
                "service": sc.service,
                "severity_hint": sc.severity_hint,
                "description": sc.description,
                "raw_diff": build_unified_diff_for_scenario(sc, repo_root),
            }
    return None
