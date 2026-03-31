"""
Pine Script v5 strategy templates for common trading approaches.
These templates serve as starting points that Claude can customize and improve.
"""

STRATEGY_SKELETON = '''//@version=5
strategy("{title}", overlay=true, initial_capital={initial_capital},
         default_qty_type=strategy.percent_of_equity, default_qty_value={risk_percent},
         commission_type=strategy.commission.percent, commission_value={commission},
         slippage={slippage}, pyramiding={max_positions})

// ============================================================================
// INPUTS
// ============================================================================
{inputs}

// ============================================================================
// INDICATORS
// ============================================================================
{indicators}

// ============================================================================
// CONDITIONS
// ============================================================================
{conditions}

// ============================================================================
// ENTRY LOGIC
// ============================================================================
{entries}

// ============================================================================
// EXIT LOGIC
// ============================================================================
{exits}

// ============================================================================
// PLOTS
// ============================================================================
{plots}
'''

TREND_FOLLOWING_TEMPLATE = '''//@version=5
strategy("AI Trend Following - {asset} {timeframe}", overlay=true, initial_capital={initial_capital},
         default_qty_type=strategy.percent_of_equity, default_qty_value={risk_percent},
         commission_type=strategy.commission.percent, commission_value={commission},
         slippage={slippage}, pyramiding=1)

// === INPUTS ===
fastLen   = input.int(12, "Fast EMA Length", minval=1)
slowLen   = input.int(26, "Slow EMA Length", minval=1)
signalLen = input.int(9, "Signal Length", minval=1)
atrLen    = input.int(14, "ATR Length", minval=1)
atrMult   = input.float(2.0, "ATR Stop Multiplier", step=0.1)
riskReward = input.float(2.0, "Risk/Reward Ratio", step=0.1)

// === INDICATORS ===
fastEMA = ta.ema(close, fastLen)
slowEMA = ta.ema(close, slowLen)
[macdLine, signalLine, hist] = ta.macd(close, fastLen, slowLen, signalLen)
atrVal = ta.atr(atrLen)
adx_val = ta.rma(ta.tr, atrLen)

// Trend filter
trendUp = fastEMA > slowEMA
trendDown = fastEMA < slowEMA

// === CONDITIONS ===
longCondition = trendUp and ta.crossover(macdLine, signalLine) and hist > 0
shortCondition = trendDown and ta.crossunder(macdLine, signalLine) and hist < 0

// === ENTRIES & EXITS ===
if longCondition
    stopLoss = close - (atrVal * atrMult)
    takeProfit = close + (atrVal * atrMult * riskReward)
    strategy.entry("Long", strategy.long)
    strategy.exit("Long Exit", "Long", stop=stopLoss, limit=takeProfit)

if shortCondition
    stopLoss = close + (atrVal * atrMult)
    takeProfit = close - (atrVal * atrMult * riskReward)
    strategy.entry("Short", strategy.short)
    strategy.exit("Short Exit", "Short", stop=stopLoss, limit=takeProfit)

// === PLOTS ===
plot(fastEMA, "Fast EMA", color=color.blue, linewidth=2)
plot(slowEMA, "Slow EMA", color=color.red, linewidth=2)
bgcolor(trendUp ? color.new(color.green, 90) : color.new(color.red, 90))
'''

MEAN_REVERSION_TEMPLATE = '''//@version=5
strategy("AI Mean Reversion - {asset} {timeframe}", overlay=true, initial_capital={initial_capital},
         default_qty_type=strategy.percent_of_equity, default_qty_value={risk_percent},
         commission_type=strategy.commission.percent, commission_value={commission},
         slippage={slippage}, pyramiding=1)

// === INPUTS ===
bbLen    = input.int(20, "Bollinger Band Length", minval=5)
bbMult   = input.float(2.0, "BB Std Dev Multiplier", step=0.1)
rsiLen   = input.int(14, "RSI Length", minval=2)
rsiOB    = input.int(70, "RSI Overbought", minval=50, maxval=95)
rsiOS    = input.int(30, "RSI Oversold", minval=5, maxval=50)
atrLen   = input.int(14, "ATR Length", minval=1)
atrMult  = input.float(1.5, "ATR Stop Multiplier", step=0.1)

// === INDICATORS ===
[bbMiddle, bbUpper, bbLower] = ta.bb(close, bbLen, bbMult)
rsiVal = ta.rsi(close, rsiLen)
atrVal = ta.atr(atrLen)

// Price distance from mean
deviation = (close - bbMiddle) / bbMiddle * 100

// === CONDITIONS ===
longCondition = close <= bbLower and rsiVal < rsiOS
shortCondition = close >= bbUpper and rsiVal > rsiOB

longExit = close >= bbMiddle or rsiVal > rsiOB
shortExit = close <= bbMiddle or rsiVal < rsiOS

// === ENTRIES & EXITS ===
if longCondition
    strategy.entry("Long", strategy.long)
    strategy.exit("Long SL", "Long", stop=close - atrVal * atrMult)

if shortCondition
    strategy.entry("Short", strategy.short)
    strategy.exit("Short SL", "Short", stop=close + atrVal * atrMult)

if longExit
    strategy.close("Long")
if shortExit
    strategy.close("Short")

// === PLOTS ===
plot(bbUpper, "BB Upper", color=color.red)
plot(bbMiddle, "BB Middle", color=color.gray)
plot(bbLower, "BB Lower", color=color.green)
bgcolor(longCondition ? color.new(color.green, 85) : shortCondition ? color.new(color.red, 85) : na)
'''

