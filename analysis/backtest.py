"""
analysis/backtest.py — Backtest Engine (แนวทาง quantstats + vectorbt จาก GitHub)

วัดผลกลยุทธ์ก่อนเทรดจริง — ตามที่ ChatGPT เน้น "Walk-Forward สำคัญมาก"
คำนวณ metrics มาตรฐานที่กองทุนใช้:
  - Total Return, CAGR
  - Sharpe Ratio (return ต่อความเสี่ยง)
  - Max Drawdown (ขาดทุนสูงสุด)
  - Win Rate

หลักการ (จากเอกสาร + ChatGPT):
  - Backtest สวยไม่พอ ต้องผ่าน Walk-Forward
  - ดู out-of-sample return ไม่ใช่แค่ in-sample
"""
import numpy as np
import pandas as pd


def run_backtest(df, signal_func=None, initial=10000):
    """
    Backtest กลยุทธ์ง่ายๆ บน DataFrame ที่มี features แล้ว
    signal_func(row) → 1 (long), 0 (cash), -1 (short)
    ถ้าไม่ระบุ ใช้ default: long เมื่อ EMA20>EMA50 + RSI<70
    """
    if df is None or len(df) < 50:
        return {"ok": False, "message": "ข้อมูลไม่พอ backtest"}

    df = df.copy()
    if signal_func is None:
        signal_func = _default_signal

    # สร้างสัญญาณ
    signals = []
    for _, row in df.iterrows():
        try:
            signals.append(signal_func(row))
        except Exception:
            signals.append(0)
    df["signal"] = signals

    # คำนวณ return
    df["returns"] = df["close"].pct_change()
    # position = signal ของแท่งก่อนหน้า (เข้าไม้หลังเห็นสัญญาณ)
    df["position"] = df["signal"].shift(1).fillna(0)
    df["strategy_returns"] = df["position"] * df["returns"]

    strat = df["strategy_returns"].dropna()
    if len(strat) < 10:
        return {"ok": False, "message": "สัญญาณไม่พอ"}

    # คำนวณ metrics
    total_return = (1 + strat).prod() - 1
    n_years = len(strat) / 252
    cagr = (1 + total_return) ** (1 / n_years) - 1 if n_years > 0 else 0

    # Sharpe (annualized)
    sharpe = (strat.mean() / strat.std() * np.sqrt(252)) if strat.std() > 0 else 0

    # Max Drawdown
    cum = (1 + strat).cumprod()
    running_max = cum.cummax()
    drawdown = (cum - running_max) / running_max
    max_dd = drawdown.min()

    # Win rate
    trades = strat[strat != 0]
    win_rate = (trades > 0).mean() * 100 if len(trades) > 0 else 0

    # เทียบ buy & hold
    bh_return = (df["close"].iloc[-1] / df["close"].iloc[0]) - 1

    return {
        "ok": True,
        "total_return": round(total_return * 100, 1),
        "cagr": round(cagr * 100, 1),
        "sharpe": round(float(sharpe), 2),
        "max_drawdown": round(max_dd * 100, 1),
        "win_rate": round(win_rate, 1),
        "trades": len(trades),
        "buy_hold_return": round(bh_return * 100, 1),
        "beat_buyhold": total_return > bh_return,
        "verdict": _bt_verdict(sharpe, max_dd),
    }


def _default_signal(row):
    """สัญญาณ default: trend following"""
    try:
        if row["ema20"] > row["ema50"] and row.get("rsi", 50) < 70:
            return 1
        return 0
    except Exception:
        return 0


def _bt_verdict(sharpe, max_dd):
    if sharpe >= 1.5 and max_dd > -0.20:
        return "ดีมาก — Sharpe สูง drawdown ต่ำ"
    elif sharpe >= 1.0:
        return "ดี — มี edge ที่ใช้ได้"
    elif sharpe >= 0.5:
        return "พอใช้ — ต้องปรับปรุง"
    else:
        return "ยังไม่ดี — กลยุทธ์นี้ยังไม่มี edge"


