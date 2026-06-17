"""
chat/assistant.py — AI Chat ผ่านเว็บ (คุย Qwen ได้เลย ไม่ต้องเปิด terminal)

ตอบคำถามเกี่ยวกับตลาด โดยอ่านข้อมูลจากระบบจริง:
  - สัญญาณล่าสุดจาก recorder
  - ความรู้จาก Knowledge Base
  - สถิติความแม่นยำ

เรียก Ollama API ตรงๆ
"""
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MODEL = "qwen3:30b"


def _gather_context():
    """รวบรวมข้อมูลปัจจุบันให้ AI ตอบได้แม่น"""
    context_parts = []

    try:
        from learning.recorder import get_signals, get_stats
        signals = get_signals(limit=10)
        if signals:
            sig_txt = "\n".join(
                f"- {s['symbol']}: {s['action']} ({s['confidence']}%) {' '.join(s.get('reasons',[])[:1])}"
                for s in signals[:8]
            )
            context_parts.append(f"สัญญาณล่าสุด:\n{sig_txt}")

        stats = get_stats()
        if stats["total"] > 0:
            context_parts.append(f"ความแม่นยำระบบ: {stats['win_rate']}% จาก {stats['total']} สัญญาณ")
    except Exception:
        pass

    try:
        from knowledge.base import get_all_topics
        topics = get_all_topics()
        if topics:
            kb_txt = "\n".join(f"- {t['topic']}: {t['content']} ({t['sentiment']})" for t in topics[:6])
            context_parts.append(f"ความรู้ล่าสุด:\n{kb_txt}")
    except Exception:
        pass

    return "\n\n".join(context_parts) if context_parts else "ยังไม่มีข้อมูลในระบบ"


def chat(message, history=None):
    """
    คุยกับ AI — message คือคำถามผู้ใช้
    history = [{role, content}] ประวัติการคุย (optional)
    """
    try:
        import ollama
    except ImportError:
        return "ยังไม่ได้ติดตั้ง ollama (pip install ollama)"

    context = _gather_context()

    system = f"""คุณคือผู้ช่วยวิเคราะห์การลงทุนของกองทุน AI Trading Fund
ตอบเป็นภาษาไทย กระชับ ตรงประเด็น

ข้อมูลปัจจุบันในระบบ:
{context}

ใช้ข้อมูลนี้ตอบคำถาม ถ้าไม่มีข้อมูลให้บอกตรงๆ อย่าเดา"""

    messages = [{"role": "system", "content": system}]
    if history:
        messages.extend(history[-6:])  # เก็บประวัติ 6 ข้อความล่าสุด
    messages.append({"role": "user", "content": message})

    try:
        resp = ollama.chat(model=MODEL, messages=messages)
        return resp["message"]["content"]
    except Exception as e:
        return f"ขออภัย เชื่อมต่อ AI ไม่ได้: {e}\n(เช็คว่า ollama รันอยู่ และมีโมเดล {MODEL})"
