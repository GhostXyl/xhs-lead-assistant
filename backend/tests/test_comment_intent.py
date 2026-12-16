import pytest

from .conftest import make_event, post_event


@pytest.mark.parametrize(
    ("text", "expected_status", "expected_conversation", "review_count", "minimum_score"),
    [
        ("总裁班怎么报名，学费多少？", "REVIEW_REQUIRED", "REVIEW_REQUIRED", 1, 55),
        ("想了解一下", "REVIEW_REQUIRED", "REVIEW_REQUIRED", 1, 15),
        ("图片拍得真好看", "IGNORED", "CLOSED", 0, 0),
        ("兼职副业推广合作，加微信", "REJECTED", "CLOSED", 0, 0),
        ("我要投诉并申请退款", "NEEDS_HUMAN", "HUMAN_ACTIVE", 0, 0),
    ],
)
def test_authorized_comment_classification_without_dm_permission(
    client, text, expected_status, expected_conversation, review_count, minimum_score
):
    event = make_event(f"comment-classification-{text}", text, event_type="comment.created")
    response = post_event(client, event)
    assert response.status_code == 200
    detail = client.get(f"/api/v1/conversations/{response.json()['conversation_id']}").json()
    assert detail["contact_permission"] == "COMMENT_ONLY"
    assert detail["lead"]["status"] == expected_status
    assert detail["status"] == expected_conversation
    assert client.get("/api/v1/review-queue").json()["total"] == review_count
    assert detail["lead"]["score"] >= minimum_score
    assert detail["ai_runs"] == []
    assert all(message["direction"] != "OUTBOUND" for message in detail["messages"])