BREAKOUT_TEMPLATE = '''//@version=5
strategy("AI Breakout - {asset} {timeframe}", overlay=true, initial_capital={initial_capital},
         default_qty_type=strategy.percent_of_equity, default_qty_value={risk_percent},
         commission_type=strategy.commission.percent, commission_value={commission},
         slippage={slippage}, pyramiding=1)

// === INPUTS ===
lookback  = input.int(20, "Lookback Period", minval=5)
volLen    = input.int(20, "Volume MA Length", minval=5)
volMult   = input.float(1.5, "Volume Multiplier", step=0.1)
atrLen    = input.int(14, "ATR Length", minval=1)
atrMult   = input.float(2.0, "ATR Stop Multiplier", step=0.1)
riskReward = input.float(2.5, "Risk/Reward Ratio", step=0.1)

// === INDICATORS ===
highestHigh = ta.highest(high, lookback)
lowestLow = ta.lowest(low, lookback)
volMA = ta.sma(volume, volLen)
atrVal = ta.atr(atrLen)

breakoutUp = close > highestHigh[1]
breakoutDown = close < lowestLow[1]
volumeConfirm = volume > volMA * volMult

// === CONDITIONS ===
longCondition = breakoutUp and volumeConfirm
shortCondition = breakoutDown and volumeConfirm

// === ENTRIES & EXITS ===
if longCondition
    stopLoss = close - (atrVal * atrMult)
    takeProfit = close + (atrVal * atrMult * riskReward)
    strategy.entry("Long", strategy.long)
    strategy.exit("Long Exit", "Long", stop=stopLoss, limit=takeProfit)

if shortCondition
    stopLoss = close + (atrVal * atrMult)
    takeProfit = close - (atrVal * atrMult * riskReward)
    strategy.entry("Short", strategy.short)
    strategy.exit("Short Exit", "Short", stop=stopLoss, limit=takeProfit)

// === PLOTS ===
plot(highestHigh, "Highest High", color=color.green, linewidth=2)
plot(lowestLow, "Lowest Low", color=color.red, linewidth=2)
plotshape(longCondition, "Long Signal", shape.triangleup, location.belowbar, color.green, size=size.small)
plotshape(shortCondition, "Short Signal", shape.triangledown, location.abovebar, color.red, size=size.small)
'''

SCALPING_TEMPLATE = '''//@version=5
strategy("AI Scalper - {asset} {timeframe}", overlay=true, initial_capital={initial_capital},
         default_qty_type=strategy.percent_of_equity, default_qty_value={risk_percent},
         commission_type=strategy.commission.percent, commission_value={commission},
         slippage={slippage}, pyramiding=1)

// === INPUTS ===
emaFast  = input.int(8, "Fast EMA", minval=1)
emaSlow  = input.int(21, "Slow EMA", minval=1)
rsiLen   = input.int(7, "RSI Length", minval=2)
rsiMid   = input.int(50, "RSI Midline")
atrLen   = input.int(10, "ATR Length", minval=1)
atrMult  = input.float(1.0, "ATR Stop Multiplier", step=0.1)
tpMult   = input.float(1.5, "Take Profit Multiplier", step=0.1)

// === INDICATORS ===
fast = ta.ema(close, emaFast)
slow = ta.ema(close, emaSlow)
rsi = ta.rsi(close, rsiLen)
atr = ta.atr(atrLen)
vwapVal = ta.vwap

// === CONDITIONS ===
bullish = fast > slow and close > vwapVal and rsi > rsiMid
bearish = fast < slow and close < vwapVal and rsi < rsiMid

longEntry = bullish and ta.crossover(fast, slow)
shortEntry = bearish and ta.crossunder(fast, slow)

// === ENTRIES & EXITS ===
if longEntry
    sl = close - atr * atrMult
    tp = close + atr * tpMult
    strategy.entry("Long", strategy.long)
    strategy.exit("Long TP/SL", "Long", stop=sl, limit=tp)

if shortEntry
    sl = close + atr * atrMult
    tp = close - atr * tpMult
    strategy.entry("Short", strategy.short)
    strategy.exit("Short TP/SL", "Short", stop=sl, limit=tp)

// === PLOTS ===
plot(fast, "Fast EMA", color=color.lime)
plot(slow, "Slow EMA", color=color.orange)
plot(vwapVal, "VWAP", color=color.purple, linewidth=2)
'''

