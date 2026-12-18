# -*- coding: utf-8 -*-
"""演示数据播种 + 后端端到端冒烟测试（临时脚本，交付前可删除）。

通过真实 HTTP API 驱动：
1. 健康检查 / 元数据；
2. 分类、评分接口各跑一次；
3. 8 个方向按“好/中/弱”分层模式各开一场面试，制造有层次的掌握度与错题本；
4. 打印学习报告与错题本统计。

重置演示数据：停止服务后删除 app/data/interview_agent.db，重启会自动建表，再运行本脚本。
"""
import time
import requests

BASE = "http://127.0.0.1:5000"
POOR = "这个我不太了解，具体细节记不清了，大概就是这样吧。"

# 每个方向的作答质量序列：good=完整参考答案，mid=约 60% 要点，weak=模糊作答（低分入错题本）
PATTERNS = {
    "java":      ["good", "good", "good"],          # 全优 -> 熟练 90
    "network":   ["good", "good", "good", "weak"],  # 良好 -> 掌握 70
    "se":        ["good", "mid", "mid"],            # 良好 -> 掌握 70
    "frontend":  ["good", "mid", "weak"],           # 一般 -> 薄弱 45
    "algorithm": ["good", "weak"],                 # 一般 -> 薄弱 45
    "database":  ["good", "mid", "weak"],           # 一般 -> 薄弱 45
    "os":        ["mid", "mid", "weak"],            # 一般 -> 薄弱 45
    "ml":        ["weak", "weak"],                  # 薄弱 -> 待加强 25
}


def wait_server(timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            r = requests.get(BASE + "/api/health", timeout=3)
            if r.ok:
                return r.json()
        except Exception:
            time.sleep(1)
    raise RuntimeError("服务未在 60s 内启动")


def tier_answer(detail, tier):
    pts = detail.get("points") or []
    if tier == "good":
        return detail["answer"]
    if tier == "mid":
        k = max(1, round(len(pts) * 0.6))
        return "；".join(pts[:k]) + "。"
    return POOR


def main():
    h = wait_server()
    print("[health]", h)
    assert h["classifier_available"] and h["scorer_available"], "模型未加载"

    # 1) 分类（多方向 / 多题型）
    for text in [
        "请说明 TCP 三次握手和四次挥手的过程",
        "HashMap 和 HashTable 有什么区别？",
        "如何优化一条执行很慢的 SQL 查询？",
    ]:
        r = requests.post(BASE + "/api/classify", json={"text": text}).json()["result"]
        print(f"[classify] {text[:22]} -> {r['category_name']} / {r['qtype_name']} "
              f"({r['source']}, cat_conf={r['confidence']}, q_conf={r.get('qtype_confidence')})")

    # 2) 单题评分（好/差各一，不写库）
    q = requests.get(BASE + "/api/questions?q=HashMap&top_k=1").json()["items"][0]
    for label, ans in [("好答案", q["answer"]), ("差答案", POOR)]:
        s = requests.post(BASE + "/api/score",
                          json={"question": q["q"], "answer": ans, "qid": q["id"]}).json()["score"]
        print(f"[score-{label}] final={s['score']} model={s['model_score']} "
              f"cov={s['coverage']['coverage_ratio']} level={s['level']}")

    # 3) 8 方向分层面试
    for cat, tiers in PATTERNS.items():
        st = requests.post(BASE + "/api/interview/start",
                           json={"direction": cat, "difficulty": None, "count": len(tiers)}).json()
        sid = st["sid"]
        for i, tier in enumerate(tiers):
            if i == 0:
                qcur = st["question"]
            else:
                qcur = a["next_question"]
            d = requests.get(f"{BASE}/api/questions/{qcur['id']}").json()["item"]
            ans = tier_answer(d, tier)
            a = requests.post(f"{BASE}/api/interview/{sid}/answer",
                             json={"answer": ans}).json()
            sc = a["score"]
            print(f"[interview {cat:9s}] {qcur['id']:16s} {tier:4s} -> "
                  f"{sc['score']} ({sc['level']}) cov={sc['coverage']['coverage_ratio']}")
            if a.get("finished"):
                print(f"    summary avg={a['summary']['avg_score']} "
                      f"level={a['summary']['level']} cov={a['summary']['avg_coverage']}")
                break

    # 4) 报告 + 错题本
    rep = requests.get(BASE + "/api/report").json()["report"]
    print("\n[report] total_practice=", rep["total_practice"],
          "avg=", rep["overall_avg_score"], "wrong=", rep["wrong_total"])
    for cid, s in rep["by_category"].items():
        print(f"  {cid:10s} n={s['practice_count']} avg={s['avg_score']} "
              f"cov={s['avg_coverage']} wrong={s['wrong_count']} "
              f"mastery={s['mastery']}({s['label']})")
    wb = requests.get(BASE + "/api/wrongbook").json()["items"]
    print("[wrongbook] 未掌握错题数 =", len(wb))
    for w in wb:
        print("   -", w["category_name"], w["question"][:38], "x", w["wrong_count"])
    print("\nSEED_DONE")


if __name__ == "__main__":
    main()
