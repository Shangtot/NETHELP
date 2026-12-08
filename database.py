
import os
import mysql.connector
from dotenv import load_dotenv

# Load database settings from the .env file
load_dotenv()


# Connect to the NETHELP MySQL database
def get_db_connection():
    connection = mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME")
    )

    return connection
