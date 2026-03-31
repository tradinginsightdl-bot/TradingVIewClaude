"""
Strategy Generator - Uses Claude AI to generate and improve TradingView Pine Script strategies.
"""

import json
import os
from datetime import datetime
from pathlib import Path

import anthropic

from src.templates.pine_templates import (
    INDICATOR_LIBRARY,
    STRATEGY_SKELETON,
    get_template,
)

SYSTEM_PROMPT = """You are an expert quantitative trader and Pine Script v5 developer.
Your job is to create profitable, robust TradingView strategies.

Rules:
1. Always use Pine Script v5 syntax (//@version=5)
2. Include proper risk management (stop losses, position sizing)
3. Use ATR-based dynamic stops rather than fixed pip values
4. Add meaningful input parameters so users can optimize
5. Avoid overfitting - prefer simple, robust logic over complex curve-fitted rules
6. Include clear comments explaining the strategy logic
7. Use proper strategy() declaration with commission, slippage settings
8. Always include both long and short conditions (or explain why one-sided)
9. Return ONLY the Pine Script code wrapped in ```pinescript ... ``` markers
10. Consider market microstructure and realistic execution

Available indicators you can use: {indicators}
"""

GENERATION_PROMPT = """Create a {style} trading strategy for {asset} on the {timeframe} timeframe.

Requirements:
- Initial capital: ${initial_capital}
- Risk per trade: {risk_percent}% of equity
- Commission: {commission}%
- Maximum {max_positions} concurrent position(s)
- The strategy should be suitable for {asset} characteristics
- Include at least 2-3 confirming indicators
- Use ATR-based stops and targets
- Add a trend filter to avoid trading against the major trend

Here is a template for reference (improve upon it, don't just copy it):
```pinescript
{template}
```

Generate an improved, production-ready strategy. Be creative with indicator combinations
but keep the logic clean and understandable. Focus on edge and robustness over complexity."""

IMPROVEMENT_PROMPT = """Analyze and improve this TradingView Pine Script strategy.

Current strategy:
```pinescript
{current_strategy}
```

Backtest results:
{backtest_results}

Target metrics:
- Win Rate: >= {target_win_rate:.0%}
- Profit Factor: >= {target_profit_factor}
- Sharpe Ratio: >= {target_sharpe}
- Max Drawdown: <= {target_max_dd:.0%}

Focus area: {focus}

Improvement instructions:
{improvement_instructions}

Analyze what's working and what isn't. Then generate an improved version that:
1. Addresses the weaknesses shown in the backtest results
2. Preserves what's already working well
3. Makes targeted, specific improvements (don't rewrite everything)
4. Explains what you changed and why in comments

Return the complete improved Pine Script strategy."""


