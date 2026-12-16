import re
from dataclasses import dataclass, field


@dataclass
class ScoreResult:
    score: int
    reasons: list[dict] = field(default_factory=list)
    extracted_fields: dict = field(default_factory=dict)


ACTION_WORDS = (
    "报名", "多少钱", "学费", "费用", "价格", "怎么买", "购买", "预约", "优惠", "怎么参加", "如何参加", "开课",
)
CITY_PATTERN = re.compile(r"(北京|上海|广州|深圳|杭州|成都|南京|苏州|武汉|重庆|西安|天津|长沙|郑州|青岛|厦门)")


def score_lead(text: str, source_matches_product: bool, valid_message_count: int) -> ScoreResult:
    score = 0
    reasons: list[dict] = []
    fields: dict = {"interest": None, "city": None, "preferred_time": None, "budget_range": None}

    if any(word in text for word in ACTION_WORDS):
        score += 40
        reasons.append({"rule": "action_intent", "points": 40, "reason": "询问报名、价格、购买或预约"})
    city = CITY_PATTERN.search(text)
    if city:
        fields["city"] = city.group(1)
        score += 20
        reasons.append({"rule": "provided_city", "points": 20, "reason": "主动提供城市"})
    if any(word in text for word in ("今天", "明天", "周末", "下周", "晚上", "上午", "下午")):
        fields["preferred_time"] = next(
            word for word in ("今天", "明天", "周末", "下周", "晚上", "上午", "下午") if word in text
        )
        if not city:
            score += 20
            reasons.append({"rule": "provided_time", "points": 20, "reason": "主动提供期望时间"})
    if source_matches_product:
        score += 15
        reasons.append({"rule": "source_match", "points": 15, "reason": "来源笔记与意向产品匹配"})
    if valid_message_count >= 2 and (score > 0 or len(text) >= 8):
        score += 10
        reasons.append({"rule": "continued_conversation", "points": 10, "reason": "多轮有效对话"})
    if len(text.strip()) <= 2 and not any(word in text for word in ACTION_WORDS):
        reasons.append({"rule": "weak_interaction", "points": 0, "reason": "泛泛互动不计高分"})
    return ScoreResult(score=max(0, min(score, 100)), reasons=reasons, extracted_fields=fields)
