
from flask import Flask, flash, jsonify, render_template, request, redirect, url_for, session
from database import get_db_connection
from werkzeug.security import check_password_hash, generate_password_hash
import os
import re
from dotenv import load_dotenv
import secrets
from datetime import datetime, timedelta, timezone
from email_service import send_otp_email


# Load settings from the .env file
load_dotenv()

# Create the NETHELP application
app = Flask(__name__)

# Protect user login sessions
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)

ADMIN_NAVIGATION_PAGES = {
    "admin_dashboard",
    "admin_pending_accounts",
    "admin_approved_accounts",
    "admin_rejected_accounts",
}
OJT_NAVIGATION_VIEWS = {"dashboard", "pending", "assigned", "history"}


def portal_navigation_guard(required_role, role_label, **login_options):
    if "user_id" not in session:
        return redirect(url_for("login", **login_options))
    if session.get("role") != required_role:
        return render_template(
            "login.html",
            error=f"This browser is signed in with a different account role. Sign in with your {role_label} account to open this page.",
            **login_options
        ), 403


# Home page
@app.route("/")
def home():
    return redirect(url_for("login"))



# Login page
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        # Get the login information
        school_id = request.form.get("school_id", "").strip()
        password = request.form.get("password", "")

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            # Find the account using its School ID
            cursor.execute(
                """
                SELECT *
                FROM users
                WHERE school_id = %s
                """,
                (school_id,)
            )

            user = cursor.fetchone()

            # Check if the account exists and password is correct
            if not user or not check_password_hash(
                user["password_hash"], password
            ):
                return render_template(
                    "login.html",
                    error="Invalid School ID or password."
                )

            # Check if Gmail is verified
            if not user["email_verified"]:
                return render_template(
                    "login.html",
                    error="Please verify your Gmail address first."
                )

            # Check administrator approval
            if user["account_status"] == "Pending":
                return render_template(
                    "login.html",
                    error="Your account is still waiting for administrator approval."
                )

            # Check if the account was rejected
            if user["account_status"] == "Rejected":
                return render_template(
                    "login.html",
                    error="Your account registration was rejected. Please contact the administrator."
                )

            # Check if the account has an assigned role
            if not user["role"]:
                return render_template(
                    "login.html",
                    error="Your account has not yet been assigned a role."
                )

            # Save login information
            session.clear()
            session.permanent = request.form.get("remember") == "1"
            session["user_id"] = user["user_id"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]

            # Redirect based on account role
            if user["role"] == "admin":
                admin_page = request.args.get("admin_page")
                if admin_page in ADMIN_NAVIGATION_PAGES:
                    return redirect(url_for(admin_page))
                return redirect(url_for("admin_dashboard"))

            if user["role"] == "ojt":
                ojt_view = request.args.get("ojt_view")
                if ojt_view in OJT_NAVIGATION_VIEWS:
                    return redirect(url_for("ojt_dashboard", _anchor=ojt_view))
                return redirect(url_for("ojt_dashboard"))

            return redirect(url_for("dashboard"))

        except Exception as error:
            print("Login error:", error)

            return render_template(
                "login.html",
                error="Unable to log in. Please try again."
            ), 500

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template(
        "login.html",
        success=request.args.get("success", "")
    )


