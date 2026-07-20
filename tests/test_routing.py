from decimal import Decimal

from app.routing import RateBook


def test_rate_snapshot_returns_expected_immutable_quote() -> None:
    rates = RateBook()

    quote = rates.quote("PHP")

    assert quote.route == ("USD", "USDC", "PHP")
    assert quote.aggregate_rate == Decimal("55.1000")
