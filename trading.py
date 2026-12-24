"""Rule-based Binance candlestick analysis for SkachatQr /goal command.

Uses public Binance spot klines only; it never places orders.
"""
import json
import time
from urllib.error import HTTPError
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
        "macd": macd_now, "macd_signal": macd_signal, "volume_ratio": volume_ratio, "volume_kind": "tick volume" if symbol == "XAUUSD" else "exchange volume", "data_source": "BiQuote XAUUSD broker CFD feed" if symbol == "XAUUSD" else "Binance Spot",
        "support": support, "resistance": resistance, "atr": atr,
        "entry": entry, "stop": stop, "target1": target1, "target2": target2,
        "reasons": reasons,
    }


# Conservative multi-timeframe signal engine. The original public API remains unchanged.
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone


def _fetch_json_with_retry(request, timeout=18, attempts=2):
    """Retry transient market-feed network failures without accepting stale data."""
    retryable_http = {408, 425, 429, 500, 502, 503, 504}
    for attempt in range(attempts):
        try:
            with urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code not in retryable_http or attempt + 1 >= attempts:
                raise
        except (TimeoutError, ConnectionError, OSError):
            if attempt + 1 >= attempts:
                raise
        time.sleep(min(2 ** attempt, 3))
    raise RuntimeError("Market data request failed after retries.")


class StaleMarketDataError(RuntimeError):
    """Expected condition: the market feed has no sufficiently fresh candle."""


def _fetch_closed_candles(symbol, interval):
    """Return chronological, closed OHLCV candles; fail closed on malformed feeds."""
    if symbol == "XAUUSD":
        url = f"https://biquote.io/api/{symbol}/ohlc?interval={interval}&limit=220"
        request = Request(url, headers={"User-Agent": "SkachatQr-Trading-Analyst/2.0"})
        payload = _fetch_json_with_retry(request, timeout=18, attempts=2)
        bars = payload.get("bars", []) if isinstance(payload, dict) else []
        # BiQuote normally returns newest-first bars. Sort by the actual UTC
        # timestamp instead of relying on response order, and never treat a
        # malformed timestamp as a usable candle.
        timestamped_bars = []
        for bar in bars:
            if not isinstance(bar, dict) or bar.get("isOpen") is True:
                continue
            try:
                raw_time = bar["openTime"]
                if isinstance(raw_time, (int, float)):
                    divisor = 1000 if abs(raw_time) >= 100_000_000_000 else 1
                    open_time = datetime.fromtimestamp(raw_time / divisor, tz=timezone.utc)
                else:
                    open_time = datetime.fromisoformat(
                        str(raw_time).strip().replace("Z", "+00:00")
                    )
                    if open_time.tzinfo is None:
                        open_time = open_time.replace(tzinfo=timezone.utc)
                    open_time = open_time.astimezone(timezone.utc)
            except (KeyError, TypeError, ValueError, OverflowError, OSError) as exc:
                raise StaleMarketDataError(
                    f"XAUUSD {interval}: feed returned an invalid candle timestamp."
                ) from exc
            timestamped_bars.append((open_time, bar))

        if not timestamped_bars:
            raise StaleMarketDataError("XAUUSD feed returned no closed candles.")
        timestamped_bars.sort(key=lambda item: item[0])
        closed_bars = [bar for _, bar in timestamped_bars]
        frame_seconds = {
            "5m": 300, "15m": 900, "30m": 1800,
            "1h": 3600, "4h": 14400, "1d": 86400,
        }[interval]
        latest_open = timestamped_bars[-1][0]
        latest_close = latest_open + timedelta(seconds=frame_seconds)
        age_seconds = (datetime.now(timezone.utc) - latest_close).total_seconds()
        # Keep the freshness guard strict: old candles must never create signals.
        if age_seconds < -60 or age_seconds > max(frame_seconds * 2, 900):
            raise StaleMarketDataError(
                f"XAUUSD {interval}: latest closed candle is stale; signal generation paused."
            )
        candles = [
            (float(b["open"]), float(b["high"]), float(b["low"]),
             float(b["close"]), float(b.get("tickVolume") or b.get("volume") or 0))
            for b in closed_bars
        ]
    else:
        url = f"{BINANCE_KLINES_URL}?symbol={symbol}&interval={interval}&limit=220"
        request = Request(url, headers={"User-Agent": "SkachatQr-Trading-Analyst/2.0"})
        with urlopen(request, timeout=15) as response:
            rows = json.loads(response.read().decode("utf-8"))
        if not isinstance(rows, list):
            raise RuntimeError(f"{symbol} {interval}: invalid candle response")
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        # Binance kline close-time is field 6; never use a still-forming candle.
        rows = [r for r in rows if isinstance(r, list) and len(r) > 6 and int(r[6]) < now_ms]
        if not rows:
            raise RuntimeError(f"{symbol} {interval}: no closed Binance candles")
        frame_seconds = {
            "5m": 300, "15m": 900, "30m": 1800,
            "1h": 3600, "4h": 14400, "1d": 86400,
        }[interval]
        latest_close_ms = int(rows[-1][6])
        age_seconds = (now_ms - latest_close_ms) / 1000
        if age_seconds < -60 or age_seconds > max(frame_seconds * 2, 900):
            raise RuntimeError(
                f"{symbol} {interval}: latest closed Binance candle is stale or has an invalid timestamp."
            )
        candles = [(float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])) for r in rows]
    if len(candles) < 80:
        raise RuntimeError(f"{symbol} {interval}: insufficient closed candles ({len(candles)})")
    for o, h, low, c, v in candles:
        if not all(map(lambda x: x == x and abs(x) != float("inf"), (o, h, low, c, v))):
            raise RuntimeError(f"{symbol} {interval}: non-finite candle values")
        if low <= 0 or v < 0 or h < max(o, c, low) or low > min(o, c):
            raise RuntimeError(f"{symbol} {interval}: inconsistent OHLCV candle")
    return candles


