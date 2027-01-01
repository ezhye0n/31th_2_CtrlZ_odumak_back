from app.main import app


def test_report_success_responses_have_schemas():
    paths = app.openapi()["paths"]
    endpoints = [
        ("/api/reports", "post", "201"),
        ("/api/reports", "get", "200"),
        ("/api/reports/{report_id}", "get", "200"),
        ("/api/reports/{report_id}/room-review", "patch", "200"),
        ("/api/reports/{report_id}/admin-review", "patch", "200"),
        ("/api/reports/{report_id}/appeal", "post", "201"),
    ]
    for path, method, code in endpoints:
        schema = paths[path][method]["responses"][code]["content"]["application/json"]["schema"]
        assert "$ref" in schema, (path, method)
