"""Calculate completed-candle simple moving averages and crossover signals."""

from dataclasses import dataclass
from math import fsum
from typing import Any, Iterable, Mapping

from market_timeframes import AggregatedCandle


INDICATOR_TYPES: dict[str, dict[str, Any]] = {
    "sma": {
        "type": "sma",
        "label": "Simple moving average",
        "description": "Average of completed-candle closing prices over the window.",
        "inputs": ["completed candle close"],
        "units": "instrument price",
        "output": "one value or a warm-up gap at each candle time",
        "settings": [
            {
                "name": "window",
                "label": "Window",
                "kind": "positive_integer",
                "minimum": 1,
                "required": True,
            }
        ],
    },
    "rolling_range": {
        "type": "rolling_range",
        "label": "Rolling price range",
        "description": (
            "Highest high minus lowest low across the completed-candle window."
        ),
        "inputs": ["completed candle high", "completed candle low"],
        "units": "instrument price",
        "output": "one value or a warm-up gap at each candle time",
        "settings": [
            {
                "name": "window",
                "label": "Window",
                "kind": "positive_integer",
                "minimum": 1,
                "required": True,
            }
        ],
    },
}


@dataclass(frozen=True)
class IndicatorPoint:
    timestamp: str
    value: float | None
    status: str
    complete: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "value": self.value,
            "status": self.status,
            "complete": self.complete,
        }


@dataclass(frozen=True)
class IndicatorResult:
    indicator_type: str
    settings: dict[str, int]
    points: tuple[IndicatorPoint, ...]

    def as_dict(self) -> dict[str, Any]:
        definition = INDICATOR_TYPES[self.indicator_type]
        return {
            "type": self.indicator_type,
            "label": definition["label"],
            "inputs": definition["inputs"],
            "units": definition["units"],
            "output": definition["output"],
            "settings": self.settings,
            "points": [point.as_dict() for point in self.points],
        }


def indicator_type_catalog() -> list[dict[str, Any]]:
    """Describe every Python indicator and its validated settings for Vue."""
    return [dict(definition) for definition in INDICATOR_TYPES.values()]


def validate_indicator_settings(
    indicator_type: str, settings: Mapping[str, Any]
) -> dict[str, int]:
    """Normalize settings for a registered indicator type."""
    if indicator_type not in INDICATOR_TYPES:
        raise ValueError(f"unsupported indicator type: {indicator_type}")
    window = settings.get("window")
    if isinstance(window, bool) or not isinstance(window, int) or window <= 0:
        raise ValueError("indicator window must be a positive whole number")
    return {"window": window}


def calculate_indicator(
    candles: Iterable[AggregatedCandle],
    *,
    indicator_type: str,
    settings: Mapping[str, Any],
) -> IndicatorResult:
    """Calculate one registered indicator from completed aggregated candles."""
    normalized = validate_indicator_settings(indicator_type, settings)
    window = normalized["window"]
    completed: list[dict[str, Any]] = []
    points: list[IndicatorPoint] = []

    for item in candles:
        timestamp = str(item.candle["timestamp"])
        if not item.complete:
            points.append(IndicatorPoint(timestamp, None, "forming", False))
            continue

        completed.append(item.candle)
        value = None
        status = "warmup"
        if len(completed) >= window:
            selected = completed[-window:]
            if indicator_type == "sma":
                value = fsum(float(candle["close"]) for candle in selected) / window
            elif indicator_type == "rolling_range":
                value = max(float(candle["high"]) for candle in selected) - min(
                    float(candle["low"]) for candle in selected
                )
            status = "available"
        points.append(IndicatorPoint(timestamp, value, status, True))

    return IndicatorResult(
        indicator_type=indicator_type,
        settings=normalized,
        points=tuple(points),
    )


def calculate_configured_indicators(
    candles: Iterable[AggregatedCandle],
    configurations: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Calculate independently configured named indicators."""
    source = list(candles)
    results = []
    for configuration in configurations:
        result = calculate_indicator(
            source,
            indicator_type=str(configuration["type"]),
            settings=configuration["settings"],
        ).as_dict()
        results.append(
            {
                "id": int(configuration["id"]),
                "name": str(configuration["name"]),
                **result,
            }
        )
    return results


@dataclass(frozen=True)
class MovingAveragePoint:
    timestamp: str
    short: float | None
    long: float | None
    comparison: str
    side: str | None
    signal: str | None
    complete: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "short": self.short,
            "long": self.long,
            "comparison": self.comparison,
            "side": self.side,
            "signal": self.signal,
            "complete": self.complete,
        }


@dataclass(frozen=True)
class MovingAverageResult:
    short_window: int
    long_window: int
    points: tuple[MovingAveragePoint, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "short_window": self.short_window,
            "long_window": self.long_window,
            "points": [point.as_dict() for point in self.points],
        }


def validate_sma_windows(short_window: int, long_window: int) -> None:
    """Require positive whole-number windows with short strictly below long."""
    if isinstance(short_window, bool) or not isinstance(short_window, int):
        raise ValueError("short SMA window must be a positive whole number")
    if isinstance(long_window, bool) or not isinstance(long_window, int):
        raise ValueError("long SMA window must be a positive whole number")
    if short_window <= 0 or long_window <= 0:
        raise ValueError("SMA windows must be positive whole numbers")
    if short_window >= long_window:
        raise ValueError("short SMA window must be smaller than long SMA window")


def calculate_moving_averages(
    candles: Iterable[AggregatedCandle],
    *,
    short_window: int,
    long_window: int,
) -> MovingAverageResult:
    """Return full-precision SMAs and confirmed signals for completed candles."""
    validate_sma_windows(short_window, long_window)
    source = list(candles)
    short_result = calculate_indicator(
        source,
        indicator_type="sma",
        settings={"window": short_window},
    )
    long_result = calculate_indicator(
        source,
        indicator_type="sma",
        settings={"window": long_window},
    )
    last_side: str | None = None
    points: list[MovingAveragePoint] = []

    for short_point, long_point in zip(short_result.points, long_result.points):
        if not short_point.complete:
            points.append(
                MovingAveragePoint(
                    timestamp=short_point.timestamp,
                    short=None,
                    long=None,
                    comparison="forming",
                    side=last_side,
                    signal=None,
                    complete=False,
                )
            )
            continue

        short_value = short_point.value
        long_value = long_point.value

        comparison = "warmup"
        signal = None
        if short_value is not None and long_value is not None:
            if short_value > long_value:
                comparison = "above"
                current_side = "above"
            elif short_value < long_value:
                comparison = "below"
                current_side = "below"
            else:
                comparison = "equal"
                current_side = last_side

            if current_side is not None:
                if last_side is not None and current_side != last_side:
                    signal = "upward" if current_side == "above" else "downward"
                last_side = current_side

        points.append(
            MovingAveragePoint(
                timestamp=short_point.timestamp,
                short=short_value,
                long=long_value,
                comparison=comparison,
                side=last_side,
                signal=signal,
                complete=True,
            )
        )

    return MovingAverageResult(
        short_window=short_window,
        long_window=long_window,
        points=tuple(points),
    )
