# -*- coding: utf-8 -*-
"""字符级词表（Char-level Vocabulary）。

中文面试题以字为单位切分，避免依赖 jieba 等分词库，
同时对未登录字使用 <unk> 兜底，适合课程项目离线运行。
"""
import json
from collections import Counter

PAD = "<pad>"
UNK = "<unk>"
PAD_ID = 0
UNK_ID = 1


class CharVocab:
    def __init__(self, itos):
        self.itos = list(itos)
        self.stoi = {c: i for i, c in enumerate(self.itos)}

    @classmethod
    def build(cls, texts, min_freq=2, max_size=8000):
        counter = Counter()
        for text in texts:
            counter.update(str(text))
        chars = [c for c, n in counter.most_common(max_size) if n >= min_freq]
        itos = [PAD, UNK] + chars
        return cls(itos)

    def encode(self, text, max_len=80):
        ids = [self.stoi.get(c, UNK_ID) for c in str(text)][:max_len]
        if len(ids) < max_len:
            ids = ids + [PAD_ID] * (max_len - len(ids))
        return ids

    def __len__(self):
        return len(self.itos)

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"itos": self.itos}, f, ensure_ascii=False, indent=1)

    @classmethod
    def load(cls, path):
        with open(path, "r", encoding="utf-8") as f:
            return cls(json.load(f)["itos"])
