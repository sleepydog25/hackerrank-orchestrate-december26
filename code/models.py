"""Small typed input contract; no network or model dependency."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_FLOOR


def dec(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Non-finite number")
    return result


def cents(value):
    return dec(value).quantize(Decimal("0.01"), rounding=ROUND_FLOOR)


def number(value):
    return None if value is None else float(value)


@dataclass(frozen=True)
class Request:
    case_id: str
    campaign_id: str
    question: str
    as_of: str
    decision_deadline: str
    budget_usd: Decimal
    objective: str
    success_event: str
    outcome_value_usd: Decimal | None
    incentive_cost_usd: Decimal | None
    secondary_metric: str
    secondary_operator: str
    secondary_limit_pct: Decimal

    @classmethod
    def from_row(cls, row):
        values = {name: row[name] for name in cls.__dataclass_fields__}
        for name in ("budget_usd", "secondary_limit_pct"):
            values[name] = dec(values[name])
        for name in ("outcome_value_usd", "incentive_cost_usd"):
            values[name] = dec(values[name]) if values[name] not in ("", None) else None
        for name in ("as_of", "decision_deadline"):
            if date.fromisoformat(values[name]).isoformat() != values[name]:
                raise ValueError("Dates must be ISO dates")
        if values["objective"] not in {"cost_per_outcome", "max_confirmed_outcomes", "net_value"}:
            raise ValueError("Unsupported objective")
        if values["secondary_operator"] not in {"<=", ">="}:
            raise ValueError("Unsupported secondary operator")
        if values["budget_usd"] < 0 or cents(values["budget_usd"]) != values["budget_usd"]:
            raise ValueError("Budget must be nonnegative USD cents")
        if not 0 <= values["secondary_limit_pct"] <= 100:
            raise ValueError("Secondary percentage outside [0, 100]")
        return cls(**values)
