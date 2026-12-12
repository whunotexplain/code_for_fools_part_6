import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
import os

load_dotenv()

class DatabaseConnection:
    def __init__(self) -> None:
        try:
            self.conn = psycopg2.connect(
                dbname=os.getenv('DB_NAME'),
                user=os.getenv('DB_USER'),
                password=os.getenv('DB_PASSWORD'),
                host=os.getenv('DB_HOST'),
                port=os.getenv('DB_PORT'),
                client_encoding='UTF-8',
                cursor_factory=RealDictCursor
            )

            self.cur = self.conn.cursor()
            print("Succesful")
        except Exception as e:
            print(f"error {e}")

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.conn.commit()
        else:
            self.conn.rollback()
        self.cur.close()
        self.conn.close()

sql = DatabaseConnection()
sql.__init__()