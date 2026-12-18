# -*- coding: utf-8 -*-
"""长期记忆模块（SQLite）。

对应智能体架构中的“记忆”层：
- 短期记忆：面试会话 sessions + 会话消息 messages（当前对话上下文）
- 长期记忆：练习记录 practice、错题本 wrong_book、用户画像 profile
所有数据保存在 app/data/interview_agent.db，重启不丢失。
"""
import json
import sqlite3
import threading
import time

from app.config import DB_PATH


class Memory:
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path
        self._lock = threading.RLock()
        self._init_db()

    def _conn(self):
        conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._lock, self._conn() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    sid TEXT PRIMARY KEY,
                    mode TEXT DEFAULT 'interview',
                    direction TEXT,
                    difficulty INTEGER,
                    count INTEGER,
                    question_ids TEXT,
                    current_index INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'ongoing',
                    summary TEXT,
                    created_at REAL,
                    updated_at REAL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sid TEXT,
                    role TEXT,
                    content TEXT,
                    meta TEXT,
                    ts REAL
                );
                CREATE TABLE IF NOT EXISTS practice (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sid TEXT,
                    qid TEXT,
                    category TEXT,
                    difficulty INTEGER,
                    question TEXT,
                    answer TEXT,
                    score REAL,
                    coverage REAL,
                    ts REAL
                );
                CREATE TABLE IF NOT EXISTS wrong_book (
                    qid TEXT PRIMARY KEY,
                    category TEXT,
                    question TEXT,
                    wrong_count INTEGER DEFAULT 1,
                    last_wrong_at REAL,
                    mastered INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS profile (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
                """
            )

    # ---------------- 会话（短期记忆） ----------------
    def create_session(self, mode, direction, difficulty, count, question_ids):
        sid = f"s{int(time.time() * 1000)}"
        now = time.time()
        with self._lock, self._conn() as c:
            c.execute(
                "INSERT INTO sessions(sid,mode,direction,difficulty,count,question_ids,"
                "current_index,status,created_at,updated_at) VALUES(?,?,?,?,?, ?,0,'ongoing',?,?)",
                (sid, mode, direction, difficulty, count, json.dumps(question_ids, ensure_ascii=False), now, now),
            )
        return sid

    def get_session(self, sid):
        with self._lock, self._conn() as c:
            row = c.execute("SELECT * FROM sessions WHERE sid=?", (sid,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["question_ids"] = json.loads(d["question_ids"] or "[]")
        if d.get("summary"):
            d["summary"] = json.loads(d["summary"])
        return d

    def update_session(self, sid, **fields):
        if not fields:
            return
        fields["updated_at"] = time.time()
        if "question_ids" in fields and not isinstance(fields["question_ids"], str):
            fields["question_ids"] = json.dumps(fields["question_ids"], ensure_ascii=False)
        if "summary" in fields and not isinstance(fields["summary"], str):
            fields["summary"] = json.dumps(fields["summary"], ensure_ascii=False)
        keys = ", ".join(f"{k}=?" for k in fields)
        vals = list(fields.values()) + [sid]
        with self._lock, self._conn() as c:
            c.execute(f"UPDATE sessions SET {keys} WHERE sid=?", vals)

    def add_message(self, sid, role, content, meta=None):
        with self._lock, self._conn() as c:
            cur = c.execute(
                "INSERT INTO messages(sid,role,content,meta,ts) VALUES(?,?,?,?,?)",
                (sid, role, content, json.dumps(meta, ensure_ascii=False) if meta else None, time.time()),
            )
            return cur.lastrowid

    def get_messages(self, sid, limit=50):
        with self._lock, self._conn() as c:
            rows = c.execute(
                "SELECT role,content,meta,ts FROM messages WHERE sid=? ORDER BY id DESC LIMIT ?",
                (sid, limit),
            ).fetchall()
        out = []
        for r in reversed(rows):
            d = dict(r)
            if d["meta"]:
                d["meta"] = json.loads(d["meta"])
            out.append(d)
        return out

    # ---------------- 练习记录（长期记忆） ----------------
    def add_practice(self, sid, qid, category, difficulty, question, answer, score, coverage):
        with self._lock, self._conn() as c:
            cur = c.execute(
                "INSERT INTO practice(sid,qid,category,difficulty,question,answer,score,coverage,ts)"
                " VALUES(?,?,?,?,?,?,?,?,?)",
                (sid, qid, category, difficulty, question, answer, score, coverage, time.time()),
            )
            return cur.lastrowid

    def list_practice(self, limit=100):
        with self._lock, self._conn() as c:
            rows = c.execute(
                "SELECT * FROM practice ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    # ---------------- 错题本（长期记忆） ----------------
    def add_wrong(self, qid, category, question):
        now = time.time()
        with self._lock, self._conn() as c:
            c.execute(
                "INSERT INTO wrong_book(qid,category,question,wrong_count,last_wrong_at,mastered)"
                " VALUES(?,?,?,1,?,0) "
                "ON CONFLICT(qid) DO UPDATE SET wrong_count=wrong_count+1,"
                "last_wrong_at=excluded.last_wrong_at, mastered=0",
                (qid, category, question, now),
            )

    def list_wrong(self, include_mastered=False):
        sql = "SELECT * FROM wrong_book"
        if not include_mastered:
            sql += " WHERE mastered=0"
        sql += " ORDER BY last_wrong_at DESC"
        with self._lock, self._conn() as c:
            rows = c.execute(sql).fetchall()
        return [dict(r) for r in rows]

    def mark_mastered(self, qid):
        with self._lock, self._conn() as c:
            c.execute("UPDATE wrong_book SET mastered=1 WHERE qid=?", (qid,))

    # ---------------- 学习画像 / 统计 ----------------
    def mastery_stats(self):
        """按方向汇总练习次数、平均分、覆盖率、错题数。"""
        with self._lock, self._conn() as c:
            rows = c.execute(
                "SELECT category, COUNT(*) n, AVG(score) avg_score, AVG(coverage) avg_cov "
                "FROM practice GROUP BY category"
            ).fetchall()
            wrong_rows = c.execute(
                "SELECT category, COUNT(*) n FROM wrong_book WHERE mastered=0 GROUP BY category"
            ).fetchall()
            total = c.execute("SELECT COUNT(*) n, AVG(score) avg_score FROM practice").fetchone()
        wrong_map = {r["category"]: r["n"] for r in wrong_rows}
        stats = {}
        for r in rows:
            stats[r["category"]] = {
                "practice_count": r["n"],
                "avg_score": round(r["avg_score"], 2) if r["avg_score"] is not None else 0,
                "avg_coverage": round(r["avg_cov"], 2) if r["avg_cov"] is not None else 0,
                "wrong_count": wrong_map.get(r["category"], 0),
            }
        return {
            "by_category": stats,
            "total_practice": total["n"],
            "overall_avg_score": round(total["avg_score"], 2) if total["avg_score"] is not None else 0,
            "wrong_total": sum(wrong_map.values()),
        }

    def save_profile(self, key, value):
        with self._lock, self._conn() as c:
            c.execute(
                "INSERT INTO profile(key,value) VALUES(?,?) ON CONFLICT(key) "
                "DO UPDATE SET value=excluded.value",
                (key, json.dumps(value, ensure_ascii=False)),
            )

    def get_profile(self, key, default=None):
        with self._lock, self._conn() as c:
            row = c.execute("SELECT value FROM profile WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        return json.loads(row["value"])
