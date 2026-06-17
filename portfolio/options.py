"""
portfolio/options.py — Option Strategies (จากเอกสาร 08 Secured Put & Covered Call)

3 กลยุทธ์หลักตามเอกสาร Earthh Evans:
  1. Cash Secured Put (CSP) — รับ premium ระหว่างรอซื้อหุ้นราคาที่ต้องการ
  2. Covered Call (CC) — ถือหุ้นแล้วขาย call เก็บ premium
  3. Wheel Strategy — วน CSP → ถูก assign → CC → ถูก call away → วนใหม่

ดึง option chain จาก yfinance (ฟรี)
คำนวณ premium yield, breakeven, annualized return

หลักจากเอกสาร: เลือกหุ้นที่ "อยากถืออยู่แล้ว" ไม่ใช่แค่หวัง premium
"""
import sys
import os
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def get_option_chain(symbol, max_expirations=3):
    """
    ดึง option chain จาก yfinance
    คืน expirations พร้อม put/call ที่น่าสนใจ
    """
    try:
        import yfinance as yf
    except ImportError:
        return {"ok": False, "message": "ต้องติดตั้ง yfinance"}

    try:
        t = yf.Ticker(symbol)
        info = t.info
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        if not price:
            return {"ok": False, "message": f"ไม่พบราคา {symbol}"}

        expirations = t.options[:max_expirations]
        if not expirations:
            return {"ok": False, "message": f"{symbol} ไม่มี option chain"}

        result = {"ok": True, "symbol": symbol, "price": round(price, 2), "expirations": []}

        for exp in expirations:
            try:
                chain = t.option_chain(exp)
                exp_date = datetime.strptime(exp, "%Y-%m-%d")
                days = (exp_date - datetime.now()).days or 1

                # CSP: put ที่ strike ต่ำกว่าราคาปัจจุบัน (OTM put)
                puts = chain.puts
                csp_candidates = []
                for _, row in puts.iterrows():
                    strike = row["strike"]
                    if strike < price * 0.97 and strike > price * 0.85:  # OTM 3-15%
                        bid = row.get("bid", 0) or 0
                        if bid > 0:
                            premium_yield = bid / strike * 100
                            annualized = premium_yield * 365 / days
                            csp_candidates.append({
                                "strike": round(strike, 1),
                                "premium": round(bid, 2),
                                "yield_pct": round(premium_yield, 2),
                                "annualized": round(annualized, 1),
                                "breakeven": round(strike - bid, 2),
                                "discount": round((price - strike) / price * 100, 1),
                            })

                # CC: call ที่ strike สูงกว่าราคาปัจจุบัน (OTM call)
                calls = chain.calls
                cc_candidates = []
                for _, row in calls.iterrows():
                    strike = row["strike"]
                    if strike > price * 1.03 and strike < price * 1.15:  # OTM 3-15%
                        bid = row.get("bid", 0) or 0
                        if bid > 0:
                            premium_yield = bid / price * 100
                            annualized = premium_yield * 365 / days
                            cc_candidates.append({
                                "strike": round(strike, 1),
                                "premium": round(bid, 2),
                                "yield_pct": round(premium_yield, 2),
                                "annualized": round(annualized, 1),
                                "upside_cap": round((strike - price) / price * 100, 1),
                            })

                # เรียงตาม annualized yield เอา 3 อันดับ
                csp_candidates.sort(key=lambda x: x["annualized"], reverse=True)
                cc_candidates.sort(key=lambda x: x["annualized"], reverse=True)

                result["expirations"].append({
                    "date": exp,
                    "days": days,
                    "csp": csp_candidates[:3],
                    "cc": cc_candidates[:3],
                })
            except Exception:
                continue

        return result
    except Exception as e:
        return {"ok": False, "message": f"ดึง option ไม่ได้: {e}"}


def suggest_wheel(symbol):
    """
    แนะนำ Wheel Strategy สำหรับหุ้น 1 ตัว
    บอกว่าควรเริ่มจาก CSP ที่ strike ไหน
    """
    chain = get_option_chain(symbol, max_expirations=2)
    if not chain.get("ok"):
        return chain

    price = chain["price"]
    best_csp = None
    best_exp = None

    for exp in chain["expirations"]:
        if exp["csp"]:
            # เลือก CSP ที่ balance ระหว่าง yield กับ discount
            for csp in exp["csp"]:
                if 20 <= exp["days"] <= 45:  # sweet spot ตามเอกสาร
                    if best_csp is None or csp["annualized"] > best_csp["annualized"]:
                        best_csp = csp
                        best_exp = exp["date"]

    if not best_csp:
        return {"ok": True, "symbol": symbol, "price": price,
                "suggestion": "ยังไม่มี CSP ที่เหมาะสมในกรอบเวลา 20-45 วัน", "chain": chain}

    return {
        "ok": True, "symbol": symbol, "price": price,
        "wheel_plan": {
            "step1": f"ขาย Cash Secured Put strike ${best_csp['strike']} หมดอายุ {best_exp}",
            "premium": f"รับ premium ${best_csp['premium']}/หุ้น = yield {best_csp['yield_pct']}% ({best_csp['annualized']}% ต่อปี)",
            "breakeven": f"ต้นทุนจริงถ้าถูก assign = ${best_csp['breakeven']} (ถูกกว่าราคาตลาด {best_csp['discount']}%)",
            "step2": "ถ้าถูก assign (ได้หุ้น) → ขาย Covered Call เก็บ premium ต่อ",
            "step3": "ถ้าถูก call away (หุ้นถูกเรียกซื้อ) → กลับไป step 1",
        },
        "chain": chain,
    }


