# import psycopg2
# import os

# DATABASE_URL = os.getenv("DATABASE_URL")

# print("Connecting to DB...")

# conn = psycopg2.connect(DATABASE_URL)
# cur = conn.cursor()

# cur.execute("SELECT 1;")
# print("DB RESPONSE:", cur.fetchone())

# cur.close()
# conn.close()

# print("DB connection successful!")
# import psycopg2
# import os

# DATABASE_URL = os.getenv("DATABASE_URL")

# print("Connecting to DB...")
# conn = psycopg2.connect(DATABASE_URL)
# print("Connected successfully!")

# conn.close()
# import os
# import psycopg2
# from dotenv import load_dotenv

# # load_dotenv()   # <<< THIS WAS MISSING
# load_dotenv(dotenv_path=".env", override=True)

# DATABASE_URL = os.getenv("DATABASE_URL")

# print("Connecting to DB...")
# print("DB URL:", DATABASE_URL)

# conn = psycopg2.connect(DATABASE_URL)
# print("Connected successfully!")

# conn.close()

import os
import psycopg2
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")

load_dotenv(dotenv_path=ENV_PATH, override=True)

DATABASE_URL = os.getenv("DATABASE_URL")

print("Connecting to DB...")
print("DB URL:", DATABASE_URL)

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL not loaded from .env")

conn = psycopg2.connect(DATABASE_URL)
print("Connected successfully!")

conn.close()


