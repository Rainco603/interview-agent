# -*- coding: utf-8 -*-
"""全局路径与常量配置。"""
import os

# app/ 的上一级即项目根目录 D:\\interview-agent
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

APP_DIR = os.path.join(BASE_DIR, "app")
DATA_DIR = os.path.join(APP_DIR, "data")
BANK_DIR = os.path.join(DATA_DIR, "bank")
MODEL_DIR = os.path.join(APP_DIR, "models")
STATIC_DIR = os.path.join(APP_DIR, "static")
TEMPLATE_DIR = os.path.join(APP_DIR, "templates")
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")
DOCS_DIR = os.path.join(BASE_DIR, "docs")

DB_PATH = os.path.join(DATA_DIR, "interview_agent.db")

# 八大岗位方向（标签体系）
CATEGORIES = [
    ("java", "Java后端开发"),
    ("frontend", "前端开发"),
    ("algorithm", "算法与数据结构"),
    ("os", "操作系统"),
    ("network", "计算机网络"),
    ("database", "数据库"),
    ("ml", "机器学习与AI"),
    ("se", "软件工程与综合"),
]
CATEGORY_NAME = dict(CATEGORIES)

# 难度标签（题库元数据，用于模拟面试筛选；难度本身主观性强，不作为 DL 分类目标）
DIFFICULTIES = [(1, "基础"), (2, "进阶"), (3, "困难")]
DIFFICULTY_NAME = dict(DIFFICULTIES)

# 题型标签（由题干措辞客观决定，作为多任务模型的第二个分类头）
QUESTION_TYPES = [
    ("concept", "概念定义题"),
    ("principle", "原理机制题"),
    ("compare", "对比区别题"),
    ("process", "流程步骤题"),
    ("design", "设计方案题"),
    ("troubleshoot", "排查优化题"),
    ("coding", "手写代码题"),
]
QUESTION_TYPE_NAME = dict(QUESTION_TYPES)

# 模拟面试默认题量
DEFAULT_INTERVIEW_COUNT = 5

for _d in (DATA_DIR, BANK_DIR, MODEL_DIR, OUTPUT_DIR, DOCS_DIR):
    os.makedirs(_d, exist_ok=True)
