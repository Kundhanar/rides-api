"""Ride pricing. Pure functions, so they're trivial to unit test."""


def ride_cost_cents(duration_seconds: int, unlock_fee_cents: int, per_minute_cents: int) -> int:
    """Unlock fee plus a per-minute rate, with partial minutes rounded up."""
    if duration_seconds < 0:
        raise ValueError("duration cannot be negative")
    minutes = -(-duration_seconds // 60)  # integer ceiling, no float rounding errors
    return unlock_fee_cents + minutes * per_minute_cents