def walk_forward(df, n_splits=4):
    """
    Walk-Forward Validation (สำคัญมากตาม ChatGPT)
    แบ่งข้อมูลเป็นช่วง train→test เลื่อนไปเรื่อยๆ
    ถ้ากำไรทุกช่วง = น่าเชื่อถือ
    """
    if df is None or len(df) < 200:
        return {"ok": False, "message": "ต้องการข้อมูล 200+ แท่งสำหรับ walk-forward"}

    df = df.copy()
    window = len(df) // (n_splits + 1)
    results = []

    for i in range(n_splits):
        test_start = window * (i + 1)
        test_end = window * (i + 2)
        test_df = df.iloc[test_start:test_end]
        if len(test_df) < 20:
            continue
        bt = run_backtest(test_df)
        if bt.get("ok"):
            results.append({
                "period": i + 1,
                "return": bt["total_return"],
                "sharpe": bt["sharpe"],
                "max_dd": bt["max_drawdown"],
            })

    if not results:
        return {"ok": False, "message": "ไม่สามารถทำ walk-forward ได้"}

    # ผ่านทุกช่วงไหม
    profitable_periods = sum(1 for r in results if r["return"] > 0)
    consistency = profitable_periods / len(results) * 100

    return {
        "ok": True,
        "periods": results,
        "profitable_periods": profitable_periods,
        "total_periods": len(results),
        "consistency": round(consistency, 0),
        "verdict": ("น่าเชื่อถือ — กำไรสม่ำเสมอทุกช่วง" if consistency >= 75
                    else "ระวัง — กำไรไม่สม่ำเสมอ อาจ overfit" if consistency >= 50
                    else "ไม่ผ่าน — กลยุทธ์ไม่เสถียร"),
    }


# ═══════════════════════════════════════════════════════
# quantstats integration (จาก GitHub quantstats_CLAUDE.md)
# เพิ่ม metrics ระดับมืออาชีพ + HTML tearsheet
# ═══════════════════════════════════════════════════════

def advanced_metrics(df, signal_func=None):
    """
    คำนวณ metrics ขั้นสูงแบบ quantstats
    Sortino, Calmar, Kelly, Risk of Ruin, Monte Carlo
    (มี fallback ถ้าไม่มี quantstats)
    """
    if df is None or len(df) < 50:
        return {"ok": False, "message": "ข้อมูลไม่พอ"}

    df = df.copy()
    if signal_func is None:
        signal_func = _default_signal
    # ใช้ apply แทน iterrows (เร็วกว่า — pandas CLAUDE.md)
    df["signal"] = df.apply(lambda row: _safe_signal(signal_func, row), axis=1)
    df["returns"] = df["close"].pct_change()
    df["position"] = df["signal"].shift(1).fillna(0)
    strat = (df["position"] * df["returns"]).dropna()

    if len(strat) < 10:
        return {"ok": False, "message": "สัญญาณไม่พอ"}

    # quantstats ต้องการ DatetimeIndex
    try:
        import pandas as pd
        if not isinstance(strat.index, pd.DatetimeIndex):
            strat.index = pd.date_range(end=pd.Timestamp.today(), periods=len(strat), freq="D")
    except Exception:
        pass

    try:
        import quantstats as qs
        metrics = {
            "sharpe": round(float(qs.stats.sharpe(strat)), 2),
            "sortino": round(float(qs.stats.sortino(strat)), 2),
            "calmar": round(float(qs.stats.calmar(strat)), 2),
            "max_drawdown": round(float(qs.stats.max_drawdown(strat)) * 100, 1),
            "win_rate": round(float(qs.stats.win_rate(strat)) * 100, 1),
            "kelly": round(float(qs.stats.kelly_criterion(strat)) * 100, 1),
            "risk_of_ruin": round(float(qs.stats.risk_of_ruin(strat)) * 100, 2),
            "profit_factor": round(float(qs.stats.profit_factor(strat)), 2),
            "cagr": round(float(qs.stats.cagr(strat)) * 100, 1),
            "volatility": round(float(qs.stats.volatility(strat)) * 100, 1),
            "engine": "quantstats",
        }
        # Monte Carlo
        try:
            mc = qs.stats.monte_carlo(strat, sims=500) if hasattr(qs.stats, "monte_carlo") else None
        except Exception:
            mc = None
        return {"ok": True, "metrics": metrics, "verdict": _adv_verdict(metrics)}
    except ImportError:
        return _fallback_advanced(strat)


