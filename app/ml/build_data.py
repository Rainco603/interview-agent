# -*- coding: utf-8 -*-
"""构建深度学习训练数据集。

产出（app/data/ 下）：
- classifier_{train,val,test}.jsonl：题目方向(8类)+题型(7类)多任务分类数据
  训练集 = 人工题库训练部分(增强) + 领域术语模板合成数据
  测试集 = 人工题库留出部分(增强) + 合成测试集
- classifier_test_curated.jsonl：24 道人工留出原题（干净文本，主评估口径）
- classifier_test_curated_aug.jsonl：上述原题的 3 倍增强版（稳健性评估）
- scorer_{train,val,test}.jsonl：“题目+作答 -> 1~5 分”评分回归数据
- dataset_stats.json：数据集统计信息

设计说明：
1. 人工题库为真实高频面试题（app/data/bank/*.json，共 192 题），按题目分层划分。
2. 分类训练数据通过“同义替换/前后缀/轻噪声”增强，并使用 app/ml/synth.py
   的领域术语库+句式模板合成扩充，解决小样本下术语覆盖不足的问题。
3. 评分数据依据“评分细则（rubric）”由参考答案要点构造不同完整度的作答：
   5 分要点完整；4 分缺个别要点；3 分约覆盖一半；2 分仅少量要点且表述模糊；
   1 分答非所问/不会/空白。属于“基于规则的仿真作答数据”。
4. 划分以“题目”为单位（同一题的增强/变体不会跨集合），防止数据泄漏。
"""
import json
import os
import random
import zlib
from collections import Counter, defaultdict

from app.config import DATA_DIR, CATEGORIES, DIFFICULTIES, QUESTION_TYPES
from app.data_loader import load_questions, write_jsonl
from app.ml.synth import generate_all
from app.ml.qtype import infer_qtype

SEED = 42
random.seed(SEED)


def stable_hash(obj):
    """跨进程稳定的字符串哈希（Python 内置 hash 受 PYTHONHASHSEED 随机化影响，
    会导致每次重建数据的训练/测试划分不一致，故用 crc32 替代）。"""
    return zlib.crc32(repr(obj).encode("utf-8"))

# 同义表达替换（仅作用于题目文本，增强泛化）
SYNONYMS = [
    ("什么是", "什么叫"), ("是什么", "是指什么"), ("区别", "不同点"),
    ("原理", "机制"), ("特点", "特性"), ("如何", "怎么"), ("简述", "谈谈"),
    ("请说明", "请介绍一下"), ("为什么", "为何"), ("作用", "用途"),
    ("优缺点", "优势和不足"), ("常见", "常用"), ("如何保证", "怎样保证"),
    ("请描述", "请讲一下"), ("分别", "各自"), ("有哪些", "都有什么"),
    ("请解释", "解释一下"), ("核心思想", "基本思路"),
]
PREFIXES = ["", "请问", "我想了解一下", "面试中经常被问到的", "请简述", "能不能解释一下", ""]
SUFFIXES = ["", "？", "呢？", "，谢谢", "，请详细说明", "？"]
STYLE_PREFIX = ["", "我觉得", "应该是", "嗯，", "我认为", "大概是"]
VAGUE_FILLER = "不过具体细节我记不太清了，大概就是这样。"


def augment_question(text, rng, qtype=None, max_tries=8):
    """对题目做一次轻量增强：同义替换 + 前后缀。

    注意：不做随机删字/相邻换字，因为那会破坏“区别/优缺点/原理”等题型线索词。
    若给定 qtype，则保证增强后的文本仍命中同一题型规则（标签与文本一致）；
    多次尝试仍不一致时，退化为仅加前后缀（不改动题干本体，必然保留线索）。
    """
    def _once():
        t = text
        pairs = SYNONYMS[:]
        rng.shuffle(pairs)
        for old, new in pairs[: rng.randint(1, 3)]:
            if old in t:
                t = t.replace(old, new, 1)
        return rng.choice(PREFIXES) + t.rstrip("？?。") + rng.choice(SUFFIXES)

    if qtype is None:
        return _once()
    for _ in range(max_tries):
        t = _once()
        if infer_qtype(t) == qtype:
            return t
    return rng.choice(PREFIXES) + text.rstrip("？?。") + rng.choice(SUFFIXES)


