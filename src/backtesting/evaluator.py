"""
Strategy Evaluator - Parses TradingView backtest results and evaluates strategy performance.

Since TradingView backtesting runs inside the browser, this module provides:
1. A parser for exported TradingView backtest results
2. A simulated backtest engine for quick local evaluation
3. Performance metrics calculation
"""

import json
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd


@dataclass
class BacktestResults:
    """Container for backtest performance metrics."""
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate: float = 0.0
    profit_factor: float = 0.0
    net_profit: float = 0.0
    net_profit_pct: float = 0.0
    gross_profit: float = 0.0
    gross_loss: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    avg_trade: float = 0.0
    avg_winning_trade: float = 0.0
    avg_losing_trade: float = 0.0
    largest_winning_trade: float = 0.0
    largest_losing_trade: float = 0.0
    avg_bars_in_trade: int = 0
    max_consecutive_wins: int = 0
    max_consecutive_losses: int = 0
    recovery_factor: float = 0.0
    expectancy: float = 0.0
    trade_log: list = field(default_factory=list)

    def to_dict(self) -> dict:
        result = asdict(self)
        result.pop("trade_log", None)
        return result

    def meets_targets(self, targets: dict) -> tuple[bool, list[str]]:
        """Check if results meet target metrics. Returns (pass, list of failures)."""
        failures = []
        if self.win_rate < targets.get("win_rate", 0):
            failures.append(f"Win rate {self.win_rate:.1%} < {targets['win_rate']:.0%}")
        if self.profit_factor < targets.get("profit_factor", 0):
            failures.append(f"Profit factor {self.profit_factor:.2f} < {targets['profit_factor']}")
        if self.sharpe_ratio < targets.get("sharpe_ratio", 0):
            failures.append(f"Sharpe ratio {self.sharpe_ratio:.2f} < {targets['sharpe_ratio']}")
        if self.max_drawdown_pct > targets.get("max_drawdown", 1):
            failures.append(f"Max drawdown {self.max_drawdown_pct:.1%} > {targets['max_drawdown']:.0%}")
        return len(failures) == 0, failures


