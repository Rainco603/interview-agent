# -*- coding: utf-8 -*-
"""题库 / 代码片段加载器：统一读取 app/data 下的 JSON 数据。"""
import glob
import json
import os

from app.config import BANK_DIR, CATEGORY_NAME, DIFFICULTY_NAME, DATA_DIR


def load_questions():
    """加载全部面试题，返回题目字典列表。

    每题字段：id, category, category_name, difficulty, difficulty_name,
              q, points(list), answer(由要点拼接), tags(list)
    """
    questions = []
    for fp in sorted(glob.glob(os.path.join(BANK_DIR, "*.json"))):
        with open(fp, "r", encoding="utf-8") as f:
            data = json.load(f)
        cat = data["category"]
        for q in data["questions"]:
            q = dict(q)
            q["category"] = cat
            q["category_name"] = CATEGORY_NAME.get(cat, cat)
            q["difficulty_name"] = DIFFICULTY_NAME.get(q["difficulty"], str(q["difficulty"]))
            # 参考答案由评分要点拼接而成，保证与评分模型使用的要点一致
            q["answer"] = "；".join(q.get("points", [])) + "。"
            q.setdefault("tags", [])
            questions.append(q)
    return questions


def load_question_map():
    return {q["id"]: q for q in load_questions()}


def load_snippets():
    fp = os.path.join(DATA_DIR, "code_snippets.json")
    with open(fp, "r", encoding="utf-8") as f:
        return json.load(f)["snippets"]


def load_jsonl(path):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
