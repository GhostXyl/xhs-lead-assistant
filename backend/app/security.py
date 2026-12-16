from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, Header, HTTPException


@dataclass
class Actor:
    id: str
    role: str


def get_actor(
    x_actor_id: str = Header(default="local-agent"),
    x_demo_role: str = Header(default="supervisor"),
) -> Actor:
    if x_demo_role not in {"agent", "supervisor", "reviewer", "knowledge_reviewer", "auditor", "operator"}:
        raise HTTPException(403, "未知角色")
    return Actor(id=x_actor_id[:64], role=x_demo_role)


def require_roles(*roles: str) -> Callable:
    def role_check(actor: Actor = Depends(get_actor)) -> Actor:
        if actor.role not in roles:
            raise HTTPException(403, "当前角色无权执行此操作")
        return actor

    return role_check


def mask_sensitive(value):
    if isinstance(value, dict):
        masked = {}
        for key, item in value.items():
            if key.lower() in {"phone", "mobile", "phone_number"} and item:
                text = str(item)
                masked[key] = text[:3] + "****" + text[-4:] if len(text) >= 7 else "****"
            else:
                masked[key] = mask_sensitive(item)
        return masked
    if isinstance(value, list):
        return [mask_sensitive(item) for item in value]
    return value
