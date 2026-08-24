import psycopg2
from psycopg2 import pool
from psycopg2.extras import RealDictCursor
import re
from difflib import SequenceMatcher
from contextlib import contextmanager

# =========================================================================
# 1. SUPABASE POOLER URI
# =========================================================================
DATABASE_URL = "postgresql://postgres.llevckozktkmlclysosi:ToluwanimiAwofisayo1504@aws-1-eu-west-1.pooler.supabase.com:5432/postgres"

_pool = None

def get_pool():
    global _pool
    if _pool is None or _pool.closed:
        _pool = pool.SimpleConnectionPool(1, 10, DATABASE_URL)
    return _pool

@contextmanager
def get_db():
    p = get_pool()
    conn = p.getconn()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        yield cur, conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        p.putconn(conn)


# ==========================================
# DASHBOARD STATS
# ==========================================
def get_dashboard_stats():
    """Fetches all 3 counts in one single database roundtrip."""
    with get_db() as (cur, _):
        cur.execute("""
            SELECT 
                (SELECT COUNT(*) FROM members) AS member_count,
                (SELECT COUNT(*) FROM activities) AS activity_count,
                (SELECT COUNT(*) FROM scores) AS score_count;
        """)
        return cur.fetchone()


# ==========================================
# MEMBER FUNCTIONS
# ==========================================
def get_member_count():
    with get_db() as (cur, _):
        cur.execute('SELECT COUNT(*) as count FROM members;')
        return cur.fetchone()["count"]

def get_members():
    with get_db() as (cur, _):
        cur.execute('SELECT "MemberID", "FullName", "Gender", "DateOfBirth", "Email", "PhoneNumber", "HouseAddress" FROM members ORDER BY "FullName" ASC;')
        return cur.fetchall()

def get_member(member_id):
    with get_db() as (cur, _):
        cur.execute('SELECT * FROM members WHERE "MemberID" = %s;', (member_id,))
        return cur.fetchone()

def add_member(fullname, gender, dob, email, phone, address):
    with get_db() as (cur, _):
        cur.execute("""
            INSERT INTO members ("FullName", "Gender", "DateOfBirth", "Email", "PhoneNumber", "HouseAddress")
            VALUES (%s, %s, %s, %s, %s, %s);
        """, (fullname, gender, dob, email, phone, address))

def add_members_bulk(members_list):
    with get_db() as (cur, _):
        for m in members_list:
            cur.execute("""
                INSERT INTO members ("FullName", "Gender", "DateOfBirth", "Email", "PhoneNumber", "HouseAddress")
                VALUES (%s, %s, %s, %s, %s, %s);
            """, m)

def update_member(member_id, fullname, gender, dob, email, phone, address):
    with get_db() as (cur, _):
        cur.execute("""
            UPDATE members
            SET "FullName" = %s, "Gender" = %s, "DateOfBirth" = %s, "Email" = %s, "PhoneNumber" = %s, "HouseAddress" = %s
            WHERE "MemberID" = %s;
        """, (fullname, gender, dob, email, phone, address, member_id))

def delete_member(member_id):
    with get_db() as (cur, _):
        cur.execute('DELETE FROM members WHERE "MemberID" = %s;', (member_id,))

def member_exists(email, phone):
    with get_db() as (cur, _):
        query = """
            SELECT COUNT(*) as count FROM members
            WHERE (LOWER("Email") = %s AND %s != '')
               OR ("PhoneNumber" = %s AND %s != '');
        """
        cur.execute(query, (email.lower().strip(), email.strip(), phone.strip(), phone.strip()))
        return cur.fetchone()["count"] > 0

def validate_member(row):
    errors = []
    if not row.get("FullName") or len(str(row["FullName"]).strip()) < 2:
        errors.append("Full name is required (min 2 chars)")
    
    email = str(row.get("Email", "")).strip()
    if email and not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
        errors.append("Invalid email format")
    
    phone = str(row.get("PhoneNumber", "")).strip()
    if phone and len(phone) < 7:
        errors.append("Phone number is too short")
    return errors


# ==========================================
# ACTIVITIES & SCORES
# ==========================================
def get_activity_count():
    with get_db() as (cur, _):
        cur.execute('SELECT COUNT(*) as count FROM activities;')
        return cur.fetchone()["count"]

def get_activities():
    with get_db() as (cur, _):
        cur.execute('SELECT "ActivityID", "ActivityName", "Category", "ActivityDate", "MaxScore", "Description" FROM activities ORDER BY "ActivityID" DESC;')
        return cur.fetchall()

def add_activity(name, category, date, max_score, description):
    with get_db() as (cur, _):
        cur.execute("""
            INSERT INTO activities ("ActivityName", "Category", "ActivityDate", "MaxScore", "Description")
            VALUES (%s, %s, %s, %s, %s);
        """, (name, category, date, max_score, description))

def delete_activity(activity_id):
    with get_db() as (cur, _):
        cur.execute('DELETE FROM activities WHERE "ActivityID" = %s;', (activity_id,))

