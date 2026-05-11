# Author: 胡凡  date: 2026/5/7
import sqlite3

conn = sqlite3.connect(r"d:\codex\medical_teaching_agent_v1\data\teaching_agent.db")
cur = conn.cursor()

for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'"):
    print(row)

for row in cur.execute("SELECT * FROM students"):
    print(row)

conn.close()