# Registration page
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        # Get the information submitted by the user
        full_name = request.form.get("full_name", "").strip()
        school_id = request.form.get("school_id", "").strip()
        email = request.form.get("email", "").strip().lower()
        requested_role = request.form.get("requested_role", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        # Check required fields
        if not all([
            full_name, school_id, email,
            requested_role, password, confirm_password
        ]):
            return render_template(
                "register.html",
                error="Please fill in all fields."
            )

        if len(email) > 74 or not re.fullmatch(
            r"[a-z0-9]+(?:\.[a-z0-9]+)*(?:\+[a-z0-9._+-]+)?@gmail\.com", email
        ):
            return render_template(
                "register.html",
                error="Enter a valid Gmail address ending in @gmail.com."
            ), 400

        # Only students and instructors can register
        if requested_role not in ["student", "instructor"]:
            return render_template(
                "register.html",
                error="Please select a valid account type."
            )

        # Check password length
        if len(password) < 8:
            return render_template(
                "register.html",
                error="Password must be at least 8 characters."
            )

        # Check if passwords match
        if password != confirm_password:
            return render_template(
                "register.html",
                error="Passwords do not match."
            )

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            # Securely hash the password
            password_hash = generate_password_hash(password)

            # Create the account pending administrator approval.
            # Email verification is not required for this local workflow.
            sql = """
                INSERT INTO users (
                    full_name,
                    school_id,
                    password_hash,
                    email,
                    requested_role,
                    role,
                    email_verified,
                    account_status
                )
                VALUES (%s, %s, %s, %s, %s, NULL, TRUE, 'Pending')
            """

            cursor.execute(
                sql,
                (
                    full_name,
                    school_id,
                    password_hash,
                    email,
                    requested_role
                )
            )

            # Save the pending account
            connection.commit()

            # Send the user back to login with the approval status.
            return redirect(url_for(
                "login",
                success="Registration submitted successfully. Your account is waiting for administrator approval."
            ))

        except Exception as error:
            if connection:
                connection.rollback()

            print("Registration error:", error)

            import traceback
            traceback.print_exc()

            return render_template(
                "register.html",
                error=f"Registration error: {str(error)}"
            )

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("register.html")

# Legacy email-verification route; local registrations no longer use it.
@app.route("/verify-email", methods=["GET", "POST"])
def verify_email():

    # Legacy route: account approval is handled by the administrator now.
    return redirect(url_for(
        "login",
        success="Registration is complete. Please wait for administrator approval."
    ))


    connection = None
    cursor = None

    if request.method == "POST":

        # Get the code entered by the user
        entered_otp = request.form.get("otp", "").strip()

        if not entered_otp.isdigit() or len(entered_otp) != 6:
            return render_template(
                "verify_email.html",
                error="Please enter a valid six-digit code."
            )

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            # Find the latest unused email verification code
            cursor.execute(
                """
                SELECT *
                FROM email_verifications
                WHERE user_id = %s
                AND is_used = FALSE
                ORDER BY verification_id DESC
                LIMIT 1
                """,
                (user_id,)
            )

            verification = cursor.fetchone()

            if not verification:
                return render_template(
                    "verify_email.html",
                    error="No active verification code found. Please request a new code."
                )

            # Check if the code has expired
            if datetime.now() > verification["expires_at"]:

                cursor.execute(
                    """
                    UPDATE email_verifications
                    SET is_used = TRUE
                    WHERE verification_id = %s
                    """,
                    (verification["verification_id"],)
                )

                connection.commit()
                print("Resend OTP saved successfully!")

                return render_template(
                    "verify_email.html",
                    error="Your verification code has expired. Please request a new code."
                )

            # Limit incorrect attempts
            if verification["attempts"] >= 5:
                return render_template(
                    "verify_email.html",
                    error="Too many incorrect attempts. Please request a new code."
                )

            # Check whether the entered code is correct
            if not check_password_hash(
                verification["otp_hash"],
                entered_otp
            ):

                cursor.execute(
                    """
                    UPDATE email_verifications
                    SET attempts = attempts + 1
                    WHERE verification_id = %s
                    """,
                    (verification["verification_id"],)
                )

                connection.commit()

                return render_template(
                    "verify_email.html",
                    error="Incorrect verification code. Please try again."
                )

            # Mark the code as used
            cursor.execute(
                """
                UPDATE email_verifications
                SET is_used = TRUE
                WHERE verification_id = %s
                """,
                (verification["verification_id"],)
            )

            # Mark the user's email as verified
            cursor.execute(
                """
                UPDATE users
                SET email_verified = TRUE
                WHERE user_id = %s
                """,
                (user_id,)
            )

            connection.commit()

            # Clear the verification session
            session.pop("email_verification_user_id", None)

            return redirect(url_for(
                "login",
                success="Gmail verified successfully. Your account is now waiting for administrator approval."
            ))

        except Exception as error:
            if connection:
                connection.rollback()

            print("Email verification error:", error)

            return render_template(
                "verify_email.html",
                error="Unable to verify your email. Please try again."
            ), 500

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("verify_email.html")


# Resend the email verification code
@app.route("/resend-email-otp", methods=["POST"])
def resend_email_otp():

    session.pop("email_verification_user_id", None)
    return redirect(url_for("login"))

    user_id = session.get("email_verification_user_id")

    if not user_id:
        return redirect(url_for("register"))

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Get the user's registered email
        cursor.execute(
            """
            SELECT email, email_verified
            FROM users
            WHERE user_id = %s
            """,
            (user_id,)
        )

        user = cursor.fetchone()

        if not user:
            session.pop("email_verification_user_id", None)
            return redirect(url_for("register"))

        if user["email_verified"]:
            session.pop("email_verification_user_id", None)
            return redirect(url_for("login"))

        # Check the last time a code was sent
        cursor.execute(
            """
            SELECT created_at
            FROM email_verifications
            WHERE user_id = %s
            ORDER BY verification_id DESC
            LIMIT 1
            """,
            (user_id,)
        )

        latest_verification = cursor.fetchone()

        if latest_verification:
            elapsed = (
                datetime.now() - latest_verification["created_at"]
            ).total_seconds()

            if elapsed < 60:
                return render_template(
                    "verify_email.html",
                    error="Please wait 60 seconds before requesting another code."
                )

        # Generate a new six-digit code
        otp = str(secrets.randbelow(900000) + 100000)

        # Hash the new code
        otp_hash = generate_password_hash(otp)

        # Set expiration to five minutes
        expires_at = datetime.now() + timedelta(minutes=5)

        # Invalidate previous codes
        cursor.execute(
            """
            UPDATE email_verifications
            SET is_used = TRUE
            WHERE user_id = %s
            AND is_used = FALSE
            """,
            (user_id,)
        )

        # Save the new verification code
        cursor.execute(
            """
            INSERT INTO email_verifications
            (user_id, otp_hash, expires_at)
            VALUES (%s, %s, %s)
            """,
            (user_id, otp_hash, expires_at)
        )

        connection.commit()
        print("Registration OTP resent successfully!")

        # Send the new code to Gmail
        send_otp_email(
            user["email"],
            otp,
            purpose="email_verification"
        )

        return render_template(
            "verify_email.html",
            success="A new verification code has been sent to your Gmail."
        )

    except Exception as error:
        if connection:
            connection.rollback()

        print("Resend email OTP error:", error)

        return render_template(
            "verify_email.html",
            error="Unable to send a new verification code. Please try again."
        ), 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# Forgot password page
@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":

        school_id = request.form.get("school_id", "").strip()
        email = request.form.get("email", "").strip().lower()

        # A new attempt replaces any earlier password reset in this browser.
        session.pop("reset_user_id", None)
        session.pop("otp_verified_user_id", None)

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            # Find the approved and verified account
            cursor.execute(
                """
                SELECT user_id, email
                FROM users
                WHERE school_id = %s
                AND email = %s
                AND account_status = 'Approved'
                AND email_verified = TRUE
                """,
                (school_id, email)
            )

            user = cursor.fetchone()

            # Use the same screen for matched and unmatched account details.
            if not user:
                session["reset_user_id"] = None
                return redirect(url_for("verify_otp"))

            # Generate a six-digit OTP
            otp = f"{secrets.randbelow(1000000):06d}"

            # Hash the OTP
            otp_hash = generate_password_hash(otp)

            # Set expiration to five minutes
            expires_at = datetime.now() + timedelta(minutes=5)

            # Save OTP in the database
            cursor.execute(
                """
                INSERT INTO password_resets (
                    user_id, otp_hash, expires_at
                )
                VALUES (%s, %s, %s)
                """,
                (user["user_id"], otp_hash, expires_at)
            )

            connection.commit()

            # Send OTP to the user's registered Gmail
            send_otp_email(user["email"], otp)

            # Remember the account requesting a reset
            session["reset_user_id"] = user["user_id"]

            return redirect(url_for("verify_otp"))

        except Exception as error:
            if connection:
                connection.rollback()

            print("Forgot password error:", error)

            return render_template(
                "forgot_password.html",
                error="Unable to send the verification code. Please try again."
            ), 500

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("forgot_password.html")
    

# OTP verification page
@app.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():

    if "reset_user_id" not in session:
        return redirect(url_for("forgot_password"))

    if request.method == "POST":

        otp = request.form.get("otp", "").strip()

        # Check if the OTP contains six digits
        if not otp.isdigit() or len(otp) != 6:
            return render_template(
                "verify_otp.html",
                error="Please enter a valid six-digit code."
            )

        reset_user_id = session["reset_user_id"]
        if reset_user_id is None:
            return render_template(
                "verify_otp.html",
                error="Incorrect verification code. Please try again."
            )

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            # Get the latest unused OTP
            cursor.execute(
                """
                SELECT *
                FROM password_resets
                WHERE user_id = %s
                AND is_used = FALSE
                ORDER BY reset_id DESC
                LIMIT 1
                """,
                (reset_user_id,)
            )

            reset = cursor.fetchone()

            if not reset:
                return render_template(
                    "verify_otp.html",
                    error="No active verification code found. Please request a new one."
                )

            # Check if the OTP has expired
            if datetime.now() > reset["expires_at"]:

                cursor.execute(
                    """
                    UPDATE password_resets
                    SET is_used = TRUE
                    WHERE reset_id = %s
                    """,
                    (reset["reset_id"],)
                )

                connection.commit()

                return render_template(
                    "verify_otp.html",
                    error="Your code has expired. Please request a new one."
                )

            # Check the number of incorrect attempts
            if reset["attempts"] >= 5:
                return render_template(
                    "verify_otp.html",
                    error="Too many incorrect attempts. Please request a new code."
                )

            # Compare the submitted OTP with the saved hash
            if not check_password_hash(reset["otp_hash"], otp):

                cursor.execute(
                    """
                    UPDATE password_resets
                    SET attempts = attempts + 1
                    WHERE reset_id = %s
                    """,
                    (reset["reset_id"],)
                )

                connection.commit()

                return render_template(
                    "verify_otp.html",
                    error="Incorrect verification code. Please try again."
                )

            # Mark the OTP as used
            cursor.execute(
                """
                UPDATE password_resets
                SET is_used = TRUE
                WHERE reset_id = %s
                """,
                (reset["reset_id"],)
            )

            connection.commit()

            # Remember that OTP verification was successful
            session["otp_verified_user_id"] = reset_user_id

            return redirect(url_for("reset_password"))

        except Exception as error:
            if connection:
                connection.rollback()

            print("OTP verification error:", error)

            return render_template(
                "verify_otp.html",
                error="Unable to verify your code. Please try again."
            ), 500

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("verify_otp.html")


# Reset password after OTP verification
@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():

    if "otp_verified_user_id" not in session:
        return redirect(url_for("forgot_password"))

    if request.method == "POST":
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(password) < 8:
            return render_template(
                "reset_password.html",
                error="Password must be at least 8 characters."
            )

        if password != confirm_password:
            return render_template(
                "reset_password.html",
                error="Passwords do not match."
            )

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute(
                """
                UPDATE users
                SET password_hash = %s
                WHERE user_id = %s
                """,
                (
                    generate_password_hash(password),
                    session["otp_verified_user_id"]
                )
            )

            connection.commit()

            session.pop("otp_verified_user_id", None)
            session.pop("reset_user_id", None)

            return redirect(url_for("login"))

        except Exception as error:
            if connection:
                connection.rollback()

            print("Reset password error:", error)

            return render_template(
                "reset_password.html",
                error="Unable to reset your password. Please try again."
            ), 500

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("reset_password.html")


def notification_request_id(notification):
    if notification["title"] in ("Request Submitted", "Request Update", "New OJT message"):
        match = re.match(r"(?:REQ-(\d+):|Your request #(\d+) )", notification["message"])
        if match:
            return int(match.group(1) or match.group(2))
    return None


def latest_request_notifications(notifications):
    visible = []
    seen_requests = set()

    for notification in notifications:
        request_id = notification_request_id(notification)

        if request_id is not None:
            if request_id in seen_requests:
                continue
            seen_requests.add(request_id)

        notification["request_id"] = request_id
        visible.append(notification)

    return visible


CANCELLATION_REASON_PREFIX = "Cancellation reason: "


def cancellation_notification_message(request_id, reason=""):
    message = f"Your request #{request_id} was cancelled by the assigned OJT."
    return f"{message} {CANCELLATION_REASON_PREFIX}{reason}" if reason else message


def add_saved_cancellation_reasons(cursor, user_id, notifications):
    older_notifications = {
        item["request_id"]: item for item in notifications
        if item["title"] == "Request Update" and item["request_id"] is not None
        and item["message"] == cancellation_notification_message(item["request_id"])
    }
    if not older_notifications:
        return

    ids = tuple(older_notifications)
    placeholders = ", ".join(["%s"] * len(ids))
    cursor.execute(
        f"""
        SELECT r.request_id, c.comment_text
        FROM requests r
        JOIN comments c ON c.request_id = r.request_id AND c.user_id = r.assigned_to
        WHERE r.user_id = %s AND r.status = 'Cancelled'
          AND r.request_id IN ({placeholders}) AND c.comment_text LIKE %s
        ORDER BY c.comment_id DESC
        """,
        (user_id, *ids, f"{CANCELLATION_REASON_PREFIX}%")
    )
    for comment in cursor.fetchall():
        reason = comment["comment_text"].removeprefix(CANCELLATION_REASON_PREFIX).strip()
        if reason and (item := older_notifications.pop(comment["request_id"], None)) is not None:
            item["message"] = cancellation_notification_message(comment["request_id"], reason)


def save_request_notification(cursor, user_id, request_id, title, message):
    # Call after locking or updating the request in the same transaction.
    cursor.execute(
        """
        SELECT notification_id
        FROM notifications
        WHERE user_id = %s
          AND title IN ('Request Submitted', 'Request Update', 'New OJT message', 'New requester message')
          AND (message LIKE %s OR message LIKE %s)
        ORDER BY created_at DESC, notification_id DESC
        LIMIT 1 FOR UPDATE
        """,
        (user_id, f"REQ-{request_id}:%", f"Your request #{request_id} %")
    )
    existing = cursor.fetchone()
    if existing:
        cursor.execute(
            """
            UPDATE notifications
            SET title = %s, message = %s, is_read = FALSE, created_at = CURRENT_TIMESTAMP
            WHERE notification_id = %s
            """,
            (title, message, existing["notification_id"])
        )
    else:
        cursor.execute(
            "INSERT INTO notifications (user_id, title, message) VALUES (%s, %s, %s)",
            (user_id, title, message)
        )


@app.get("/request-alerts")
def request_alerts():
    role = session.get("role")
    if "user_id" not in session or role not in ("student", "instructor", "ojt"):
        return "", 403

    is_ojt = role == "ojt"
    with get_db_connection() as connection, connection.cursor(dictionary=True) as cursor:
        visibility = "(r.status = 'Pending' OR r.assigned_to = %s)" if is_ojt else "r.user_id = %s"
        cursor.execute(
            f"""
            SELECT r.request_id, r.status, r.assistance_type, r.assigned_to,
                   u.full_name AS requester_name,
                   (SELECT MAX(c.comment_id)
                    FROM comments c
                    WHERE c.request_id = r.request_id AND c.user_id =
                        CASE WHEN %s THEN r.user_id ELSE r.assigned_to END) AS message_id,
                   CASE WHEN %s THEN (
                       SELECT n.is_read FROM notifications n
                       WHERE n.user_id = r.assigned_to AND n.title = 'New requester message'
                         AND n.message LIKE CONCAT('REQ-', r.request_id, ':%%')
                       ORDER BY n.created_at DESC, n.notification_id DESC
                       LIMIT 1
                   ) END AS requester_message_read
            FROM requests r
            JOIN users u ON u.user_id = r.user_id
            WHERE {visibility}
            ORDER BY r.request_id
            """,
            (is_ojt, is_ojt, session["user_id"])
        )
        requests = cursor.fetchall()

    detail_route = "ojt_request_detail" if is_ojt else "student_request_details"
    for item in requests:
        item["url"] = url_for(detail_route, request_id=item["request_id"])
        item["unread_requester_message"] = item["requester_message_read"] == 0
    return jsonify(requests), 200, {"Cache-Control": "no-store"}


def request_location_key(request_fields):
    assistance, building, floor, room = (
        " ".join(request_fields[field].casefold().split())
        for field in ("assistance_type", "building", "floor", "room")
    )
    return assistance, building, floor, room.removeprefix("room ")


# Student dashboard and technical-assistance request submission
@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    if session.get("role") not in ["student", "instructor"]:
        return "Access denied.", 403

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        duplicate_request_id = None

        if request.method == "POST":
            assistance_type = request.form.get("assistance_type", "").strip()
            building = request.form.get("building", "").strip()
            floor = request.form.get("floor", "").strip()
            room = request.form.get("room", "").strip()
            description = request.form.get("description", "").strip()

            validation_error = None
            if not all([assistance_type, building, floor, room, description]):
                validation_error = "Please fill in all request fields."
            elif not re.fullmatch(r"[0-9]{1,50}", room):
                validation_error = "Enter the room number using digits only."

            if validation_error:
                return render_template(
                    "dashboard.html",
                    full_name=session.get("full_name", "User"),
                    role=session.get("role", ""),
                    notifications=[],
                    requests=[],
                    error=validation_error
                ), 400

            # Serialize submissions from the same requester so concurrent retries cannot create a duplicate.
            cursor.execute(
                "SELECT user_id FROM users WHERE user_id = %s FOR UPDATE",
                (session["user_id"],)
            )
            if not cursor.fetchone():
                session.clear()
                return redirect(url_for("login"))

            submitted_key = request_location_key({
                "assistance_type": assistance_type, "building": building,
                "floor": floor, "room": room
            })
            cursor.execute(
                """
                SELECT request_id, assistance_type, building, floor, room
                FROM requests
                WHERE user_id = %s AND status IN ('Pending', 'Accepted', 'In Progress')
                ORDER BY request_id DESC
                """,
                (session["user_id"],)
            )
            duplicate_request_id = next(
                (item["request_id"] for item in cursor.fetchall() if request_location_key(item) == submitted_key),
                None
            )
            if duplicate_request_id is None:
                cursor.execute(
                    """
                    INSERT INTO requests (user_id, assistance_type, building, floor, room, description, status)
                    VALUES (%s, %s, %s, %s, %s, %s, 'Pending')
                    """,
                    (session["user_id"], assistance_type, building, floor, room, description)
                )
                new_request_id = cursor.lastrowid

                cursor.execute(
                    """
                    INSERT INTO notifications (user_id, title, message)
                    VALUES (%s, %s, %s)
                    """,
                    (
                        session["user_id"],
                        "Request Submitted",
                        f"REQ-{new_request_id}: Your {assistance_type} request was submitted and is now Pending."
                    )
                )
                connection.commit()
                flash({
                    "request_id": new_request_id,
                    "title": "Request submitted",
                    "description": f"REQ-{new_request_id} · {assistance_type}"
                }, "request-toast")
                return redirect(url_for("dashboard"), code=303)

        cursor.execute(
            """
            SELECT notification_id, title, message, is_read, created_at
            FROM notifications
            WHERE user_id = %s
            ORDER BY created_at DESC, notification_id DESC
            """,
            (session["user_id"],)
        )

        notifications = latest_request_notifications(cursor.fetchall())
        unread_count = sum(1 for notification in notifications if not notification["is_read"])
        if request.method == "GET" and request.args.get("view") == "notification-count":
            return jsonify(unread=unread_count), 200, {"Cache-Control": "no-store"}

        add_saved_cancellation_reasons(cursor, session["user_id"], notifications)

        notifications_only = request.method == "GET" and request.args.get("view") == "notifications"
        request_fields = "request_id, status" if notifications_only else (
            "request_id, status, assistance_type, building, floor, room, description, created_at, updated_at"
        )
        cursor.execute(
            f"""
            SELECT {request_fields}
            FROM requests
            WHERE user_id = %s
            ORDER BY created_at DESC
            """,
            (session["user_id"],)
        )
        student_requests = cursor.fetchall()
        request_statuses = {item["request_id"]: item["status"] for item in student_requests}
        for notification in notifications:
            notification["request_status"] = request_statuses.get(notification["request_id"], "")

        if "notification_delete_token" not in session:
            session["notification_delete_token"] = secrets.token_hex(32)
        if notifications_only:
            return render_template(
                "request_notifications.html", notifications=notifications, unread=unread_count
            ), 200, {"Cache-Control": "no-store"}

        return render_template(
            "dashboard.html",
            full_name=session.get("full_name", "User"),
            role=session.get("role", ""),
            notifications=notifications,
            unread_notifications=unread_count,
            requests=student_requests,
            error="You already have an active request for this assistance and location." if duplicate_request_id else None,
            duplicate_request_id=duplicate_request_id
        )

    except Exception as error:
        if connection:
            connection.rollback()

        print("Dashboard error:", error)
        return "Unable to load dashboard.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


@app.post("/notifications/delete")
def delete_notifications():
    user_id = session.get("user_id")
    if not user_id or session.get("role") not in ("student", "instructor"):
        return "", 403

    token = session.get("notification_delete_token")
    submitted_token = request.form.get("delete_token", "")
    if not token or not secrets.compare_digest(token.encode("ascii"), submitted_token.encode("utf-8")):
        return "Reload Notifications and try again.", 400
    if request.form.get("confirm_request_deletion") != "1":
        return "Confirm deletion of the notifications and their linked requests.", 400

    single_id = request.form.get("notification_id")
    clear_all = request.form.get("scope") == "all" and single_id is None
    selections = [single_id] if single_id is not None else request.form.getlist("notification_ids")
    if not clear_all and (not selections or any(not item.isascii() or not item.isdigit() for item in selections)):
        return "Select a notification to delete.", 400

    with get_db_connection() as connection, connection.cursor(dictionary=True) as cursor:
        cursor.execute(
            "SELECT notification_id, title, message FROM notifications WHERE user_id = %s",
            (user_id,)
        )
        rows = [(item["notification_id"], notification_request_id(item)) for item in cursor.fetchall()]
        selected = set(selections)
        selected_rows = [(notification_id, request_id) for notification_id, request_id in rows
                         if clear_all or str(notification_id) in selected]
        request_ids = sorted({request_id for _, request_id in selected_rows if request_id is not None})
        if request_ids:
            placeholders = ", ".join(["%s"] * len(request_ids))
            # Lock requests before touching their notifications, as status and comment updates do.
            cursor.execute(
                f"""
                SELECT request_id FROM requests
                WHERE user_id = %s AND request_id IN ({placeholders})
                ORDER BY request_id FOR UPDATE
                """,
                (user_id, *request_ids)
            )
            owned_request_ids = [item["request_id"] for item in cursor.fetchall()]
            if owned_request_ids:
                placeholders = ", ".join(["%s"] * len(owned_request_ids))
                cursor.execute(
                    f"""
                    DELETE n FROM notifications n
                    JOIN requests r ON n.user_id IN (r.user_id, r.assigned_to)
                    WHERE r.user_id = %s AND r.request_id IN ({placeholders})
                      AND n.title IN ('Request Submitted', 'Request Update', 'New OJT message', 'New requester message')
                      AND (n.message LIKE CONCAT('REQ-', r.request_id, ':%%')
                           OR n.message LIKE CONCAT('Your request #', r.request_id, ' %%'))
                    """,
                    (user_id, *owned_request_ids)
                )
                # Request comments are removed by the request's foreign key cascade.
                cursor.execute(
                    f"DELETE FROM requests WHERE user_id = %s AND request_id IN ({placeholders})",
                    (user_id, *owned_request_ids)
                )

        # Include older notifications in the same group, even if the request was already removed.
        selected_ids = {notification_id for notification_id, _ in selected_rows}
        selected_requests = set(request_ids)
        ids = [notification_id for notification_id, request_id in rows
               if notification_id in selected_ids or request_id in selected_requests]
        if ids:
            placeholders = ", ".join(["%s"] * len(ids))
            cursor.execute(
                f"DELETE FROM notifications WHERE user_id = %s AND notification_id IN ({placeholders})",
                (user_id, *ids)
            )
        connection.commit()

    if request.accept_mimetypes.best == "application/json":
        return "", 204
    return redirect(url_for("dashboard", _anchor="notifications"))


@app.route("/notifications/read-all", methods=["POST"])
def mark_notifications_read():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE notifications
            SET is_read = TRUE
            WHERE user_id = %s AND is_read = FALSE
            """,
            (session["user_id"],)
        )
        connection.commit()
        return redirect(url_for("dashboard") + "#notifications")

    except Exception as error:
        if connection:
            connection.rollback()
        print("Mark notifications read error:", error)
        return "Unable to update notifications.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


@app.post("/notifications/requests/<int:request_id>/read")
def mark_request_notification_read(request_id):
    role = session.get("role")
    if "user_id" not in session or role not in ("student", "instructor", "ojt"):
        return "", 403

    viewed_status = request.form.get("status")
    viewed_comment_id = request.form.get("last_comment_id", type=int)
    if not viewed_status or viewed_comment_id is None:
        return "", 400

    user_id = session["user_id"]
    is_ojt = role == "ojt"
    owner_column = "assigned_to" if is_ojt else "user_id"
    with get_db_connection() as connection, connection.cursor(dictionary=True) as cursor:
        # Status and comment updates acquire the same lock before sending notifications.
        cursor.execute(
            f"SELECT status FROM requests WHERE request_id = %s AND {owner_column} = %s FOR UPDATE",
            (request_id, user_id)
        )
        item = cursor.fetchone()
        if not item:
            return "", 404

        cursor.execute(
            "SELECT COALESCE(MAX(comment_id), 0) AS last_comment_id FROM comments WHERE request_id = %s",
            (request_id,)
        )
        current_comment_id = cursor.fetchone()["last_comment_id"]
        if item["status"] != viewed_status or current_comment_id != viewed_comment_id:
            return "", 409

        cursor.execute(
            """
            UPDATE notifications SET is_read = TRUE
            WHERE user_id = %s AND is_read = FALSE
              AND (CASE WHEN %s THEN title = 'New requester message'
                   ELSE title IN ('Request Submitted', 'Request Update', 'New OJT message') END)
              AND (message LIKE %s OR message LIKE %s)
            """,
            (user_id, is_ojt, f"REQ-{request_id}:%", f"Your request #{request_id} %")
        )
        connection.commit()
    return "", 204


# Cancel a student's own request only while it is pending
@app.route("/requests/<int:request_id>/cancel", methods=["POST"])
def cancel_request(request_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") not in ["student", "instructor"]:
        return "Access denied.", 403

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT request_id
            FROM requests
            WHERE request_id = %s
            AND user_id = %s
            AND status = 'Pending'
            """,
            (request_id, session["user_id"])
        )

        pending_request = cursor.fetchone()

        if not pending_request:
            return "Request cannot be cancelled.", 400

        cursor.execute(
            """
            UPDATE requests
            SET status = 'Cancelled'
            WHERE request_id = %s
            AND user_id = %s
            AND status = 'Pending'
            """,
            (request_id, session["user_id"])
        )
        if cursor.rowcount != 1:
            connection.rollback()
            return "Request cannot be cancelled.", 409

        save_request_notification(
            cursor, session["user_id"], request_id, "Request Update",
            f"Your request #{request_id} is now Cancelled."
        )
        connection.commit()
        flash({
            "request_id": request_id,
            "title": "Request cancelled",
            "description": f"REQ-{request_id}"
        }, "request-toast")
        return redirect(url_for("dashboard"))

    except Exception as error:
        if connection:
            connection.rollback()

        print("Cancel request error:", error)
        return "Unable to cancel the request.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