def _adx_value(candles, period=14):
    if len(candles) < period * 2 + 2:
        return None
    plus_dm, minus_dm, trs = [], [], []
    for i in range(1, len(candles)):
        _, ph, pl, pc, _ = candles[i - 1]
        _, high, low, close, _ = candles[i]
        up, down = high - ph, pl - low
        plus_dm.append(up if up > down and up > 0 else 0.0)
        minus_dm.append(down if down > up and down > 0 else 0.0)
        trs.append(max(high - low, abs(high - pc), abs(low - pc)))
    tr_s = sum(trs[:period])
    plus_s, minus_s = sum(plus_dm[:period]), sum(minus_dm[:period])
    dx_values = []
    for i in range(period, len(trs)):
        # Wilder smoothing must include the first observation after the seed window.
        tr_s = tr_s - tr_s / period + trs[i]
        plus_s = plus_s - plus_s / period + plus_dm[i]
        minus_s = minus_s - minus_s / period + minus_dm[i]
        if tr_s <= 0:
            dx_values.append(0.0)
        else:
            pdi, mdi = 100 * plus_s / tr_s, 100 * minus_s / tr_s
            dx_values.append(100 * abs(pdi - mdi) / max(pdi + mdi, 1e-12))
    if len(dx_values) < period:
        return None
    value = sum(dx_values[:period]) / period
    for dx in dx_values[period:]:
        value = (value * (period - 1) + dx) / period
    return value


