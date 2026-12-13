# Synthetic Food-Delivery Microservices Repository (SYNTHETIC DEMO)

> **DISCLAIMER:** This repository is 100% **synthetic** and created purely for demonstrating **SWIGGY TRACE**. It has no affiliation with, access to, or integration with Swiggy's internal systems, production repositories, or proprietary data.

## Services
- `services/common`: Shared dataclasses and money/coordinate helpers.
- `services/restaurants`: Menu catalog, item availability, prep-time & kitchen surge load.
- `services/delivery`: Haversine distance, rider dispatch, batching, and ETA SLA estimation.
- `services/pricing`: Cart subtotal, coupon/promo discounts, surge multipliers, delivery fee, GST, rounding.
- `services/payments`: Idempotent payment authorization/capture, COD limits, refunds, settlement fee.
- `services/notifications`: Event templates, SMS/push payload builders, bounded retry formatting.
- `services/orders`: End-to-end order placement, state transitions, and cancellation orchestration.