def format_request_wait(seconds):
    if seconds is None:
        return "Unknown"
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if seconds >= size:
            count = seconds // size
            return f"{count} {unit}{'s' if count != 1 else ''}"
    return "Just now"


# OJT dashboard - view and manage student requests
@app.route("/ojt/dashboard")
def ojt_dashboard():
    ojt_view = request.args.get("view")
    if ojt_view not in OJT_NAVIGATION_VIEWS:
        ojt_view = "dashboard"
    if (denied := portal_navigation_guard("ojt", "OJT", ojt_view=ojt_view)) is not None:
        return denied

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT
                r.request_id,
                r.user_id,
                r.assistance_type,
                r.building,
                r.floor,
                r.room,
                r.description,
                r.status,
                r.created_at,
                r.updated_at,
                GREATEST(0, TIMESTAMPDIFF(SECOND, r.created_at, NOW())) AS wait_seconds,
                r.assigned_to,
                u.full_name AS student_name,
                u.school_id
            FROM requests r
            JOIN users u ON u.user_id = r.user_id
            WHERE r.status = 'Pending' OR r.assigned_to = %s
            ORDER BY
                CASE r.status
                    WHEN 'Pending' THEN 1
                    WHEN 'Accepted' THEN 2
                    WHEN 'In Progress' THEN 3
                    WHEN 'Completed' THEN 4
                    ELSE 5
                END,
                r.created_at DESC
            """,
            (session["user_id"],)
        )

        requests_list = cursor.fetchall()

        pending_requests = sorted(
            (item for item in requests_list if item["status"] == "Pending"),
            key=lambda item: (item["created_at"] is None, item["created_at"], item["request_id"])
        )
        duplicate_groups = {}
        for item in pending_requests:
            item["wait_label"] = format_request_wait(item["wait_seconds"])
            key = (item["user_id"], *request_location_key(item))
            duplicate_groups.setdefault(key, []).append(item)

        for group in duplicate_groups.values():
            if len(group) > 1:
                first, second = group[:2]
                first["duplicate_id"] = second["request_id"]
                for item in group[1:]:
                    item["duplicate_id"] = first["request_id"]

        oldest = pending_requests[0] if pending_requests else None
        assigned_requests = sorted(
            (
                item for item in requests_list
                if item["assigned_to"] == session["user_id"]
                and item["status"] in ["Accepted", "In Progress"]
            ),
            key=lambda item: item["status"] != "In Progress"
        )
        request_history = sorted(
            (
                item for item in requests_list
                if item["assigned_to"] == session["user_id"]
                and item["status"] in ["Completed", "Cancelled"]
            ),
            key=lambda item: (
                item["updated_at"] or item["created_at"] or datetime.min,
                item["request_id"]
            ),
            reverse=True
        )

        waiting_count = len(pending_requests)
        assigned_count = len(assigned_requests)
        in_progress_count = sum(item["status"] == "In Progress" for item in assigned_requests)
        completed_count = sum(item["status"] == "Completed" for item in request_history)

        return render_template(
            "ojt_dashboard.html",
            dashboard_date=datetime.now(timezone(timedelta(hours=8))).date(),
            full_name=session.get("full_name", "OJT"),
            pending_requests=pending_requests,
            longest_wait=oldest["wait_label"] if oldest and oldest["wait_seconds"] is not None else None,
            assigned_requests=assigned_requests,
            request_history=request_history,
            waiting_count=waiting_count,
            assigned_count=assigned_count,
            in_progress_count=in_progress_count,
            completed_count=completed_count
        )

    except Exception as error:
        print("OJT dashboard error:", error)
        return "Unable to load OJT dashboard.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# OJT request detail page
@app.route("/ojt/requests/<int:request_id>")
def ojt_request_detail(request_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "ojt":
        return "Access denied. OJT only.", 403

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT
                r.request_id,
                r.assistance_type,
                r.building,
                r.floor,
                r.room,
                r.description,
                r.status,
                r.assigned_to,
                r.created_at,
                r.updated_at,
                u.full_name AS student_name,
                u.school_id,
                u.email
            FROM requests r
            JOIN users u ON u.user_id = r.user_id
            WHERE r.request_id = %s
            """,
            (request_id,)
        )

        request_detail = cursor.fetchone()

        if not request_detail:
            return "Request not found.", 404

        # Get all comments belonging to this request
        cursor.execute(
            """
            SELECT
                c.comment_id,
                c.comment_text,
                c.created_at,
                u.full_name,
                u.role
            FROM comments c
            JOIN users u ON u.user_id = c.user_id
            WHERE c.request_id = %s
            ORDER BY c.created_at ASC
            """,
            (request_id,)
        )

        comments = cursor.fetchall()

        return render_template(
            "ojt_request_detail.html",
            full_name=session.get("full_name", "OJT"),
            request=request_detail,
            comments=comments
        )

    except Exception as error:
        print("OJT request detail error:", error)
        return "Unable to load request details.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# OJT users update request status
