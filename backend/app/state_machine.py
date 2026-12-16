from .errors import DomainError

ALLOWED_TRANSITIONS = {
    "NEW": {"AI_ACTIVE", "REVIEW_REQUIRED", "HUMAN_ACTIVE", "LEAD_CAPTURED", "CLOSED_OPT_OUT", "CLOSED"},
    "AI_ACTIVE": {"HUMAN_ACTIVE", "LEAD_CAPTURED", "CLOSED_OPT_OUT", "CLOSED"},
    "REVIEW_REQUIRED": {"AI_ACTIVE", "HUMAN_ACTIVE", "CLOSED_OPT_OUT", "CLOSED"},
    "HUMAN_ACTIVE": {"AI_ACTIVE", "LEAD_CAPTURED", "CLOSED_OPT_OUT", "CLOSED"},
    "LEAD_CAPTURED": {"CRM_SYNCED", "HUMAN_ACTIVE", "CLOSED_OPT_OUT", "CLOSED"},
    "CRM_SYNCED": {"CLOSED", "CLOSED_OPT_OUT"},
    "CLOSED": {"AI_ACTIVE", "HUMAN_ACTIVE"},
    "CLOSED_OPT_OUT": set(),
}


def transition(conversation, target: str) -> None:
    if conversation.status == target:
        return
    if target not in ALLOWED_TRANSITIONS.get(conversation.status, set()):
        raise DomainError(
            f"会话不能从 {conversation.status} 变更为 {target}",
            409,
            "invalid_state_transition",
        )
    conversation.status = target
    conversation.version += 1
