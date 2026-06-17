"""
strategy/template.py — Strategy Template (จาก GitHub freqtrade IStrategy pattern)

โครงสร้าง strategy class มาตรฐานแบบ freqtrade
ให้เขียนกลยุทธ์ใหม่ได้ง่าย แยก logic ชัดเจน:
  - populate_indicators: คำนวณ indicator
  - entry_signal: เงื่อนไขเข้า
  - exit_signal: เงื่อนไขออก
  - position_size: ขนาดไม้

ใช้ร่วมกับ backtest.py ได้ทันที
"""


class BaseStrategy:
    """
    Strategy base class แบบ freqtrade IStrategy
    สืบทอดแล้ว override method ที่ต้องการ
    """
    # parameters (override ได้)
    name = "BaseStrategy"
    timeframe = "1d"
    risk_per_trade = 0.01      # เสี่ยง 1% ต่อไม้
    stop_atr_mult = 1.5        # stop = 1.5 × ATR
    take_profit_rr = 2.0       # target = 2R

    def populate_indicators(self, df):
        """
        คำนวณ indicators ที่ต้องใช้
        override เพื่อเพิ่ม indicator เฉพาะกลยุทธ์
        """
        from analysis.features import compute_features
        result = compute_features(df)
        return result["dataframe"] if result else df

    def entry_signal(self, row):
        """
        เงื่อนไขเข้า — return True ถ้าควรเข้า
        override ตามกลยุทธ์
        default: trend following (EMA20 > EMA50 + RSI ไม่ overbought)
        """
        try:
            return (row["ema20"] > row["ema50"]
                    and row.get("rsi", 50) < 65
                    and row.get("macd_diff", 0) > 0)
        except Exception:
            return False

    def exit_signal(self, row):
        """เงื่อนไขออก — return True ถ้าควรออก"""
        try:
            return (row["ema20"] < row["ema50"]
                    or row.get("rsi", 50) > 75)
        except Exception:
            return False

    def position_size(self, account, entry, atr):
        """ขนาดไม้อิง ATR"""
        from agents.risk_manager import position_size_atr
        return position_size_atr(account, entry, atr,
                                 self.risk_per_trade, self.stop_atr_mult)

    def to_signal_func(self):
        """แปลงเป็น signal function สำหรับ backtest"""
        def signal(row):
            if self.entry_signal(row):
                return 1
            elif self.exit_signal(row):
                return 0
            return 0
        return signal


class TrendFollowStrategy(BaseStrategy):
    """กลยุทธ์ตามเทรนด์ — EMA crossover + MACD + ADX"""
    name = "Trend Following"

    def entry_signal(self, row):
        try:
            return (row["ema20"] > row["ema50"]
                    and row.get("adx", 0) > 25
                    and row.get("macd_diff", 0) > 0
                    and row.get("rsi", 50) < 70)
        except Exception:
            return False


class MeanReversionStrategy(BaseStrategy):
    """กลยุทธ์สวนกลับ — ซื้อ oversold ในเทรนด์ขึ้น"""
    name = "Mean Reversion"

    def entry_signal(self, row):
        try:
            return (row.get("rsi", 50) < 35
                    and row.get("bb_pct", 0.5) < 0.2
                    and row["close"] > row.get("sma200", row["close"]))
        except Exception:
            return False

    def exit_signal(self, row):
        try:
            return row.get("rsi", 50) > 60
        except Exception:
            return False


class BreakoutStrategy(BaseStrategy):
    """กลยุทธ์ทะลุกรอบ — breakout + volume"""
    name = "Breakout"

    def entry_signal(self, row):
        try:
            return (row.get("bb_pct", 0.5) > 0.95
                    and row.get("mfi", 50) > 60
                    and row.get("adx", 0) > 20)
        except Exception:
            return False


# registry ของกลยุทธ์ที่มี
STRATEGIES = {
    "trend": TrendFollowStrategy,
    "mean_reversion": MeanReversionStrategy,
    "breakout": BreakoutStrategy,
}


def get_strategy(name="trend"):
    """ดึง strategy instance ตามชื่อ"""
    cls = STRATEGIES.get(name, TrendFollowStrategy)
    return cls()


def list_strategies():
    """รายชื่อกลยุทธ์ที่มี"""
    return [{"key": k, "name": v.name} for k, v in STRATEGIES.items()]


def backtest_strategy(symbol, strategy_name="trend"):
    """backtest กลยุทธ์ที่เลือกกับสินค้า"""
    import sys, os
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from analysis.features import compute_features
    from analysis.backtest import run_backtest, walk_forward, advanced_metrics

    try:
        import yfinance as yf
        plain = symbol.split(":")[-1]
        yf_sym = plain + "=X" if (len(plain) == 6 and plain.isalpha()) else plain
        hist = yf.Ticker(yf_sym).history(period="2y")
    except Exception as e:
        return {"ok": False, "message": str(e)}

    result = compute_features(hist)
    if not result:
        return {"ok": False, "message": "ข้อมูลไม่พอ"}

    strat = get_strategy(strategy_name)
    df = strat.populate_indicators(hist)
    signal_func = strat.to_signal_func()

    bt = run_backtest(df, signal_func)
    wf = walk_forward(df)
    adv = advanced_metrics(df, signal_func)

    return {
        "ok": True,
        "strategy": strat.name,
        "symbol": symbol,
        "backtest": bt,
        "walk_forward": wf,
        "advanced": adv.get("metrics") if adv.get("ok") else None,
    }
