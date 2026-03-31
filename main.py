#!/usr/bin/env python3
"""
TradingView Strategy Auto-Builder
Powered by Claude AI

Automatically generates, backtests, and improves TradingView Pine Script strategies
across multiple timeframes (1m, 5m, 15m, 1h, 1D).
"""

import sys
from pathlib import Path

import click
import yaml
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.generators.strategy_generator import StrategyGenerator
from src.backtesting.evaluator import StrategyEvaluator, BacktestResults
from src.optimization.optimizer import StrategyOptimizer
from src.templates.pine_templates import TEMPLATES, TIMEFRAME_PROFILES

console = Console()

ALL_TIMEFRAMES = ["1m", "5m", "15m", "1h", "1D"]


def load_config(config_path: str = "config/default.yaml") -> dict:
    """Load configuration from YAML file."""
    path = Path(config_path)
    if not path.exists():
        console.print(f"[red]Config file not found: {config_path}[/red]")
        sys.exit(1)
    with open(path) as f:
        return yaml.safe_load(f)


@click.group()
@click.option("--config", "-c", default="config/default.yaml", help="Config file path")
@click.pass_context
def cli(ctx, config):
    """TradingView Strategy Auto-Builder - Powered by Claude AI

    Automatically generate, backtest, and improve TradingView Pine Script
    strategies across multiple timeframes using Claude AI.
    """
    ctx.ensure_object(dict)
    ctx.obj["config"] = load_config(config)


# =========================================================================
# GENERATE
# =========================================================================

@cli.command()
@click.option("--asset", "-a", help="Trading asset (e.g., BTCUSDT, AAPL)")
@click.option("--timeframe", "-t", help="Single timeframe (e.g., 1h, 4h, 1D)")
@click.option(
    "--style",
    "-s",
    type=click.Choice(list(TEMPLATES.keys())),
    help="Strategy style (auto-selected per TF if omitted)",
)
@click.option("--all-timeframes", "-A", is_flag=True, help="Generate for all configured timeframes")
@click.pass_context
def generate(ctx, asset, timeframe, style, all_timeframes):
    """Generate trading strategies using Claude AI.

    Use -A to generate strategies for all timeframes (1m, 5m, 15m, 1h, 1D),
    each with timeframe-appropriate indicators and parameters.
    """
    config = ctx.obj["config"]
    if asset:
        config["strategy"]["asset"] = asset
    if style:
        config["strategy"]["style"] = style

    generator = StrategyGenerator(config)

    if all_timeframes:
        timeframes = config.get("strategy", {}).get("timeframes", ALL_TIMEFRAMES)
        console.print(
            Panel(
                f"[bold]Generating Strategies for ALL Timeframes[/bold]\n"
                f"Asset: {config['strategy']['asset']}\n"
                f"Timeframes: {', '.join(timeframes)}\n"
                "[dim]Each TF gets a tailored strategy with optimized parameters.[/dim]",
                title="Multi-Timeframe Generator",
                border_style="blue",
            )
        )

        for i, tf in enumerate(timeframes, 1):
            tf_profile = config.get("timeframe_profiles", {}).get(tf, {})
            tf_style = tf_profile.get("style", style or "trend_following")
            console.print(
                f"\n[cyan]({i}/{len(timeframes)}) Generating {tf} strategy "
                f"(style: {tf_style})...[/cyan]"
            )
            code, filepath = generator.generate(timeframe=tf)
            console.print(f"[green]Saved: {filepath}[/green] ({len(code.splitlines())} lines)")

        console.print(f"\n[bold green]All {len(timeframes)} strategies generated![/bold green]")
    else:
        tf = timeframe or config["strategy"].get("timeframe", "1h")
        if timeframe:
            config["strategy"]["timeframe"] = timeframe

        tf_profile = config.get("timeframe_profiles", {}).get(tf, {})
        tf_style = tf_profile.get("style", style or config["strategy"].get("style", "trend_following"))

        console.print(
            Panel(
                f"[bold]Generating Strategy[/bold]\n"
                f"Asset: {config['strategy']['asset']}\n"
                f"Timeframe: {tf}\n"
                f"Style: {tf_style}",
                title="Strategy Generator",
            )
        )

        code, filepath = generator.generate(timeframe=tf)

        console.print(f"\n[green]Strategy generated successfully![/green]")
        console.print(f"[cyan]Saved to: {filepath}[/cyan]")
        console.print(f"[dim]Lines of code: {len(code.splitlines())}[/dim]\n")
        console.print(Panel(code, title=f"Generated Pine Script [{tf}]", border_style="green"))

        console.print(
            f"\n[bold]Next steps:[/bold]\n"
            f"1. Copy the Pine Script to TradingView\n"
            f"2. Set chart to {tf} timeframe and open Strategy Tester\n"
            f"3. Run: [cyan]python main.py improve -s {filepath} -t {tf}[/cyan]\n"
            f"4. Or run: [cyan]python main.py optimize -t {tf}[/cyan]"
        )


