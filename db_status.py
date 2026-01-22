"""
Database helper for Cleaning Service Status
Only DB logic lives here
"""

import os
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime, timezone
import uuid

DATABASE_URL = os.getenv("DATABASE_URL")


def get_db_connection():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL not set in environment")
    return psycopg2.connect(DATABASE_URL)


def create_cleaning_job():
    job_id = str(uuid.uuid4())

    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute(
        """
        INSERT INTO cleaning_service_status (
            job_id,
            status,
            started_at
        )
        VALUES (%s, %s, %s)
        """,
        (job_id, "RUNNING", datetime.now(timezone.utc))
    )

    conn.commit()
    cur.close()
    conn.close()

    return job_id


def update_counts(
    job_id,
    raw_count,
    raw_remaining,
    processed_count,
    duplicate_count,
    failed_count
):
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE cleaning_service_status
        SET raw_count=%s,
            raw_remaining=%s,
            processed_count=%s,
            duplicate_count=%s,
            failed_count=%s
        WHERE job_id=%s
        """,
        (
            raw_count,
            raw_remaining,
            processed_count,
            duplicate_count,
            failed_count,
            job_id
        )
    )

    conn.commit()
    cur.close()
    conn.close()


def mark_success(job_id):
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE cleaning_service_status
        SET status='SUCCESS',
            finished_at=%s
        WHERE job_id=%s
        """,
        (datetime.now(timezone.utc), job_id)
    )

    conn.commit()
    cur.close()
    conn.close()


def mark_failed(job_id, error_message):
    conn = get_db_connection()
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE cleaning_service_status
        SET status='FAILED',
            error_message=%s,
            finished_at=%s
        WHERE job_id=%s
        """,
        (error_message[:2000], datetime.now(timezone.utc), job_id)
    )

    conn.commit()
    cur.close()
    conn.close()
def fetch_cleaning_jobs(limit: int = 50):
    """
    Fetch latest cleaning service jobs
    """
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        """
        SELECT
            job_id,
            status,
            started_at,
            finished_at,
            raw_count,
            raw_remaining,
            processed_count,
            duplicate_count,
            failed_count,
            error_message
        FROM cleaning_service_status
        ORDER BY started_at DESC
        LIMIT %s
        """,
        (limit,)
    )

    rows = cur.fetchall()

    cur.close()
    conn.close()

    return rows
