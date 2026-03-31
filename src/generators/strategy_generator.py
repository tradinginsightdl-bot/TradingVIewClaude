"""
Strategy Generator - Uses Claude AI to generate and improve TradingView Pine Script strategies.
Supports multi-timeframe generation with timeframe-specific indicator and risk guidance.
"""

import json
import os
from datetime import datetime
from pathlib import Path

import anthropic

from src.templates.pine_templates import (
    INDICATOR_LIBRARY,
    get_template,
    get_timeframe_profile,
    get_best_style_for_timeframe,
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
11. Adapt indicator periods and stop distances to the timeframe being traded

Available indicators you can use: {indicators}
"""

GENERATION_PROMPT = """Create a {style} trading strategy for {asset} on the {timeframe} timeframe.

Requirements:
- Initial capital: ${initial_capital}
- Risk per trade: {risk_percent}% of equity
- Commission: {commission}%
- Maximum {max_positions} concurrent position(s)
- The strategy should be suitable for {asset} characteristics on {timeframe}

=== TIMEFRAME-SPECIFIC GUIDANCE FOR {timeframe} ===
Indicators: {tf_indicator_guidance}
Risk Management: {tf_risk_guidance}
Trade Frequency: {tf_entry_guidance}

=== STRATEGY REQUIREMENTS ===
- Include at least 2-3 confirming indicators appropriate for {timeframe}
- Use ATR-based stops and targets with multipliers suited for {timeframe}
- Add a trend filter to avoid trading against the major trend
- Add session/time filters if applicable for the timeframe
- Include a minimum trade quality filter (avoid low-probability setups)

Here is a template for reference (improve upon it significantly, don't just copy it):
```pinescript
{template}
```

Generate an improved, production-ready strategy. Be creative with indicator combinations
but keep the logic clean and understandable. The strategy must be optimized specifically
for the {timeframe} timeframe - do NOT use generic settings. Focus on achieving:
- Win rate >= 60%
- Profit factor >= 1.5
- Sharpe ratio >= 1.0
- Max drawdown <= 20%
"""

IMPROVEMENT_PROMPT = """Analyze and improve this TradingView Pine Script strategy for the {timeframe} timeframe.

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

=== TIMEFRAME-SPECIFIC GUIDANCE FOR {timeframe} ===
Indicators: {tf_indicator_guidance}
Risk Management: {tf_risk_guidance}

Focus area: {focus}

Improvement instructions:
{improvement_instructions}

{cross_timeframe_context}

Analyze what's working and what isn't. Then generate an improved version that:
1. Addresses the weaknesses shown in the backtest results
2. Preserves what's already working well
3. Makes targeted, specific improvements (don't rewrite everything)
4. Ensures all indicator parameters are appropriate for {timeframe}
5. Explains what you changed and why in comments

Return the complete improved Pine Script strategy."""

CROSS_TF_CONTEXT_PROMPT = """
=== CROSS-TIMEFRAME INSIGHTS ===
This strategy is being optimized across multiple timeframes. Here are results from other timeframes:
{other_tf_results}

Use these insights to inform improvements - patterns that work across timeframes are more robust.
If a particular indicator or entry logic works well on adjacent timeframes, consider adapting it.
"""


def _build_config_for_timeframe(config: dict, timeframe: str) -> dict:
    """Build a merged config by overlaying timeframe-specific profile onto defaults."""
    merged = {
        "strategy": dict(config.get("strategy", {})),
        "backtest": dict(config.get("backtest", {})),
        "optimization": dict(config.get("optimization", {})),
        "claude": dict(config.get("claude", {})),
    }
    merged["strategy"]["timeframe"] = timeframe

    tf_profiles = config.get("timeframe_profiles", {})
    profile = tf_profiles.get(timeframe, {})

    if profile:
        if "style" in profile:
            merged["strategy"]["style"] = profile["style"]
        if "risk_percent" in profile:
            merged["strategy"]["risk_percent"] = profile["risk_percent"]
        if "max_positions" in profile:
            merged["strategy"]["max_positions"] = profile["max_positions"]
        if "slippage" in profile:
            merged["backtest"]["slippage"] = profile["slippage"]
        if "min_trades" in profile:
            merged["backtest"]["min_trades"] = profile["min_trades"]
        if "targets" in profile:
            merged["optimization"]["targets"] = profile["targets"]

    return merged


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
        self.max_tokens = config.get("claude", {}).get("max_tokens", 8096)
        self.temperature = config.get("claude", {}).get("temperature", 0.7)
        self.output_dir = Path("strategies/generated")
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate(self, timeframe: str = None) -> tuple[str, Path]:
        """Generate a new strategy from scratch based on configuration."""
        strategy_cfg = self.config.get("strategy", {})
        backtest_cfg = self.config.get("backtest", {})

        tf = timeframe or strategy_cfg.get("timeframe", "1h")

        # Get timeframe-specific config
        tf_config = _build_config_for_timeframe(self.config, tf)
        tf_strategy = tf_config["strategy"]
        tf_backtest = tf_config["backtest"]

        style = tf_strategy.get("style", get_best_style_for_timeframe(tf))
        tf_profile = get_timeframe_profile(tf)

        template = get_template(style)
        formatted_template = template.format(
            asset=tf_strategy.get("asset", "BTCUSDT"),
            timeframe=tf,
            initial_capital=tf_backtest.get("initial_capital", 10000),
            risk_percent=tf_strategy.get("risk_percent", 2.0),
            commission=tf_backtest.get("commission", 0.1),
            slippage=tf_backtest.get("slippage", 2),
            max_positions=tf_strategy.get("max_positions", 1),
        )

        indicators_str = json.dumps(INDICATOR_LIBRARY, indent=2)

        prompt = GENERATION_PROMPT.format(
            style=style.replace("_", " "),
            asset=tf_strategy.get("asset", "BTCUSDT"),
            timeframe=tf,
            initial_capital=tf_backtest.get("initial_capital", 10000),
            risk_percent=tf_strategy.get("risk_percent", 2.0),
            commission=tf_backtest.get("commission", 0.1),
            max_positions=tf_strategy.get("max_positions", 1),
            template=formatted_template,
            tf_indicator_guidance=tf_profile.get("indicator_guidance", ""),
            tf_risk_guidance=tf_profile.get("risk_guidance", ""),
            tf_entry_guidance=tf_profile.get("entry_count_guidance", ""),
        )

        response = self._call_claude(
            system=SYSTEM_PROMPT.format(indicators=indicators_str),
            prompt=prompt,
        )

        pine_code = self._extract_pine_code(response)
        asset = tf_strategy.get("asset", "BTCUSDT")
        filepath = self._save_strategy(pine_code, f"{style}_{tf}", asset)
        return pine_code, filepath

    def generate_all_timeframes(self) -> dict[str, tuple[str, Path]]:
        """Generate strategies for all configured timeframes."""
        timeframes = self.config.get("strategy", {}).get(
            "timeframes", ["1m", "5m", "15m", "1h", "1D"]
        )
        results = {}
        for tf in timeframes:
            code, filepath = self.generate(timeframe=tf)
            results[tf] = (code, filepath)
        return results

    def improve(
        self,
        current_strategy: str,
        backtest_results: dict,
        focus: str = "all",
        custom_instructions: str = "",
        timeframe: str = None,
        cross_tf_results: dict = None,
    ) -> tuple[str, Path]:
        """Improve an existing strategy based on backtest results."""
        tf = timeframe or self.config.get("strategy", {}).get("timeframe", "1h")
        tf_config = _build_config_for_timeframe(self.config, tf)
        targets = tf_config.get("optimization", {}).get("targets", {})
        tf_profile = get_timeframe_profile(tf)

        results_str = self._format_backtest_results(backtest_results)

        improvement_instructions = custom_instructions or self._generate_improvement_hints(
            backtest_results, targets
        )

        # Build cross-timeframe context if available
        cross_tf_context = ""
        if cross_tf_results:
            other_results = []
            for other_tf, other_metrics in cross_tf_results.items():
                if other_tf != tf:
                    other_results.append(
                        f"  {other_tf}: WR={other_metrics.get('win_rate', 0):.1%}, "
                        f"PF={other_metrics.get('profit_factor', 0):.2f}, "
                        f"Sharpe={other_metrics.get('sharpe_ratio', 0):.2f}, "
                        f"MaxDD={other_metrics.get('max_drawdown_pct', 0):.1%}"
                    )
            if other_results:
                cross_tf_context = CROSS_TF_CONTEXT_PROMPT.format(
                    other_tf_results="\n".join(other_results)
                )

        prompt = IMPROVEMENT_PROMPT.format(
            current_strategy=current_strategy,
            backtest_results=results_str,
            timeframe=tf,
            target_win_rate=targets.get("win_rate", 0.60),
            target_profit_factor=targets.get("profit_factor", 1.5),
            target_sharpe=targets.get("sharpe_ratio", 1.0),
            target_max_dd=targets.get("max_drawdown", 0.20),
            focus=focus,
            improvement_instructions=improvement_instructions,
            tf_indicator_guidance=tf_profile.get("indicator_guidance", ""),
            tf_risk_guidance=tf_profile.get("risk_guidance", ""),
            cross_timeframe_context=cross_tf_context,
        )

        indicators_str = json.dumps(INDICATOR_LIBRARY, indent=2)

        response = self._call_claude(
            system=SYSTEM_PROMPT.format(indicators=indicators_str),
            prompt=prompt,
        )

        pine_code = self._extract_pine_code(response)
        filepath = self._save_strategy(pine_code, f"improved_{tf}", "strategy")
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
        target_wr = targets.get("win_rate", 0.60)
        if win_rate < target_wr:
            gap = target_wr - win_rate
            if gap > 0.15:
                hints.append(
                    f"- CRITICAL: Win rate ({win_rate:.1%}) is far below target ({target_wr:.0%}). "
                    "Major changes needed: add stronger confirmation filters, require multiple "
                    "indicator alignment, add trend strength filter (ADX>25), or consider "
                    "switching to a more selective entry approach."
                )
            else:
                hints.append(
                    f"- Win rate ({win_rate:.1%}) is below target ({target_wr:.0%}). "
                    "Consider adding confirmation filters, tightening entry conditions, "
                    "or adding a volatility filter to avoid choppy markets."
                )

        pf = results.get("profit_factor", 0)
        if pf < targets.get("profit_factor", 1.5):
            hints.append(
                f"- Profit factor ({pf:.2f}) is below target ({targets['profit_factor']}). "
                "Consider improving risk/reward ratio, moving stops to breakeven sooner, "
                "or using trailing stops to let winners run longer."
            )

        sharpe = results.get("sharpe_ratio", 0)
        if sharpe < targets.get("sharpe_ratio", 1.0):
            hints.append(
                f"- Sharpe ratio ({sharpe:.2f}) is below target ({targets['sharpe_ratio']}). "
                "Consider reducing trade frequency, adding volatility regime filter, "
                "or improving consistency of returns."
            )

        max_dd = results.get("max_drawdown", results.get("max_drawdown_pct", 1))
        if max_dd > targets.get("max_drawdown", 0.20):
            hints.append(
                f"- Max drawdown ({max_dd:.1%}) exceeds target ({targets['max_drawdown']:.0%}). "
                "Consider adding a daily/weekly loss limit, reducing position size during "
                "drawdowns, or adding a regime filter to avoid trading in bear markets."
            )

        if not hints:
            hints.append(
                "- All targets met! Focus on robustness: test on different date ranges, "
                "reduce parameter count, ensure the edge is not from curve fitting."
            )

        return "\n".join(hints)
