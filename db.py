import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inkpaint.db")

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = get_conn()
    c = conn.cursor()

    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='teacher_reviews'")
    table_exists = c.fetchone()
    if table_exists:
        c.execute("PRAGMA table_info(teacher_reviews)")
        cols = [row[1] for row in c.fetchall()]
        if 'teacher_name' not in cols:
            c.execute("DROP TABLE teacher_reviews")

    c.executescript("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nickname TEXT NOT NULL,
            stage TEXT NOT NULL CHECK(stage IN ('临摹','半创作','独立创作')),
            join_date TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS copy_assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            reference_name TEXT NOT NULL,
            copy_date TEXT NOT NULL,
            self_rating TEXT NOT NULL CHECK(self_rating IN ('优','良','中','差')),
            FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS original_works (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            subject TEXT NOT NULL CHECK(subject IN ('山水','花鸟','人物','抽象')),
            completion_date TEXT NOT NULL,
            image_url TEXT,
            FOREIGN KEY(student_id) REFERENCES students(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS teacher_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            teacher_name TEXT NOT NULL,
            target_type TEXT NOT NULL CHECK(target_type IN ('copy','original')),
            target_id INTEGER NOT NULL,
            comment TEXT NOT NULL,
            rating TEXT NOT NULL CHECK(rating IN ('A','B','C','D')),
            created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            UNIQUE(teacher_name, target_type, target_id) ON CONFLICT REPLACE
        );
    """)
    conn.commit()
    conn.close()

def query_all(sql, params=()):
    conn = get_conn()
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    return rows

def query_one(sql, params=()):
    conn = get_conn()
    row = conn.execute(sql, params).fetchone()
    conn.close()
    return dict(row) if row else None

def execute(sql, params=()):
    conn = get_conn()
    cur = conn.execute(sql, params)
    result = cur.lastrowid
    conn.commit()
    conn.close()
    return result
