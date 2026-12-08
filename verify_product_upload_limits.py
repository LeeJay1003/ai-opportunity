"""Authenticated smoke checks for product-form upload request limits."""

import io

import app as app_module
from app import app


def login_as_city(client):
    with app.app_context():
        row = app_module.get_db().execute(
            "SELECT id FROM users WHERE role='city' AND active=1 ORDER BY id LIMIT 1"
        ).fetchone()
        assert row
        user_id = row[0]
    with client.session_transaction() as session:
        session["user_id"] = user_id
        session["csrf"] = "upload-limit-smoke"


def main():
    with app.test_client() as client:
        login_as_city(client)
        response = client.post(
            "/products/new",
            data={
                "csrf_token": "upload-limit-smoke",
                "probe": (io.BytesIO(b"0" * (3 * 1024 * 1024)), "probe.bin"),
            },
            content_type="multipart/form-data",
        )
        assert response.status_code == 200
        assert "单次提交的全部文件合计不超过200MB".encode() in response.data

        original_limit = app.config["MAX_CONTENT_LENGTH"]
        app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
        try:
            response = client.post(
                "/products/new",
                data={
                    "csrf_token": "upload-limit-smoke",
                    "probe": (io.BytesIO(b"0" * (2 * 1024 * 1024)), "probe.bin"),
                },
                content_type="multipart/form-data",
            )
            assert response.status_code == 413
            assert "上传内容过大".encode() in response.data
        finally:
            app.config["MAX_CONTENT_LENGTH"] = original_limit

    print("PRODUCT_UPLOAD_LIMIT_SMOKE_OK")


if __name__ == "__main__":
    main()