SWING_TEMPLATE = '''//@version=5
strategy("AI Swing Trader - {asset} {timeframe}", overlay=true, initial_capital={initial_capital},
         default_qty_type=strategy.percent_of_equity, default_qty_value={risk_percent},
         commission_type=strategy.commission.percent, commission_value={commission},
         slippage={slippage}, pyramiding=1)

// === INPUTS ===
maLen     = input.int(50, "Trend MA Length", minval=10)
swingLen  = input.int(10, "Swing Lookback", minval=3)
rsiLen    = input.int(14, "RSI Length", minval=2)
atrLen    = input.int(14, "ATR Length", minval=1)
atrMult   = input.float(2.5, "ATR Stop Multiplier", step=0.1)
trailMult = input.float(3.0, "Trailing Stop ATR Mult", step=0.1)

// === INDICATORS ===
trendMA = ta.sma(close, maLen)
rsi = ta.rsi(close, rsiLen)
atr = ta.atr(atrLen)

swingHigh = ta.pivothigh(high, swingLen, swingLen)
swingLow = ta.pivotlow(low, swingLen, swingLen)

// Trend direction
uptrend = close > trendMA
downtrend = close < trendMA

// === CONDITIONS ===
longCondition = uptrend and not na(swingLow) and rsi > 40 and rsi < 70
shortCondition = downtrend and not na(swingHigh) and rsi < 60 and rsi > 30

// === ENTRIES & EXITS ===
if longCondition
    stopLoss = low - atr * atrMult
    strategy.entry("Swing Long", strategy.long)
    strategy.exit("Swing L Exit", "Swing Long", stop=stopLoss, trail_offset=atr * trailMult, trail_points=atr * trailMult)

if shortCondition
    stopLoss = high + atr * atrMult
    strategy.entry("Swing Short", strategy.short)
    strategy.exit("Swing S Exit", "Swing Short", stop=stopLoss, trail_offset=atr * trailMult, trail_points=atr * trailMult)

// === PLOTS ===
plot(trendMA, "Trend MA", color=uptrend ? color.green : color.red, linewidth=2)
plotshape(not na(swingHigh), "Swing High", shape.triangledown, location.abovebar, color.red, offset=-swingLen)
plotshape(not na(swingLow), "Swing Low", shape.triangleup, location.belowbar, color.green, offset=-swingLen)
'''

TEMPLATES = {
    "trend_following": TREND_FOLLOWING_TEMPLATE,
    "mean_reversion": MEAN_REVERSION_TEMPLATE,
    "breakout": BREAKOUT_TEMPLATE,
    "scalping": SCALPING_TEMPLATE,
    "swing": SWING_TEMPLATE,
}

INDICATOR_LIBRARY = {
    "moving_averages": ["EMA", "SMA", "WMA", "VWMA", "HMA", "DEMA", "TEMA"],
    "oscillators": ["RSI", "Stochastic", "CCI", "Williams %R", "MFI", "ROC"],
    "volatility": ["Bollinger Bands", "ATR", "Keltner Channel", "Donchian Channel"],
    "volume": ["OBV", "VWAP", "Volume Profile", "CMF", "A/D Line"],
    "trend": ["MACD", "ADX", "Ichimoku", "Supertrend", "Parabolic SAR"],
    "momentum": ["Momentum", "TSI", "Ultimate Oscillator", "Awesome Oscillator"],
}

