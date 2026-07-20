from dataclasses import dataclass
from decimal import Decimal

SUPPORTED_TARGETS = {"USDC", "EUR", "PHP", "AED"}


@dataclass(frozen=True)
class Quote:
    target_currency: str
    aggregate_rate: Decimal
    route: tuple[str, ...]


class RateBook:
    """Small immutable fixture; graph implementation is intentionally prebuilt."""

    def __init__(self) -> None:
        self._quotes = {
            "USDC": Quote("USDC", Decimal("0.999"), ("USD", "USDC")),
            "EUR": Quote("EUR", Decimal("0.9200"), ("USD", "EUR")),
            "PHP": Quote("PHP", Decimal("55.1000"), ("USD", "USDC", "PHP")),
            "AED": Quote("AED", Decimal("3.6700"), ("USD", "AED")),
        }

    def quote(self, target_currency: str) -> Quote:
        return self._quotes[target_currency]
