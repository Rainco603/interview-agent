# -*- coding: utf-8 -*-
"""智能体工具层（对应架构图“工具”层）。

包含：
- QuestionRetriever：题库检索（TF-IDF 字符 n-gram 余弦相似度 + 条件过滤）
- ClassifierTool：深度学习题目分类模型（TextCNN 多任务）+ 领域词典兜底
- ScorerTool：深度学习作答评分模型（TextCNN 回归）+ 评分要点覆盖分析
- CodeTool：代码片段库与受限 Python 运行器（代码库工具）
"""
import os
import re
import sys
import json
import tempfile
import subprocess
import threading

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.config import (MODEL_DIR, CATEGORIES, CATEGORY_NAME, DIFFICULTY_NAME,
                        QUESTION_TYPES, QUESTION_TYPE_NAME)
from app.data_loader import load_questions, load_snippets
from app.ml.vocab import CharVocab
from app.ml.model import MultiTaskTextCNN, AnswerScorer
from app.ml.synth import TERMS
from app.ml.qtype import infer_qtype
from app.ml.hybrid import lexicon_scores, fuse_category

import torch  # noqa: E402

# ----------------------------------------------------------------------
# 1. 题库检索工具
# ----------------------------------------------------------------------
class QuestionRetriever:
    def __init__(self):
        self.questions = load_questions()
        self.by_id = {q["id"]: q for q in self.questions}
        # 检索文本 = 题干 + 参考答案要点 + 标签
        self._docs = [
            q["q"] + " " + " ".join(q.get("points", [])) + " " + " ".join(q.get("tags", []))
            for q in self.questions
        ]
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), max_features=12000)
        self.tfidf = self.vectorizer.fit_transform(self._docs)

    def search(self, query, category=None, difficulty=None, top_k=5):
        """按相似度检索题目，可按方向/难度过滤。"""
        qv = self.vectorizer.transform([query])
        sims = cosine_similarity(qv, self.tfidf)[0]
        candidates = []
        for i, q in enumerate(self.questions):
            if category and q["category"] != category:
                continue
            if difficulty and q["difficulty"] != difficulty:
                continue
            candidates.append((float(sims[i]), q))
        candidates.sort(key=lambda x: x[0], reverse=True)
        return [
            {"score": round(s, 4), **{k: q[k] for k in
                                      ("id", "category", "category_name", "difficulty",
                                       "difficulty_name", "q", "points", "answer", "tags")}}
            for s, q in candidates[:top_k]
        ]

    def recommend(self, category=None, difficulty=None, n=5, exclude_ids=None):
        """按方向/难度随机抽题（模拟面试出题），不足时放宽难度。"""
        exclude_ids = exclude_ids or set()
        pool = [q for q in self.questions if q["id"] not in exclude_ids]
        if category:
            pool = [q for q in pool if q["category"] == category]
        if difficulty:
            exact = [q for q in pool if q["difficulty"] == difficulty]
            if len(exact) >= n:
                pool = exact
            else:
                # 难度不足时补充相邻难度
                rest = [q for q in pool if q["difficulty"] != difficulty]
                pool = exact + rest
        import random
        random.Random().shuffle(pool)
        return pool[:n]

    def get(self, qid):
        return self.by_id.get(qid)


