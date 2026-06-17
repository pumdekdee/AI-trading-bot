import ollama
import json
import re
import csv
import os
from datetime import datetime

RD_REPORT_FILE = "rd_report.txt"
WEIGHT_FILE    = "agent_weights.json"


# ==============================
# Helper
# ==============================

def load_log(log_file="trading_log.csv"):
    """โหลด trading log"""
    if not os.path.exists(log_file):
        return []
    with open(log_file, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def parse_json_safe(text):
    text = text.replace("```json","").replace("```","").strip()
    try:
        return json.loads(text)
    except:
        pass
    try:
        match = re.search(r'\{.*?\}', text, re.DOTALL)
        if match:
            return json.loads(match.group())
    except:
        pass
    return {}


def ask_rd_agent(role, task, data_summary):
    """ถาม R&D agent"""
    prompt = f"""
You are the {role} of an AI Trading Fund R&D Department.

Your task: {task}

Trading data summary:
{data_summary}

Reply ONLY in JSON:
{{"findings": "max 30 words", "recommendation": "max 20 words", "priority": "HIGH or MEDIUM or LOW"}}
"""
    try:
        response = ollama.chat(
            model="qwen3:30b",
            messages=[{"role": "user", "content": prompt}]
        )
        text   = response['message']['content'].strip()
        result = parse_json_safe(text)
        return {
            "findings"      : str(result.get("findings",       "No findings")),
            "recommendation": str(result.get("recommendation", "No recommendation")),
            "priority"      : str(result.get("priority",       "LOW")),
        }
    except Exception as e:
        return {"findings": f"Error: {e}", "recommendation": "-", "priority": "LOW"}


# ==============================
# 4 R&D Analysts
# ==============================

def performance_analyst(logs):
    """วิเคราะห์ performance — win rate, P&L"""
    print("    📊 Performance Analyst กำลังวิเคราะห์...")

    total       = len(logs)
    approved    = [l for l in logs if l.get("approved") == "True"]
    buy_trades  = [l for l in approved if l.get("action") == "BUY"]
    sell_trades = [l for l in approved if l.get("action") == "SELL"]

    summary = f"""
Total signals  : {total}
Approved trades: {len(approved)}
BUY trades     : {len(buy_trades)}
SELL trades    : {len(sell_trades)}
HOLD (rejected): {total - len(approved)}
Approval rate  : {round(len(approved)/total*100, 1) if total > 0 else 0}%
"""

    result = ask_rd_agent(
        role = "Performance Analyst",
        task = "Analyze trading performance metrics and identify strengths/weaknesses",
        data_summary = summary
    )

    print(f"      Findings: {result['findings']}")
    return {"analyst": "Performance", **result, "raw": summary}


def pattern_researcher(logs):
    """ค้นหา pattern ที่ได้กำไรบ่อย"""
    print("    🔮 Pattern Researcher กำลังวิเคราะห์...")

    # นับ pattern จาก trend + action
    up_buy   = len([l for l in logs if l.get("trend") == "UP"   and l.get("action") == "BUY"])
    up_sell  = len([l for l in logs if l.get("trend") == "UP"   and l.get("action") == "SELL"])
    dn_buy   = len([l for l in logs if l.get("trend") == "DOWN" and l.get("action") == "BUY"])
    dn_sell  = len([l for l in logs if l.get("trend") == "DOWN" and l.get("action") == "SELL"])

    # RSI zones
    rsi_low  = len([l for l in logs if float(l.get("rsi", 50)) < 30])
    rsi_high = len([l for l in logs if float(l.get("rsi", 50)) > 70])
    rsi_mid  = len(logs) - rsi_low - rsi_high

    summary = f"""
Trend + Action combinations:
- UP trend   + BUY  : {up_buy}
- UP trend   + SELL : {up_sell}
- DOWN trend + BUY  : {dn_buy}
- DOWN trend + SELL : {dn_sell}

RSI zones when signals fired:
- Oversold  (RSI < 30) : {rsi_low}
- Neutral   (30-70)    : {rsi_mid}
- Overbought (RSI > 70): {rsi_high}
"""

    result = ask_rd_agent(
        role = "Pattern Researcher",
        task = "Find which market conditions produce the most signals and identify best entry patterns",
        data_summary = summary
    )

    print(f"      Findings: {result['findings']}")
    return {"analyst": "Pattern", **result, "raw": summary}


def strategy_optimizer(logs):
    """แนะนำปรับ weight ของ agent"""
    print("    ⚙️  Strategy Optimizer กำลังวิเคราะห์...")

    approved = len([l for l in logs if l.get("approved") == "True"])
    rejected = len(logs) - approved
    total    = len(logs)

    # เช็ค R/R ratio เฉลี่ย
    rr_list = []
    for l in logs:
        try:
            rr = float(l.get("rr_ratio", 0))
            if rr > 0:
                rr_list.append(rr)
        except:
            pass
    avg_rr = round(sum(rr_list)/len(rr_list), 2) if rr_list else 0

    summary = f"""
Total signals    : {total}
Approved         : {approved} ({round(approved/total*100,1) if total>0 else 0}%)
Rejected by Risk : {rejected}
Average R/R ratio: {avg_rr}
Target R/R       : 1.5 minimum
"""

    result = ask_rd_agent(
        role = "Strategy Optimizer",
        task = "Analyze if current strategy parameters need adjustment and suggest improvements",
        data_summary = summary
    )

    print(f"      Findings: {result['findings']}")
    return {"analyst": "Strategy", **result, "raw": summary}


def risk_reviewer(logs):
    """ตรวจสอบ risk และ drawdown"""
    print("    ⚠️  Risk Reviewer กำลังวิเคราะห์...")

    # หา consecutive HOLDs (losing streak pattern)
    actions       = [l.get("action","HOLD") for l in logs[-20:]]
    hold_streak   = 0
    max_streak    = 0
    for a in actions:
        if a == "HOLD":
            hold_streak += 1
            max_streak   = max(max_streak, hold_streak)
        else:
            hold_streak  = 0

    # เช็ค SL ที่ใช้
    sl_list = []
    for l in logs:
        try:
            sl = float(l.get("sl_pips", 0))
            if sl > 0:
                sl_list.append(sl)
        except:
            pass
    avg_sl = round(sum(sl_list)/len(sl_list), 1) if sl_list else 0

    summary = f"""
Last 20 signals analyzed:
- Max HOLD streak : {max_streak}
- Average SL      : {avg_sl} pips
- Total logs      : {len(logs)}
- Recent actions  : {', '.join(actions[-10:])}
"""

    result = ask_rd_agent(
        role = "Risk Reviewer",
        task = "Review risk parameters and identify if current SL/TP settings need adjustment",
        data_summary = summary
    )

    print(f"      Findings: {result['findings']}")
    return {"analyst": "Risk", **result, "raw": summary}


# ==============================
# R&D Chief — รวมรายงาน
# ==============================

def run_rd():
    """รัน R&D Department ทั้งหมด"""
    print(f"\n{'='*40}")
    print(f"🔬 R&D Department เริ่มวิเคราะห์...")
    print(f"{'='*40}")

    logs = load_log()

    if len(logs) < 5:
        print(f"  ⚠️ Log ยังน้อยเกินไป ({len(logs)} records)")
        print(f"  ต้องการอย่างน้อย 5 records")
        return None

    print(f"  📂 โหลด {len(logs)} records จาก log\n")

    # รัน 4 analysts
    perf    = performance_analyst(logs)
    print()
    pattern = pattern_researcher(logs)
    print()
    strategy= strategy_optimizer(logs)
    print()
    risk    = risk_reviewer(logs)

    # R&D Chief สรุป
    print(f"\n  📝 R&D Chief กำลังสรุปรายงาน...")

    all_findings = f"""
Performance: {perf['findings']} → {perf['recommendation']}
Pattern    : {pattern['findings']} → {pattern['recommendation']}
Strategy   : {strategy['findings']} → {strategy['recommendation']}
Risk       : {risk['findings']} → {risk['recommendation']}
"""

    chief_prompt = f"""
You are the R&D Chief of an AI Trading Fund.
Summarize these analyst reports into actionable recommendations:

{all_findings}

Reply ONLY in JSON:
{{
  "overall_health": "GOOD or FAIR or POOR",
  "top_priority"  : "most important action in 20 words",
  "quick_wins"    : "easy improvements in 20 words",
  "warning"       : "any red flags in 15 words"
}}
"""

    try:
        response = ollama.chat(
            model="qwen3:30b",
            messages=[{"role": "user", "content": chief_prompt}]
        )
        text   = response['message']['content'].strip()
        chief  = parse_json_safe(text)
    except:
        chief  = {
            "overall_health": "FAIR",
            "top_priority"  : "Collect more data for better analysis",
            "quick_wins"    : "Monitor win rate trends",
            "warning"       : "Insufficient data for conclusions",
        }

    # บันทึกรายงาน
    save_rd_report(perf, pattern, strategy, risk, chief, len(logs))

    # แสดงสรุป
    health_icon = {"GOOD": "🟢", "FAIR": "🟡", "POOR": "🔴"}.get(
        chief.get("overall_health","FAIR"), "🟡"
    )

    print(f"\n{'='*40}")
    print(f"  {health_icon} Fund Health : {chief.get('overall_health','FAIR')}")
    print(f"  🎯 Priority  : {chief.get('top_priority','-')}")
    print(f"  ✨ Quick Win : {chief.get('quick_wins','-')}")
    print(f"  ⚠️  Warning  : {chief.get('warning','-')}")
    print(f"\n  📄 รายงานบันทึกที่ {RD_REPORT_FILE}")

    return chief


def save_rd_report(perf, pattern, strategy, risk, chief, total_logs):
    """บันทึกรายงาน R&D ลงไฟล์"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    with open(RD_REPORT_FILE, "a", encoding="utf-8") as f:
        f.write(f"\n{'='*50}\n")
        f.write(f"R&D Report — {now}\n")
        f.write(f"Total logs analyzed: {total_logs}\n")
        f.write(f"{'='*50}\n\n")

        for analyst in [perf, pattern, strategy, risk]:
            f.write(f"[{analyst['analyst']}]\n")
            f.write(f"Findings      : {analyst['findings']}\n")
            f.write(f"Recommendation: {analyst['recommendation']}\n")
            f.write(f"Priority      : {analyst['priority']}\n\n")

        f.write(f"[R&D Chief Summary]\n")
        f.write(f"Health    : {chief.get('overall_health','-')}\n")
        f.write(f"Priority  : {chief.get('top_priority','-')}\n")
        f.write(f"Quick Win : {chief.get('quick_wins','-')}\n")
        f.write(f"Warning   : {chief.get('warning','-')}\n")

