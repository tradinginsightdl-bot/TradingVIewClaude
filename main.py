#!/usr/bin/env python3
"""
TradingView Strategy Auto-Builder
Powered by Claude AI

Automatically generates, backtests, and improves TradingView Pine Script strategies.
"""

import sys
from pathlib import Path

import click
import yaml
from rich.console import Console
from rich.panel import Panel

from src.generators.strategy_generator import StrategyGenerator
from src.backtesting.evaluator import StrategyEvaluator, BacktestResults
from src.optimization.optimizer import StrategyOptimizer
from src.templates.pine_templates import TEMPLATES

console = Console()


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
    """TradingView Strategy Auto-Builder - Powered by Claude AI"""
    ctx.ensure_object(dict)
    ctx.obj["config"] = load_config(config)


@cli.command()
@click.option("--asset", "-a", help="Trading asset (e.g., BTCUSDT, AAPL)")
@click.option("--timeframe", "-t", help="Timeframe (e.g., 1h, 4h, 1D)")
@click.option(
    "--style",
    "-s",
    type=click.Choice(list(TEMPLATES.keys())),
    help="Strategy style",
)
@click.pass_context
def generate(ctx, asset, timeframe, style):
    """Generate a new trading strategy using Claude AI."""
    config = ctx.obj["config"]
    if asset:
        config["strategy"]["asset"] = asset
    if timeframe:
        config["strategy"]["timeframe"] = timeframe
    if style:
        config["strategy"]["style"] = style

    console.print(
        Panel(
            f"[bold]Generating Strategy[/bold]\n"
            f"Asset: {config['strategy']['asset']}\n"
            f"Timeframe: {config['strategy']['timeframe']}\n"
            f"Style: {config['strategy']['style']}",
            title="Strategy Generator",
        )
    )

    generator = StrategyGenerator(config)
    code, filepath = generator.generate()

    console.print(f"\n[green]Strategy generated successfully![/green]")
    console.print(f"[cyan]Saved to: {filepath}[/cyan]")
    console.print(f"[dim]Lines of code: {len(code.splitlines())}[/dim]\n")

    console.print(Panel(code, title="Generated Pine Script", border_style="green"))

    console.print(
        "\n[bold]Next steps:[/bold]\n"
        "1. Copy the Pine Script to TradingView\n"
        "2. Add it to a chart and open Strategy Tester\n"
        "3. Run: [cyan]python main.py improve --strategy {filepath}[/cyan] to improve it\n"
        "4. Or run: [cyan]python main.py optimize[/cyan] for auto-improvement loop"
    )


@cli.command()
@click.option("--strategy", "-s", required=True, help="Path to strategy .pine file")
@click.option("--results", "-r", help="Path to backtest results (JSON or text)")
@click.option("--focus", "-f", default="all", help="Improvement focus area")
@click.pass_context
def improve(ctx, strategy, results, focus):
    """Improve an existing strategy based on backtest results."""
    config = ctx.obj["config"]
    config["optimization"]["focus"] = focus

    strategy_path = Path(strategy)
    if not strategy_path.exists():
        console.print(f"[red]Strategy file not found: {strategy}[/red]")
        sys.exit(1)

    optimizer = StrategyOptimizer(config)

    if results:
        improved = optimizer.run_single_improvement(strategy, results)
    else:
        console.print("[cyan]No results file provided. Starting interactive mode.[/cyan]")
        strategy_code = strategy_path.read_text()
        improved, filepath = optimizer.generator.improve(
            current_strategy=strategy_code,
            backtest_results={
                "note": "No backtest results provided. Please improve based on code review and best practices."
            },
            focus=focus,
        )
        console.print(f"[green]Improved strategy saved to: {filepath}[/green]")

    console.print(Panel(improved, title="Improved Pine Script", border_style="green"))


@cli.command()
@click.option("--strategy", "-s", help="Path to starting strategy (generates new if omitted)")
@click.option("--iterations", "-n", type=int, help="Max improvement iterations")
@click.option("--focus", "-f", default="all", help="Improvement focus area")
@click.option(
    "--source",
    type=click.Choice(["manual", "json"]),
    default="manual",
    help="How to provide backtest results",
)
@click.pass_context
def optimize(ctx, strategy, iterations, focus, source):
    """Run the auto-improvement optimization loop."""
    config = ctx.obj["config"]
    if iterations:
        config["optimization"]["max_iterations"] = iterations
    if focus:
        config["optimization"]["focus"] = focus

    initial_strategy = None
    if strategy:
        path = Path(strategy)
        if path.exists():
            initial_strategy = path.read_text()
        else:
            console.print(f"[red]Strategy file not found: {strategy}[/red]")
            sys.exit(1)

    optimizer = StrategyOptimizer(config)
    final_strategy = optimizer.run_auto_loop(
        initial_strategy=initial_strategy,
        results_source=source,
    )
    optimizer.show_comparison()

    console.print(
        Panel(final_strategy, title="Final Strategy", border_style="bold green")
    )


@cli.command()
@click.option("--results", "-r", required=True, help="Path to backtest results")
@click.pass_context
def evaluate(ctx, results):
    """Evaluate and display backtest results."""
    config = ctx.obj["config"]
    evaluator = StrategyEvaluator(config)

    results_path = Path(results)
    if not results_path.exists():
        console.print(f"[red]Results file not found: {results}[/red]")
        sys.exit(1)

    if results_path.suffix == ".json":
        bt_results = evaluator.parse_results_json(str(results_path))
    else:
        text = results_path.read_text()
        bt_results = evaluator.parse_tradingview_results(text)

    report = evaluator.generate_report(bt_results)
    console.print(report)


@cli.command(name="list-styles")
def list_styles():
    """List available strategy styles/templates."""
    console.print("\n[bold]Available Strategy Styles:[/bold]\n")
    styles = {
        "trend_following": "EMA crossover + MACD with ATR-based stops. Best for trending markets.",
        "mean_reversion": "Bollinger Bands + RSI for oversold/overbought entries. Best for ranging markets.",
        "breakout": "Price channel breakout with volume confirmation. Best for consolidation breakouts.",
        "scalping": "Fast EMA + RSI + VWAP for quick trades. Best for high-liquidity, low-timeframe.",
        "swing": "Swing high/low detection with trend filter. Best for multi-day positions.",
    }
    for name, desc in styles.items():
        console.print(f"  [cyan]{name:20s}[/cyan] {desc}")
    console.print()


if __name__ == "__main__":
    cli()
