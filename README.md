# TradingView Strategy Auto-Builder

**Claude AI can NOW automatically build and improve your TradingView strategies (while you sleep).**

An automated pipeline that uses Claude AI to generate, evaluate, and iteratively improve TradingView Pine Script trading strategies. Define your targets, and let AI optimize until they're met.

## How It Works

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐     ┌──────────────┐
│  Claude AI   │────>│  Pine Script │────>│ TradingView  │────>│  Backtest    │
│  Generator   │     │  Strategy    │     │  Backtester  │     │  Results     │
└─────────────┘     └──────────────┘     └─────────────┘     └──────┬───────┘
       ^                                                            │
       │              ┌──────────────┐                              │
       └──────────────│  Claude AI   │<─────────────────────────────┘
                      │  Optimizer   │
                      └──────────────┘
```

1. **Generate** - Claude creates a strategy based on your asset, timeframe, and style
2. **Backtest** - You run it in TradingView's Strategy Tester
3. **Evaluate** - Paste results back; the system checks against your targets
4. **Improve** - Claude analyzes weaknesses and generates an improved version
5. **Repeat** - Loop continues until performance targets are met

## Quick Start

### 1. Install

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="your-api-key-here"
```

### 2. Generate a Strategy

```bash
# Generate a trend-following strategy for BTC on 1h timeframe
python main.py generate --asset BTCUSDT --timeframe 1h --style trend_following

# Generate a mean reversion strategy for ETH
python main.py generate -a ETHUSDT -t 4h -s mean_reversion

# Generate a breakout strategy for stocks
python main.py generate -a AAPL -t 1D -s breakout
```

### 3. Run the Auto-Improvement Loop

```bash
# Start optimization loop (generates new strategy + iterates)
python main.py optimize

# Optimize an existing strategy
python main.py optimize --strategy strategies/generated/my_strategy.pine

# Specify iterations and focus area
python main.py optimize -n 10 --focus entries
```

### 4. Single Improvement

```bash
# Improve a strategy with backtest results
python main.py improve --strategy my_strategy.pine --results backtest_results.json

# Improve based on code review only
python main.py improve --strategy my_strategy.pine
```

### 5. Evaluate Results

```bash
python main.py evaluate --results examples/sample_results.json
```

## Strategy Styles

| Style | Description | Best For |
|-------|-------------|----------|
| `trend_following` | EMA crossover + MACD with ATR stops | Trending markets |
| `mean_reversion` | Bollinger Bands + RSI oversold/overbought | Ranging markets |
| `breakout` | Channel breakout with volume confirmation | Consolidation breakouts |
| `scalping` | Fast EMA + RSI + VWAP quick trades | High liquidity, low TF |
| `swing` | Swing high/low with trend filter | Multi-day positions |

## Configuration

Edit `config/default.yaml` to customize:

```yaml
strategy:
  asset: "BTCUSDT"
  timeframe: "1h"
  style: "trend_following"
  risk_percent: 2.0

optimization:
  max_iterations: 5
  targets:
    win_rate: 0.55
    profit_factor: 1.5
    sharpe_ratio: 1.0
    max_drawdown: 0.20
```

## Project Structure

```
TradingViewClaude/
├── main.py                          # CLI entry point
├── config/
│   └── default.yaml                 # Configuration
├── src/
│   ├── generators/
│   │   └── strategy_generator.py    # Claude AI strategy generation
│   ├── templates/
│   │   └── pine_templates.py        # Pine Script v5 templates
│   ├── backtesting/
│   │   └── evaluator.py             # Performance evaluation
│   └── optimization/
│       └── optimizer.py             # Auto-improvement loop
├── strategies/
│   └── generated/                   # Output strategies saved here
├── examples/
│   └── sample_results.json          # Example backtest results
└── requirements.txt
```

## Optimization Targets

The auto-improvement loop checks these metrics after each iteration:

| Metric | Default Target | Description |
|--------|---------------|-------------|
| Win Rate | > 55% | Percentage of profitable trades |
| Profit Factor | > 1.5 | Gross profit / gross loss |
| Sharpe Ratio | > 1.0 | Risk-adjusted return |
| Max Drawdown | < 20% | Largest peak-to-trough decline |

## Tips

- **Start simple** - Let Claude generate a basic strategy first, then iterate
- **Be specific** - Use the `--focus` flag to target specific weaknesses (entries, exits, filters, risk_management)
- **Check for overfitting** - If a strategy looks too good, test on different timeframes/assets
- **Use realistic settings** - Set commission and slippage to match your broker
- **Run multiple styles** - Generate different strategy types and compare results