@app.route("/ojt/requests/<int:request_id>/<string:action>", methods=["POST"])
def update_request_status(request_id, action):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "ojt":
        return "Access denied. OJT only.", 403

    allowed_actions = {
        "accept": (("Pending",), "Accepted"),
        "progress": (("Accepted",), "In Progress"),
        "complete": (("In Progress",), "Completed"),
        "cancel": (("Pending", "Accepted", "In Progress"), "Cancelled")
    }

    if action not in allowed_actions:
        return "Invalid request action.", 400

    allowed_statuses, new_status = allowed_actions[action]
    cancel_reason = request.form.get("cancel_reason", "").strip() if action == "cancel" else ""
    if action == "cancel" and not 0 < len(cancel_reason) <= 500:
        return "Enter a cancellation reason of 1 to 500 characters.", 400

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT request_id, user_id, status, assigned_to
            FROM requests
            WHERE request_id = %s
            """,
            (request_id,)
        )

        student_request = cursor.fetchone()

        if not student_request:
            return "Request not found.", 404

        current_status = student_request["status"]
        if current_status not in allowed_statuses:
            return "Request status no longer allows this action.", 400

        if action == "cancel" and request.form.get("expected_status", current_status) != current_status:
            return "Request status changed. Open the request again before cancelling.", 409

        if current_status == "Pending":
            cursor.execute(
                """
                UPDATE requests
                SET status = %s, assigned_to = %s
                WHERE request_id = %s AND status = 'Pending'
                """,
                (new_status, session["user_id"], request_id)
            )
        else:
            if student_request["assigned_to"] != session["user_id"]:
                return "Only the assigned OJT can update this request.", 403

            cursor.execute(
                """
                UPDATE requests
                SET status = %s
                WHERE request_id = %s
                AND status = %s
                AND assigned_to = %s
                """,
                (
                    new_status,
                    request_id,
                    current_status,
                    session["user_id"]
                )
            )

        if cursor.rowcount != 1:
            connection.rollback()
            return "Request status could not be updated.", 409

        if cancel_reason:
            cursor.execute(
                "INSERT INTO comments (request_id, user_id, comment_text) VALUES (%s, %s, %s)",
                (request_id, session["user_id"], f"{CANCELLATION_REASON_PREFIX}{cancel_reason}")
            )

        save_request_notification(
            cursor, student_request["user_id"], request_id, "Request Update",
            cancellation_notification_message(request_id, cancel_reason)
            if action == "cancel" else f"Your request #{request_id} is now {new_status}."
        )

        connection.commit()
        if action in ("progress", "complete") and request.form.get("return_to") == "assigned":
            return redirect(url_for("ojt_dashboard", _anchor="assigned"))
        return redirect(url_for("ojt_request_detail", request_id=request_id))

    except Exception as error:
        if connection:
            connection.rollback()

        print("OJT request update error:", error)
        return "Unable to update request status.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# OJT users can send comments on requests
@app.route("/ojt/requests/<int:request_id>/comment", methods=["POST"])
def add_ojt_comment(request_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "ojt":
        return "Access denied. OJT only.", 403

    comment_text = request.form.get("comment_text", "").strip()

    if not comment_text:
        return redirect(url_for(
            "ojt_request_detail",
            request_id=request_id
        ))

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Check whether the request exists
        cursor.execute(
            """
            SELECT request_id, user_id, assigned_to
            FROM requests
            WHERE request_id = %s
            FOR UPDATE
            """,
            (request_id,)
        )

        student_request = cursor.fetchone()

        if not student_request:
            return "Request not found.", 404

        # Only the assigned OJT can comment
        if student_request["assigned_to"] != session["user_id"]:
            return "You are not assigned to this request.", 403

        # Save the comment
        cursor.execute(
            """
            INSERT INTO comments (request_id, user_id, comment_text)
            VALUES (%s, %s, %s)
            """,
            (request_id, session["user_id"], comment_text)
        )

        save_request_notification(
            cursor, student_request["user_id"], request_id, "New OJT message",
            f"Your request #{request_id} has a new message from OJT Support."
        )

        connection.commit()

        return redirect(url_for(
            "ojt_request_detail",
            request_id=request_id
        ))

    except Exception as error:
        if connection:
            connection.rollback()

        print("OJT comment error:", error)
        return "Unable to send comment.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# Student request details and conversation
@app.route("/requests/<int:request_id>/details", methods=["GET", "POST"])
def student_request_details(request_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") not in ["student", "instructor"]:
        return "Access denied. Student account only.", 403

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT
                r.request_id,
                r.assistance_type,
                r.building,
                r.floor,
                r.room,
                r.description,
                r.status,
                r.assigned_to,
                r.created_at,
                r.updated_at,
                u.full_name AS student_name,
                u.school_id,
                o.full_name AS ojt_name
            FROM requests r
            JOIN users u ON u.user_id = r.user_id
            LEFT JOIN users o ON o.user_id = r.assigned_to
            WHERE r.request_id = %s
            AND r.user_id = %s
            """,
            (request_id, session["user_id"])
        )

        request_detail = cursor.fetchone()

        if not request_detail:
            return "Request not found.", 404

        if request.method == "POST":
            comment_text = request.form.get("comment_text", "").strip()

            if comment_text:
                cursor.execute(
                    "SELECT assigned_to FROM requests WHERE request_id = %s AND user_id = %s FOR UPDATE",
                    (request_id, session["user_id"])
                )
                assignment = cursor.fetchone()
                if not assignment:
                    return "Request not found.", 404
                cursor.execute(
                    """
                    INSERT INTO comments (request_id, user_id, comment_text)
                    VALUES (%s, %s, %s)
                    """,
                    (request_id, session["user_id"], comment_text)
                )
                if assignment["assigned_to"]:
                    save_request_notification(
                        cursor, assignment["assigned_to"], request_id, "New requester message",
                        f"REQ-{request_id}: The requester sent a new message."
                    )
                connection.commit()

        cursor.execute(
            """
            SELECT
                c.comment_id,
                c.user_id,
                c.comment_text,
                c.created_at,
                u.full_name,
                u.role
            FROM comments c
            JOIN users u ON u.user_id = c.user_id
            WHERE c.request_id = %s
            ORDER BY c.created_at ASC, c.comment_id ASC
            """,
            (request_id,)
        )

        comments = cursor.fetchall()
        cancellation_reason = None
        if request_detail["status"] == "Cancelled":
            cancellation_reason = next((
                comment["comment_text"].removeprefix(CANCELLATION_REASON_PREFIX).strip()
                for comment in reversed(comments)
                if comment["role"] == "ojt" and comment["user_id"] == request_detail["assigned_to"]
                and comment["comment_text"].startswith(CANCELLATION_REASON_PREFIX)
            ), None)

        if request.args.get("view") == "conversation":
            return render_template(
                "request_conversation.html", request=request_detail, comments=comments,
                is_ojt=False, last_comment_id=max((comment["comment_id"] for comment in comments), default=0),
                cancellation_reason=cancellation_reason
            ), 200, {"Cache-Control": "no-store"}

        return render_template(
            "request_details.html",
            full_name=session.get("full_name", "Student"),
            request=request_detail,
            comments=comments,
            cancellation_reason=cancellation_reason
        )

    except Exception as error:
        if connection:
            connection.rollback()

        print("Student request details error:", error)
        return "Unable to load request details.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


