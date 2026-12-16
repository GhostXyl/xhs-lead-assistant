from ...schemas.ai import EmailDraft
from .base import AIRequest, AIResult, validate_evidence_ids


class MockAIProvider:
    def generate(self, request: AIRequest[EmailDraft]) -> AIResult[EmailDraft]:
        company_name = getattr(request.payload, "company_name", "贵司")
        purpose = getattr(request.payload, "purpose", "requested_followup")
        if purpose == "marketing_updates":
            subject = "您订阅的合成产品更新"
            body = f"您好：\n\n这是一封面向{company_name}的合成订阅更新邮件。内容由测试模板生成，供人工审核。"
        else:
            subject = "关于您提交的产品咨询"
            body = (
                f"您好：\n\n我们收到了贵司（{company_name}）的产品咨询。"
                "本邮件用于回应您的主动请求，内容由测试模板生成，供人工审核。"
            )
        output = EmailDraft(
            subject=subject,
            body_text=body,
            evidence_ids=list(request.evidence_ids),
            warnings=["草稿仅供人工审核，不构成事实核验或发送批准"],
        )
        validate_evidence_ids(request.evidence_ids, output.evidence_ids)
        return AIResult(
            output=output,
            provider="mock",
            model="deterministic-template-v1",
            generator_label="测试生成器",
            warnings=output.warnings,
        )
