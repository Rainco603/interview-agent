# -*- coding: utf-8 -*-
"""PyTorch 数据集封装。"""
import torch
from torch.utils.data import Dataset

from app.data_loader import load_jsonl
from app.config import DATA_DIR
import os


class ClassifyDataset(Dataset):
    """题目文本 -> (字符ID序列, 方向标签, 题型标签)。"""

    def __init__(self, split, vocab, cat2idx, type2idx, max_len=80):
        path = os.path.join(DATA_DIR, f"classifier_{split}.jsonl")
        self.rows = load_jsonl(path)
        self.vocab = vocab
        self.cat2idx = cat2idx
        self.type2idx = type2idx
        self.max_len = max_len

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r = self.rows[i]
        x = self.vocab.encode(r["text"], self.max_len)
        return (
            torch.tensor(x, dtype=torch.long),
            torch.tensor(self.cat2idx[r["category"]], dtype=torch.long),
            torch.tensor(self.type2idx[r["qtype"]], dtype=torch.long),
        )


class ScoreDataset(Dataset):
    """题目+作答 -> (字符ID序列, 分数)。"""

    def __init__(self, split, vocab, max_len=256):
        path = os.path.join(DATA_DIR, f"scorer_{split}.jsonl")
        self.rows = load_jsonl(path)
        self.vocab = vocab
        self.max_len = max_len

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r = self.rows[i]
        # 用句号分隔题目与作答，模型可区分两段语义
        text = r["question"].rstrip("？?。") + "。" + r["answer"]
        x = self.vocab.encode(text, self.max_len)
        return torch.tensor(x, dtype=torch.long), torch.tensor(float(r["score"]), dtype=torch.float)