# =========================================================================
# IMPROVE
# =========================================================================

@cli.command()
@click.option("--strategy", "-s", required=True, help="Path to strategy .pine file")
@click.option("--results", "-r", help="Path to backtest results (JSON or text)")
@click.option("--timeframe", "-t", help="Timeframe this strategy is for")
@click.option("--focus", "-f", default="all", help="Focus: entries, exits, filters, risk_management, all")
@click.pass_context
def improve(ctx, strategy, results, timeframe, focus):
    """Improve an existing strategy based on backtest results."""
    config = ctx.obj["config"]
    config["optimization"]["focus"] = focus
    tf = timeframe or config.get("strategy", {}).get("timeframe", "1h")

    strategy_path = Path(strategy)
    if not strategy_path.exists():
        console.print(f"[red]Strategy file not found: {strategy}[/red]")
        sys.exit(1)

    optimizer = StrategyOptimizer(config)

    if results:
        improved = optimizer.run_single_improvement(strategy, results, timeframe=tf)
    else:
        console.print(f"[cyan]No results file provided. Improving {tf} strategy via code review.[/cyan]")
        strategy_code = strategy_path.read_text()
        improved, filepath = optimizer.generator.improve(
            current_strategy=strategy_code,
            backtest_results={
                "note": "No backtest results provided. Improve based on code review and best practices."
            },
            focus=focus,
            timeframe=tf,
        )
        console.print(f"[green]Improved strategy saved to: {filepath}[/green]")

    console.print(Panel(improved, title=f"Improved Pine Script [{tf}]", border_style="green"))


# =========================================================================
# OPTIMIZE
# =========================================================================

@cli.command()
@click.option("--strategy", "-s", help="Path to starting strategy (generates new if omitted)")
@click.option("--timeframe", "-t", help="Single timeframe to optimize")
@click.option("--iterations", "-n", type=int, help="Max improvement iterations per timeframe")
@click.option("--focus", "-f", default="all", help="Focus: entries, exits, filters, risk_management, all")
@click.option(
    "--source",
    type=click.Choice(["manual", "json"]),
    default="manual",
    help="How to provide backtest results",
)
@click.option("--all-timeframes", "-A", is_flag=True,
              help="Optimize across ALL timeframes (1m, 5m, 15m, 1h, 1D)")
@click.pass_context
def optimize(ctx, strategy, timeframe, iterations, focus, source, all_timeframes):
    """Run the auto-improvement optimization loop.

    Use -A for multi-timeframe mode: generates and optimizes a tailored strategy
    for each timeframe (1m, 5m, 15m, 1h, 1D), using cross-timeframe insights.

    Target: 60% win rate, 1.5 profit factor, 1.0 Sharpe, <20% max drawdown.
    """
    config = ctx.obj["config"]
    if iterations:
        config["optimization"]["max_iterations"] = iterations
    if focus:
        config["optimization"]["focus"] = focus

    optimizer = StrategyOptimizer(config)

    if all_timeframes:
        # Multi-timeframe mode
        final_strategies = optimizer.run_multi_timeframe_loop(results_source=source)
        optimizer.show_comparison()

        console.print(
            Panel(
                f"[bold green]Multi-timeframe optimization complete![/bold green]\n"
                f"Strategies generated for: {', '.join(final_strategies.keys())}\n"
                f"Files saved in: strategies/generated/",
                title="Done",
            )
        )
    else:
        # Single timeframe mode
        tf = timeframe or config.get("strategy", {}).get("timeframe", "1h")

        initial_strategy = None
        if strategy:
            path = Path(strategy)
            if path.exists():
                initial_strategy = path.read_text()
            else:
                console.print(f"[red]Strategy file not found: {strategy}[/red]")
                sys.exit(1)

        final_strategy = optimizer.run_auto_loop(
            initial_strategy=initial_strategy,
            results_source=source,
            timeframe=tf,
        )
        optimizer.show_comparison()
        console.print(
            Panel(final_strategy, title=f"Final Strategy [{tf}]", border_style="bold green")
        )


