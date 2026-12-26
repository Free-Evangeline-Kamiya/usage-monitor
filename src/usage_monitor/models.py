import re
from dataclasses import dataclass
from datetime import datetime

KINDS = ("quota", "balance", "estimated_balance", "budget", "cost",
         "credits", "requests", "tokens", "custom")


def required(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected nonempty string")
    return value


def decimal_string(value):
    if value is not None and not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", required(value)):
        raise ValueError("invalid decimal")


def utc(value):
    if value is None:
        return None
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)", required(value)):
        raise ValueError("expected UTC timestamp")
    return datetime.fromisoformat(value)


@dataclass(frozen=True)
class Metric:
    id: str
    label: str
    kind: str
    value: str | None
    unit: str
    observed_at: str | None
    resets_at: str | None = None

    def __post_init__(self):
        required(self.id)
        required(self.label)
        if self.kind not in KINDS or not isinstance(self.unit, str):
            raise ValueError("invalid kind or unit")
        decimal_string(self.value)
        utc(self.observed_at)
        utc(self.resets_at)