def _snapshot(candles):
    closes = [c[3] for c in candles]
    volumes = [c[4] for c in candles]
    e9, e21, e50 = _ema(closes, 9), _ema(closes, 21), _ema(closes, 50)
    rsi = _rsi(closes)
    fast, slow = _ema(closes, 12), _ema(closes, 26)
    macd = [a - b if a is not None and b is not None else None for a, b in zip(fast, slow)]
    valid_macd = [x for x in macd if x is not None]
    macd_signal_values = _ema(valid_macd, 9)
    macd_now = valid_macd[-1]
    macd_signal = macd_signal_values[-1]
    ranges = []
    for i in range(1, len(candles)):
        high, low, prev = candles[i][1], candles[i][2], candles[i - 1][3]
        ranges.append(max(high - low, abs(high - prev), abs(low - prev)))
    atr = sum(ranges[-14:]) / 14
    adx = _adx_value(candles)
    pattern, pattern_bias = _candle_pattern(candles)
    avg_volume = sum(volumes[-21:-1]) / 20
    volume_ratio = volumes[-1] / avg_volume if avg_volume > 0 else 0.0
    price = closes[-1]
    # Directional score deliberately excludes candle pattern from the core trend vote.
    score = 0
    if e9[-1] > e21[-1] > e50[-1] and price > e21[-1]:
        score += 2
    elif e9[-1] < e21[-1] < e50[-1] and price < e21[-1]:
        score -= 2
    if macd_now > macd_signal and macd_now > 0:
        score += 1
    elif macd_now < macd_signal and macd_now < 0:
        score -= 1
    if rsi is not None:
        if 54 <= rsi <= 68:
            score += 1
        elif 32 <= rsi <= 46:
            score -= 1
    if adx is not None and adx >= 18:
        if e9[-1] > e21[-1]:
            score += 1
        elif e9[-1] < e21[-1]:
            score -= 1
    if volume_ratio >= 1.20:
        if closes[-1] > candles[-1][0]:
            score += 1
        elif closes[-1] < candles[-1][0]:
            score -= 1
    if pattern_bias == "bullish":
        score += 1
    elif pattern_bias == "bearish":
        score -= 1
    support = min(c[2] for c in candles[-30:])
    resistance = max(c[1] for c in candles[-30:])
    return {
        "price": price, "ema9": e9[-1], "ema21": e21[-1], "ema50": e50[-1],
        "rsi": rsi, "macd": macd_now, "macd_signal": macd_signal,
        "atr": atr, "adx": adx, "pattern": pattern, "pattern_bias": pattern_bias,
        "volume_ratio": volume_ratio, "support": support, "resistance": resistance,
        "score": score,
    }


