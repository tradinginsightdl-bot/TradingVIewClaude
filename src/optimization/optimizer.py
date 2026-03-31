"""
Strategy Optimizer - Automated improvement loop that uses Claude to iteratively
refine strategies based on backtest feedback.
"""

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from src.backtesting.evaluator import BacktestResults, StrategyEvaluator
from src.generators.strategy_generator import StrategyGenerator

console = Console()


class StrategyOptimizer:
    """
    Runs an automated optimization loop:
    1. Generate/load a strategy
    2. Evaluate it (via TradingView results or local simulation)
    3. Send results to Claude for improvement
    4. Repeat until targets are met or max iterations reached
    """

    def __init__(self, config: dict):
        self.config = config
        self.generator = StrategyGenerator(config)
        self.evaluator = StrategyEvaluator(config)
        self.opt_cfg = config.get("optimization", {})
        self.max_iterations = self.opt_cfg.get("max_iterations", 5)
        self.targets = self.opt_cfg.get("targets", {})
        self.focus = self.opt_cfg.get("focus", "all")
        self.history: list[dict] = []
        self.output_dir = Path("strategies/generated")

    def run_auto_loop(
        self,
        initial_strategy: Optional[str] = None,
        results_source: str = "manual",
    ) -> str:
        """
        Run the full auto-improvement loop.

        Args:
            initial_strategy: Starting Pine Script code (generates new if None)
            results_source: How to get backtest results:
                - "manual": Prompt user to paste TradingView results
                - "json": Load from JSON file
                - "simulate": Use local simulation (requires price data)
        """
        console.print(
            Panel(
                "[bold green]TradingView Strategy Auto-Builder[/bold green]\n"
                f"Max iterations: {self.max_iterations} | Focus: {self.focus}\n"
                f"Targets: WR>{self.targets.get('win_rate', 0):.0%} | "
                f"PF>{self.targets.get('profit_factor', 0)} | "
                f"Sharpe>{self.targets.get('sharpe_ratio', 0)} | "
                f"MaxDD<{self.targets.get('max_drawdown', 1):.0%}",
                title="Optimization Loop",
            )
        )

        # Step 1: Get initial strategy
        if initial_strategy:
            current_strategy = initial_strategy
            console.print("[cyan]Using provided strategy as starting point.[/cyan]")
        else:
            console.print("[cyan]Generating initial strategy with Claude AI...[/cyan]")
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                task = progress.add_task("Calling Claude API...", total=None)
                current_strategy, filepath = self.generator.generate()
                progress.update(task, completed=True)
            console.print(f"[green]Initial strategy saved to: {filepath}[/green]")
            console.print_json(data={"lines": len(current_strategy.splitlines())})

        # Step 2: Optimization loop
        for iteration in range(1, self.max_iterations + 1):
            console.print(f"\n[bold yellow]--- Iteration {iteration}/{self.max_iterations} ---[/bold yellow]")

            # Get backtest results
            results = self._get_backtest_results(results_source, iteration)
            if results is None:
                console.print("[red]No results provided. Stopping optimization.[/red]")
                break

            # Display results
            report = self.evaluator.generate_report(results)
            console.print(report)

            # Check if targets met
            passed, failures = results.meets_targets(self.targets)
            if passed:
                console.print(
                    Panel(
                        "[bold green]ALL TARGETS MET![/bold green]\n"
                        f"Optimization complete after {iteration} iteration(s).",
                        title="Success",
                    )
                )
                self._save_iteration(iteration, current_strategy, results, "PASSED")
                break

            console.print(f"[yellow]Targets not yet met ({len(failures)} failures). Improving...[/yellow]")
            for f in failures:
                console.print(f"  [red]x[/red] {f}")

            # Improve strategy
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
            ) as progress:
                task = progress.add_task(
                    f"Claude is improving the strategy (iteration {iteration})...",
                    total=None,
                )
                current_strategy, filepath = self.generator.improve(
                    current_strategy=current_strategy,
                    backtest_results=results.to_dict(),
                    focus=self.focus,
                )
                progress.update(task, completed=True)

            console.print(f"[green]Improved strategy saved to: {filepath}[/green]")
            self._save_iteration(iteration, current_strategy, results, "IMPROVING")

        else:
            console.print(
                Panel(
                    f"[yellow]Max iterations ({self.max_iterations}) reached.[/yellow]\n"
                    "Consider adjusting targets or running more iterations.",
                    title="Optimization Paused",
                )
            )

        # Save optimization history
        self._save_history()
        return current_strategy

    def run_single_improvement(
        self, strategy_path: str, results_path: str
    ) -> str:
        """Run a single improvement iteration from files."""
        strategy_code = Path(strategy_path).read_text()

        if results_path.endswith(".json"):
            results = self.evaluator.parse_results_json(results_path)
        else:
            results_text = Path(results_path).read_text()
            results = self.evaluator.parse_tradingview_results(results_text)

        console.print("[cyan]Current strategy performance:[/cyan]")
        console.print(self.evaluator.generate_report(results))

        console.print("[cyan]Improving strategy with Claude AI...[/cyan]")
        improved_code, filepath = self.generator.improve(
            current_strategy=strategy_code,
            backtest_results=results.to_dict(),
            focus=self.focus,
        )

        console.print(f"[green]Improved strategy saved to: {filepath}[/green]")
        return improved_code

    def _get_backtest_results(
        self, source: str, iteration: int
    ) -> Optional[BacktestResults]:
        """Get backtest results from the specified source."""
        if source == "manual":
            return self._get_manual_results()
        elif source == "json":
            return self._get_json_results(iteration)
        else:
            console.print(f"[red]Unknown results source: {source}[/red]")
            return None

    def _get_manual_results(self) -> Optional[BacktestResults]:
        """Prompt user to paste TradingView results."""
        console.print(
            Panel(
                "[bold]Instructions:[/bold]\n"
                "1. Copy the strategy to TradingView\n"
                "2. Open the Strategy Tester tab\n"
                "3. Copy the performance summary\n"
                "4. Paste it below (press Enter twice to finish, or 'skip' to stop)\n\n"
                "[dim]Or paste a JSON file path for structured results.[/dim]",
                title="Paste Backtest Results",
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
            return self.evaluator.parse_results_json(text)

        return self.evaluator.parse_tradingview_results(text)

    def _get_json_results(self, iteration: int) -> Optional[BacktestResults]:
        """Load results from a JSON file."""
        json_path = self.output_dir / f"results_iter_{iteration}.json"
        if json_path.exists():
            return self.evaluator.parse_results_json(str(json_path))

        console.print(f"[yellow]Results file not found: {json_path}[/yellow]")
        console.print("Enter path to results JSON (or 'skip'):")
        path = input().strip()
        if path.lower() == "skip":
            return None
        return self.evaluator.parse_results_json(path)

    def _save_iteration(
        self,
        iteration: int,
        strategy: str,
        results: BacktestResults,
        status: str,
    ):
        """Save iteration data to history."""
        self.history.append(
            {
                "iteration": iteration,
                "timestamp": datetime.now().isoformat(),
                "status": status,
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

    def show_comparison(self):
        """Show a comparison table of all iterations."""
        if not self.history:
            console.print("[yellow]No optimization history to display.[/yellow]")
            return

        table = Table(title="Optimization Progress")
        table.add_column("Iter", style="cyan")
        table.add_column("Status", style="bold")
        table.add_column("Trades")
        table.add_column("Win Rate")
        table.add_column("Profit Factor")
        table.add_column("Sharpe")
        table.add_column("Max DD")
        table.add_column("Net Profit")

        for h in self.history:
            m = h["metrics"]
            status_color = "green" if h["status"] == "PASSED" else "yellow"
            table.add_row(
                str(h["iteration"]),
                f"[{status_color}]{h['status']}[/{status_color}]",
                str(m.get("total_trades", "N/A")),
                f"{m.get('win_rate', 0):.1%}",
                f"{m.get('profit_factor', 0):.2f}",
                f"{m.get('sharpe_ratio', 0):.2f}",
                f"{m.get('max_drawdown_pct', 0):.1%}",
                f"${m.get('net_profit', 0):,.2f}",
            )

        console.print(table)
