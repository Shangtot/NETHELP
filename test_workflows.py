from flask import session
from werkzeug.security import generate_password_hash

from app import app
from database import get_db_connection


def cleanup(cursor, connection, student_id=None, ojt_id=None, request_id=None):
    if request_id:
        cursor.execute("DELETE FROM comments WHERE request_id = %s", (request_id,))
        cursor.execute("DELETE FROM notifications WHERE user_id IN (%s, %s)", (student_id, ojt_id))
        cursor.execute("DELETE FROM requests WHERE request_id = %s", (request_id,))
    if student_id:
        cursor.execute("DELETE FROM users WHERE user_id = %s", (student_id,))
    if ojt_id:
        cursor.execute("DELETE FROM users WHERE user_id = %s", (ojt_id,))
    connection.commit()


connection = get_db_connection()
cursor = connection.cursor(dictionary=True)
student_id = None
ojt_id = None
request_id = None

try:
    password_hash = generate_password_hash("TestPassword123")

    cursor.execute(
        """
        INSERT INTO users (
            full_name, school_id, password_hash, email, requested_role,
            role, email_verified, account_status
        )
        VALUES (%s, %s, %s, %s, 'student', 'student', TRUE, 'Approved')
        """,
        ("Temporary Student", "TEST-STUDENT", password_hash, "student@test.local")
    )
    student_id = cursor.lastrowid

    cursor.execute(
        """
        INSERT INTO users (
            full_name, school_id, password_hash, email, requested_role,
            role, email_verified, account_status
        )
        VALUES (%s, %s, %s, %s, 'student', 'ojt', TRUE, 'Approved')
        """,
        ("Temporary OJT", "TEST-OJT", password_hash, "ojt@test.local")
    )
    ojt_id = cursor.lastrowid

    cursor.execute(
        """
        INSERT INTO requests (
            user_id, assistance_type, building, floor, room, description, status
        )
        VALUES (%s, 'Wi-Fi', 'Main', '2', '201', 'Temporary workflow test', 'Pending')
        """,
        (student_id,)
    )
    request_id = cursor.lastrowid
    connection.commit()

    client = app.test_client()

    with client.session_transaction() as test_session:
        test_session["user_id"] = student_id
        test_session["full_name"] = "Temporary Student"
        test_session["role"] = "student"

    response = client.get(f"/requests/{request_id}/details")
    assert response.status_code == 200

    response = client.post(
        f"/requests/{request_id}/details",
        data={"comment_text": "Student test comment"}
    )
    assert response.status_code == 200

    with client.session_transaction() as test_session:
        test_session["user_id"] = ojt_id
        test_session["full_name"] = "Temporary OJT"
        test_session["role"] = "ojt"

    response = client.post(f"/ojt/requests/{request_id}/accept", follow_redirects=False)
    assert response.status_code == 302

    response = client.post(
        f"/ojt/requests/{request_id}/comment",
        data={"comment_text": "OJT test reply"}
    )
    assert response.status_code == 302

    for action in ("progress", "complete"):
        response = client.post(
            f"/ojt/requests/{request_id}/{action}",
            follow_redirects=False
        )
        assert response.status_code == 302

    cursor.execute(
        "SELECT status, assigned_to FROM requests WHERE request_id = %s",
        (request_id,)
    )
    final_request = cursor.fetchone()
    assert final_request["status"] == "Completed"
    assert final_request["assigned_to"] == ojt_id

    cursor.execute(
        "SELECT comment_text FROM comments WHERE request_id = %s ORDER BY created_at ASC",
        (request_id,)
    )
    comments = [row["comment_text"] for row in cursor.fetchall()]
    assert "Student test comment" in comments
    assert "OJT test reply" in comments

    print("Workflow tests passed")

finally:
    cleanup(cursor, connection, student_id, ojt_id, request_id)
    cursor.close()
    connection.close()
