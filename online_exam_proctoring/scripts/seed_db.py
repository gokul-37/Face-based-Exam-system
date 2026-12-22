"""Seed script to create demo accounts and sample MCQ exams (idempotent).

Run from inside online_exam_proctoring/:
    python scripts/seed_db.py
"""

import sqlite3
import sys
from pathlib import Path

# Allow running directly as `python scripts/seed_db.py`
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from werkzeug.security import generate_password_hash

from config import Config
from db import init_db

DEMO_USERS = [
    ("Admin Proctor", "admin@exam.local", "Admin@123", "admin"),
    ("Aarav Mehta", "student@exam.local", "Student@123", "student"),
]

SAMPLE_EXAMS = [
    {
        "title": "Computer Science Fundamentals — Sample Exam",
        "description": "A short 15-minute MCQ exam covering core CS, networking, and database basics.",
        "duration_minutes": 15,
        "is_active": 1,
        "questions": [
            (
                "Which data structure follows the Last-In, First-Out (LIFO) principle?",
                "Queue",
                "Stack",
                "Linked List",
                "Hash Table",
                "B",
                1,
            ),
            (
                "What is the time complexity of binary search on a sorted array of n elements?",
                "O(n)",
                "O(n log n)",
                "O(log n)",
                "O(1)",
                "C",
                1,
            ),
            (
                "Which SQL clause is used to filter rows before grouping?",
                "WHERE",
                "ORDER BY",
                "GROUP BY",
                "HAVING",
                "A",
                1,
            ),
            (
                "Which protocol secures HTTP traffic using TLS encryption?",
                "FTP",
                "SMTP",
                "Telnet",
                "HTTPS",
                "D",
                1,
            ),
            (
                "In relational databases, what ensures each record in a table is uniquely identified?",
                "Foreign Key",
                "Primary Key",
                "Index View",
                "Trigger",
                "B",
                1,
            ),
        ],
    },
    {
        "title": "Web Technologies & Database Management",
        "description": "HTML/JS Web APIs, HTTP methods, Flask fundamentals, and SQL normalization.",
        "duration_minutes": 15,
        "is_active": 1,
        "questions": [
            (
                "Which browser Web API allows a web page to request access to a student's webcam stream?",
                "navigator.geolocation.getCurrentPosition()",
                "navigator.mediaDevices.getUserMedia()",
                "window.localStorage.getItem()",
                "document.querySelectorAll()",
                "B",
                1,
            ),
            (
                "Which HTTP status code indicates a client lacks permission to access a resource?",
                "200 OK",
                "302 Found",
                "403 Forbidden",
                "404 Not Found",
                "C",
                1,
            ),
            (
                "Which normal form removes partial dependencies on a composite primary key?",
                "1NF",
                "2NF",
                "3NF",
                "BCNF",
                "B",
                1,
            ),
            (
                "Which HTML attribute links a <label> element to a specific form input?",
                "for",
                "name",
                "target",
                "ref",
                "A",
                1,
            ),
            (
                "Why are parameterized SQL queries used in backend web applications?",
                "To make CSS load faster",
                "To compress JSON responses",
                "To increase webcam frame rate",
                "To prevent SQL injection attacks",
                "D",
                1,
            ),
        ],
    },
    {
        "title": "Python Programming & Data Structures",
        "description": "Core Python syntax, collections, complexity, and problem-solving concepts.",
        "duration_minutes": 20,
        "is_active": 1,
        "questions": [
            (
                "Which built-in Python type is immutable?",
                "list",
                "dict",
                "tuple",
                "set",
                "C",
                1,
            ),
            (
                "What does len({1, 2, 2, 3, 3, 3}) return in Python?",
                "6",
                "3",
                "2",
                "TypeError",
                "B",
                1,
            ),
            (
                "Which data structure is best suited for Breadth-First Search (BFS) on a graph?",
                "Queue",
                "Stack",
                "Binary Heap",
                "Disjoint Set",
                "A",
                1,
            ),
            (
                "What is the average-case lookup time complexity of a Python dictionary?",
                "O(n)",
                "O(log n)",
                "O(n log n)",
                "O(1)",
                "D",
                1,
            ),
            (
                "Which keyword is used in Python to define a generator function?",
                "return",
                "yield",
                "async",
                "lambda",
                "B",
                1,
            ),
        ],
    },
    {
        "title": "Computer Networks & Cybersecurity",
        "description": "OSI layers, TCP/UDP, password hashing, CSRF, and secure web transport.",
        "duration_minutes": 15,
        "is_active": 1,
        "questions": [
            (
                "Which transport-layer protocol guarantees reliable, ordered delivery of packets?",
                "UDP",
                "ICMP",
                "TCP",
                "ARP",
                "C",
                1,
            ),
            (
                "What is the primary purpose of a CSRF token in HTML forms?",
                "To compress uploaded images",
                "To prevent forged cross-site requests using a victim's session",
                "To encrypt SQLite database files",
                "To speed up DNS resolution",
                "B",
                1,
            ),
            (
                "Which port does HTTPS use by default?",
                "22",
                "80",
                "443",
                "3306",
                "C",
                1,
            ),
            (
                "Why should user passwords be stored using salted hashes rather than plaintext?",
                "To reduce storage usage",
                "To allow admins to read passwords easily",
                "To make login forms load faster",
                "To protect credentials even if the database is leaked",
                "D",
                1,
            ),
            (
                "At which OSI layer do IP addresses and routers primarily operate?",
                "Network Layer",
                "Data Link Layer",
                "Presentation Layer",
                "Session Layer",
                "A",
                1,
            ),
        ],
    },
    {
        "title": "Operating Systems & Linux Basics",
        "description": "Processes, threads, scheduling, memory management, and shell commands.",
        "duration_minutes": 20,
        "is_active": 1,
        "questions": [
            (
                "Which condition is NOT one of the four Coffman conditions for deadlock?",
                "Mutual Exclusion",
                "Hold and Wait",
                "Preemption",
                "Circular Wait",
                "C",
                1,
            ),
            (
                "What is the key difference between a thread and a process?",
                "Threads within the same process share memory space",
                "Processes share the same call stack",
                "Threads cannot execute on multiple CPU cores",
                "Processes have no program counter",
                "A",
                1,
            ),
            (
                "Which CPU scheduling algorithm allocates a fixed time quantum to each process in order?",
                "First-Come, First-Served",
                "Round Robin",
                "Shortest Job First",
                "LIFO Scheduling",
                "B",
                1,
            ),
            (
                "Which Linux command displays the current working directory path?",
                "ls",
                "cd",
                "mv",
                "pwd",
                "D",
                1,
            ),
            (
                "What is virtual memory paging primarily used for?",
                "To eliminate the need for CPU caches",
                "To replace network adapters",
                "To map logical addresses to physical frames in RAM or disk",
                "To compile Python scripts to C",
                "C",
                1,
            ),
        ],
    },
]


