
from database import get_db_connection

try:
    connection = get_db_connection()

    if connection.is_connected():
        print("NETHELP database connected successfully!")

    connection.close()

except Exception as error:
    print("Database connection failed.")
    print("Error:", error)