# =========================================================================
# EVALUATE
# =========================================================================

@cli.command()
@click.option("--results", "-r", required=True, help="Path to backtest results (JSON or text)")
@click.option("--timeframe", "-t", help="Timeframe label for the report")
@click.option("--multi", "-m", is_flag=True, help="Parse multi-timeframe JSON results")
@click.pass_context
def evaluate(ctx, results, timeframe, multi):
    """Evaluate and display backtest results.

    Use -m for multi-timeframe JSON files with results for each TF.
    """
    config = ctx.obj["config"]
    evaluator = StrategyEvaluator(config)

    results_path = Path(results)
    if not results_path.exists():
        console.print(f"[red]Results file not found: {results}[/red]")
        sys.exit(1)

    if multi:
        mtf_results = evaluator.parse_multi_timeframe_json(str(results_path))
        console.print(evaluator.generate_multi_tf_report(mtf_results))
        for tf, result in mtf_results.timeframe_results.items():
            console.print(evaluator.generate_report(result, timeframe=tf))
    else:
        tf = timeframe or ""
        if results_path.suffix == ".json":
            bt_results = evaluator.parse_results_json(str(results_path), timeframe=tf)
        else:
            text = results_path.read_text()
            bt_results = evaluator.parse_tradingview_results(text, timeframe=tf)

        console.print(evaluator.generate_report(bt_results, timeframe=tf))


# =========================================================================
# INFO COMMANDS
# =========================================================================

@cli.command(name="list-styles")
def list_styles():
    """List available strategy styles and timeframe profiles."""
    console.print("\n[bold]Available Strategy Styles:[/bold]\n")
    styles = {
        "trend_following": "EMA crossover + MACD with ATR-based stops. Best for trending markets.",
        "mean_reversion": "Bollinger Bands + RSI for oversold/overbought. Best for ranging markets.",
        "breakout": "Price channel breakout with volume confirmation. Best for consolidation.",
        "scalping": "Fast EMA + RSI + VWAP for quick trades. Best for high-liquidity, low-TF.",
        "swing": "Swing high/low detection with trend filter. Best for multi-day positions.",
    }
    for name, desc in styles.items():
        console.print(f"  [cyan]{name:20s}[/cyan] {desc}")

    console.print("\n[bold]Timeframe Profiles:[/bold]\n")
    table = Table()
    table.add_column("TF", style="bold cyan")
    table.add_column("Default Style")
    table.add_column("Risk %")
    table.add_column("Win Rate Target")
    table.add_column("Notes")

    for tf in ["1m", "5m", "15m", "1h", "1D"]:
        profile = TIMEFRAME_PROFILES.get(tf, {})
        styles = profile.get("recommended_styles", [])
        table.add_row(
            tf,
            styles[0] if styles else "N/A",
            "See config",
            "60%",
            profile.get("entry_count_guidance", "")[:60],
        )

    console.print(table)
    console.print()


@cli.command(name="dashboard")
@click.option("--results", "-r", required=True, help="Path to multi-TF results JSON")
@click.pass_context
def dashboard(ctx, results):
    """Show multi-timeframe performance dashboard."""
    config = ctx.obj["config"]
    evaluator = StrategyEvaluator(config)

    results_path = Path(results)
    if not results_path.exists():
        console.print(f"[red]Results file not found: {results}[/red]")
        sys.exit(1)

    mtf_results = evaluator.parse_multi_timeframe_json(str(results_path))
    console.print(evaluator.generate_multi_tf_report(mtf_results))


if __name__ == "__main__":
    cli()