def seed_all(db_path: Path) -> None:
    init_db(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys = ON;")

        # 1. Seed demo users
        admin_id = None
        for name, email, password, role in DEMO_USERS:
            row = conn.execute(
                "SELECT id FROM users WHERE email = ?", (email,)
            ).fetchone()
            if row is None:
                cur = conn.execute(
                    """
                    INSERT INTO users (name, email, password_hash, role)
                    VALUES (?, ?, ?, ?)
                    """,
                    (name, email, generate_password_hash(password), role),
                )
                uid = cur.lastrowid
                print(f"[created] {role}: {email}")
            else:
                uid = row[0]
                print(f"[exists]  {role}: {email}")
            if role == "admin":
                admin_id = uid

        # 2. Seed all sample exams and questions (idempotent by title)
        for exam in SAMPLE_EXAMS:
            exam_row = conn.execute(
                "SELECT id FROM exams WHERE title = ?", (exam["title"],)
            ).fetchone()
            if exam_row is None and admin_id is not None:
                cur = conn.execute(
                    """
                    INSERT INTO exams (title, description, duration_minutes, is_active, created_by)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        exam["title"],
                        exam["description"],
                        exam["duration_minutes"],
                        exam["is_active"],
                        admin_id,
                    ),
                )
                exam_id = cur.lastrowid
                for q in exam["questions"]:
                    conn.execute(
                        """
                        INSERT INTO questions (
                            exam_id, question_text, option_a, option_b, option_c, option_d,
                            correct_option, marks
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (exam_id, *q),
                    )
                print(f"[created] exam: {exam['title']} ({len(exam['questions'])} questions)")
            else:
                print(f"[exists]  exam: {exam['title']}")

        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    seed_all(Config.DATABASE_PATH)
    print(f"Database ready at: {Config.DATABASE_PATH}")
    print("Demo admin:   admin@exam.local   / Admin@123")
    print("Demo student: student@exam.local / Student@123")
