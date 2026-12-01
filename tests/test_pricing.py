import pytest

from app.services.pricing import ride_cost_cents


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, 100),  # unlock fee only
        (1, 125),  # partial minute rounds up
        (60, 125),
        (61, 150),
        (30 * 60, 850),
    ],
)
def test_ride_cost(seconds, expected):
    assert ride_cost_cents(seconds, unlock_fee_cents=100, per_minute_cents=25) == expected


def test_negative_duration_rejected():
    with pytest.raises(ValueError):
        ride_cost_cents(-1, 100, 25)
