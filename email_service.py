
import os
import smtplib

from email.message import EmailMessage
from dotenv import load_dotenv

# Load Gmail settings from the .env file
load_dotenv()


# Send an OTP for registration verification or password recovery
def send_otp_email(recipient_email, otp, purpose="password_reset"):

    # Get the sender Gmail settings
    sender_email = os.getenv("MAIL_USERNAME")
    sender_password = os.getenv("MAIL_PASSWORD")
    sender_name = os.getenv("MAIL_SENDER")

    # Check if Gmail settings are complete
    if not all([sender_email, sender_password, sender_name]):
        raise ValueError("Gmail settings are missing from the .env file.")

    # Prepare the email message
    message = EmailMessage()

    if purpose == "email_verification":

        message["Subject"] = "NETHELP Email Verification Code"

        message.set_content(f"""
Hello!

Thank you for registering with NETHELP.

Your email verification code is:

{otp}

This code will expire in 5 minutes.

If you did not register for NETHELP, you can ignore this email.

NETHELP - OJT Service Request and Assistance Management System
""")

    else:

        message["Subject"] = "NETHELP Password Reset Code"

        message.set_content(f"""
Hello!

You requested to reset your NETHELP password.

Your verification code is:

{otp}

This code will expire in 5 minutes.

If you did not request this code, you can ignore this email.

NETHELP - OJT Service Request and Assistance Management System
""")

    message["From"] = sender_name
    message["To"] = recipient_email

    # Connect to Gmail and send the email
    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(sender_email, sender_password)
        server.send_message(message)

    return True
