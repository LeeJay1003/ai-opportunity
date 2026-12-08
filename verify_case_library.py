"""Authenticated smoke checks for the excellent-case library."""

from app import app


def main():
    with app.app_context():
        import app as app_module

        connection = app_module.get_db()
        city_user = connection.execute(
            "SELECT id FROM users WHERE role='city' AND active=1 ORDER BY id LIMIT 1"
        ).fetchone()
        first_case = connection.execute(
            "SELECT id,title,cover_image FROM excellent_cases ORDER BY id DESC LIMIT 1"
        ).fetchone()
        assert city_user and first_case
        user_id = city_user[0]
        case_id, title, cover_image = first_case

    with app.test_client() as client:
        with client.session_transaction() as session:
            session["user_id"] = user_id
            session["csrf"] = "case-library-smoke"

        response = client.get("/cases")
        assert response.status_code == 200
        assert "优秀案例展示".encode() in response.data
        assert "关键技术".encode() in response.data
        assert title.encode() in response.data

        response = client.get("/cases?region=武进区")
        assert response.status_code == 200
        assert "武进高新区人民医院智能外呼".encode() in response.data

        response = client.get("/cases?page=4")
        assert response.status_code == 200
        assert "第 4/4 页".encode() in response.data

        response = client.get(f"/cases/{case_id}")
        assert response.status_code == 200
        assert "案例区域".encode() in response.data
        assert "关键技术".encode() in response.data

        response = client.get(f"/uploads/{cover_image}")
        assert response.status_code == 200
        assert response.content_type == "image/jpeg"
        assert response.headers.get("X-Content-Type-Options") == "nosniff"

    print("CASE_LIBRARY_SMOKE_OK")


if __name__ == "__main__":
    main()