def get_score_count():
    with get_db() as (cur, _):
        cur.execute('SELECT COUNT(*) as count FROM scores;')
        return cur.fetchone()["count"]

def get_activity_members(activity_id):
    with get_db() as (cur, _):
        query = """
            SELECT 
                m."MemberID", 
                m."FullName", 
                m."PhoneNumber",
                COALESCE(s."Score", 0) as "Score"
            FROM members m
            LEFT JOIN scores s ON m."MemberID" = s."MemberID" AND s."ActivityID" = %s
            ORDER BY m."FullName" ASC;
        """
        cur.execute(query, (activity_id,))
        return cur.fetchall()

def save_score(member_id, activity_id, score):
    with get_db() as (cur, _):
        cur.execute("""
            INSERT INTO scores ("MemberID", "ActivityID", "Score")
            VALUES (%s, %s, %s);
        """, (member_id, activity_id, score))

def save_attendance(activity_id, member_id):
    with get_db() as (cur, _):
        cur.execute('SELECT "MaxScore" FROM activities WHERE "ActivityID" = %s;', (activity_id,))
        act = cur.fetchone()
        score_val = act["MaxScore"] if act and act.get("MaxScore") else 10
        save_score(member_id, activity_id, score_val)


# ==========================================
# LEADERBOARD (OVERALL & PER MONTH)
# ==========================================
def get_available_months():
    """
    Returns a distinct list of YYYY-MM months that have activities.
    Example: [{'value': '2026-08', 'label': 'August 2026'}]
    """
    with get_db() as (cur, _):
        cur.execute("""
            SELECT DISTINCT 
                TO_CHAR("ActivityDate"::date, 'YYYY-MM') AS month_val,
                TO_CHAR("ActivityDate"::date, 'FMMonth YYYY') AS month_label
            FROM activities
            WHERE "ActivityDate" IS NOT NULL AND "ActivityDate"::text != ''
            ORDER BY month_val DESC;
        """)
        rows = cur.fetchall()
        return [{"value": r["month_val"], "label": r["month_label"]} for r in rows if r["month_val"]]


def get_leaderboard(month=None):
    """
    If month is provided (e.g. '2026-08'), calculates standings only for activities in that month.
    If month is None or 'all', calculates all-time total score.
    """
    with get_db() as (cur, _):
        if month and month != "all":
            query = """
                SELECT 
                    m."MemberID", 
                    m."FullName", 
                    COALESCE(m."PhoneNumber", '') as "PhoneNumber",
                    COALESCE(m."Email", '') as "Email",
                    m."Gender",
                    COALESCE(SUM(s."Score"), 0)::integer as "TotalScore",
                    COUNT(s."ScoreID")::integer as "ActivitiesCount"
                FROM members m
                LEFT JOIN (
                    SELECT s_inner."MemberID", s_inner."Score", s_inner."ScoreID"
                    FROM scores s_inner
                    JOIN activities a ON s_inner."ActivityID" = a."ActivityID"
                    WHERE TO_CHAR(a."ActivityDate"::date, 'YYYY-MM') = %s
                ) s ON m."MemberID" = s."MemberID"
                GROUP BY m."MemberID", m."FullName", m."PhoneNumber", m."Email", m."Gender"
                ORDER BY "TotalScore" DESC, m."FullName" ASC;
            """
            cur.execute(query, (month,))
        else:
            query = """
                SELECT 
                    m."MemberID", 
                    m."FullName", 
                    COALESCE(m."PhoneNumber", '') as "PhoneNumber",
                    COALESCE(m."Email", '') as "Email",
                    m."Gender",
                    COALESCE(SUM(s."Score"), 0)::integer as "TotalScore",
                    COUNT(s."ScoreID")::integer as "ActivitiesCount"
                FROM members m
                LEFT JOIN scores s ON m."MemberID" = s."MemberID"
                GROUP BY m."MemberID", m."FullName", m."PhoneNumber", m."Email", m."Gender"
                ORDER BY "TotalScore" DESC, m."FullName" ASC;
            """
            cur.execute(query)
        rows = cur.fetchall()

    leaderboard_data = []
    for idx, r in enumerate(rows):
        leaderboard_data.append({
            "Rank": idx + 1,
            "MemberID": r["MemberID"],
            "FullName": r["FullName"],
            "PhoneNumber": r["PhoneNumber"],
            "Email": r["Email"],
            "Gender": r.get("Gender", "N/A"),
            "TotalScore": int(r["TotalScore"]),
            "ActivitiesCount": int(r["ActivitiesCount"])
        })
    return leaderboard_data


def find_best_match(ocr_name):
    members = get_members()
    best_match = None
    highest_ratio = 0.0
    
    for m in members:
        ratio = SequenceMatcher(None, ocr_name.lower(), m["FullName"].lower()).ratio()
        if ratio > highest_ratio:
            highest_ratio = ratio
            best_match = m
            
    if highest_ratio >= 0.55:
        return {
            "MemberID": best_match["MemberID"],
            "FullName": best_match["FullName"],
            "Confidence": round(highest_ratio * 100, 1)
        }
    return None