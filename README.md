# TradingView Strategy Auto-Builder

**Claude AI can NOW automatically build and improve your TradingView strategies (while you sleep).**

An automated pipeline that uses Claude AI to generate, evaluate, and iteratively improve TradingView Pine Script trading strategies across **multiple timeframes** (1m, 5m, 15m, 1h, 1D). Define your targets, and let AI optimize until they're met.

## How It Works

```
                        ┌─────────────────────────────────────────┐
                        │     MULTI-TIMEFRAME OPTIMIZATION        │
                        │   1m  |  5m  |  15m  |  1h  |  1D      │
                        └───────────────┬─────────────────────────┘
                                        │
    ┌─────────────┐     ┌───────────────▼──┐     ┌─────────────┐     ┌──────────────┐
    │  Claude AI   │────>│  Pine Script     │────>│ TradingView  │────>│  Backtest    │
    │  Generator   │     │  Strategy (per   │     │  Backtester  │     │  Results     │
    │  (TF-aware)  │     │  timeframe)      │     │              │     │  (per TF)    │
    └─────────────┘     └──────────────────┘     └─────────────┘     └──────┬───────┘
           ^                                                                │
           │    ┌──────────────────────┐                                    │
           │    │  Cross-TF Insights   │   (learnings from other TFs       │
           │    │  + Gap Analysis      │    inform improvements)           │
           │    └──────────┬───────────┘                                    │
           │               │                                                │
           └───────────────┤  Claude AI  │<─────────────────────────────────┘
                           │  Optimizer  │
                           └─────────────┘
```

1. **Generate** - Claude creates timeframe-specific strategies (scalping for 1m, swing for 1D, etc.)
2. **Backtest** - You run each strategy in TradingView's Strategy Tester on the matching timeframe
3. **Evaluate** - Paste results back; the system checks against per-timeframe targets
4. **Improve** - Claude analyzes weaknesses + cross-TF insights and generates improvements
5. **Repeat** - Loop continues until 60% win rate + all targets are met

## Quick Start

### 1. Install

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY="your-api-key-here"
```

### 2. Generate Strategies

```bash
# Generate strategies for ALL timeframes at once (1m, 5m, 15m, 1h, 1D)
python main.py generate --asset BTCUSDT --all-timeframes

# Generate for a single timeframe
python main.py generate --asset BTCUSDT --timeframe 1h

# Generate with a specific style
python main.py generate -a ETHUSDT -t 15m -s breakout
```

### 3. Run Multi-Timeframe Optimization

```bash
# Optimize across ALL timeframes (the main feature)
python main.py optimize --all-timeframes

# Optimize a single timeframe
python main.py optimize -t 1h

# Optimize an existing strategy
python main.py optimize -t 5m --strategy strategies/generated/my_5m_strategy.pine

# Specify iterations and focus area
python main.py optimize -A -n 10 --focus entries
```

### 4. Single Improvement

```bash
# Improve a specific strategy with backtest results
python main.py improve -s my_strategy.pine -r results.json -t 1h

# Improve based on code review only
python main.py improve -s my_strategy.pine -t 15m
```

### 5. Evaluate Results

```bash
# Single timeframe results
python main.py evaluate -r examples/sample_results.json -t 1h

# Multi-timeframe results dashboard
python main.py evaluate -r examples/sample_multi_tf_results.json --multi