def fetch_pending_registrations(cursor):
    cursor.execute(
        """
        SELECT user_id, full_name, school_id, email, requested_role, created_at,
               GREATEST(0, TIMESTAMPDIFF(SECOND, created_at, NOW())) AS wait_seconds
        FROM users
        WHERE account_status = 'Pending' AND requested_role IS NOT NULL
        ORDER BY created_at DESC, user_id DESC
        """
    )
    users = cursor.fetchall()
    for user in users:
        user["wait_label"] = format_request_wait(user["wait_seconds"])
    return users


def admin_navigation_guard():
    return portal_navigation_guard("admin", "administrator", admin_page=request.endpoint)


# Admin dashboard - view pending registrations
@app.route("/admin/dashboard")
def admin_dashboard():
    if (denied := admin_navigation_guard()) is not None:
        return denied

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        pending_users = fetch_pending_registrations(cursor)

        pending_count = len(pending_users)

        cursor.execute("SELECT COUNT(*) AS total FROM users WHERE account_status = 'Approved'")
        approved_count = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM users WHERE account_status = 'Rejected'")
        rejected_count = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM users WHERE role = 'student'")
        student_count = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM users WHERE role = 'ojt'")
        ojt_count = cursor.fetchone()["total"]

        return render_template(
            "admin_dashboard.html",
            dashboard_date=datetime.now(timezone(timedelta(hours=8))).date(),
            pending_users=pending_users,
            pending_count=pending_count,
            approved_count=approved_count,
            rejected_count=rejected_count,
            student_count=student_count,
            ojt_count=ojt_count
        )

    except Exception as error:
        print("Admin dashboard error:", error)
        return "Unable to load administrator dashboard.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


