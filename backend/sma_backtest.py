"""Deterministic, read-only historical SMA crossover backtesting."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Iterable

from market_candles import parse_utc
from market_indicators import MovingAveragePoint, calculate_moving_averages, validate_sma_windows
from market_replay import ReplaySelection, ReplayService
from market_timeframes import AggregatedCandle, TIMEFRAME_MINUTES


CENT = Decimal("0.01")


def _money(value: Decimal | str | int | float) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def _number(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


@dataclass(frozen=True)
class BacktestSettings:
    symbol: str
    timeframe: str
    start: str
    end: str
    short_window: int
    long_window: int
    starting_cash: Decimal
    order_size: int


class SmaBacktestEngine:
    """Apply completed-candle signals and fill them at the next candle open."""

    def __init__(self, settings: BacktestSettings):
        self.settings = settings
        self.cash = settings.starting_cash
        self.shares = 0
        self.average_cost: Decimal | None = None
        self.realized = Decimal("0.00")
        self.pending: dict[str, Any] | None = None
        self.trades: list[dict[str, Any]] = []
        self.signal_events: list[dict[str, Any]] = []
        self.equity_curve: list[dict[str, Any]] = []
        self.completed_candles = 0
        self.last_close: Decimal | None = None
        self.last_timestamp: str | None = None
        self.peak_equity = settings.starting_cash
        self.max_drawdown_pct = Decimal("0")
        self.wins = 0
        self.losses = 0
        self.round_trips = 0

    def _fill_pending(self, candle: dict[str, Any]) -> None:
        if self.pending is None:
            return
        price = _money(candle["open"])
        fill_time = str(candle["timestamp"])
        pending = self.pending
        self.pending = None

        if pending["side"] == "buy":
            quantity = self.settings.order_size
            value = _money(price * quantity)
            if value > self.cash:
                pending["outcome"] = "rejected_insufficient_cash"
                pending["detail"] = (
                    f"Next-open cost ${value:,.2f} exceeded available cash ${self.cash:,.2f}."
                )
                pending["event"]["outcome"] = pending["outcome"]
                pending["event"]["detail"] = pending["detail"]
                return
            self.cash = _money(self.cash - value)
            self.shares = quantity
            self.average_cost = price
            realized_delta = Decimal("0.00")
        else:
            quantity = self.shares
            if quantity <= 0 or self.average_cost is None:
                pending["outcome"] = "skipped_no_position"
                pending["detail"] = "The account was flat at the next candle open."
                pending["event"]["outcome"] = pending["outcome"]
                pending["event"]["detail"] = pending["detail"]
                return
            value = _money(price * quantity)
            realized_delta = _money((price - self.average_cost) * quantity)
            self.cash = _money(self.cash + value)
            self.realized = _money(self.realized + realized_delta)
            self.shares = 0
            self.average_cost = None
            self.round_trips += 1
            if realized_delta > 0:
                self.wins += 1
            elif realized_delta < 0:
                self.losses += 1

        pending["outcome"] = "filled"
        pending["fill_time"] = fill_time
        pending["event"]["outcome"] = "filled"
        pending["event"]["detail"] = (
            f"Filled {pending['side']} at the next completed candle open, ${price:,.2f}."
        )
        self.trades.append(
            {
                "number": len(self.trades) + 1,
                "side": pending["side"],
                "signal": pending["signal"],
                "signal_time": pending["signal_time"],
                "fill_time": fill_time,
                "price": _number(price),
                "quantity": quantity,
                "value": _number(value),
                "cash_after": _number(self.cash),
                "shares_after": self.shares,
                "realized_pnl": _number(realized_delta),
                "cumulative_realized_pnl": _number(self.realized),
            }
        )

    def _record_signal(self, point: MovingAveragePoint) -> None:
        if point.signal is None:
            return
        event = {
            "timestamp": point.timestamp,
            "signal": point.signal,
            "short_sma": point.short,
            "long_sma": point.long,
            "outcome": "ignored",
            "detail": "",
        }
        if point.signal == "upward" and self.shares == 0 and self.pending is None:
            event["outcome"] = "pending_next_open"
            event["detail"] = "A simulated buy will use the next completed candle's open."
            self.pending = {
                "side": "buy",
                "signal": point.signal,
                "signal_time": point.timestamp,
                "event": event,
            }
        elif point.signal == "downward" and self.shares > 0 and self.pending is None:
            event["outcome"] = "pending_next_open"
            event["detail"] = "The full simulated position will close at the next completed candle's open."
            self.pending = {
                "side": "sell",
                "signal": point.signal,
                "signal_time": point.timestamp,
                "event": event,
            }
        elif point.signal == "upward":
            event["outcome"] = "ignored_already_long"
            event["detail"] = "The long-only account already held a position."
        else:
            event["outcome"] = "ignored_flat"
            event["detail"] = "A downward signal cannot close a flat long-only account."
        self.signal_events.append(event)

    def process(self, candle: dict[str, Any], point: MovingAveragePoint) -> None:
        """Process one newly completed candle exactly once."""
        timestamp = str(candle["timestamp"])
        if self.last_timestamp is not None and timestamp <= self.last_timestamp:
            return
        self._fill_pending(candle)
        self.completed_candles += 1
        self.last_timestamp = timestamp
        self.last_close = _money(candle["close"])
        self._record_signal(point)

        market_value = _money(self.last_close * self.shares)
        equity = _money(self.cash + market_value)
        self.peak_equity = max(self.peak_equity, equity)
        drawdown_pct = (
            Decimal("0")
            if self.peak_equity == 0
            else ((self.peak_equity - equity) / self.peak_equity * 100)
        )
        self.max_drawdown_pct = max(self.max_drawdown_pct, drawdown_pct)
        unrealized = (
            _money((self.last_close - self.average_cost) * self.shares)
            if self.shares and self.average_cost is not None
            else Decimal("0.00")
        )
        self.equity_curve.append(
            {
                "timestamp": timestamp,
                "close": _number(self.last_close),
                "cash": _number(self.cash),
                "shares": self.shares,
                "equity": _number(equity),
                "realized_pnl": _number(self.realized),
                "unrealized_pnl": _number(unrealized),
                "drawdown_pct": float(drawdown_pct.quantize(Decimal("0.0001"))),
                "signal": point.signal,
            }
        )

    def result(self, *, observation_count: int) -> dict[str, Any]:
        if self.completed_candles == 0 or self.last_close is None:
            raise ValueError("the selected range produced no completed candles")
        market_value = _money(self.last_close * self.shares)
        ending_equity = _money(self.cash + market_value)
        unrealized = (
            _money((self.last_close - self.average_cost) * self.shares)
            if self.shares and self.average_cost is not None
            else Decimal("0.00")
        )
        net_profit = _money(ending_equity - self.settings.starting_cash)
        total_return = net_profit / self.settings.starting_cash * 100
        round_trips = self.round_trips
        pending_signal = None
        if self.pending is not None:
            pending_signal = {
                "signal": self.pending["signal"],
                "signal_time": self.pending["signal_time"],
                "reason": "No later completed candle was available for a next-open fill.",
            }

        return {
            "strategy": "Long-only SMA crossover",
            "symbol": self.settings.symbol,
            "timeframe": self.settings.timeframe,
            "range": {"start": self.settings.start, "end": self.settings.end},
            "parameters": {
                "short_window": self.settings.short_window,
                "long_window": self.settings.long_window,
                "starting_cash": _number(self.settings.starting_cash),
                "order_size": self.settings.order_size,
            },
            "data": {
                "source": "SQLite recorded observations in original receipt order",
                "observation_count": observation_count,
                "completed_candle_count": self.completed_candles,
                "last_completed_candle": self.last_timestamp,
                "last_close": _number(self.last_close),
            },
            "performance": {
                "starting_cash": _number(self.settings.starting_cash),
                "ending_cash": _number(self.cash),
                "ending_shares": self.shares,
                "ending_market_value": _number(market_value),
                "ending_equity": _number(ending_equity),
                "net_profit": _number(net_profit),
                "total_return_pct": float(total_return.quantize(Decimal("0.0001"))),
                "realized_pnl": _number(self.realized),
                "unrealized_pnl": _number(unrealized),
                "max_drawdown_pct": float(self.max_drawdown_pct.quantize(Decimal("0.0001"))),
                "trade_count": len(self.trades),
                "completed_round_trips": round_trips,
                "winning_round_trips": self.wins,
                "losing_round_trips": self.losses,
                "win_rate_pct": (
                    float((Decimal(self.wins) / round_trips * 100).quantize(Decimal("0.01")))
                    if round_trips
                    else None
                ),
            },
            "trades": self.trades,
            "signals": self.signal_events,
            "equity_curve": self.equity_curve,
            "pending_signal": pending_signal,
            "assumptions": [
                "Only completed candles can create an SMA crossover signal.",
                "A signal is decided at its candle close and fills at the next completed candle's open.",
                "The strategy is long-only: upward buys the configured whole-share quantity; downward closes the full position.",
                "Fees, slippage, spread, taxes, dividends, and interest are zero.",
                "Orders that exceed available cash are rejected; fractional shares and short positions are not allowed.",
                "Late revisions are applied only when received and never cause a retroactive trade.",
            ],
            "interpretation": {
                "establishes": (
                    "This run shows how the stated SMA rules and execution assumptions would have changed "
                    "one simulated account over the selected recorded observations."
                ),
                "uncertain": (
                    "It does not establish future profitability. Results remain sensitive to the selected period, "
                    "SMA windows, missing observations, execution assumptions, and omitted trading costs."
                ),
            },
        }


def _settings(
    *,
    symbol: str,
    timeframe: str,
    start: str,
    end: str,
    short_window: int,
    long_window: int,
    starting_cash: Decimal | str | int | float,
    order_size: int,
) -> BacktestSettings:
    normalized_symbol = str(symbol or "").strip().upper()
    if not normalized_symbol:
        raise ValueError("symbol is required")
    if timeframe not in TIMEFRAME_MINUTES:
        raise ValueError("unsupported timeframe")
    start_time = parse_utc(start)
    end_time = parse_utc(end)
    if start_time > end_time:
        raise ValueError("backtest start must not follow end")
    validate_sma_windows(short_window, long_window)
    if isinstance(order_size, bool) or not isinstance(order_size, int) or order_size <= 0:
        raise ValueError("order size must be a positive whole number")
    normalized_cash = _money(starting_cash)
    if normalized_cash <= 0:
        raise ValueError("starting cash must be greater than zero")
    return BacktestSettings(
        symbol=normalized_symbol,
        timeframe=timeframe,
        start=start_time.isoformat().replace("+00:00", "Z"),
        end=end_time.isoformat().replace("+00:00", "Z"),
        short_window=short_window,
        long_window=long_window,
        starting_cash=normalized_cash,
        order_size=order_size,
    )


def simulate_sma_strategy(
    candles: Iterable[AggregatedCandle],
    *,
    symbol: str,
    timeframe: str,
    short_window: int,
    long_window: int,
    starting_cash: Decimal | str | int | float,
    order_size: int,
) -> dict[str, Any]:
    """Run the same strategy over an already ordered completed-candle fixture."""
    source = list(candles)
    if not source:
        raise ValueError("at least one candle is required")
    settings = _settings(
        symbol=symbol,
        timeframe=timeframe,
        start=str(source[0].candle["timestamp"]),
        end=str(source[-1].candle["timestamp"]),
        short_window=short_window,
        long_window=long_window,
        starting_cash=starting_cash,
        order_size=order_size,
    )
    engine = SmaBacktestEngine(settings)
    averages = calculate_moving_averages(
        source,
        short_window=short_window,
        long_window=long_window,
    )
    for candle, point in zip(source, averages.points):
        if candle.complete:
            engine.process(candle.candle, point)
    return engine.result(observation_count=len(source))


async def run_historical_sma_backtest(
    database_path: str | Path,
    *,
    symbol: str,
    timeframe: str,
    start: str,
    end: str,
    short_window: int = 5,
    long_window: int = 20,
    starting_cash: Decimal | str | int | float = 1000,
    order_size: int = 1,
) -> dict[str, Any]:
    """Replay stored observations incrementally and return an isolated result."""
    settings = _settings(
        symbol=symbol,
        timeframe=timeframe,
        start=start,
        end=end,
        short_window=short_window,
        long_window=long_window,
        starting_cash=starting_cash,
        order_size=order_size,
    )
    selection = ReplaySelection(
        symbol=settings.symbol,
        start=parse_utc(settings.start),
        end=parse_utc(settings.end),
        timeframe=settings.timeframe,
        speed=1_000_000_000,
        short_window=settings.short_window,
        long_window=settings.long_window,
    )
    engine = SmaBacktestEngine(settings)
    processed_timestamps: set[str] = set()
    observation_count = 0
    async for message in ReplayService(database_path).messages(selection):
        if message.get("type") != "replay_update":
            continue
        observation_count += 1
        completed = message.get("completed_candle")
        if not completed:
            continue
        timestamp = str(completed["timestamp"])
        if timestamp in processed_timestamps:
            continue
        point_payload = next(
            (
                point
                for point in message.get("moving_averages", {}).get("points", [])
                if point.get("timestamp") == timestamp and point.get("complete")
            ),
            None,
        )
        if point_payload is None:
            continue
        processed_timestamps.add(timestamp)
        engine.process(
            completed,
            MovingAveragePoint(
                timestamp=timestamp,
                short=point_payload.get("short"),
                long=point_payload.get("long"),
                comparison=str(point_payload.get("comparison", "warmup")),
                side=point_payload.get("side"),
                signal=point_payload.get("signal"),
                complete=True,
            ),
        )
    return engine.result(observation_count=observation_count)
