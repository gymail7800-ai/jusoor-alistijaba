"""Free, deterministic digital-company planning prototype.

This module produces an advisory plan only. It does not call an LLM, n8n,
CrewAI, Supabase, external APIs, or any outbound communication provider.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


WorkType = Literal["operations", "research", "intake", "reporting"]


class CompanyPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objective: str = Field(min_length=5, max_length=1000)
    work_type: WorkType = "operations"


class AgentAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sequence: int
    agent_id: str
    department: str
    responsibility: str
    expected_output: str
    status: Literal["planned"] = "planned"
    can_mutate_records: bool = False
    can_contact_people: bool = False
    can_call_external_services: bool = False


class CompanyPlanResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["simulated"] = "simulated"
    objective: str
    work_type: WorkType
    coordinator: str = "digital_ceo"
    assignments: list[AgentAssignment]
    quality_gate: str = "qa_compliance"
    requires_human_approval: bool = True
    external_actions_performed: bool = False
    records_written: bool = False
    execution_mode: Literal["deterministic_mock"] = "deterministic_mock"


_DEPARTMENTS = (
    (
        "operations_manager",
        "مدير العمليات",
        "تفكيك الهدف إلى مهام مرتبة وتحديد الاعتماديات والأولويات.",
        "خطة تنفيذ ومهام محددة ومسؤوليات واضحة.",
    ),
    (
        "intake_classifier",
        "إدارة استقبال وتصنيف الطلبات",
        "تحديد نوع العمل ونطاقه والمعلومات الناقصة دون جمع بيانات شخصية.",
        "تصنيف الطلب وقائمة المعلومات المطلوبة.",
    ),
    (
        "research_analyst",
        "إدارة البحث والرصد",
        "تحديد أسئلة البحث والمصادر العامة المطلوبة وبيان ما يحتاج إلى تحقق.",
        "موجز بحث ومصادر مطلوب التحقق منها.",
    ),
    (
        "documentation_specialist",
        "إدارة التوثيق والمعرفة",
        "تحويل النتائج المتوقعة إلى وثائق وإجراءات تشغيل قابلة للمراجعة.",
        "مسودة وثيقة أو إجراء تشغيلي.",
    ),
    (
        "communications_drafter",
        "إدارة التواصل والمراسلات",
        "إعداد مسودات تواصل داخلية فقط دون إرسالها لأي شخص.",
        "مسودة رسالة أو تحديث داخلي غير مرسل.",
    ),
    (
        "qa_compliance",
        "إدارة الجودة والامتثال",
        "مراجعة الاكتمال والمخاطر والخصوصية والصلاحيات والحاجة إلى موافقة بشرية.",
        "قائمة تحقق وملاحظات ومقترح اعتماد بشري.",
    ),
)


def build_company_plan(request: CompanyPlanRequest) -> CompanyPlanResult:
    """Return a deterministic six-department plan with no execution side effects."""
    assignments = [
        AgentAssignment(
            sequence=index,
            agent_id=agent_id,
            department=department,
            responsibility=responsibility,
            expected_output=expected_output,
        )
        for index, (
            agent_id,
            department,
            responsibility,
            expected_output,
        ) in enumerate(_DEPARTMENTS, start=1)
    ]
    return CompanyPlanResult(
        objective=request.objective,
        work_type=request.work_type,
        assignments=assignments,
    )
