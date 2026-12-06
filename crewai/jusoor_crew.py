import json
import os
import requests
from crewai import Agent, Task, Crew, Process, LLM

SUPABASE_URL = os.environ.get("JUSOOR_SB_URL", "https://" + "qqblgfwujlvvngknaqow" + ".supabase.co")
SUPABASE_KEY = os.environ.get("JUSOOR_SB_KEY", "sb_publishable_DX-RX0_67fsD6Ilc4KBC_w_oZ2hHjuM")

def fetch_jusoor_data():
    headers = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}
    url = f"{SUPABASE_URL}/rest/v1/jusoor_state?id=eq.main&select=data"
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    rows = resp.json()
    data = rows[0].get("data", {}) if rows else {}
    gaps = data.get("gaps", []) if isinstance(data, dict) else []
    complaints = data.get("complaints", []) if isinstance(data, dict) else []
    if not complaints:
        c_resp = requests.get(f"{SUPABASE_URL}/rest/v1/complaints?select=*&limit=50", headers=headers, timeout=15)
        if c_resp.ok:
            complaints = c_resp.json()
    return gaps, complaints

def send_telegram(text: str):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    base_url = "https://" + "api.telegram" + ".org"
    url = f"{base_url}/bot{token}/sendMessage"
    for i in range(0, len(text), 4000):
        chunk = text[i:i + 4000]
        resp = requests.post(url, json={"chat_id": chat_id, "text": chunk}, timeout=30)
        resp.raise_for_status()

def publish_to_supabase(summary: str):
    headers = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}", "Content-Type": "application/json", "Prefer": "return=minimal"}
    try:
        r_notif = requests.post(f"{SUPABASE_URL}/rest/v1/notifications", headers=headers, json={"type": "crewai_brief", "title": "تقرير فريق CrewAI", "body": summary}, timeout=30)
        if not r_notif.ok:
            print("Supabase notifications warning:", r_notif.status_code, r_notif.text)
    except Exception as e:
        print("Supabase notifications error:", e)
    try:
        r_audit = requests.post(f"{SUPABASE_URL}/rest/v1/audit_events", headers=headers, json={"action": "crewai_run", "actor": "crewai", "details": summary[:1000]}, timeout=30)
        if not r_audit.ok:
            r_audit = requests.post(f"{SUPABASE_URL}/rest/v1/audit_events", headers=headers, json={"event_type": "crewai_run", "actor": "crewai", "actor_role": "system", "payload": {"summary": summary[:1000]}}, timeout=30)
            if not r_audit.ok:
                print("Supabase audit_events warning:", r_audit.status_code, r_audit.text)
    except Exception as e:
        print("Supabase audit_events error:", e)

def main():
    gaps, complaints = fetch_jusoor_data()
    context_payload = json.dumps(
        {
            "gaps_count": len(gaps),
            "gaps": gaps[:40],
            "complaints_count": len(complaints),
            "complaints": complaints[:30],
        },
        ensure_ascii=False,
    )

    llm = LLM(
        model="gemini/gemini-3.5-flash-lite",
        api_key=os.environ["GEMINI_API_KEY"],
    )

    field_agent = Agent(
        role="محلل الفجوات الميدانية FIELD-05",
        goal="تحليل الفجوات الميدانية والشكاوى المسجلة في مشروع جسور وتحديد الأولويات الحرجة جغرافياً وقطاعياً.",
        backstory="خبير ميداني في الاستجابة الإنسانية وتحليل البيانات لتحديد الاحتياجات الأشد إلحاحاً وشكاوى المستفيدين.",
        llm=llm,
        verbose=True,
    )

    rev_agent = Agent(
        role="مصمم الشراكات REV-04",
        goal="تصميم حلول تمويل وشراكات عملية لسد الفجوات الميدانية ومعالجة الشكاوى ذات الأولوية.",
        backstory="متخصص في بناء الشراكات مع المانحين والقطاع الخاص والمنظمات المحلية لتمويل التدخلات الميدانية.",
        llm=llm,
        verbose=True,
    )

    ops_agent = Agent(
        role="مدير العمليات OPS-01",
        goal="تجميع التحليل الميداني ومقترحات الشراكات في ملخص تنفيذي يومي واضح ومباشر باللغة العربية.",
        backstory="مدير عمليات استراتيجية يحول التحليلات إلى خطة عمل تنفيذية مختصرة لمتخذي القرار.",
        llm=llm,
        verbose=True,
    )

    task_field = Task(
        description=f"حلّل بيانات الفجوات والشكاوى التالية من قاعدة بيانات مشروع جسور وحدد أبرز 5 أولويات عاجلة والأنماط المتكررة في الشكاوى:\n{context_payload}",
        expected_output="تقرير تحليلي بالعربية يوضح الفجوات الحرجة والشكاوى الرئيسية وأولويات التدخل.",
        agent=field_agent,
    )

    task_rev = Task(
        description="بناءً على تحليل الفجوات والشكاوى، اقترح فرص شراكات وتمويل محددة وقابلة للتنفيذ الفوري لكل أولوية.",
        expected_output="قائمة مقترحات شراكات وتمويل عملية ومرتبطة بالفجوات المحددة.",
        agent=rev_agent,
        context=[task_field],
    )

    task_ops = Task(
        description="أعد الملخص التنفيذي اليومي النهائي باللغة العربية لفريق مشروع جسور بحيث يكون مختصراً ومنظماً ومناسباً للإرسال عبر تيليجرام، مع إبراز: (1) وضع الفجوات والشكاوى، (2) الأولويات العاجلة، (3) خطة الشراكات والخطوات التنفيذية لليوم.",
        expected_output="ملخص تنفيذي يومي باللغة العربية جاهز للإرسال إلى تيليجرام.",
        agent=ops_agent,
        context=[task_field, task_rev],
    )

    crew = Crew(
        agents=[field_agent, rev_agent, ops_agent],
        tasks=[task_field, task_rev, task_ops],
        process=Process.sequential,
        verbose=True,
    )

    result = crew.kickoff()
    summary = str(result).strip()
    print(summary)
    send_telegram(summary)
    publish_to_supabase(summary)

if __name__ == "__main__":
    main()  