class StrategyGenerator:
    """Generates and improves TradingView strategies using Claude AI."""

    def __init__(self, config: dict):
        self.config = config
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError(
                "ANTHROPIC_API_KEY environment variable is required. "
                "Get your key at https://console.anthropic.com/"
            )
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = config.get("claude", {}).get("model", "claude-sonnet-4-6")
        self.max_tokens = config.get("claude", {}).get("max_tokens", 4096)
        self.temperature = config.get("claude", {}).get("temperature", 0.7)
        self.output_dir = Path("strategies/generated")
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate(self) -> str:
        """Generate a new strategy from scratch based on configuration."""
        strategy_cfg = self.config.get("strategy", {})
        backtest_cfg = self.config.get("backtest", {})
        style = strategy_cfg.get("style", "trend_following")

        template = get_template(style)
        formatted_template = template.format(
            asset=strategy_cfg.get("asset", "BTCUSDT"),
            timeframe=strategy_cfg.get("timeframe", "1h"),
            initial_capital=backtest_cfg.get("initial_capital", 10000),
            risk_percent=strategy_cfg.get("risk_percent", 2.0),
            commission=backtest_cfg.get("commission", 0.1),
            slippage=backtest_cfg.get("slippage", 2),
            max_positions=strategy_cfg.get("max_positions", 1),
        )

        indicators_str = json.dumps(INDICATOR_LIBRARY, indent=2)

        prompt = GENERATION_PROMPT.format(
            style=style.replace("_", " "),
            asset=strategy_cfg.get("asset", "BTCUSDT"),
            timeframe=strategy_cfg.get("timeframe", "1h"),
            initial_capital=backtest_cfg.get("initial_capital", 10000),
            risk_percent=strategy_cfg.get("risk_percent", 2.0),
            commission=backtest_cfg.get("commission", 0.1),
            max_positions=strategy_cfg.get("max_positions", 1),
            template=formatted_template,
        )

        response = self._call_claude(
            system=SYSTEM_PROMPT.format(indicators=indicators_str),
            prompt=prompt,
        )

        pine_code = self._extract_pine_code(response)
        filepath = self._save_strategy(pine_code, style, strategy_cfg.get("asset", "BTCUSDT"))
        return pine_code, filepath

    def improve(
        self,
        current_strategy: str,
        backtest_results: dict,
        focus: str = "all",
        custom_instructions: str = "",
    ) -> str:
        """Improve an existing strategy based on backtest results."""
        opt_cfg = self.config.get("optimization", {})
        targets = opt_cfg.get("targets", {})

        results_str = self._format_backtest_results(backtest_results)

        improvement_instructions = custom_instructions or self._generate_improvement_hints(
            backtest_results, targets
        )

        prompt = IMPROVEMENT_PROMPT.format(
            current_strategy=current_strategy,
            backtest_results=results_str,
            target_win_rate=targets.get("win_rate", 0.55),
            target_profit_factor=targets.get("profit_factor", 1.5),
            target_sharpe=targets.get("sharpe_ratio", 1.0),
            target_max_dd=targets.get("max_drawdown", 0.20),
            focus=focus,
            improvement_instructions=improvement_instructions,
        )

        indicators_str = json.dumps(INDICATOR_LIBRARY, indent=2)

        response = self._call_claude(
            system=SYSTEM_PROMPT.format(indicators=indicators_str),
            prompt=prompt,
        )

        pine_code = self._extract_pine_code(response)
        filepath = self._save_strategy(pine_code, "improved", "strategy")
        return pine_code, filepath

    def _call_claude(self, system: str, prompt: str) -> str:
        """Make a call to Claude API."""
        message = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text

    def _extract_pine_code(self, response: str) -> str:
        """Extract Pine Script code from Claude's response."""
        if "```pinescript" in response:
            start = response.index("```pinescript") + len("```pinescript")
            end = response.index("```", start)
            return response[start:end].strip()
        elif "```pine" in response:
            start = response.index("```pine") + len("```pine")
            end = response.index("```", start)
            return response[start:end].strip()
        elif "```" in response:
            start = response.index("```") + 3
            # Skip optional language identifier on same line
            newline = response.index("\n", start)
            start = newline + 1
            end = response.index("```", start)
            return response[start:end].strip()
        return response.strip()

    def _save_strategy(self, code: str, style: str, asset: str) -> Path:
        """Save generated strategy to file."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{style}_{asset}_{timestamp}.pine"
        filepath = self.output_dir / filename
        filepath.write_text(code)
        return filepath

    def _format_backtest_results(self, results: dict) -> str:
        """Format backtest results for the improvement prompt."""
        lines = []
        for key, value in results.items():
            if isinstance(value, float):
                if "rate" in key or "drawdown" in key:
                    lines.append(f"  {key}: {value:.2%}")
                else:
                    lines.append(f"  {key}: {value:.2f}")
            else:
                lines.append(f"  {key}: {value}")
        return "\n".join(lines)

    def _generate_improvement_hints(self, results: dict, targets: dict) -> str:
        """Generate specific improvement suggestions based on gap analysis."""
        hints = []

        win_rate = results.get("win_rate", 0)
        if win_rate < targets.get("win_rate", 0.55):
            hints.append(
                f"- Win rate ({win_rate:.1%}) is below target ({targets['win_rate']:.0%}). "
                "Consider adding confirmation filters or tightening entry conditions."
            )

        pf = results.get("profit_factor", 0)
        if pf < targets.get("profit_factor", 1.5):
            hints.append(
                f"- Profit factor ({pf:.2f}) is below target ({targets['profit_factor']}). "
                "Consider improving risk/reward ratio or cutting losing trades faster."
            )

        sharpe = results.get("sharpe_ratio", 0)
        if sharpe < targets.get("sharpe_ratio", 1.0):
            hints.append(
                f"- Sharpe ratio ({sharpe:.2f}) is below target ({targets['sharpe_ratio']}). "
                "Consider reducing trade frequency or adding volatility filters."
            )

        max_dd = results.get("max_drawdown", 1)
        if max_dd > targets.get("max_drawdown", 0.20):
            hints.append(
                f"- Max drawdown ({max_dd:.1%}) exceeds target ({targets['max_drawdown']:.0%}). "
                "Consider adding portfolio-level risk controls or reducing position size."
            )

        if not hints:
            hints.append("- All targets met! Focus on robustness and reducing overfitting risk.")

        return "\n".join(hints)
