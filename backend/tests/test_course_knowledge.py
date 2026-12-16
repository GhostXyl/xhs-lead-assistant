from .conftest import make_event, post_event


def test_seed_contains_twenty_real_course_cards(client):
    response = client.get("/api/v1/knowledge-items")
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 20
    assert {item["product_id"] for item in items} == {"yashanghui_entrepreneur_program"}
    assert all("演示" not in item["title"] for item in items)
    assert any("学制 10 个月" in fact for item in items for fact in item["facts"])


def test_ai_answers_real_course_audience_and_duration(client):
    response = post_event(client, make_event("real-course-faq", "亚商汇适合谁，学制多久？"))
    detail = client.get(f"/api/v1/conversations/{response.json()['conversation_id']}").json()
    answer = detail["ai_runs"][0]["output"]["reply_text"]
    assert "上海交大教育集团" in answer
    assert "企业创始人" in answer


def test_source_note_priority_falls_back_to_general_course_faq(client):
    event = make_event("degree-boundary", "有学历学位或证书吗？")
    event["attribution"] = {"content_ref": "note_002"}
    response = post_event(client, event)
    detail = client.get(f"/api/v1/conversations/{response.json()['conversation_id']}").json()
    run = detail["ai_runs"][0]
    assert "未说明学历、学位" in run["output"]["reply_text"]
    knowledge = client.get("/api/v1/knowledge-items").json()["items"]
    degree_card = next(item for item in knowledge if item["note_ref"] == "note_019")
    assert run["knowledge_refs"] == [f"{degree_card['id']}:v1"]


def test_enrollment_answer_does_not_request_sensitive_documents_in_chat(client):
    response = post_event(client, make_event("enrollment-privacy", "怎么报名，需要哪些资料？"))
    detail = client.get(f"/api/v1/conversations/{response.json()['conversation_id']}").json()
    answer = detail["ai_runs"][0]["output"]["reply_text"]
    assert "不要在评论区或 AI 对话中发送身份证" in answer
    assert "官方报名渠道" in answer
