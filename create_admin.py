
from database import get_db_connection
from werkzeug.security import generate_password_hash
from getpass import getpass


print("===== NETHELP ADMIN ACCOUNT SETUP =====")

# Get administrator information
full_name = input("Full Name: ")
school_id = input("School ID: ")
email = input("Gmail Address: ")
password = getpass("Create Password: ")
confirm_password = getpass("Confirm Password: ")

# Check required information
if not all([full_name, school_id, email, password]):
    print("Error: All fields are required.")
    raise SystemExit

if password != confirm_password:
    print("Error: Passwords do not match.")
    raise SystemExit

if len(password) < 8:
    print("Error: Password must be at least 8 characters.")
    raise SystemExit

# Securely hash the password
password_hash = generate_password_hash(password)

try:
    connection = get_db_connection()
    cursor = connection.cursor()

    # Create the first approved administrator
    sql = """
        INSERT INTO users (
            full_name,
            school_id,
            password_hash,
            role,
            email,
            email_verified,
            account_status
        )
        VALUES (%s, %s, %s, 'admin', %s, TRUE, 'Approved')
    """

    cursor.execute(
        sql,
        (full_name, school_id, password_hash, email)
    )

    connection.commit()

    print("\nAdministrator account created successfully!")

except Exception as error:
    print("\nAdministrator account creation failed.")
    print("Error:", error)

finally:
    if 'cursor' in locals():
        cursor.close()

    if 'connection' in locals() and connection.is_connected():
        connection.close()
