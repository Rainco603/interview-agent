# -*- coding: utf-8 -*-
"""Flask Web 服务：把 InterviewAgent 的能力暴露为 REST API，并托管前端页面。

启动：python run.py  （默认 http://127.0.0.1:5000）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, request, jsonify, render_template, send_from_directory  # noqa: E402

from app.config import (CATEGORIES, QUESTION_TYPES, DIFFICULTIES,  # noqa: E402
                        CATEGORY_NAME, QUESTION_TYPE_NAME, DIFFICULTY_NAME,
                        STATIC_DIR, TEMPLATE_DIR, DATA_DIR)
from app.agent.core import InterviewAgent  # noqa: E402
from app.data_loader import load_questions, load_snippets  # noqa: E402

app = Flask(__name__, template_folder=TEMPLATE_DIR, static_folder=STATIC_DIR)
app.config["JSON_AS_ASCII"] = False
app.json.ensure_ascii = False

# 全局智能体单例（首次初始化时加载深度学习模型）
agent = InterviewAgent()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health")
def health():
    return jsonify({
        "ok": True,
        "classifier_available": agent.classifier.available,
        "scorer_available": agent.scorer.available,
        "question_count": len(agent.retriever.questions),
    })


@app.route("/api/meta")
def meta():
    return jsonify({
        "categories": [{"id": c, "name": n} for c, n in CATEGORIES],
        "question_types": [{"id": t, "name": n} for t, n in QUESTION_TYPES],
        "difficulties": [{"id": d, "name": n} for d, n in DIFFICULTIES],
        "category_name": CATEGORY_NAME,
        "qtype_name": QUESTION_TYPE_NAME,
        "difficulty_name": DIFFICULTY_NAME,
    })


# ---------------- 题库检索 ----------------
@app.route("/api/questions")
def list_questions():
    category = request.args.get("category") or None
    difficulty = request.args.get("difficulty", type=int)
    q = request.args.get("q") or None
    top_k = request.args.get("top_k", default=20, type=int)
    if q:
        rows = agent.search(q, category=category, difficulty=difficulty, top_k=top_k)
        return jsonify({"ok": True, "mode": "search", "items": rows})
    # 无关键词：按条件列出（最多 200 条）
    qs = agent.retriever.questions
    if category:
        qs = [x for x in qs if x["category"] == category]
    if difficulty:
        qs = [x for x in qs if x["difficulty"] == difficulty]
    qs = qs[:200]
    items = [{k: x[k] for k in ("id", "category", "category_name", "difficulty",
                                "difficulty_name", "q", "tags")} for x in qs]
    return jsonify({"ok": True, "mode": "list", "items": items, "total": len(qs)})


@app.route("/api/questions/<qid>")
def get_question(qid):
    q = agent.retriever.get(qid)
    if not q:
        return jsonify({"ok": False, "error": "题目不存在"}), 404
    return jsonify({"ok": True, "item": q})


# ---------------- 深度学习分类 ----------------
@app.route("/api/classify", methods=["POST"])
def classify():
    data = request.get_json(force=True)
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "请输入题目文本"}), 400
    return jsonify({"ok": True, "result": agent.classify(text)})


# ---------------- 作答评分 ----------------
@app.route("/api/score", methods=["POST"])
def score():
    data = request.get_json(force=True)
    question = (data.get("question") or "").strip()
    answer = (data.get("answer") or "").strip()
    qid = data.get("qid")
    if not question and not qid:
        return jsonify({"ok": False, "error": "请提供题目或题目ID"}), 400
    if not answer:
        return jsonify({"ok": False, "error": "请输入你的作答"}), 400
    return jsonify(agent.score_standalone(question, answer, qid))


# ---------------- 模拟面试 ----------------
@app.route("/api/interview/start", methods=["POST"])
def interview_start():
    data = request.get_json(force=True)
    return jsonify(agent.start_interview(
        direction=data.get("direction"),
        difficulty=data.get("difficulty"),
        count=data.get("count", 5),
        user_text=data.get("text"),
    ))


@app.route("/api/interview/<sid>")
def interview_get(sid):
    s = agent.get_interview(sid)
    if not s:
        return jsonify({"ok": False, "error": "会话不存在"}), 404
    return jsonify({"ok": True, "session": s})


@app.route("/api/interview/<sid>/answer", methods=["POST"])
def interview_answer(sid):
    data = request.get_json(force=True)
    answer = (data.get("answer") or "").strip()
    if not answer:
        return jsonify({"ok": False, "error": "请输入作答内容"}), 400
    return jsonify(agent.submit_answer(sid, answer))


@app.route("/api/interview/<sid>/end", methods=["POST"])
def interview_end(sid):
    return jsonify(agent.end_interview(sid))


# ---------------- 错题本 / 报告 ----------------
@app.route("/api/wrongbook")
def wrongbook():
    include = request.args.get("include_mastered", "0") == "1"
    return jsonify({"ok": True, "items": agent.wrong_book(include)})


@app.route("/api/wrongbook/<qid>/master", methods=["POST"])
def wrong_master(qid):
    return jsonify(agent.master_wrong(qid))


@app.route("/api/report")
def report():
    return jsonify({"ok": True, "report": agent.report()})


# ---------------- 代码库 ----------------
@app.route("/api/code/topics")
def code_topics():
    return jsonify({"ok": True, "topics": agent.code_topics()})


@app.route("/api/code/list")
def code_list():
    topic = request.args.get("topic")
    return jsonify({"ok": True, "items": agent.code_list(topic)})


@app.route("/api/code/run", methods=["POST"])
def code_run():
    if os.environ.get("PUBLIC_DEPLOY") == "1":
        return jsonify({"ok": True, "result": {
            "ok": False, "stdout": "",
            "stderr": "公网演示模式已关闭在线代码执行，请下载项目后在本地运行完整版。",
        }})
    data = request.get_json(force=True)
    code = data.get("code") or ""
    return jsonify({"ok": True, "result": agent.code_run(code)})


# ---------------- 统一对话 ----------------
@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True)
    message = data.get("message") or ""
    sid = data.get("sid")
    return jsonify(agent.chat(message, sid))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
