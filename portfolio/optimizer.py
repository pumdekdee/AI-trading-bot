"""
portfolio/optimizer.py — Portfolio Optimizer (จาก GitHub PyPortfolioOpt README)

หา weight ที่เหมาะที่สุดของพอร์ต:
  - Max Sharpe Ratio (return ต่อความเสี่ยงดีสุด)
  - Min Volatility (เสี่ยงต่ำสุด)
  - Hierarchical Risk Parity (HRP) — เหมาะพอร์ตที่ correlate กัน
  - Efficient Frontier (เส้นพอร์ตที่ดีที่สุด)

หลักการ Markowitz (จากเอกสาร Asset Allocation Part 5):
  "ไม่ได้หาหุ้นที่ดีที่สุด แต่หาชุดสินทรัพย์ที่อยู่ด้วยกันแล้วดีที่สุด"

fallback: equal weight ถ้าไม่มี PyPortfolioOpt
"""
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _fetch_price_history(symbols, period="1y"):
    """ดึงราคาย้อนหลังของหลาย symbol เป็น DataFrame"""
    try:
        import yfinance as yf
        import pandas as pd
    except ImportError:
        return None

    prices = {}
    for sym in symbols:
        try:
            plain = sym.split(":")[-1]
            yf_sym = plain
            if "/" in sym or (len(plain) == 6 and plain.isalpha()):
                yf_sym = plain.replace("/", "") + "=X"
            hist = yf.Ticker(yf_sym).history(period=period)
            if len(hist) > 50:
                prices[sym] = hist["Close"]
        except Exception:
            continue

    if len(prices) < 2:
        return None
    return pd.DataFrame(prices).dropna()


def optimize_portfolio(symbols, method="max_sharpe"):
    """
    หา optimal weights ของพอร์ต
    method: max_sharpe | min_volatility | hrp
    """
    if len(symbols) < 2:
        return {"ok": False, "message": "ต้องมีอย่างน้อย 2 สินทรัพย์"}

    prices = _fetch_price_history(symbols)
    if prices is None or len(prices.columns) < 2:
        return {"ok": False, "message": "ดึงราคาไม่พอ (ต้องการ 2+ สินทรัพย์ที่มีข้อมูล)"}

    try:
        from pypfopt import EfficientFrontier, risk_models, expected_returns, HRPOpt

        mu = expected_returns.mean_historical_return(prices)
        S = risk_models.sample_cov(prices)

        if method == "hrp":
            returns = prices.pct_change().dropna()
            hrp = HRPOpt(returns)
            weights = hrp.optimize()
            perf = hrp.portfolio_performance()
        else:
            ef = EfficientFrontier(mu, S)
            if method == "min_volatility":
                ef.min_volatility()
            else:
                ef.max_sharpe()
            weights = ef.clean_weights()
            perf = ef.portfolio_performance()

        # perf = (expected_return, volatility, sharpe)
        weights_clean = {k: round(v * 100, 1) for k, v in weights.items() if v > 0.005}

        return {
            "ok": True,
            "method": method,
            "weights": weights_clean,
            "expected_return": round(perf[0] * 100, 1),
            "volatility": round(perf[1] * 100, 1),
            "sharpe": round(perf[2], 2),
            "engine": "pypfopt",
            "verdict": _opt_verdict(perf[2]),
        }
    except ImportError:
        return _fallback_optimize(prices, symbols)
    except Exception as e:
        return {"ok": False, "message": f"optimize ผิดพลาด: {e}"}


def _fallback_optimize(prices, symbols):
    """equal weight + คำนวณ metrics เองถ้าไม่มี pypfopt"""
    import numpy as np
    returns = prices.pct_change().dropna()
    n = len(prices.columns)
    w = 1 / n
    port_ret = returns.mean(axis=1)
    ann_ret = port_ret.mean() * 252
    ann_vol = port_ret.std() * np.sqrt(252)
    sharpe = ann_ret / ann_vol if ann_vol else 0
    return {
        "ok": True, "method": "equal_weight",
        "weights": {s: round(w * 100, 1) for s in prices.columns},
        "expected_return": round(ann_ret * 100, 1),
        "volatility": round(ann_vol * 100, 1),
        "sharpe": round(sharpe, 2),
        "engine": "equal-weight-fallback",
        "verdict": "ติดตั้ง PyPortfolioOpt เพื่อ optimize เต็มรูปแบบ",
    }


def _opt_verdict(sharpe):
    if sharpe >= 2.0:
        return "พอร์ตยอดเยี่ยม — risk-adjusted return สูงมาก"
    elif sharpe >= 1.0:
        return "พอร์ตดี — สมดุล return/risk"
    elif sharpe >= 0.5:
        return "พอใช้ — พิจารณาปรับสัดส่วน"
    return "ควรปรับพอร์ต — Sharpe ต่ำ"


def optimize_current_portfolio(method="max_sharpe"):
    """optimize พอร์ตที่ถืออยู่จริง"""
    from portfolio.paper import get_portfolio
    pf = get_portfolio(with_prices=False)
    positions = pf["stock"] + pf["forex"]
    symbols = [p.get("tv_symbol", p["symbol"]) for p in positions]
    if len(symbols) < 2:
        return {"ok": False, "message": "พอร์ตต้องมีอย่างน้อย 2 ตัวเพื่อ optimize"}
    result = optimize_portfolio(symbols, method)
    # เทียบกับสัดส่วนปัจจุบัน
    if result.get("ok"):
        total = sum(p.get("value", p["price"] * p["quantity"]) for p in positions)
        current = {}
        for p in positions:
            val = p.get("value", p["price"] * p["quantity"])
            current[p.get("tv_symbol", p["symbol"])] = round(val / total * 100, 1) if total else 0
        result["current_weights"] = current
    return result
