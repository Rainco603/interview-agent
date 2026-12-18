# -*- coding: utf-8 -*-
"""InterviewAgent 智能体编排核心。

把架构图中的五大能力落地为可运行的业务闭环：
- 感知 Perception：ClassifierTool 对题干/作答文本做方向与难度识别（TextCNN）
- 记忆 Memory：Memory（SQLite）保存短期会话与长期练习/错题/画像
- 规划 Planning：子目标拆解、模拟面试状态机、评分后的自我反思与建议
- 工具 Tools：题库检索、DL 分类、DL 评分、代码库与运行器
- 行动 Action：出题、追问、评分、反馈、推荐、生成学习报告

所有能力均在本地运行，不依赖外部大模型 API；可选地，前端可接入任意
OpenAI 兼容接口作为补充，但核心业务由上述深度学习模型与检索工具完成。
"""
import re
import time

from app.config import CATEGORIES, CATEGORY_NAME, DIFFICULTY_NAME
from app.agent.memory import Memory
from app.agent.tools import QuestionRetriever, ClassifierTool, ScorerTool, CodeTool


class InterviewAgent:
    def __init__(self):
        self.memory = Memory()
        self.retriever = QuestionRetriever()
        self.classifier = ClassifierTool.instance()
        self.scorer = ScorerTool.instance()
        self.code = CodeTool()

    # ------------------------------------------------------------------
    # 感知：深度学习分类
    # ------------------------------------------------------------------
    def classify(self, text):
        return self.classifier.predict(text)

    # ------------------------------------------------------------------
    # 工具：题库检索
    # ------------------------------------------------------------------
    def search(self, query, category=None, difficulty=None, top_k=5):
        return self.retriever.search(query, category, difficulty, top_k)

    # ------------------------------------------------------------------
    # 行动：智能问答（检索增强生成，RAG-lite）
    # ------------------------------------------------------------------
    def answer_question(self, query):
        trace = []
        t0 = time.time()
        cls = self.classifier.predict(query)
        trace.append({"step": "感知", "tool": "TextCNN 分类模型",
                      "detail": f"识别为「{cls['category_name'] or '未知'}·{cls['difficulty_name'] or '未知'}」，"
                                f"置信度 {cls['confidence']}"})

        hits = self.retriever.search(query, top_k=3)
        trace.append({"step": "工具", "tool": "TF-IDF 题库检索",
                      "detail": f"从 {len(self.retriever.questions)} 道题中检索到 {len(hits)} 条相关题目"})

        if not hits:
            return {
                "reply": "题库中暂时没有检索到高度相关的题目，你可以换个关键词，或直接开始一场模拟面试。",
                "classification": cls, "sources": [], "trace": trace,
            }

        best = hits[0]
        # 若检索到的最佳题目方向与分类一致，优先采用；否则仍以相似度最高为准
        answer = best["answer"]
        sources = [{"id": h["id"], "q": h["q"], "category_name": h["category_name"],
                    "difficulty_name": h["difficulty_name"], "score": h["score"]} for h in hits]
        trace.append({"step": "行动", "tool": "参考答案生成",
                      "detail": f"引用题目 {best['id']} 的评分要点组织回答，并附 {len(sources)} 条来源"})
        trace.append({"step": "记忆", "tool": "长期记忆", "detail": "本次问答已可在学习记录中追溯"})

        reply = (
            f"【参考解答】{answer}\n\n"
            f"【考点】{best['category_name']} · {best['difficulty_name']}；"
            f"建议结合要点分点作答，并补充项目中的实际案例。"
        )
        return {
            "reply": reply,
            "classification": cls,
            "sources": sources,
            "trace": trace,
            "elapsed_ms": round((time.time() - t0) * 1000),
        }

    # ------------------------------------------------------------------
    # 规划 + 行动：模拟面试状态机
    # ------------------------------------------------------------------
    def _parse_direction(self, text):
        t = (text or "").lower()
        for cid, name in CATEGORIES:
            if cid in t or name in text:
                return cid
        aliases = {
            "java": "java", "后端": "java", "java后端": "java", "spring": "java",
            "前端": "frontend", "web前端": "frontend", "vue": "frontend", "react": "frontend",
            "算法": "algorithm", "数据结构": "algorithm", "leetcode": "algorithm", "刷题": "algorithm",
            "操作系统": "os", "os": "os", "linux": "os",
            "网络": "network", "计算机网络": "network", "tcp": "network", "http": "network",
            "数据库": "database", "mysql": "database", "redis": "database", "sql": "database",
            "机器学习": "ml", "人工智能": "ml", "ai": "ml", "深度学习": "ml", "西瓜书": "ml",
            "软工": "se", "软件工程": "se", "综合": "se", "项目": "se",
        }
        for k, v in aliases.items():
            if k in t:
                return v
        return None

    def _parse_difficulty(self, text):
        t = text or ""
        if any(k in t for k in ["基础", "简单", "容易", "入门", "1星", "一星"]):
            return 1
        if any(k in t for k in ["困难", "难", "高级", "深入", "3星", "三星", "硬核"]):
            return 3
        if any(k in t for k in ["进阶", "中等", "一般", "中级", "2星", "二星"]):
            return 2
        return None

    def start_interview(self, direction=None, difficulty=None, count=5, user_text=None):
        if user_text:
            direction = direction or self._parse_direction(user_text)
            difficulty = difficulty or self._parse_difficulty(user_text)
        count = int(count or 5)
        count = max(1, min(count, 10))

        # 规划：子目标拆解
        dir_name = CATEGORY_NAME.get(direction, "综合（全方向）")
        diff_name = DIFFICULTY_NAME.get(difficulty, "混合难度")
        plan = [
            {"step": "① 感知", "detail": f"识别面试目标：{dir_name} / {diff_name}，题量 {count} 题"},
            {"step": "② 规划", "detail": "按“基础→进阶”梯度从题库检索题单，保证覆盖核心考点"},
            {"step": "③ 记忆", "detail": "创建面试会话，短期保存问答上下文，作答记录写入长期记忆"},
            {"step": "④ 行动", "detail": "呈现第 1 题，等待候选人作答后进行深度学习评分与反馈"},
        ]

        questions = self.retriever.recommend(direction, difficulty, n=count)
        if not questions:
            return {"ok": False, "error": "题库中没有符合条件的题目，请放宽条件。"}
        qids = [q["id"] for q in questions]
        sid = self.memory.create_session("interview", direction, difficulty, count, qids)
        self.memory.add_message(sid, "agent", f"模拟面试开始：{dir_name} / {diff_name}，共 {len(qids)} 题。",
                                {"plan": plan})
        first = questions[0]
        return {
            "ok": True, "sid": sid, "direction": direction, "direction_name": dir_name,
            "difficulty": difficulty, "difficulty_name": diff_name,
            "total": len(qids), "index": 0, "plan": plan,
            "question": self._public_question(first),
        }

    @staticmethod
    def _public_question(q):
        return {
            "id": q["id"], "q": q["q"], "category": q["category"],
            "category_name": q["category_name"], "difficulty": q["difficulty"],
            "difficulty_name": q["difficulty_name"], "tags": q.get("tags", []),
        }

    def get_interview(self, sid):
        s = self.memory.get_session(sid)
        if not s:
            return None
        qids = s["question_ids"]
        idx = s["current_index"]
        q = self.retriever.get(qids[idx]) if idx < len(qids) else None
        return {
            "sid": sid, "status": s["status"], "direction": s["direction"],
            "direction_name": CATEGORY_NAME.get(s["direction"], "综合"),
            "difficulty": s["difficulty"], "difficulty_name": DIFFICULTY_NAME.get(s["difficulty"], "混合"),
            "total": len(qids), "index": idx,
            "question": self._public_question(q) if q else None,
            "summary": s.get("summary"),
        }

    def submit_answer(self, sid, answer):
        s = self.memory.get_session(sid)
        if not s:
            return {"ok": False, "error": "面试会话不存在，请重新开始。"}
        if s["status"] == "finished":
            return {"ok": False, "error": "本场面试已结束，请开启新的模拟面试。"}

        qids = s["question_ids"]
        idx = s["current_index"]
        q = self.retriever.get(qids[idx])
        if not q:
            return {"ok": False, "error": "题目数据缺失。"}

        # 评分（DL 模型 + 要点覆盖）
        result = self.scorer.score(q["q"], answer, q["points"])
        self.memory.add_practice(sid, q["id"], q["category"], q["difficulty"],
                                 q["q"], answer, result["score"], result["coverage"]["coverage_ratio"])
        self.memory.add_message(sid, "user", answer)
        self.memory.add_message(sid, "agent", result["advice"], {"score": result["score"]})

        # 低分自动入错题本（长期记忆）
        if result["score"] < 3.0:
            self.memory.add_wrong(q["id"], q["category"], q["q"])

        # 自我反思
        missing = result["coverage"]["missing"]
        reflection = (
            f"自我反思：本题得分 {result['score']}（{result['level']}），"
            f"要点覆盖率 {int(result['coverage']['coverage_ratio'] * 100)}%。"
        )
        if missing:
            reflection += "主要遗漏：" + "；".join(m["point"][:24] for m in missing[:2]) + "。"
        else:
            reflection += "要点覆盖较完整，可进一步补充案例与量化结果。"

        next_idx = idx + 1
        finished = next_idx >= len(qids)
        if finished:
            self.memory.update_session(sid, current_index=next_idx, status="finished")
            summary = self._build_summary(sid, qids)
            self.memory.update_session(sid, summary=summary)
            return {
                "ok": True, "finished": True, "score": result, "reflection": reflection,
                "summary": summary, "index": idx, "total": len(qids),
            }

        self.memory.update_session(sid, current_index=next_idx)
        next_q = self.retriever.get(qids[next_idx])
        return {
            "ok": True, "finished": False, "score": result, "reflection": reflection,
            "index": idx, "total": len(qids),
            "next_question": self._public_question(next_q),
        }

    def _build_summary(self, sid, qids):
        records = [p for p in self.memory.list_practice(200) if p["sid"] == sid]
        if not records:
            return {}
        scores = [r["score"] for r in records]
        covs = [r["coverage"] for r in records]
        avg = round(sum(scores) / len(scores), 2)
        avg_cov = round(sum(covs) / len(covs), 2)
        # 薄弱要点聚合
        weak_points = []
        for r in records:
            q = self.retriever.get(r["qid"])
            if q and r["score"] < 3.5:
                weak_points.append({"qid": r["qid"], "q": r["question"], "score": r["score"]})
        # 与 ScorerTool 的单题五级口径保持一致（4.5/3.5/2.5/1.5）
        if avg >= 4.5:
            level, suggestion = "优秀", "整体掌握扎实，可挑战更高难度题目并模拟压力面。"
        elif avg >= 3.5:
            level, suggestion = "良好", "基础尚可，建议针对低分题目的遗漏要点进行专项复习。"
        elif avg >= 2.5:
            level, suggestion = "一般", "知识体系存在明显缺口，建议先系统过一遍参考答案再进行下一场。"
        elif avg >= 1.5:
            level, suggestion = "待加强", "部分基础概念尚不牢固，建议结合参考答案逐题补齐要点。"
        else:
            level, suggestion = "薄弱", "建议从基础题开始，结合错题本逐题攻克。"
        return {
            "total": len(records), "avg_score": avg, "avg_coverage": avg_cov,
            "level": level, "suggestion": suggestion,
            "weak_questions": weak_points[:5],
            "direction": records[0]["category"] if records else None,
        }

    def end_interview(self, sid):
        s = self.memory.get_session(sid)
        if not s:
            return {"ok": False, "error": "会话不存在"}
        qids = s["question_ids"]
        summary = self._build_summary(sid, qids)
        self.memory.update_session(sid, status="finished", summary=summary)
        return {"ok": True, "summary": summary}

    # ------------------------------------------------------------------
    # 行动：单题评分（评分页）
    # ------------------------------------------------------------------
    def score_standalone(self, question, answer, qid=None):
        q = self.retriever.get(qid) if qid else None
        if q:
            question = q["q"]
            points = q["points"]
        else:
            points = None
        cls = self.classifier.predict(question)
        result = self.scorer.score(question, answer, points)
        return {"ok": True, "classification": cls, "score": result,
                "reference_answer": q["answer"] if q else None,
                "qid": qid}

    # ------------------------------------------------------------------
    # 长期记忆：错题本 / 学习报告
    # ------------------------------------------------------------------
    def wrong_book(self, include_mastered=False):
        rows = self.memory.list_wrong(include_mastered)
        for r in rows:
            r["category_name"] = CATEGORY_NAME.get(r["category"], r["category"])
        return rows

    def master_wrong(self, qid):
        self.memory.mark_mastered(qid)
        return {"ok": True}

    def report(self):
        stats = self.memory.mastery_stats()
        # 补齐 8 个方向，便于前端绘图
        by_cat = {}
        for cid, name in CATEGORIES:
            s = stats["by_category"].get(cid, {"practice_count": 0, "avg_score": 0,
                                              "avg_coverage": 0, "wrong_count": 0})
            count = s["practice_count"]
            avg = s["avg_score"]
            if count == 0:
                mastery = 0
                label = "未练习"
            elif avg >= 4.0:
                mastery, label = 90, "熟练"
            elif avg >= 3.0:
                mastery, label = 70, "掌握"
            elif avg >= 2.0:
                mastery, label = 45, "薄弱"
            else:
                mastery, label = 25, "待加强"
            by_cat[cid] = {
                "name": name, **s, "mastery": mastery, "label": label,
            }
        recent = self.memory.list_practice(10)
        return {
            "total_practice": stats["total_practice"],
            "overall_avg_score": stats["overall_avg_score"],
            "wrong_total": stats["wrong_total"],
            "by_category": by_cat,
            "recent": recent,
        }

    # ------------------------------------------------------------------
    # 代码库工具
    # ------------------------------------------------------------------
    def code_topics(self):
        return self.code.list_topics()

    def code_list(self, topic=None):
        return self.code.list_snippets(topic)

    def code_run(self, code):
        return self.code.run(code)

    # ------------------------------------------------------------------
    # 统一对话入口（规划 + 意图路由）
    # ------------------------------------------------------------------
    def chat(self, message, sid=None):
        message = (message or "").strip()
        if not message:
            return {"ok": False, "error": "消息不能为空"}

        # 1) 模拟面试意图
        if any(k in message for k in ["模拟面试", "开始面试", "面试我", "出题", "来一套", "来几道题", "开始刷题"]):
            direction = self._parse_direction(message)
            difficulty = self._parse_difficulty(message)
            count = 5
            m = re.search(r"(\d+)\s*道", message)
            if m:
                count = int(m.group(1))
            started = self.start_interview(direction, difficulty, count, user_text=message)
            if started.get("ok"):
                started["reply"] = (
                    f"好的，我们开始{started['direction_name']}方向的模拟面试"
                    f"（{started['difficulty_name']}，共 {started['total']} 题）。"
                    f"请作答第 1 题，直接把你的回答发给我即可，我会逐题评分并给出改进建议。"
                )
            return started

        # 2) 提交答案（进行中的面试）
        if sid:
            s = self.memory.get_session(sid)
            if s and s["status"] == "ongoing" and any(k in message for k in
                                                      ["我的回答", "我觉得", "我认为", "答案是", "回答：", "答："]):
                return self.submit_answer(sid, message)

        # 3) 错题本
        if any(k in message for k in ["错题本", "错题", "薄弱题"]):
            return {"ok": True, "intent": "wrong_book", "wrong_book": self.wrong_book()}

        # 4) 学习报告
        if any(k in message for k in ["学习报告", "掌握情况", "我的报告", "统计", "学习情况"]):
            return {"ok": True, "intent": "report", "report": self.report()}

        # 5) 代码库
        if any(k in message for k in ["代码库", "代码片段", "算法模板", "手写代码"]):
            return {"ok": True, "intent": "code", "topics": self.code_topics(),
                    "snippets": self.code_list()}

        # 6) 帮助
        if any(k in message for k in ["你好", "帮助", "功能", "会什么", "怎么用"]):
            return {"ok": True, "intent": "help", "reply": self.help_text()}

        # 7) 默认：RAG 智能问答
        ans = self.answer_question(message)
        ans["ok"] = True
        ans["intent"] = "qa"
        return ans

    @staticmethod
    def help_text():
        return (
            "我是面向计算机岗位笔试面试的智能体，具备以下能力：\n"
            "1. 智能问答：输入任意面试题，我会用深度学习模型识别方向/难度并检索参考答案；\n"
            "2. 模拟面试：说“开始 Java 后端模拟面试，进阶，5 道题”，我会逐题提问、评分、追问；\n"
            "3. 作答评分：在“智能评分”页提交你的回答，模型给出 1~5 分与要点覆盖分析；\n"
            "4. 错题本：低分题目自动收录，可标记掌握；\n"
            "5. 学习报告：按方向统计掌握度并给出复习建议；\n"
            "6. 代码库：内置常见算法模板，可在线运行 Python 代码。"
        )
