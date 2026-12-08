
from flask import Flask, render_template, request, redirect, url_for, session
from database import get_db_connection
from werkzeug.security import check_password_hash, generate_password_hash
import os
from dotenv import load_dotenv
import secrets
from datetime import datetime, timedelta
from email_service import send_otp_email


# Load settings from the .env file
load_dotenv()

# Create the NETHELP application
app = Flask(__name__)

# Protect user login sessions
app.secret_key = os.getenv("SECRET_KEY")


# Home page
@app.route("/")
def home():
    return redirect(url_for("login"))


# Login page
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        school_id = request.form.get("school_id", "").strip()
        password = request.form.get("password", "")

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            # Find the account using its School ID
            sql = """
                SELECT *
                FROM users
                WHERE school_id = %s
            """

            cursor.execute(sql, (school_id,))
            user = cursor.fetchone()

            # Check if the account exists and the password is correct
            if user and check_password_hash(
                user["password_hash"], password
            ):

                # Check account approval and email verification
                if (
                    user["account_status"] != "Approved"
                    or not user["email_verified"]
                    or not user["role"]
                ):
                    return render_template(
                        "login.html",
                        error="Your account is not yet approved or verified."
                    )

                # Save account information in the login session
                session.clear()
                session["user_id"] = user["user_id"]
                session["full_name"] = user["full_name"]
                session["role"] = user["role"]

                return redirect(url_for("dashboard"))

            return render_template(
                "login.html",
                error="Invalid School ID or password."
            )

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

    return render_template("login.html")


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

            # Save the account as pending approval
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
                VALUES (%s, %s, %s, %s, %s, NULL, FALSE, 'Pending')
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

            connection.commit()

            return render_template(
                "register.html",
                success="Registration successful! Your requested role is waiting for administrator approval."
            )

        except Exception as error:
            if connection:
                connection.rollback()

            print("Registration error:", error)

            return render_template(
                "register.html",
                error="Registration failed. Your School ID or email may already be registered."
            )

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("register.html")


# Forgot password page
@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":

        school_id = request.form.get("school_id", "").strip()
        email = request.form.get("email", "").strip().lower()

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

            # Show a general message if the account is not found
            if not user:
                return render_template(
                    "forgot_password.html",
                    success="If the account details are valid, a verification code will be sent."
                )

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

    # Check which account requested the password reset
    reset_user_id = session.get("reset_user_id")

    if not reset_user_id:
        return redirect(url_for("forgot_password"))

    if request.method == "POST":

        otp = request.form.get("otp", "").strip()

        # Check if the OTP contains six digits
        if not otp.isdigit() or len(otp) != 6:
            return render_template(
                "verify_otp.html",
                error="Please enter a valid six-digit code."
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


        # Temporary dashboard after successful login
@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    return f"""
        <h1>Welcome to NETHELP, {session['full_name']}!</h1>
        <p>Your role: {session['role']}</p>
        <a href="/logout">Logout</a>
    """


# Logout page
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# Start the application
if __name__ == "__main__":
    app.run(debug=True)