def analyze_candles(symbol, interval, include_candles=False):
    """Multi-timeframe, risk-filtered analysis. It never places orders."""
    symbol, interval = str(symbol).upper(), str(interval)
    if symbol not in ALLOWED_SYMBOLS or interval not in ALLOWED_INTERVALS:
        raise ValueError("Unsupported market or timeframe.")
    # The selected chart is checked against two higher timeframes where available.
    confirmations = {
        "5m": ["15m", "1h"], "15m": ["1h", "4h"],
        "30m": ["1h", "4h"], "1h": ["4h", "1d"], "4h": ["1d"],
    }[interval]
    frames = [interval] + confirmations
    with ThreadPoolExecutor(max_workers=len(frames)) as pool:
        futures = [pool.submit(_fetch_closed_candles, symbol, frame) for frame in frames]
        candles_by_frame = [future.result() for future in futures]
    snaps = [_snapshot(c) for c in candles_by_frame]
    primary = snaps[0]
    higher = snaps[1:]
    price, atr = primary["price"], primary["atr"]
    if not price or atr <= 0:
        raise RuntimeError("Invalid price or ATR; refusing to create a signal.")

    def bias(s):
        if s["score"] >= 2 and s["ema9"] > s["ema21"] and s["price"] > s["ema21"]:
            return "LONG"
        if s["score"] <= -2 and s["ema9"] < s["ema21"] and s["price"] < s["ema21"]:
            return "SHORT"
        return "WAIT"

    primary_bias = bias(primary)
    higher_biases = [bias(s) for s in higher]
    confirmations_text = [f"{frame}: {b}" for frame, b in zip(confirmations, higher_biases)]
    aligned = bool(higher_biases) and all(b == primary_bias and b != "WAIT" for b in higher_biases)
    reasons = []
    if primary["ema9"] > primary["ema21"] > primary["ema50"]:
        reasons.append("EMA 9/21/50 trend bullish")
    elif primary["ema9"] < primary["ema21"] < primary["ema50"]:
        reasons.append("EMA 9/21/50 trend bearish")
    else:
        reasons.append("EMA trend is mixed")
    reasons.append(f"MACD {'bullish' if primary['macd'] > primary['macd_signal'] else 'bearish'}")
    reasons.append(f"ADX {primary['adx']:.1f}" if primary["adx"] is not None else "ADX unavailable")
    reasons.append(primary["pattern"])
    reasons.extend(confirmations_text)
    if primary["volume_ratio"] >= 1.2:
        reasons.append("Volume confirms the latest move")
    else:
        reasons.append("Volume confirmation is weak")

    direction = primary_bias if aligned else "WAIT"
    # Avoid chasing an already extended candle; wait for a pullback/retest.
    extension_atr = abs(price - primary["ema21"]) / atr
    if direction != "WAIT" and extension_atr > 1.25:
        reasons.append("Price is overextended from EMA21; wait for pullback")
        direction = "WAIT"
    if primary["adx"] is None or primary["adx"] < 18:
        reasons.append("Trend strength is too weak")
        direction = "WAIT"
    if primary["rsi"] is not None and (
        (direction == "LONG" and primary["rsi"] >= 72) or
        (direction == "SHORT" and primary["rsi"] <= 28)
    ):
        reasons.append("RSI is stretched; entry risk is elevated")
        direction = "WAIT"

    entry = stop = target1 = target2 = None
    entry_low = entry_high = None
    if direction == "LONG":
        # Pullback zone near EMA21; do not imply a market order at the current price.
        entry_low, entry_high = sorted((primary["ema21"] - 0.10 * atr, primary["ema21"] + 0.15 * atr))
        entry = (entry_low + entry_high) / 2
        stop = min(primary["support"] - 0.15 * atr, entry - 1.35 * atr)
        risk = entry - stop
        target1, target2 = entry + 1.5 * risk, entry + 2.2 * risk
    elif direction == "SHORT":
        entry_low, entry_high = sorted((primary["ema21"] - 0.15 * atr, primary["ema21"] + 0.10 * atr))
        entry = (entry_low + entry_high) / 2
        stop = max(primary["resistance"] + 0.15 * atr, entry + 1.35 * atr)
        risk = stop - entry
        target1, target2 = entry - 1.5 * risk, entry - 2.2 * risk

    # Strength is an indicator-agreement score, never a win-probability estimate.
    agreement = sum(1 for b in higher_biases if b == primary_bias and b != "WAIT")
    strength = min(95, 55 + 10 * agreement + min(15, max(0, abs(primary["score"]) - 2) * 5)) if direction != "WAIT" else 0
    result = {
        "symbol": symbol, "interval": interval, "price": price, "direction": direction,
        "confidence": strength, "pattern": primary["pattern"], "rsi": primary["rsi"],
        "ema9": primary["ema9"], "ema21": primary["ema21"], "ema50": primary["ema50"],
        "macd": primary["macd"], "macd_signal": primary["macd_signal"],
        "volume_ratio": primary["volume_ratio"],
        "volume_kind": "tick volume" if symbol == "XAUUSD" else "exchange volume",
        "data_source": "biquote MT5 feed" if symbol == "XAUUSD" else "Binance Spot",
        "support": primary["support"], "resistance": primary["resistance"], "atr": atr,
        "adx": primary["adx"], "entry": entry, "entry_low": entry_low, "entry_high": entry_high,
        "stop": stop, "target1": target1, "target2": target2,
        "target1_pct": ((target1 - entry) / entry * 100) if target1 is not None else None,
        "target2_pct": ((target2 - entry) / entry * 100) if target2 is not None else None,
        "reasons": reasons, "confirmations": confirmations_text,
        "confirmation_count": agreement, "confirmation_total": len(higher_biases),
        "signal_quality": "confirmed" if direction != "WAIT" else "no_trade",
    }
    # Reuse the already-fetched M5 candles in the watcher; avoid a duplicate API call.
    if include_candles:
        result["_candles"] = candles_by_frame[0]
    return result