def split_questions(questions, train_ratio=0.70, val_ratio=0.15):
    """按 (category, difficulty) 分层抽样，以题目为单位划分。"""
    groups = defaultdict(list)
    for q in questions:
        groups[(q["category"], q["difficulty"])].append(q)

    train, val, test = [], [], []
    for key, qs in sorted(groups.items()):
        rng = random.Random(SEED + stable_hash(key) % 100000)
        qs = qs[:]
        rng.shuffle(qs)
        n = len(qs)
        n_train = round(n * train_ratio)
        n_val = round(n * val_ratio)
        train += qs[:n_train]
        val += qs[n_train:n_train + n_val]
        test += qs[n_train + n_val:]
    return train, val, test


def build_classifier_rows(questions, n_aug=5, include_aug=True):
    rows = []
    for q in questions:
        qtype = infer_qtype(q["q"])
        base = {"qid": q["id"], "text": q["q"],
                "category": q["category"], "difficulty": q["difficulty"], "qtype": qtype}
        rows.append(dict(base))
        if include_aug:
            rng = random.Random(stable_hash(q["id"]) % 100000)
            for _ in range(n_aug):
                rows.append({
                    "qid": q["id"],
                    "text": augment_question(q["q"], rng, qtype),
                    "category": q["category"],
                    "difficulty": q["difficulty"],
                    "qtype": qtype,
                })
    return rows


def split_synthetic(rows, train_ratio=0.8, val_ratio=0.1):
    """合成数据按类别+题型分层划分。"""
    groups = defaultdict(list)
    for r in rows:
        groups[(r["category"], r["qtype"])].append(r)
    tr, va, te = [], [], []
    for key, rs in sorted(groups.items()):
        rng = random.Random(SEED + stable_hash(key) % 99991)
        rs = rs[:]
        rng.shuffle(rs)
        n = len(rs)
        n_tr = round(n * train_ratio)
        n_va = round(n * val_ratio)
        tr += rs[:n_tr]
        va += rs[n_tr:n_tr + n_va]
        te += rs[n_tr + n_va:]
    return tr, va, te


