from app.main import app


def test_comment_responses_have_schemas():
    paths = app.openapi()["paths"]
    endpoints = [
        ("/api/memos/{memo_id}/comments", "get", "200"),
        ("/api/memos/{memo_id}/comments", "post", "201"),
        ("/api/comments/{comment_id}", "patch", "200"),
        ("/api/comments/{comment_id}", "delete", "200"),
        ("/api/comments/{comment_id}/reports", "post", "201"),
    ]
    for path, method, code in endpoints:
        responses = paths[path][method]["responses"]
        assert "$ref" in responses[code]["content"]["application/json"]["schema"]
        assert "$ref" in responses["400"]["content"]["application/json"]["schema"]