class StrategyEvaluator:
    """Evaluates trading strategy performance."""

    def __init__(self, config: dict):
        self.config = config
        self.backtest_cfg = config.get("backtest", {})
        self.initial_capital = self.backtest_cfg.get("initial_capital", 10000)

    def parse_tradingview_results(self, results_text: str) -> BacktestResults:
        """Parse results copied from TradingView's Strategy Tester tab."""
        results = BacktestResults()

        patterns = {
            "total_trades": r"Total.*?Trades[:\s]+(\d+)",
            "winning_trades": r"(?:Winning|Profitable).*?Trades[:\s]+(\d+)",
            "losing_trades": r"(?:Losing|Unprofitable).*?Trades[:\s]+(\d+)",
            "win_rate": r"(?:Win\s*Rate|Percent\s*Profitable)[:\s]+([\d.]+)\s*%",
            "profit_factor": r"Profit\s*Factor[:\s]+([\d.]+)",
            "net_profit": r"Net\s*Profit[:\s]+\$?([\d,.-]+)",
            "net_profit_pct": r"Net\s*Profit[:\s]+.*?([\d.]+)\s*%",
            "max_drawdown": r"Max.*?Drawdown[:\s]+\$?([\d,.-]+)",
            "max_drawdown_pct": r"Max.*?Drawdown[:\s]+.*?([\d.]+)\s*%",
            "sharpe_ratio": r"Sharpe\s*Ratio[:\s]+([-\d.]+)",
            "avg_trade": r"Avg\.?\s*Trade[:\s]+\$?([-\d,.]+)",
        }

        for attr, pattern in patterns.items():
            match = re.search(pattern, results_text, re.IGNORECASE)
            if match:
                value = match.group(1).replace(",", "")
                if attr in ("total_trades", "winning_trades", "losing_trades"):
                    setattr(results, attr, int(value))
                elif attr == "win_rate":
                    results.win_rate = float(value) / 100
                elif attr == "max_drawdown_pct":
                    results.max_drawdown_pct = float(value) / 100
                else:
                    setattr(results, attr, float(value))

        if results.total_trades > 0 and results.win_rate == 0 and results.winning_trades > 0:
            results.win_rate = results.winning_trades / results.total_trades

        return results

    def parse_results_json(self, json_path: str) -> BacktestResults:
        """Parse backtest results from a JSON file."""
        with open(json_path) as f:
            data = json.load(f)

        results = BacktestResults()
        for key in vars(results):
            if key in data and key != "trade_log":
                setattr(results, key, data[key])

        return results

    def simulate_from_signals(
        self,
        prices: pd.DataFrame,
        signals: pd.DataFrame,
    ) -> BacktestResults:
        """
        Run a simple backtest simulation from price data and signals.

        prices: DataFrame with columns [open, high, low, close, volume]
        signals: DataFrame with columns [signal] where 1=long, -1=short, 0=flat
        """
        results = BacktestResults()
        capital = self.initial_capital
        position = 0  # 1=long, -1=short, 0=flat
        entry_price = 0.0
        trades = []
        equity_curve = [capital]
        peak_equity = capital
        max_dd = 0.0

        commission_rate = self.backtest_cfg.get("commission", 0.1) / 100

        for i in range(len(prices)):
            signal = signals.iloc[i]["signal"] if i < len(signals) else 0
            current_price = prices.iloc[i]["close"]

            # Close existing position if signal changes
            if position != 0 and signal != position:
                pnl = (current_price - entry_price) * position
                pnl_pct = pnl / entry_price
                commission_cost = abs(current_price * commission_rate) + abs(
                    entry_price * commission_rate
                )
                net_pnl = pnl - commission_cost
                capital += capital * (pnl_pct - commission_rate * 2)

                trades.append(
                    {
                        "entry_price": entry_price,
                        "exit_price": current_price,
                        "direction": "long" if position == 1 else "short",
                        "pnl": net_pnl,
                        "pnl_pct": pnl_pct,
                    }
                )
                position = 0

            # Open new position
            if signal != 0 and position == 0:
                position = signal
                entry_price = current_price

            equity_curve.append(capital)
            peak_equity = max(peak_equity, capital)
            drawdown = (peak_equity - capital) / peak_equity if peak_equity > 0 else 0
            max_dd = max(max_dd, drawdown)

        # Calculate metrics
        results.total_trades = len(trades)
        if trades:
            winning = [t for t in trades if t["pnl"] > 0]
            losing = [t for t in trades if t["pnl"] <= 0]
            results.winning_trades = len(winning)
            results.losing_trades = len(losing)
            results.win_rate = len(winning) / len(trades) if trades else 0

            results.gross_profit = sum(t["pnl"] for t in winning)
            results.gross_loss = abs(sum(t["pnl"] for t in losing))
            results.profit_factor = (
                results.gross_profit / results.gross_loss
                if results.gross_loss > 0
                else float("inf")
            )

            results.net_profit = capital - self.initial_capital
            results.net_profit_pct = results.net_profit / self.initial_capital
            results.max_drawdown_pct = max_dd

            pnl_series = [t["pnl_pct"] for t in trades]
            if len(pnl_series) > 1:
                avg_return = np.mean(pnl_series)
                std_return = np.std(pnl_series)
                results.sharpe_ratio = (
                    avg_return / std_return * np.sqrt(252)
                    if std_return > 0
                    else 0
                )
                downside = [r for r in pnl_series if r < 0]
                downside_std = np.std(downside) if downside else 0
                results.sortino_ratio = (
                    avg_return / downside_std * np.sqrt(252)
                    if downside_std > 0
                    else 0
                )

            results.avg_trade = np.mean([t["pnl"] for t in trades])
            if winning:
                results.avg_winning_trade = np.mean([t["pnl"] for t in winning])
                results.largest_winning_trade = max(t["pnl"] for t in winning)
            if losing:
                results.avg_losing_trade = np.mean([t["pnl"] for t in losing])
                results.largest_losing_trade = min(t["pnl"] for t in losing)

            results.recovery_factor = (
                results.net_profit / results.max_drawdown_pct
                if results.max_drawdown_pct > 0
                else 0
            )
            results.expectancy = (
                results.win_rate * results.avg_winning_trade
                - (1 - results.win_rate) * abs(results.avg_losing_trade)
                if results.avg_losing_trade != 0
                else 0
            )

            results.trade_log = trades

        return results

    def generate_report(self, results: BacktestResults) -> str:
        """Generate a formatted performance report."""
        targets = self.config.get("optimization", {}).get("targets", {})
        passed, failures = results.meets_targets(targets)

        report = f"""
{'='*60}
  STRATEGY PERFORMANCE REPORT
{'='*60}

  TRADE STATISTICS
  ----------------
  Total Trades:       {results.total_trades}
  Winning Trades:     {results.winning_trades}
  Losing Trades:      {results.losing_trades}
  Win Rate:           {results.win_rate:.1%}

  PROFITABILITY
  -------------
  Net Profit:         ${results.net_profit:,.2f} ({results.net_profit_pct:.1%})
  Gross Profit:       ${results.gross_profit:,.2f}
  Gross Loss:         ${results.gross_loss:,.2f}
  Profit Factor:      {results.profit_factor:.2f}
  Avg Trade:          ${results.avg_trade:,.2f}

  RISK METRICS
  ------------
  Max Drawdown:       {results.max_drawdown_pct:.1%}
  Sharpe Ratio:       {results.sharpe_ratio:.2f}
  Sortino Ratio:      {results.sortino_ratio:.2f}
  Recovery Factor:    {results.recovery_factor:.2f}
  Expectancy:         ${results.expectancy:,.2f}

  TRADE DETAILS
  -------------
  Avg Winner:         ${results.avg_winning_trade:,.2f}
  Avg Loser:          ${results.avg_losing_trade:,.2f}
  Largest Winner:     ${results.largest_winning_trade:,.2f}
  Largest Loser:      ${results.largest_losing_trade:,.2f}

  TARGET ASSESSMENT
  -----------------
  Status: {"PASSED" if passed else "NEEDS IMPROVEMENT"}
"""
        if failures:
            for f in failures:
                report += f"  - {f}\n"

        report += f"\n{'='*60}\n"
        return report