# Performance dashboard
python main.py dashboard -r examples/sample_multi_tf_results.json
```

### 6. View Available Options

```bash
python main.py list-styles
```

## Timeframe Profiles

Each timeframe is automatically configured with the best strategy style, risk parameters, and indicator guidance:

| Timeframe | Default Style | Risk/Trade | Min Trades | Indicators Used | Notes |
|-----------|--------------|------------|------------|-----------------|-------|
| **1m** | Scalping | 1.0% | 100 | EMA(5/8/13), RSI(5-7), VWAP | Ultra-short, session filter critical |
| **5m** | Scalping | 1.5% | 80 | EMA(8/21/55), RSI(7-14), Stochastic | Short-term momentum |
| **15m** | Breakout | 2.0% | 50 | EMA(12/26/50), MACD, BB(20,2) | Intraday breakouts + volume |
| **1h** | Trend Following | 2.0% | 30 | EMA(12/26/50/200), MACD, ADX | Medium-term trend following |
| **1D** | Swing | 3.0% | 20 | EMA(20/50/200), Ichimoku, Donchian | Daily swing with trailing stops |

## Strategy Styles

| Style | Description | Best For |
|-------|-------------|----------|
| `trend_following` | EMA crossover + MACD with ATR stops | Trending markets (1h, 4h) |
| `mean_reversion` | Bollinger Bands + RSI oversold/overbought | Ranging markets (15m, 1h) |
| `breakout` | Channel breakout with volume confirmation | Consolidation breakouts (15m) |
| `scalping` | Fast EMA + RSI + VWAP quick trades | High liquidity (1m, 5m) |
| `swing` | Swing high/low with trend filter | Multi-day positions (1D) |

## Configuration

Edit `config/default.yaml` to customize everything:

```yaml
strategy:
  asset: "BTCUSDT"
  timeframes: ["1m", "5m", "15m", "1h", "1D"]
  risk_percent: 2.0

optimization:
  max_iterations: 10
  targets:
    win_rate: 0.60        # 60% win rate
    profit_factor: 1.5
    sharpe_ratio: 1.0
    max_drawdown: 0.20    # 20% max drawdown

# Per-timeframe overrides
timeframe_profiles:
  "1m":
    style: "scalping"
    risk_percent: 1.0
    targets:
      win_rate: 0.60
      max_drawdown: 0.15
  "1D":
    style: "swing"
    risk_percent: 3.0
    max_positions: 2
```

## Project Structure

```
TradingViewClaude/
├── main.py                          # CLI entry point
├── config/
│   └── default.yaml                 # Multi-timeframe configuration
├── src/
│   ├── generators/
│   │   └── strategy_generator.py    # Claude AI generation + TF-aware prompts
│   ├── templates/
│   │   └── pine_templates.py        # Pine Script v5 templates + TF profiles
│   ├── backtesting/
│   │   └── evaluator.py             # Performance evaluation + multi-TF scoring
│   └── optimization/
│       └── optimizer.py             # Single + multi-TF optimization loops
├── strategies/
│   └── generated/                   # Output strategies (per-TF files)
├── examples/
│   ├── sample_results.json          # Single-TF example results
│   └── sample_multi_tf_results.json # Multi-TF example results
└── requirements.txt
```

## Optimization Targets

The optimization loop checks these metrics after each iteration (configurable per timeframe):

| Metric | Default Target | Description |
|--------|---------------|-------------|
| Win Rate | >= 60% | Percentage of profitable trades |
| Profit Factor | >= 1.5 | Gross profit / gross loss |
| Sharpe Ratio | >= 1.0 | Risk-adjusted return |
| Max Drawdown | <= 20% | Largest peak-to-trough decline |

## Key Features

- **Multi-Timeframe**: Generate and optimize strategies for 1m, 5m, 15m, 1h, and 1D simultaneously
- **Cross-TF Learning**: Insights from one timeframe inform improvements on others
- **Timeframe-Aware AI**: Claude receives specific guidance on which indicators and parameters work best per timeframe
- **Composite Scoring**: Each strategy gets a 0-100 score for easy comparison
- **Gap Analysis**: Automatically identifies weaknesses and generates targeted improvement hints
- **Performance Dashboard**: Visual comparison across all timeframes

## Tips

- **Start with `-A` flag** - Multi-timeframe mode gives the best results via cross-TF learning
- **Use `--focus`** - Target specific weaknesses: `entries`, `exits`, `filters`, `risk_management`
- **Check for overfitting** - If a strategy looks too good, test on different date ranges
- **Realistic settings** - Set commission and slippage to match your actual broker
- **1m strategies** need more trades (100+) for statistical significance
- **1D strategies** need fewer trades but wider stops and trailing exits