def count_pending_registrations(cursor):
    cursor.execute(
        """
        SELECT COUNT(*) AS total
        FROM users
        WHERE account_status = 'Pending' AND requested_role IS NOT NULL
        """
    )
    return cursor.fetchone()["total"]


@app.route("/admin/pending")
def admin_pending_accounts():
    if (denied := admin_navigation_guard()) is not None:
        return denied

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        users = fetch_pending_registrations(cursor)

        return render_template(
            "admin_accounts.html",
            page_title="Pending registrations",
            active_view="pending",
            users=users,
            pending_count=len(users),
            empty_title="No pending registrations",
            empty_message="All registration requests have been reviewed."
        )

    except Exception as error:
        print("Pending accounts error:", error)
        return "Unable to load pending accounts.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


@app.route("/admin/approved")
def admin_approved_accounts():
    if (denied := admin_navigation_guard()) is not None:
        return denied

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT user_id, full_name, school_id, email, role, approved_at
            FROM users
            WHERE account_status = 'Approved'
            ORDER BY approved_at DESC
            """
        )
        users = cursor.fetchall()

        return render_template(
            "admin_accounts.html",
            page_title="Approved Accounts",
            active_view="approved",
            users=users,
            pending_count=count_pending_registrations(cursor),
            empty_title="No approved accounts",
            empty_message="Approved accounts will appear here."
        )

    except Exception as error:
        print("Approved accounts error:", error)
        return "Unable to load approved accounts.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


@app.route("/admin/rejected")
def admin_rejected_accounts():
    if (denied := admin_navigation_guard()) is not None:
        return denied

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT user_id, full_name, school_id, email, requested_role, approved_at
            FROM users
            WHERE account_status = 'Rejected'
            ORDER BY approved_at DESC
            """
        )
        users = cursor.fetchall()

        return render_template(
            "admin_accounts.html",
            page_title="Rejected Accounts",
            active_view="rejected",
            users=users,
            pending_count=count_pending_registrations(cursor),
            empty_title="No rejected accounts",
            empty_message="Rejected registrations will appear here."
        )

    except Exception as error:
        print("Rejected accounts error:", error)
        return "Unable to load rejected accounts.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


