import os
from datetime import datetime, timezone
import requests
from crewai import Agent, Task, Crew, Process, LLM


def send_telegram(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("Warning: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set; skipping Telegram notification.")
        return
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for i in range(0, len(text), 4000):
        resp = requests.post(
            url,
            json={"chat_id": chat_id, "text": text[i : i + 4000]},
            timeout=30,
        )
        resp.raise_for_status()


def read_file_safe(path: str, max_chars: int = 45000) -> str:
    if not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    if len(content) > max_chars:
        return content[:max_chars] + "\n\n... [TRUNCATED] ..."
    return content


def main() -> None:
    llm = LLM(
        model="gemini/gemini-3.5-flash-lite",
        api_key=os.environ["GEMINI_API_KEY"],
    )

    index_html = read_file_safe("index.html", max_chars=45000)
    prev_report = read_file_safe("docs/audits/DEV_AGENT_REPORT.md", max_chars=8000)
    today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    reviewer = Agent(
        role="مراجع الكود والأمان (Code & Security Reviewer)",
        goal="مراجعة index.html لاكتشاف أي ثغرات أمنية أو أخطاء برمجية أو مشاكل في الأداء وإمكانية الوصول.",
        backstory="مهندس أمن سيبراني ومراجع كود خبير في تطبيقات الويب الحديثة وواجهات HTML/JS.",
        llm=llm,
        verbose=True,
    )

    developer = Agent(
        role="مهندس التطوير (Development Engineer)",
        goal="اقتراح وصياغة تحسينات برمجية وتوثيقية دقيقة وقابلة للتنفيذ لملفات المشروع.",
        backstory="مطور ويب متمرس يحوّل ملاحظات المراجعة إلى حلول نظيفة وموثقة بدقة.",
        llm=llm,
        verbose=True,
    )

    qa_auditor = Agent(
        role="مدقق الجودة (QA Auditor)",
        goal="التحقق من دقة التحسينات والتقرير النهائي وخلوهما من الأخطاء قبل اعتمادهما.",
        backstory="مهندس ضمان جودة دقيق يراجع المخرجات البرمجية والتوثيقية لضمان الجاهزية.",
        llm=llm,
        verbose=True,
    )

    review_task = Task(
        description=(
            f"راجع محتوى ملف index.html التالي بدقة:\n\n```html\n{index_html}\n```\n\n"
            "استخرج أهم الملاحظات حول: (1) الأمان (مثل XSS أو التعامل مع المدخلات)، "
            "(2) جودة الكود وبنية HTML/JS، (3) الأداء وتجربة المستخدم وإمكانية الوصول."
        ),
        expected_output="قائمة منظمة بالملاحظات الأمنية والبرمجية والتوثيقية مع الإشارة إلى المواضع الدقيقة.",
        agent=reviewer,
    )

    dev_task = Task(
        description=(
            "بناءً على تقرير المراجعة، اقترح تحسينات برمجية وتوثيقية دقيقة لملفات المشروع، "
            "وحدّث محتوى التقرير التقني docs/audits/DEV_AGENT_REPORT.md ليشمل خطوات الإصلاح المقترحة.\n\n"
            f"التقرير السابق (إن وجد):\n{prev_report or 'لا يوجد تقرير سابق.'}"
        ),
        expected_output="مسودة محدثة ومنظمة لتقرير التحسينات البرمجية والتوثيقية.",
        agent=developer,
        context=[review_task],
    )

    qa_task = Task(
        description=(
            f"دقّق مسودة التقرير والتحسينات وتأكد من دقتها ووضوحها بتاريخ {today_utc}. "
            "أخرج التقرير النهائي بصيغة Markdown نظيفة وجاهزة للحفظ في docs/audits/DEV_AGENT_REPORT.md، "
            "مع قسم موجز في البداية بعنوان '## ملخص التحديث'."
        ),
        expected_output="التقرير النهائي بصيغة Markdown صالحة وجاهزة للحفظ في docs/audits/DEV_AGENT_REPORT.md.",
        agent=qa_auditor,
        context=[review_task, dev_task],
    )

    crew = Crew(
        agents=[reviewer, developer, qa_auditor],
        tasks=[review_task, dev_task, qa_task],
        process=Process.sequential,
        verbose=True,
    )

    result = crew.kickoff()
    report_body = str(result).strip()

    os.makedirs("docs", exist_ok=True)
    header = f"# تقرير وكلاء التطوير التلقائي - جسور الاستجابة\n\n**آخر تحديث:** {today_utc}\n\n"
    full_report = header + report_body + "\n"
    with open("docs/audits/DEV_AGENT_REPORT.md", "w", encoding="utf-8") as f:
        f.write(full_report)

    summary = f"تحديث وكلاء المطورين (Jusoor Auto Dev) - {today_utc}\n\n{report_body[:1500]}"
    print(summary)
    send_telegram(summary)


if __name__ == "__main__":
    main()