def build_scorer_rows(questions, all_questions):
    """依据评分细则为每道题构造不同完整度的作答样本。

    每个分数档构造多个变体，避免模型只靠“答案长度”打分：
    - 5 分：要点完整（含“答：”等前缀）
    - 4 分：缺 1 个要点（分别尝试缺失首/末要点）
    - 3 分：约覆盖一半要点（两种切分）
    - 2 分：仅首个要点 + 模糊填充
    - 1 分：答非所问（他题答案，随机截断以平衡长度）或明确不会/空白
    """
    other_answers = [q["answer"] for q in all_questions]
    rows = []
    rng = random.Random(SEED + 7)
    for q in questions:
        pts = q["points"]
        n = len(pts)
        full = "；".join(pts) + "。"
        variants = []

        # 5 分：完整
        variants.append((5.0, full))
        variants.append((5.0, "答：" + full))

        # 4 分：缺一个要点（首/末各一）
        if n >= 3:
            variants.append((4.0, "；".join(pts[:-1]) + "。"))
            variants.append((4.0, "；".join(pts[1:]) + "。"))
        else:
            variants.append((4.0, full))

        # 3 分：约一半要点（前半 / 后半）
        k = max(1, n // 2)
        variants.append((3.0, "；".join(pts[:k]) + "。"))
        if n - k >= 1:
            variants.append((3.0, "；".join(pts[k:]) + "。"))

        # 2 分：仅一个要点 + 模糊填充
        variants.append((2.0, pts[0] + "。" + VAGUE_FILLER))
        variants.append((2.0, pts[0] + "。" + VAGUE_FILLER))

        # 1 分：答非所问（截断到随机长度，避免长度泄漏标签）
        off = rng.choice(other_answers)
        if len(off) > 60:
            off = off[:rng.randint(30, 70)] + "……"
        variants.append((1.0, off))
        variants.append((1.0, rng.choice([
            "这个我不太了解。", "不知道，没学过。", "嗯……这个问题我不会。",
            "我完全没有思路。", ""])))

        for score, ans in variants:
            if rng.random() < 0.5 and ans.strip() and not ans.startswith("答："):
                ans = rng.choice(STYLE_PREFIX) + ans
            rows.append({
                "qid": q["id"],
                "question": q["q"],
                "answer": ans,
                "score": score,
                "category": q["category"],
                "difficulty": q["difficulty"],
            })
    rng.shuffle(rows)
    return rows


def main():
    questions = load_questions()
    print(f"人工题库加载完成：{len(questions)} 道题")

    train_q, val_q, test_q = split_questions(questions)
    print(f"人工题目划分：训练 {len(train_q)} / 验证 {len(val_q)} / 测试 {len(test_q)}")

    # ---------- 合成数据 ----------
    synth = generate_all(seed=SEED, n_per_type=55)
    synth_tr, synth_va, synth_te = split_synthetic(synth)
    print(f"合成题目：总计 {len(synth)}，划分 {len(synth_tr)}/{len(synth_va)}/{len(synth_te)}")

    # ---------- 分类数据（人工 + 合成） ----------
    cls_train = build_classifier_rows(train_q, n_aug=5) + synth_tr
    cls_val = build_classifier_rows(val_q, n_aug=3) + synth_va
    # 主评估口径：24 道留出原题（干净文本）；另存 3 倍增强版用于稳健性评估
    curated_clean = build_classifier_rows(test_q, n_aug=0)
    curated_aug = build_classifier_rows(test_q, n_aug=3)
    cls_test = curated_aug + synth_te
    rng = random.Random(SEED)
    rng.shuffle(cls_train)
    rng.shuffle(cls_val)
    rng.shuffle(cls_test)

    for name, rows in [("train", cls_train), ("val", cls_val), ("test", cls_test),
                       ("test_curated", curated_clean),
                       ("test_curated_aug", curated_aug)]:
        write_jsonl(os.path.join(DATA_DIR, f"classifier_{name}.jsonl"), rows)

    # ---------- 评分数据 ----------
    sc_train = build_scorer_rows(train_q, questions)
    sc_val = build_scorer_rows(val_q, questions)
    sc_test = build_scorer_rows(test_q, questions)
    for name, rows in [("train", sc_train), ("val", sc_val), ("test", sc_test)]:
        write_jsonl(os.path.join(DATA_DIR, f"scorer_{name}.jsonl"), rows)

    # ---------- 统计信息 ----------
    stats = {
        "seed": SEED,
        "question_total": len(questions),
        "question_split": {"train": len(train_q), "val": len(val_q), "test": len(test_q)},
        "category_distribution": dict(Counter(q["category"] for q in questions)),
        "difficulty_distribution": dict(Counter(q["difficulty"] for q in questions)),
        "synthetic_total": len(synth),
        "synthetic_split": {"train": len(synth_tr), "val": len(synth_va), "test": len(synth_te)},
        "classifier_rows": {
            "train": len(cls_train), "val": len(cls_val), "test": len(cls_test),
            "test_curated": len(curated_clean),
            "test_curated_aug": len(curated_aug),
        },
        "scorer_rows": {
            "train": len(sc_train), "val": len(sc_val), "test": len(sc_test),
        },
        "scorer_score_distribution": dict(Counter(r["score"] for r in sc_train)),
        "categories": [{"id": cid, "name": name} for cid, name in CATEGORIES],
        "difficulties": [{"id": d, "name": name} for d, name in DIFFICULTIES],
        "question_types": [{"id": t, "name": n} for t, n in QUESTION_TYPES],
        "qtype_distribution_curated": dict(Counter(infer_qtype(q["q"]) for q in questions)),
    }
    with open(os.path.join(DATA_DIR, "dataset_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    print("分类样本：", stats["classifier_rows"])
    print("评分样本：", stats["scorer_rows"])
    print("评分训练集分数分布：", stats["scorer_score_distribution"])
    print("数据集构建完成，输出目录：", DATA_DIR)


if __name__ == "__main__":
    main()
