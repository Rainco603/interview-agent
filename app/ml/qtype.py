# -*- coding: utf-8 -*-
"""题型自动标注：根据题干措辞把面试题归入 7 类题型。

题型由题干中的显性语言线索（“什么是/区别/原理/如何设计/排查/手写”等）决定，
比主观难度更客观、可复现，适合作为深度学习多任务模型的第二个分类目标。
标注采用“优先级匹配”，命中即返回；规则顺序即优先级。
"""
import re

from app.config import QUESTION_TYPES

TYPE_NAME = dict(QUESTION_TYPES)

# (题型, 正则线索列表)，按优先级从高到低排列
RULES = [
    ("coding", [
        r"手写", r"写出", r"代码实现", r"请实现", r"编程", r"用代码", r"LRU",
        r"写一个", r"实现一个(函数|算法|程序|代码|缓存|结构)", r"编码实现",
    ]),
    ("troubleshoot", [
        r"排查", r"调优", r"故障", r"瓶颈", r"线上", r"CPU\s*100", r"内存泄漏",
        r"性能优化", r"慢查询", r"死锁.*排查", r"异常排查", r"如何定位", r"如何排查",
        r"出现.*问题", r"故障.*恢复", r"如何优化",
        r"为什么.*(慢|耗时|卡顿|性能|瓶颈)",
        r"(慢|耗时|卡顿|性能差|瓶颈).{0,12}(优化|调优|解决|定位)",
    ]),
    ("design", [
        r"如何设计", r"设计一个", r"设计.*方案", r"方案", r"架构", r"高并发", r"高可用",
        r"如何保证", r"系统设计", r"如何实现一个", r"整体设计",
    ]),
    ("compare", [
        r"区别", r"不同", r"对比", r"优缺点", r"选型", r"权衡", r"和.*有什么",
        r"与.*的区别", r"vs", r"分别适合", r"分别适用", r"各自",
    ]),
    ("principle", [
        r"原理", r"机制", r"底层", r"工作原理", r"如何工作", r"实现原理", r"源码",
        r"内部实现", r"为什么", r"如何保证", r"核心思想", r"本质",
    ]),
    ("process", [
        r"流程", r"步骤", r"过程", r"如何实现", r"怎么实现", r"如何使用",
        r"如何部署", r"部署流程", r"部署步骤", r"部署到", r"部署应用",
        r"如何配置", r"配置步骤", r"配置流程", r"进行配置",
        r"如何进行", r"怎样", r"如何完成", r"如何构建", r"构建过程",
    ]),
    ("concept", [
        r"什么是", r"是什么", r"请解释", r"解释一下", r"定义", r"基本概念", r"简介",
        r"特点", r"作用", r"有哪些", r"请说明", r"简述", r"谈谈", r"理解", r"分别是什么",
    ]),
]

# 兜底：未命中任何规则时归为概念题
DEFAULT_TYPE = "concept"


def infer_qtype(text):
    t = text or ""
    for qtype, patterns in RULES:
        for p in patterns:
            if re.search(p, t, flags=re.IGNORECASE):
                return qtype
    return DEFAULT_TYPE


def qtype_name(qtype):
    return TYPE_NAME.get(qtype, qtype)


if __name__ == "__main__":
    from app.data_loader import load_questions
    from collections import Counter
    qs = load_questions()
    c = Counter(infer_qtype(q["q"]) for q in qs)
    print("题库题型分布：")
    for qid, name in QUESTION_TYPES:
        print(f"  {name}: {c.get(qid, 0)}")
    print("\n抽样：")
    for q in qs[:12]:
        print(f"  [{infer_qtype(q['q']):12s}] {q['q'][:42]}")
