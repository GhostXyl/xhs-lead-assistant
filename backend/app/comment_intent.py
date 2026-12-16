import re
from dataclasses import dataclass, field


@dataclass
class CommentAssessment:
    status: str
    reason: str
    risk_flags: list[str] = field(default_factory=list)


INTENT_WORDS = (
    "总裁班", "报名", "学费", "费用", "多少钱", "价格", "怎么参加", "如何参加", "开课",
    "课程安排", "上课", "预约", "感兴趣", "想了解", "详细了解", "怎么咨询", "适合",
)
COURSE_CONTEXT_WORDS = ("课程", "总裁班", "报名", "学费", "开课", "上课")
SPAM_WORDS = ("兼职", "副业", "刷单", "互粉", "互赞", "推广合作", "加微", "微信号")
RISK_WORDS = ("投诉", "骗子", "退款", "曝光", "维权")
URL_PATTERN = re.compile(r"https?://|www\.", re.IGNORECASE)


def assess_comment(text: str, source_matches_product: bool) -> CommentAssessment:
    normalized = text.strip()
    if any(word in normalized for word in RISK_WORDS):
        return CommentAssessment(
            "NEEDS_HUMAN",
            "评论包含投诉或舆情风险，仅由人工在授权公开场景处理",
            ["PUBLIC_REPUTATION_RISK"],
        )
    spam_hits = [word for word in SPAM_WORDS if word in normalized]
    if spam_hits or URL_PATTERN.search(normalized):
        return CommentAssessment("REJECTED", "疑似广告、推广或无关引流，已过滤", ["SPAM_OR_ADVERTISING"])

    has_intent = any(word in normalized for word in INTENT_WORDS)
    has_course_context = source_matches_product or any(word in normalized for word in COURSE_CONTEXT_WORDS)
    if has_intent and has_course_context:
        return CommentAssessment(
            "REVIEW_REQUIRED",
            "包含总裁班课程意向信号，仅进入人工审核，不形成私信授权",
            ["COURSE_INTEREST"],
        )
    if source_matches_product and normalized in {"想了解一下", "想详细了解", "感兴趣", "求介绍"}:
        return CommentAssessment(
            "REVIEW_REQUIRED",
            "在总裁班来源笔记下表达进一步了解意愿，等待人工审核",
            ["COURSE_INTEREST"],
        )
    return CommentAssessment("IGNORED", "未发现明确课程需求，无需跟进", ["NO_BUSINESS_INTENT"])
