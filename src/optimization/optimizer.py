"""
Strategy Optimizer - Automated improvement loop that uses Claude to iteratively
refine strategies based on backtest feedback. Supports multi-timeframe optimization.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from src.backtesting.evaluator import (
    BacktestResults,
    MultiTimeframeResults,
    StrategyEvaluator,
)
from src.generators.strategy_generator import StrategyGenerator, _build_config_for_timeframe

console = Console()


class StrategyOptimizer:
    """
    Runs an automated optimization loop:
    1. Generate/load a strategy
    2. Evaluate it (via TradingView results or local simulation)
    3. Send results to Claude for improvement
    4. Repeat until targets are met or max iterations reached

    Supports both single-timeframe and multi-timeframe modes.
    """

    def __init__(self, config: dict):
        self.config = config
        self.generator = StrategyGenerator(config)
        self.evaluator = StrategyEvaluator(config)
        self.opt_cfg = config.get("optimization", {})
        self.max_iterations = self.opt_cfg.get("max_iterations", 10)
        self.targets = self.opt_cfg.get("targets", {})
        self.focus = self.opt_cfg.get("focus", "all")
        self.history: list[dict] = []
        self.output_dir = Path("strategies/generated")

    # =========================================================================
    # SINGLE TIMEFRAME
    # =========================================================================

    def run_auto_loop(
        self,
        initial_strategy: Optional[str] = None,
        results_source: str = "manual",
        timeframe: str = None,
    ) -> str:
        """
        Run the full auto-improvement loop for a single timeframe.

        Args:
            initial_strategy: Starting Pine Script code (generates new if None)
            results_source: How to get backtest results ("manual" or "json")
            timeframe: Override timeframe from config
        """
        tf = timeframe or self.config.get("strategy", {}).get("timeframe", "1h")
        tf_config = _build_config_for_timeframe(self.config, tf)
        tf_targets = tf_config.get("optimization", {}).get("targets", self.targets)

        console.print(
            Panel(
                f"[bold green]TradingView Strategy Auto-Builder[/bold green]\n"
                f"Timeframe: [cyan]{tf}[/cyan] | Max iterations: {self.max_iterations} | Focus: {self.focus}\n"
                f"Targets: WR>{tf_targets.get('win_rate', 0):.0%} | "
                f"PF>{tf_targets.get('profit_factor', 0)} | "
                f"Sharpe>{tf_targets.get('sharpe_ratio', 0)} | "
                f"MaxDD<{tf_targets.get('max_drawdown', 1):.0%}",
                title=f"Optimization Loop [{tf}]",
            )
        )

        # Step 1: Get initial strategy
        if initial_strategy:
            current_strategy = initial_strategy
            console.print(f"[cyan]Using provided strategy as starting point for {tf}.[/cyan]")
        else:
            console.print(f"[cyan]Generating initial {tf} strategy with Claude AI...[/cyan]")
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                task = progress.add_task(f"Calling Claude API for {tf}...", total=None)
                current_strategy, filepath = self.generator.generate(timeframe=tf)
                progress.update(task, completed=True)
            console.print(f"[green]Initial {tf} strategy saved to: {filepath}[/green]")
            console.print(f"[dim]Lines of code: {len(current_strategy.splitlines())}[/dim]")

        # Step 2: Optimization loop
        for iteration in range(1, self.max_iterations + 1):
            console.print(
                f"\n[bold yellow]--- [{tf}] Iteration {iteration}/{self.max_iterations} ---[/bold yellow]"
            )

            results = self._get_backtest_results(results_source, iteration, tf)
            if results is None:
                console.print("[red]No results provided. Stopping optimization.[/red]")
                break

            report = self.evaluator.generate_report(results, timeframe=tf)
            console.print(report)

            passed, failures = results.meets_targets(tf_targets)
            if passed:
                console.print(
                    Panel(
                        f"[bold green]ALL TARGETS MET FOR {tf}![/bold green]\n"
                        f"Score: {results.score():.1f}/100\n"
                        f"Optimization complete after {iteration} iteration(s).",
                        title="Success",
                    )
                )
                self._save_iteration(iteration, current_strategy, results, "PASSED", tf)
                break

            console.print(
                f"[yellow]Targets not yet met ({len(failures)} failures). Improving...[/yellow]"
            )
            for f in failures:
                console.print(f"  [red]x[/red] {f}")

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                task = progress.add_task(
                    f"Claude is improving the {tf} strategy (iter {iteration})...",
                    total=None,
                )
                current_strategy, filepath = self.generator.improve(
                    current_strategy=current_strategy,
                    backtest_results=results.to_dict(),
                    focus=self.focus,
                    timeframe=tf,
                )
                progress.update(task, completed=True)

            console.print(f"[green]Improved strategy saved to: {filepath}[/green]")
            self._save_iteration(iteration, current_strategy, results, "IMPROVING", tf)

        else:
            console.print(
                Panel(
                    f"[yellow]Max iterations ({self.max_iterations}) reached for {tf}.[/yellow]\n"
                    "Consider adjusting targets or running more iterations.",
                    title="Optimization Paused",
                )
            )

        self._save_history()
        return current_strategy

    # =========================================================================
    # MULTI-TIMEFRAME
    # =========================================================================

    def run_multi_timeframe_loop(
        self,
        results_source: str = "manual",
    ) -> dict[str, str]:
        """
        Run optimization across all configured timeframes.

        For each timeframe:
        1. Generate a tailored strategy
        2. Run the optimization loop
        3. Track results across all TFs
        4. Use cross-TF insights to inform improvements

        Returns dict of {timeframe: final_strategy_code}
        """
        timeframes = self.config.get("strategy", {}).get(
            "timeframes", ["1m", "5m", "15m", "1h", "1D"]
        )

        console.print(
            Panel(
                "[bold green]MULTI-TIMEFRAME STRATEGY OPTIMIZER[/bold green]\n\n"
                f"Timeframes: [cyan]{', '.join(timeframes)}[/cyan]\n"
                f"Max iterations per TF: {self.max_iterations}\n"
                f"Focus: {self.focus}\n\n"
                "[dim]Each timeframe gets a tailored strategy with optimized parameters.[/dim]",
                title="Multi-Timeframe Mode",
                border_style="bold blue",
            )
        )

        final_strategies = {}
        mtf_results = MultiTimeframeResults()
        cross_tf_metrics = {}  # tf -> latest metrics dict for cross-TF sharing

        for tf_idx, tf in enumerate(timeframes, 1):
            console.print(
                f"\n\n{'='*60}\n"
                f"  TIMEFRAME {tf_idx}/{len(timeframes)}: [bold cyan]{tf}[/bold cyan]\n"
                f"{'='*60}"
            )

            tf_config = _build_config_for_timeframe(self.config, tf)
            tf_targets = tf_config.get("optimization", {}).get("targets", self.targets)
            tf_profile_notes = self.config.get("timeframe_profiles", {}).get(tf, {}).get("notes", "")

            if tf_profile_notes:
                console.print(f"[dim]Strategy: {tf_profile_notes}[/dim]")

            console.print(
                f"[dim]Targets: WR>{tf_targets.get('win_rate', 0):.0%} | "
                f"PF>{tf_targets.get('profit_factor', 0)} | "
                f"Sharpe>{tf_targets.get('sharpe_ratio', 0)} | "
                f"MaxDD<{tf_targets.get('max_drawdown', 1):.0%}[/dim]"
            )

            # Generate initial strategy for this TF
            console.print(f"\n[cyan]Generating initial {tf} strategy...[/cyan]")
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                task = progress.add_task(f"Claude AI generating {tf} strategy...", total=None)
                current_strategy, filepath = self.generator.generate(timeframe=tf)
                progress.update(task, completed=True)

            console.print(f"[green]Strategy saved: {filepath}[/green]")

            # Optimization loop for this TF
            for iteration in range(1, self.max_iterations + 1):
                console.print(
                    f"\n[bold yellow]--- [{tf}] Iteration {iteration}/{self.max_iterations} ---[/bold yellow]"
                )

                results = self._get_backtest_results(results_source, iteration, tf)
                if results is None:
                    console.print(f"[red]No results for {tf}. Skipping to next TF.[/red]")
                    break

                report = self.evaluator.generate_report(results, timeframe=tf)
                console.print(report)

                # Update cross-TF metrics
                cross_tf_metrics[tf] = results.to_dict()
                mtf_results.add_result(tf, results)

                passed, failures = results.meets_targets(tf_targets)
                if passed:
                    console.print(
                        Panel(
                            f"[bold green]TARGETS MET FOR {tf}![/bold green]\n"
                            f"Score: {results.score():.1f}/100 | "
                            f"Completed in {iteration} iteration(s).",
                            title=f"{tf} Complete",
                        )
                    )
                    self._save_iteration(iteration, current_strategy, results, "PASSED", tf)
                    break

                console.print(
                    f"[yellow]{len(failures)} target(s) not met. Improving with cross-TF insights...[/yellow]"
                )
                for f in failures:
                    console.print(f"  [red]x[/red] {f}")

                # Improve with cross-timeframe context
                with Progress(
                    SpinnerColumn(),
                    TextColumn("[progress.description]{task.description}"),
                    console=console,
                ) as progress:
                    task = progress.add_task(
                        f"Claude improving {tf} strategy (iter {iteration})...",
                        total=None,
                    )
                    current_strategy, filepath = self.generator.improve(
                        current_strategy=current_strategy,
                        backtest_results=results.to_dict(),
                        focus=self.focus,
                        timeframe=tf,
                        cross_tf_results=cross_tf_metrics if len(cross_tf_metrics) > 1 else None,
                    )
                    progress.update(task, completed=True)

                console.print(f"[green]Improved: {filepath}[/green]")
                self._save_iteration(iteration, current_strategy, results, "IMPROVING", tf)
            else:
                console.print(
                    f"[yellow]Max iterations reached for {tf}. Moving to next timeframe.[/yellow]"
                )

            final_strategies[tf] = current_strategy

        # Final summary
        console.print("\n\n")
        console.print(self.evaluator.generate_multi_tf_report(mtf_results))

        self._save_history()
        self._save_multi_tf_summary(final_strategies, mtf_results)
        return final_strategies

    def run_single_improvement(
        self, strategy_path: str, results_path: str, timeframe: str = None
    ) -> str:
        """Run a single improvement iteration from files."""
        strategy_code = Path(strategy_path).read_text()
        tf = timeframe or self.config.get("strategy", {}).get("timeframe", "1h")

        if results_path.endswith(".json"):
            results = self.evaluator.parse_results_json(results_path, timeframe=tf)
        else:
            results_text = Path(results_path).read_text()
            results = self.evaluator.parse_tradingview_results(results_text, timeframe=tf)

        console.print(f"[cyan]Current strategy performance on {tf}:[/cyan]")
        console.print(self.evaluator.generate_report(results, timeframe=tf))

        console.print(f"[cyan]Improving {tf} strategy with Claude AI...[/cyan]")
        improved_code, filepath = self.generator.improve(
            current_strategy=strategy_code,
            backtest_results=results.to_dict(),
            focus=self.focus,
            timeframe=tf,
        )

        console.print(f"[green]Improved strategy saved to: {filepath}[/green]")
        return improved_code

    # =========================================================================
    # INTERNALS
    # =========================================================================

    def _get_backtest_results(
        self, source: str, iteration: int, timeframe: str = ""
    ) -> Optional[BacktestResults]:
        """Get backtest results from the specified source."""
        if source == "manual":
            return self._get_manual_results(timeframe)
        elif source == "json":
            return self._get_json_results(iteration, timeframe)
        else:
            console.print(f"[red]Unknown results source: {source}[/red]")
            return None

    def _get_manual_results(self, timeframe: str = "") -> Optional[BacktestResults]:
        """Prompt user to paste TradingView results."""
        tf_label = f" [{timeframe}]" if timeframe else ""
        console.print(
            Panel(
                f"[bold]Paste Backtest Results{tf_label}[/bold]\n\n"
                "1. Copy the generated Pine Script to TradingView\n"
                f"2. Set chart to [cyan]{timeframe}[/cyan] timeframe\n"
                "3. Open the Strategy Tester tab\n"
                "4. Copy the performance summary\n"
                "5. Paste below (press Enter twice to finish, or 'skip' to skip)\n\n"
                "[dim]Or type a JSON file path for structured results.[/dim]",
                title=f"Input Results{tf_label}",
            )
        )

        lines = []
        try:
            while True:
                line = input()
                if line.strip().lower() == "skip":
                    return None
                if line == "" and lines and lines[-1] == "":
                    break
                lines.append(line)
        except EOFError:
            pass

        text = "\n".join(lines).strip()
        if not text:
            return None

        if text.endswith(".json"):
            return self.evaluator.parse_results_json(text, timeframe=timeframe)

        return self.evaluator.parse_tradingview_results(text, timeframe=timeframe)

    def _get_json_results(
        self, iteration: int, timeframe: str = ""
    ) -> Optional[BacktestResults]:
        """Load results from a JSON file."""
        tf_suffix = f"_{timeframe}" if timeframe else ""
        json_path = self.output_dir / f"results{tf_suffix}_iter_{iteration}.json"
        if json_path.exists():
            return self.evaluator.parse_results_json(str(json_path), timeframe=timeframe)

        console.print(f"[yellow]Results file not found: {json_path}[/yellow]")
        console.print(f"Enter path to results JSON for {timeframe or 'strategy'} (or 'skip'):")
        path = input().strip()
        if path.lower() == "skip":
            return None
        return self.evaluator.parse_results_json(path, timeframe=timeframe)

    def _save_iteration(
        self,
        iteration: int,
        strategy: str,
        results: BacktestResults,
        status: str,
        timeframe: str = "",
    ):
        """Save iteration data to history."""
        self.history.append(
            {
                "iteration": iteration,
                "timeframe": timeframe,
                "timestamp": datetime.now().isoformat(),
                "status": status,
                "score": results.score(),
                "metrics": results.to_dict(),
                "strategy_lines": len(strategy.splitlines()),
            }
        )

    def _save_history(self):
        """Save optimization history to JSON."""
        history_path = self.output_dir / f"optimization_history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(history_path, "w") as f:
            json.dump(self.history, f, indent=2)
        console.print(f"[dim]History saved to: {history_path}[/dim]")

    def _save_multi_tf_summary(
        self, strategies: dict[str, str], mtf_results: MultiTimeframeResults
    ):
        """Save a summary of all timeframe strategies and results."""
        summary = {
            "timestamp": datetime.now().isoformat(),
            "timeframes": {},
        }
        for tf, code in strategies.items():
            result = mtf_results.get_result(tf)
            summary["timeframes"][tf] = {
                "strategy_file": f"strategies/generated/{tf}_final.pine",
                "strategy_lines": len(code.splitlines()),
                "score": result.score() if result else 0,
                "metrics": result.to_dict() if result else {},
            }
            # Save individual strategy files
            final_path = self.output_dir / f"{tf}_final.pine"
            final_path.write_text(code)

        summary_path = self.output_dir / f"multi_tf_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(summary_path, "w") as f:
            json.dump(summary, f, indent=2)
        console.print(f"[dim]Multi-TF summary saved to: {summary_path}[/dim]")

    def show_comparison(self):
        """Show a comparison table of all iterations."""
        if not self.history:
            console.print("[yellow]No optimization history to display.[/yellow]")
            return

        table = Table(title="Optimization Progress")
        table.add_column("TF", style="bold")
        table.add_column("Iter", style="cyan")
        table.add_column("Status", style="bold")
        table.add_column("Score")
        table.add_column("Trades")
        table.add_column("Win Rate")
        table.add_column("PF")
        table.add_column("Sharpe")
        table.add_column("Max DD")
        table.add_column("Net Profit")

        for h in self.history:
            m = h["metrics"]
            status_color = "green" if h["status"] == "PASSED" else "yellow"
            table.add_row(
                h.get("timeframe", ""),
                str(h["iteration"]),
                f"[{status_color}]{h['status']}[/{status_color}]",
                f"{h.get('score', 0):.0f}",
                str(m.get("total_trades", "N/A")),
                f"{m.get('win_rate', 0):.1%}",
                f"{m.get('profit_factor', 0):.2f}",
                f"{m.get('sharpe_ratio', 0):.2f}",
                f"{m.get('max_drawdown_pct', 0):.1%}",
                f"${m.get('net_profit', 0):,.2f}",
            )

        console.print(table)