@app.route("/admin/approved/<int:user_id>/delete", methods=["GET", "POST"])
def delete_approved_requester(user_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    if session.get("role") != "admin":
        return "Access denied. Administrator only.", 403

    deleting = request.method == "POST"
    if deleting:
        token = session.get("requester_delete_token", "")
        submitted_token = request.form.get("delete_token", "")
        if not token or not secrets.compare_digest(token.encode("ascii"), submitted_token.encode("utf-8")):
            return "Open the deletion confirmation again.", 400

    try:
        with get_db_connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT user_id, full_name, school_id, role
                FROM users
                WHERE user_id = %s AND account_status = 'Approved' AND role IN ('student', 'instructor')
                """ + (" FOR UPDATE" if deleting else ""),
                (user_id,)
            )
            account = cursor.fetchone()
            if not account:
                return "Approved student or instructor account not found.", 404

            if not deleting:
                token = session.get("requester_delete_token")
                if not token:
                    token = secrets.token_hex(32)
                    session["requester_delete_token"] = token
                return render_template("admin_delete_requester.html", account=account, delete_token=token)

            # Request comments and account verification records use foreign-key cascades.
            cursor.execute("DELETE FROM comments WHERE user_id = %s", (user_id,))
            cursor.execute("DELETE FROM requests WHERE user_id = %s", (user_id,))
            cursor.execute("DELETE FROM users WHERE user_id = %s", (user_id,))
            connection.commit()
            flash(f"{account['role'].capitalize()} account permanently deleted.")
            return redirect(url_for("admin_approved_accounts"))

    except Exception as error:
        print("Account deletion error:", error)
        return "Unable to delete this account.", 500


# Admin action - approve, reject, or reopen an account
@app.route("/admin/review/<int:user_id>", methods=["POST"])
def review_account(user_id):

    # Make sure the user is logged in
    if "user_id" not in session:
        return redirect(url_for("login"))

    # Only administrators can review accounts
    if session.get("role") != "admin":
        return "Access denied. Administrator only.", 403

    # Get the action and assigned role from the form
    action = request.form.get("action", "").strip()
    assigned_role = request.form.get("assigned_role", "").strip()
    if action not in ("approve", "reject", "reopen"):
        return "Invalid administrator action.", 400

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        expected_status = "Rejected" if action == "reopen" else "Pending"
        cursor.execute(
            """
            SELECT user_id
            FROM users
            WHERE user_id = %s
            AND account_status = %s
            AND requested_role IS NOT NULL
            FOR UPDATE
            """,
            (user_id, expected_status)
        )

        if not cursor.fetchone():
            return "Account not found or already reviewed.", 404

        if action == "reopen":
            cursor.execute(
                """
                UPDATE users
                SET account_status = 'Pending', role = NULL,
                    approved_at = NULL, approved_by = NULL
                WHERE user_id = %s
                """,
                (user_id,)
            )
            connection.commit()
            return redirect(url_for("admin_pending_accounts", _anchor=f"registration-{user_id}"))

        # Approve the account using the role selected by admin
        if action == "approve":

            if assigned_role not in ["student", "instructor", "ojt"]:
                return "Please select a valid role.", 400

            cursor.execute(
                """
                UPDATE users
                SET role = %s,
                    account_status = 'Approved',
                    approved_at = NOW(),
                    approved_by = %s
                WHERE user_id = %s
                """,
                (assigned_role, session["user_id"], user_id)
            )

            cursor.execute(
                """
                INSERT INTO notifications (user_id, title, message)
                VALUES (%s, %s, %s)
                """,
                (
                    user_id,
                    "Account Approved",
                    "Your account has been approved. You can now access NETHELP."
                )
            )

        # Reject the account
        elif action == "reject":

            cursor.execute(
                """
                UPDATE users
                SET role = NULL,
                    account_status = 'Rejected',
                    approved_at = NOW(),
                    approved_by = %s
                WHERE user_id = %s
                """,
                (session["user_id"], user_id)
            )

            cursor.execute(
                """
                INSERT INTO notifications (user_id, title, message)
                VALUES (%s, %s, %s)
                """,
                (
                    user_id,
                    "Account Rejected",
                    "Your registration was rejected. Please contact the administrator."
                )
            )

        connection.commit()

        return redirect(url_for("admin_dashboard"))

    except Exception as error:
        if connection:
            connection.rollback()

        print("Account review error:", error)
        return "Unable to review this account.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# Logout page
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# Start the application
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=True)
