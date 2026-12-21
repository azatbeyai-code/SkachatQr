"""Rule-based Binance candlestick analysis for SkachatQr /goal command.

Uses public Binance spot klines only; it never places orders.
"""
import json
from urllib.request import Request, urlopen


BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"
ALLOWED_SYMBOLS = {"BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "XAUUSD"}
ALLOWED_INTERVALS = {"5m", "15m", "30m", "1h", "4h"}


def _ema(values, period):
    if len(values) < period:
        return []
    alpha = 2 / (period + 1)
    result = [sum(values[:period]) / period]
    for value in values[period:]:
        result.append(value * alpha + result[-1] * (1 - alpha))
    return [None] * (period - 1) + result


def _rsi(values, period=14):
    if len(values) <= period:
        return None
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    gains = [max(change, 0) for change in changes]
    losses = [max(-change, 0) for change in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - 100 / (1 + rs)


def _candle_pattern(candles):
    previous, current = candles[-2], candles[-1]
    po, ph, pl, pc = previous[:4]
    o, h, low, close = current[:4]
    body = abs(close - o)
    span = max(h - low, 1e-12)
    upper = h - max(o, close)
    lower = min(o, close) - low
    if pc < po and close > o and o <= pc and close >= po:
        return "Bullish Engulfing", "bullish"
    if pc > po and close < o and o >= pc and close <= po:
        return "Bearish Engulfing", "bearish"
    if lower >= body * 2 and upper <= max(body, span * 0.12) and close > o:
        return "Hammer", "bullish"
    if upper >= body * 2 and lower <= max(body, span * 0.12) and close < o:
        return "Shooting Star", "bearish"
    if body <= span * 0.08:
        return "Doji", "neutral"
    return "No clear pattern", "neutral"


def analyze_candles(symbol, interval):
    symbol = str(symbol).upper()
    interval = str(interval)
    if symbol not in ALLOWED_SYMBOLS or interval not in ALLOWED_INTERVALS:
        raise ValueError("Unsupported market or timeframe.")
    if symbol == "XAUUSD":
        # XAUUSD spot candles come from a public MT5/forex feed, not Binance.
        market_url = f"https://biquote.io/api/{symbol}/ohlc?interval={interval}&limit=180"
        request = Request(market_url, headers={"User-Agent": "SkachatQr-Trading-Analyst/1.0"})
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
        bars = payload.get("bars", []) if isinstance(payload, dict) else []
        candles = [
            (float(bar["open"]), float(bar["high"]), float(bar["low"]),
             float(bar["close"]), float(bar.get("tickVolume") or bar.get("volume") or 0))
            for bar in reversed(bars) if not bar.get("isOpen", False)
        ]
        if len(candles) < 60:
            raise RuntimeError("XAUUSD feed returned insufficient closed candles.")
    else:
        request = Request(
            f"{BINANCE_KLINES_URL}?symbol={symbol}&interval={interval}&limit=120",
            headers={"User-Agent": "SkachatQr-Trading-Analyst/1.0"},
        )
        with urlopen(request, timeout=15) as response:
            rows = json.loads(response.read().decode("utf-8"))
        if not isinstance(rows, list) or len(rows) < 60:
            raise RuntimeError("Binance returned insufficient candle data.")

        # Ignore the still-forming candle; analyze closed candles only.
        rows = rows[:-1]
        candles = [
            (float(row[1]), float(row[2]), float(row[3]), float(row[4]), float(row[5]))
            for row in rows
        ]
    closes = [c[3] for c in candles]
    volumes = [c[4] for c in candles]
    ema9 = _ema(closes, 9)
    ema21 = _ema(closes, 21)
    ema50 = _ema(closes, 50)
    rsi = _rsi(closes)
    macd_fast = _ema(closes, 12)
    macd_slow = _ema(closes, 26)
    macd_line = [a - b if a is not None and b is not None else None for a, b in zip(macd_fast, macd_slow)]
    valid_macd = [v for v in macd_line if v is not None]
    signal_line = _ema(valid_macd, 9)
    macd_now = valid_macd[-1] if valid_macd else 0.0
    macd_signal = signal_line[-1] if signal_line else 0.0

    true_ranges = []
    for i in range(1, len(candles)):
        high, low = candles[i][1], candles[i][2]
        prev_close = candles[i - 1][3]
        true_ranges.append(max(high - low, abs(high - prev_close), abs(low - prev_close)))
    atr = sum(true_ranges[-14:]) / min(14, len(true_ranges))
    price = closes[-1]
    pattern, pattern_bias = _candle_pattern(candles)
    volume_avg = sum(volumes[-21:-1]) / 20
    volume_ratio = volumes[-1] / volume_avg if volume_avg else 0.0

    score = 0
    reasons = []
    if ema9[-1] > ema21[-1] > ema50[-1]:
        score += 1
        reasons.append("EMA trend bullish")
    elif ema9[-1] < ema21[-1] < ema50[-1]:
        score -= 1
        reasons.append("EMA trend bearish")
    if macd_now > macd_signal:
        score += 1
        reasons.append("MACD bullish")
    elif macd_now < macd_signal:
        score -= 1
        reasons.append("MACD bearish")
    if rsi is not None:
        if 52 <= rsi <= 68:
            score += 1
            reasons.append("RSI supports buyers")
        elif 32 <= rsi <= 48:
            score -= 1
            reasons.append("RSI supports sellers")
        elif rsi >= 75 or rsi <= 25:
            reasons.append("RSI extreme; caution")
    if pattern_bias == "bullish":
        score += 1
        reasons.append(pattern)
    elif pattern_bias == "bearish":
        score -= 1
        reasons.append(pattern)
    if volume_ratio >= 1.25:
        reasons.append("Volume above average")

    support = min(c[2] for c in candles[-20:])
    resistance = max(c[1] for c in candles[-20:])
    direction = "LONG" if score >= 3 else "SHORT" if score <= -3 else "WAIT"
    confidence = min(95, 55 + abs(score) * 10 + (5 if volume_ratio >= 1.25 else 0)) if direction != "WAIT" else 50
    entry = price
    if direction == "LONG":
        stop = min(entry - 1.5 * atr, support - 0.15 * atr)
        risk = max(entry - stop, atr)
        target1, target2 = entry + risk * 1.5, entry + risk * 2.2
    elif direction == "SHORT":
        stop = max(entry + 1.5 * atr, resistance + 0.15 * atr)
        risk = max(stop - entry, atr)
        target1, target2 = entry - risk * 1.5, entry - risk * 2.2
    else:
        stop = target1 = target2 = None

    return {
        "symbol": symbol, "interval": interval, "price": price, "direction": direction,
        "confidence": confidence, "pattern": pattern, "rsi": rsi,
        "target1_pct": (((target1 - entry) / entry) * 100) if target1 is not None and entry else None,
        "target2_pct": (((target2 - entry) / entry) * 100) if target2 is not None and entry else None,
        "ema9": ema9[-1], "ema21": ema21[-1], "ema50": ema50[-1],
        "macd": macd_now, "macd_signal": macd_signal, "volume_ratio": volume_ratio, "volume_kind": "tick volume" if symbol == "XAUUSD" else "exchange volume", "data_source": "biquote MT5 feed" if symbol == "XAUUSD" else "Binance Spot",
        "support": support, "resistance": resistance, "atr": atr,
        "entry": entry, "stop": stop, "target1": target1, "target2": target2,
        "reasons": reasons,
    }