# ═══════════════════════════════════════════════════════
# QuantLib Greeks (จาก GitHub QuantLib_CLAUDE.md)
# คำนวณ Delta/Gamma/Vega/Theta/Rho ด้วย Black-Scholes
# ═══════════════════════════════════════════════════════

def calculate_greeks(spot, strike, days_to_expiry, volatility,
                     option_type="put", risk_free=0.04):
    """
    คำนวณ Option Greeks ด้วย QuantLib (Black-Scholes-Merton)
    ตาม blueprint ใน QuantLib_CLAUDE.md
    fallback: คำนวณเอง (Black-Scholes manual) ถ้าไม่มี QuantLib

    Greeks สำคัญสำหรับ CSP/Covered Call (จากเอกสาร 08):
      Delta = โอกาสถูก assign
      Theta = เวลาช่วยคนขาย (มูลค่าเสื่อม/วัน)
      Vega  = ไวต่อ IV
    """
    try:
        import QuantLib as ql

        today = ql.Date.todaysDate()
        ql.Settings.instance().evaluationDate = today
        maturity = today + int(max(days_to_expiry, 1))

        opt_type = ql.Option.Put if option_type == "put" else ql.Option.Call
        payoff = ql.PlainVanillaPayoff(opt_type, strike)
        exercise = ql.EuropeanExercise(maturity)
        option = ql.VanillaOption(payoff, exercise)

        spot_handle = ql.QuoteHandle(ql.SimpleQuote(spot))
        flat_ts = ql.YieldTermStructureHandle(
            ql.FlatForward(today, risk_free, ql.Actual365Fixed()))
        div_ts = ql.YieldTermStructureHandle(
            ql.FlatForward(today, 0.0, ql.Actual365Fixed()))
        vol_ts = ql.BlackVolTermStructureHandle(
            ql.BlackConstantVol(today, ql.NullCalendar(), volatility, ql.Actual365Fixed()))

        process = ql.BlackScholesMertonProcess(spot_handle, div_ts, flat_ts, vol_ts)
        option.setPricingEngine(ql.AnalyticEuropeanEngine(process))

        return {
            "ok": True, "engine": "quantlib",
            "price": round(option.NPV(), 3),
            "delta": round(option.delta(), 3),
            "gamma": round(option.gamma(), 4),
            "vega": round(option.vega() / 100, 3),   # per 1% vol
            "theta": round(option.theta() / 365, 3), # per day
            "rho": round(option.rho() / 100, 3),
            "assign_prob": round(abs(option.delta()) * 100, 0),  # Delta ≈ โอกาส assign
        }
    except ImportError:
        return _greeks_manual(spot, strike, days_to_expiry, volatility, option_type, risk_free)
    except Exception as e:
        return {"ok": False, "message": str(e)}


def _greeks_manual(spot, strike, days, vol, opt_type, rf):
    """Black-Scholes manual fallback"""
    import math
    from math import log, sqrt, exp
    try:
        from statistics import NormalDist
        N = NormalDist().cdf
        n = NormalDist().pdf
    except ImportError:
        return {"ok": False, "message": "ต้องการ Python 3.8+ หรือ QuantLib"}

    T = max(days, 1) / 365
    if vol <= 0 or T <= 0:
        return {"ok": False, "message": "ค่า vol/time ไม่ถูกต้อง"}

    d1 = (log(spot / strike) + (rf + vol**2 / 2) * T) / (vol * sqrt(T))
    d2 = d1 - vol * sqrt(T)

    if opt_type == "put":
        delta = N(d1) - 1
        price = strike * exp(-rf * T) * N(-d2) - spot * N(-d1)
        rho = -strike * T * exp(-rf * T) * N(-d2) / 100
    else:
        delta = N(d1)
        price = spot * N(d1) - strike * exp(-rf * T) * N(d2)
        rho = strike * T * exp(-rf * T) * N(d2) / 100

    gamma = n(d1) / (spot * vol * sqrt(T))
    vega = spot * n(d1) * sqrt(T) / 100
    theta = (-spot * n(d1) * vol / (2 * sqrt(T))) / 365

    return {
        "ok": True, "engine": "manual-bs",
        "price": round(price, 3),
        "delta": round(delta, 3),
        "gamma": round(gamma, 4),
        "vega": round(vega, 3),
        "theta": round(theta, 3),
        "rho": round(rho, 3),
        "assign_prob": round(abs(delta) * 100, 0),
    }


def wheel_with_greeks(symbol):
    """suggest_wheel + เพิ่ม Greeks ให้ CSP ที่แนะนำ"""
    result = suggest_wheel(symbol)
    if not result.get("ok") or "chain" not in result:
        return result
    chain = result["chain"]
    price = chain.get("price", 0)
    # เพิ่ม Greeks ให้ CSP แต่ละตัว
    for exp in chain.get("expirations", []):
        for csp in exp.get("csp", []):
            # ประมาณ IV จาก yield (rough)
            iv = min(max(csp.get("yield_pct", 5) / 100 * 4, 0.15), 1.5)
            g = calculate_greeks(price, csp["strike"], exp["days"], iv, "put")
            if g.get("ok"):
                csp["delta"] = g["delta"]
                csp["theta"] = g["theta"]
                csp["assign_prob"] = g["assign_prob"]
    return result