def _safe_signal(fn, row):
    try: return fn(row)
    except Exception: return 0


def _fallback_advanced(strat):
    """คำนวณเองถ้าไม่มี quantstats"""
    import numpy as np
    ann = np.sqrt(252)
    mean, std = strat.mean(), strat.std()
    downside = strat[strat < 0].std()
    cum = (1 + strat).cumprod()
    dd = ((cum - cum.cummax()) / cum.cummax()).min()
    wins = strat[strat > 0]
    losses = strat[strat < 0]
    wr = len(wins) / len(strat[strat != 0]) if len(strat[strat != 0]) else 0
    metrics = {
        "sharpe": round(mean / std * ann, 2) if std else 0,
        "sortino": round(mean / downside * ann, 2) if downside else 0,
        "calmar": round((mean * 252) / abs(dd), 2) if dd else 0,
        "max_drawdown": round(dd * 100, 1),
        "win_rate": round(wr * 100, 1),
        "kelly": round((wr - (1 - wr)) * 100, 1),
        "profit_factor": round(wins.sum() / abs(losses.sum()), 2) if len(losses) and losses.sum() else 0,
        "cagr": round(((1 + strat).prod() ** (252 / len(strat)) - 1) * 100, 1),
        "volatility": round(std * ann * 100, 1),
        "engine": "manual",
    }
    return {"ok": True, "metrics": metrics, "verdict": _adv_verdict(metrics)}


def _adv_verdict(m):
    if m["sharpe"] >= 1.5 and m["sortino"] >= 2.0:
        return "ดีเยี่ยม — Sharpe/Sortino สูง น่าพัฒนาต่อ"
    elif m["sharpe"] >= 1.0:
        return "ดี — มี edge ที่ใช้ได้"
    elif m["sharpe"] >= 0.5:
        return "พอใช้ — ต้องปรับปรุง"
    return "ยังไม่มี edge"


def generate_html_report(symbol, df, signal_func=None, output_dir="data/reports"):
    """
    สร้าง HTML tearsheet ด้วย quantstats (เทียบ benchmark)
    คืน path ของไฟล์
    """
    import os
    if df is None or len(df) < 50:
        return {"ok": False, "message": "ข้อมูลไม่พอ"}
    df = df.copy()
    if signal_func is None:
        signal_func = _default_signal
    # ใช้ apply แทน iterrows (เร็วกว่า — pandas CLAUDE.md)
    df["signal"] = df.apply(lambda row: _safe_signal(signal_func, row), axis=1)
    df["returns"] = df["close"].pct_change()
    df["position"] = df["signal"].shift(1).fillna(0)
    strat = (df["position"] * df["returns"]).dropna()
    strat.index = df.index[-len(strat):]

    try:
        import quantstats as qs
        os.makedirs(output_dir, exist_ok=True)
        path = os.path.join(output_dir, f"{symbol.replace(':','_')}_report.html")
        qs.reports.html(strat, output=path, title=f"{symbol} Strategy Report")
        return {"ok": True, "path": path, "message": "สร้าง HTML report สำเร็จ"}
    except ImportError:
        return {"ok": False, "message": "ติดตั้ง quantstats: pip install quantstats"}
    except Exception as e:
        return {"ok": False, "message": str(e)}