# ----------------------------------------------------------------------
# 2. 深度学习题目分类工具（TextCNN 多任务）
# ----------------------------------------------------------------------
class ClassifierTool:
    _instance = None
    _lock = threading.Lock()

    # 难度规则估算用的高难度线索词（仅用于未知题目的辅助展示，非 DL 输出）
    HARD_MARKERS = ["源码", "底层", "优化", "调优", "排查", "高并发", "高可用", "分布式",
                    "架构", "设计", "原理", "机制", "演进", "故障", "瓶颈", "一致性", "协议"]
    EASY_MARKERS = ["什么是", "是什么", "定义", "特点", "有哪些", "简述", "基本概念", "作用"]

    def __init__(self):
        self.model = None
        self.vocab = None
        self.cat2idx = None
        self.type2idx = None
        self._load()

    @classmethod
    def instance(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _load(self):
        ckpt_path = os.path.join(MODEL_DIR, "classifier.pt")
        vocab_path = os.path.join(MODEL_DIR, "vocab.json")
        if not os.path.exists(ckpt_path):
            self.available = False
            return
        ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
        self.vocab = CharVocab.load(vocab_path)
        self.cat2idx = ckpt["cat2idx"]
        self.type2idx = ckpt.get("type2idx", {t: i for i, (t, _) in enumerate(QUESTION_TYPES)})
        self.idx2cat = {i: c for c, i in self.cat2idx.items()}
        self.idx2type = {i: t for t, i in self.type2idx.items()}
        self.model = MultiTaskTextCNN(
            vocab_size=ckpt["vocab_size"],
            num_categories=len(self.cat2idx),
            num_types=len(self.type2idx),
            embed_dim=ckpt.get("embed_dim", 128),
            num_filters=ckpt.get("num_filters", 256),
            dropout=ckpt.get("dropout", 0.5),
        )
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()
        self.max_len = ckpt.get("max_len", 80)
        self.available = True

    def _lexicon_predict(self, text):
        """领域词典加权命中统计（委托 app.ml.hybrid，保证训练/线上一致）。"""
        scores, hits, best = lexicon_scores(text)
        return best, hits.get(best, []) if best else [], scores

    def estimate_difficulty(self, text, qtype=None):
        """规则估算难度（1/2/3），仅用于未知题目辅助展示。"""
        t = text or ""
        score = 0
        for k in self.HARD_MARKERS:
            if k in t:
                score += 1
        for k in self.EASY_MARKERS:
            if k in t:
                score -= 1
        if len(t) > 45:
            score += 1
        if qtype in ("design", "troubleshoot", "coding"):
            score += 1
        if score >= 2:
            return 3
        if score <= -1:
            return 1
        return 2

    # 题型混合决策阈值：DL 置信度高于该值时采用 DL，否则回退到确定性规则
    QTYPE_CONF_THR = 0.55

    def predict(self, text):
        """返回方向/题型预测、置信度、概率分布、词典命中与规则难度估算。

        混合感知策略：
        - 方向：TextCNN 概率与加权领域词典融合（fuse_category），强词典线索可校正；
        - 题型：TextCNN 高置信时采用 DL，低置信时回退到与标注口径一致的规则推断，
          并同时返回 dl_qtype / rule_qtype 以便解释。
        """
        lex_scores, lex_hits_map, lex_cat = lexicon_scores(text)
        lex_hits = lex_hits_map.get(lex_cat, []) if lex_cat else []
        rule_qtype = infer_qtype(text)
        diff = self.estimate_difficulty(text, rule_qtype)
        result = {
            "text": text,
            "category": None, "category_name": None,
            "qtype": rule_qtype, "qtype_name": QUESTION_TYPE_NAME.get(rule_qtype, rule_qtype),
            "dl_qtype": None, "rule_qtype": rule_qtype,
            "qtype_source": "规则",
            "difficulty": diff,
            "difficulty_name": DIFFICULTY_NAME[diff],
            "confidence": 0.0, "category_probs": {}, "qtype_probs": {},
            "lexicon_category": lex_cat,
            "lexicon_hits": lex_hits,
            "category_source": "规则",
            "source": "规则",
        }
        if not self.available:
            if lex_cat:
                result.update(category=lex_cat, category_name=CATEGORY_NAME[lex_cat],
                              category_source="词典兜底", source="词典兜底")
            return result

        ids = torch.tensor([self.vocab.encode(text, self.max_len)], dtype=torch.long)
        with torch.no_grad():
            logits_c, logits_t = self.model(ids)
            pc = torch.softmax(logits_c, dim=1)[0].numpy()
            pt = torch.softmax(logits_t, dim=1)[0].numpy()
        ci = int(pc.argmax())
        ti = int(pt.argmax())
        dl_cat = self.idx2cat[ci]
        dl_qtype = self.idx2type[ti]
        cat_conf = float(pc[ci])
        type_conf = float(pt[ti])

        # 方向：DL 概率 + 加权词典融合
        cat_probs = {self.idx2cat[i]: float(pc[i]) for i in range(len(self.idx2cat))}
        cat, cat_source, _, _ = fuse_category(cat_probs, text)

        # 题型混合决策
        if type_conf >= self.QTYPE_CONF_THR:
            qtype = dl_qtype
            qtype_source = "TextCNN" if dl_qtype == rule_qtype else "TextCNN"
        else:
            qtype = rule_qtype
            qtype_source = "规则兜底(DL低置信)"

        result.update(
            category=cat,
            category_name=CATEGORY_NAME[cat],
            qtype=qtype,
            qtype_name=QUESTION_TYPE_NAME[qtype],
            dl_qtype=dl_qtype,
            dl_qtype_name=QUESTION_TYPE_NAME[dl_qtype],
            qtype_source=qtype_source,
            category_source=cat_source,
            confidence=round(cat_conf, 4),
            qtype_confidence=round(type_conf, 4),
            category_probs={CATEGORY_NAME[c]: round(float(pc[i]), 4)
                            for i, c in self.idx2cat.items()},
            qtype_probs={QUESTION_TYPE_NAME[t]: round(float(pt[i]), 4)
                         for i, t in self.idx2type.items()},
        )
        # 综合来源标签（供前端展示）
        if cat_source == "TextCNN+词典校正" or qtype_source.startswith("规则"):
            result["source"] = "TextCNN+混合校正"
        elif cat_source == "TextCNN+词典一致":
            result["source"] = "TextCNN+词典一致"
        else:
            result["source"] = "TextCNN"
        return result


# ----------------------------------------------------------------------
# 3. 深度学习作答评分工具（TextCNN 回归 + 要点覆盖分析）
# ----------------------------------------------------------------------
class ScorerTool:
    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        self.model = None
        self.vocab = None
        self._load()

    @classmethod
    def instance(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    def _load(self):
        ckpt_path = os.path.join(MODEL_DIR, "scorer.pt")
        vocab_path = os.path.join(MODEL_DIR, "vocab.json")
        if not os.path.exists(ckpt_path):
            self.available = False
            return
        ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
        self.vocab = CharVocab.load(vocab_path)
        self.model = AnswerScorer(
            vocab_size=ckpt["vocab_size"],
            embed_dim=ckpt.get("embed_dim", 128),
            num_filters=ckpt.get("num_filters", 256),
            dropout=ckpt.get("dropout", 0.5),
        )
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()
        self.max_len = ckpt.get("max_len", 256)
        self.available = True

    @staticmethod
    def _bigrams(s):
        s = re.sub(r"[，。；、：:；\s\?？!！“”\"'（）()]", "", s)
        return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) >= 2 else {s}

    def coverage_analysis(self, points, answer):
        """基于字符二元组召回率，判断每个评分要点是否被覆盖。"""
        ans_bg = self._bigrams(answer)
        covered, missing = [], []
        for p in points:
            p_bg = self._bigrams(p)
            if not p_bg:
                continue
            recall = len(p_bg & ans_bg) / len(p_bg)
            # 要点较短时补充单字命中率
            chars = set(re.sub(r"[，。；、：:；\s\?？!！“”\"'（）()]", "", p))
            char_hit = len(chars & set(answer)) / max(1, len(chars))
            is_cov = recall >= 0.40 or char_hit >= 0.85
            (covered if is_cov else missing).append({"point": p, "recall": round(recall, 2)})
        total = len(covered) + len(missing)
        ratio = round(len(covered) / total, 3) if total else 0.0
        return {"covered": covered, "missing": missing, "coverage_ratio": ratio}

    def score(self, question, answer, points=None):
        """返回模型评分、要点覆盖、反馈建议。"""
        answer = (answer or "").strip()
        # 空答案直接 1 分
        if not answer:
            model_score = 1.0
        elif not self.available:
            model_score = 3.0
        else:
            text = question.rstrip("？?。") + "。" + answer
            ids = torch.tensor([self.vocab.encode(text, self.max_len)], dtype=torch.long)
            with torch.no_grad():
                pred = self.model(ids).item()
            model_score = float(np.clip(pred, 1.0, 5.0))

        cov = self.coverage_analysis(points or [], answer) if points else {
            "covered": [], "missing": [], "coverage_ratio": 0.0}

        # 综合分：模型分与要点覆盖率加权（覆盖率作为可解释校准）
        coverage_score = cov["coverage_ratio"] * 5.0
        final = round(0.7 * model_score + 0.3 * coverage_score, 1) if points else round(model_score, 1)
        final = float(np.clip(final, 1.0, 5.0))

        if final >= 4.5:
            level = "优秀"
            advice = "回答完整、要点齐全，可进一步补充实际项目案例或量化结果。"
        elif final >= 3.5:
            level = "良好"
            advice = "整体方向正确，建议补全遗漏要点并按“总-分-总”结构组织语言。"
        elif final >= 2.5:
            level = "一般"
            advice = "只覆盖了部分要点，建议先列出答题框架，再逐条展开关键概念与原理。"
        elif final >= 1.5:
            level = "待加强"
            advice = "回答过于简略或偏离要点，建议对照参考答案要点系统复习该知识点。"
        else:
            level = "薄弱"
            advice = "几乎没有有效作答，建议先学习该题的参考答案与相关基础概念。"

        if cov["missing"]:
            advice += " 遗漏要点：" + "；".join(m["point"][:28] for m in cov["missing"][:3]) + "。"

        return {
            "model_score": round(model_score, 2),
            "coverage_score": round(coverage_score, 2),
            "score": final,
            "level": level,
            "advice": advice,
            "coverage": cov,
        }


# ----------------------------------------------------------------------
# 4. 代码库工具
# ----------------------------------------------------------------------
class CodeTool:
    def __init__(self):
        self.snippets = load_snippets()

    def list_topics(self):
        topics = {}
        for s in self.snippets:
            topics.setdefault(s["topic"], []).append({"id": s["id"], "title": s["title"]})
        return topics

    def list_snippets(self, topic=None):
        if topic:
            return [s for s in self.snippets if s["topic"] == topic]
        return self.snippets

    def get(self, sid):
        for s in self.snippets:
            if s["id"] == sid:
                return s
        return None

    BLOCKED = ["os.system", "subprocess", "shutil.rmtree", "socket", "urllib",
               "requests.", "eval(", "exec(", "__import__", "ctypes", "pickle.loads",
               "rmtree", "format("]

    def run(self, code, timeout=5):
        """在临时目录中运行 Python 代码（教学演示用，带超时与危险调用拦截）。"""
        code = code or ""
        for bad in self.BLOCKED:
            if bad in code:
                return {"ok": False, "stdout": "", "stderr": f"为安全起见，已拦截危险调用：{bad}"}
        with tempfile.TemporaryDirectory(prefix="ia_code_") as d:
            path = os.path.join(d, "main.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write(code)
            try:
                proc = subprocess.run(
                    [sys.executable, path], capture_output=True, text=True,
                    timeout=timeout, cwd=d, encoding="utf-8", errors="replace",
                )
                return {"ok": proc.returncode == 0, "stdout": proc.stdout[-4000:],
                        "stderr": proc.stderr[-2000:]}
            except subprocess.TimeoutExpired:
                return {"ok": False, "stdout": "", "stderr": f"运行超过 {timeout} 秒，已终止（可能存在死循环）。"}
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "stdout": "", "stderr": f"运行异常：{e}"}