# Timeframe-specific guidance for Claude when generating strategies
TIMEFRAME_PROFILES = {
    "1m": {
        "recommended_styles": ["scalping"],
        "indicator_guidance": (
            "Use fast indicators: EMA(5/8/13), RSI(5-7), VWAP, volume spikes. "
            "Avoid slow indicators like SMA(200) or weekly pivots. "
            "ATR period should be 7-10. Tight stops (0.5-1x ATR). "
            "Quick targets (1-1.5x ATR). Sessions filter is critical - "
            "only trade during high-volume sessions (London/NY overlap)."
        ),
        "risk_guidance": (
            "Maximum 1% risk per trade. Commission impact is high at this frequency. "
            "Need >60% win rate to overcome spread + commission drag. "
            "Avoid holding through news events. Use time-based exits as backstop."
        ),
        "entry_count_guidance": "Expect 5-20 trades per day. Minimum 100 trades for valid backtest.",
    },
    "5m": {
        "recommended_styles": ["scalping", "breakout"],
        "indicator_guidance": (
            "Use EMA(8/21/55), RSI(7-14), VWAP, Stochastic(5,3,3). "
            "Volume confirmation is important. ATR(10-14) for stops. "
            "Stops at 1-1.5x ATR. Targets at 1.5-2x ATR. "
            "Consider session-based filters for crypto/forex."
        ),
        "risk_guidance": (
            "1-1.5% risk per trade. Good balance of frequency and accuracy. "
            "Need consistent entries with tight risk management."
        ),
        "entry_count_guidance": "Expect 2-8 trades per day. Minimum 80 trades for valid backtest.",
    },
    "15m": {
        "recommended_styles": ["breakout", "trend_following", "mean_reversion"],
        "indicator_guidance": (
            "Use EMA(12/26/50), MACD(12,26,9), RSI(14), Bollinger Bands(20,2). "
            "Volume profile and VWAP are excellent confirmation tools. "
            "ATR(14) for dynamic stops. Stops at 1.5-2x ATR. Targets at 2-2.5x ATR. "
            "Ichimoku cloud works well on this timeframe."
        ),
        "risk_guidance": (
            "2% risk per trade. Balance between intraday and swing. "
            "Can hold positions for several hours."
        ),
        "entry_count_guidance": "Expect 1-4 trades per day. Minimum 50 trades for valid backtest.",
    },
    "1h": {
        "recommended_styles": ["trend_following", "breakout", "mean_reversion"],
        "indicator_guidance": (
            "Use EMA(12/26/50/200), MACD(12,26,9), RSI(14), ADX(14). "
            "Bollinger Bands(20,2) and Keltner Channels complement well. "
            "ATR(14) for stops. Stops at 2-2.5x ATR. Targets at 2-3x ATR. "
            "Higher timeframe trend filter (use daily EMA for trend confirmation). "
            "Supertrend indicator works excellently on hourly."
        ),
        "risk_guidance": (
            "2% risk per trade. Medium-term holding (hours to a day). "
            "Wider stops allow for noise absorption."
        ),
        "entry_count_guidance": "Expect 0-2 trades per day. Minimum 30 trades for valid backtest.",
    },
    "1D": {
        "recommended_styles": ["swing", "trend_following"],
        "indicator_guidance": (
            "Use EMA(20/50/200), MACD(12,26,9), RSI(14), ADX(14). "
            "Weekly pivots and support/resistance levels. "
            "ATR(14) for stops. Stops at 2.5-3.5x ATR. Use trailing stops. "
            "Ichimoku cloud is powerful on daily. Donchian Channel breakouts (20-day). "
            "Weekly trend filter essential. Volume should confirm breakouts."
        ),
        "risk_guidance": (
            "2-3% risk per trade. Can pyramid up to 2 positions in strong trends. "
            "Trailing stops are essential for letting winners run. "
            "Hold positions for days to weeks."
        ),
        "entry_count_guidance": "Expect 1-3 trades per week. Minimum 20 trades for valid backtest.",
    },
}

# Default recommended style per timeframe
TIMEFRAME_DEFAULT_STYLE = {
    "1m": "scalping",
    "5m": "scalping",
    "15m": "breakout",
    "1h": "trend_following",
    "4h": "trend_following",
    "1D": "swing",
    "1W": "swing",
}


def get_template(style: str) -> str:
    return TEMPLATES.get(style, TREND_FOLLOWING_TEMPLATE)


def get_timeframe_profile(timeframe: str) -> dict:
    """Get the timeframe-specific profile with indicator/risk guidance."""
    return TIMEFRAME_PROFILES.get(timeframe, TIMEFRAME_PROFILES["1h"])


def get_best_style_for_timeframe(timeframe: str) -> str:
    """Get the recommended strategy style for a given timeframe."""
    return TIMEFRAME_DEFAULT_STYLE.get(timeframe, "trend_following")


def format_template(style: str, **kwargs) -> str:
    template = get_template(style)
    return template.format(**kwargs)
