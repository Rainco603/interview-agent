# -*- coding: utf-8 -*-
"""深度学习 + 领域词典的混合感知策略（方向分类）。

TextCNN 负责语义泛化，领域词典负责可解释的强线索与低置信兜底。
词典命中按“词长”加权（越长越具体，例如“接口幂等性”权重高于“接口”），
再用置信度门控决定是否用词典校正模型结果。该模块同时被：
- app/agent/tools.py 的 ClassifierTool（线上推理）
- app/ml/train_classifier.py（测试集混合准确率评估）
复用，保证“评估口径”与“线上行为”一致。
"""
from app.ml.synth import TERMS

# 词典校正门控阈值（可解释、保守，避免误覆盖模型的高置信判断）
CONF_THR = 0.85      # 模型置信度达到该值时，默认信任模型
MIN_WEIGHT = 4.0     # 词典首选的加权得分至少达到该值才允许校正
MIN_MARGIN = 3.0     # 词典首选相对模型首选的加权得分领先至少该值


def lexicon_scores(text):
    """统计每个方向的词典加权得分与命中词。

    返回 (scores, hits, best_cat)：
    - scores: {cat: float}
    - hits:   {cat: [命中词...]}
    - best_cat: 得分最高的方向；无任何命中时为 None
    """
    text_l = (text or "").lower()
    scores, hits = {}, {}
    for cat, terms in TERMS.items():
        s, hs = 0.0, []
        for term in terms:
            if term.lower() in text_l:
                s += float(len(term))  # 中文按字符数，长词更具体、权重更高
                hs.append(term)
        scores[cat] = s
        hits[cat] = hs
    best = max(scores, key=scores.get) if scores else None
    if best is not None and scores[best] == 0:
        best = None
    return scores, hits, best


def fuse_category(model_probs, text, conf_thr=CONF_THR,
                  min_weight=MIN_WEIGHT, min_margin=MIN_MARGIN):
    """融合模型概率与词典证据，返回 (final_cat, source, lex_best, lex_hits)。

    model_probs: {cat_id: probability}
    决策规则：
    1. 词典无命中：完全采用 TextCNN；
    2. 模型首选与词典首选一致：采用模型（二者互相印证）；
    3. 二者不一致：仅当词典首选足够强（权重≥min_weight）、相对模型首选
       有明显领先（≥min_margin）且模型置信度不足 conf_thr 时，才用词典校正；
       否则保留模型结果，避免过度校正。
    """
    scores, hits, lex_cat = lexicon_scores(text)
    model_cat = max(model_probs, key=model_probs.get) if model_probs else None
    model_conf = model_probs.get(model_cat, 0.0) if model_cat else 0.0

    if lex_cat is None or model_cat is None:
        return model_cat, "TextCNN", lex_cat, (hits.get(lex_cat, []) if lex_cat else [])

    if model_cat == lex_cat:
        return model_cat, "TextCNN+词典一致", lex_cat, hits.get(lex_cat, [])

    margin = scores[lex_cat] - scores.get(model_cat, 0.0)
    if (scores[lex_cat] >= min_weight and margin >= min_margin
            and model_conf < conf_thr):
        return lex_cat, "TextCNN+词典校正", lex_cat, hits.get(lex_cat, [])

    return model_cat, "TextCNN", lex_cat, hits.get(lex_cat, [])
