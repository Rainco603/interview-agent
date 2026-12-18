# -*- coding: utf-8 -*-
"""深度学习模型定义。

1. MultiTaskTextCNN：共享 TextCNN 编码器 + 两个分类头，
   同时完成「岗位方向分类（8 类）」和「题型分类（7 类）」，
   对应智能体的“感知”能力（难度仅作题库元数据与规则估算，不作为 DL 目标）。
2. AnswerScorer：TextCNN 编码器 + 回归头，
   对“题目 + 作答”文本输出 1~5 分的质量评分。

结构参考 Kim Yoon 2014 的 TextCNN：
词向量 -> 多尺寸卷积核(2/3/4) -> ReLU -> 最大池化 -> 拼接 -> Dropout -> 全连接。
"""
import torch
import torch.nn as nn


class TextCNNEncoder(nn.Module):
    def __init__(self, vocab_size, embed_dim=128, num_filters=256,
                 kernel_sizes=(2, 3, 4), dropout=0.5, padding_idx=0):
        super().__init__()
        self.embedding = nn.Embedding(vocab_size, embed_dim, padding_idx=padding_idx)
        self.convs = nn.ModuleList([
            nn.Conv1d(embed_dim, num_filters, kernel_size=k, padding=k // 2)
            for k in kernel_sizes
        ])
        self.dropout = nn.Dropout(dropout)
        self.out_dim = num_filters * len(kernel_sizes)

    def forward(self, x):
        # x: (batch, seq_len)
        emb = self.embedding(x)          # (B, L, E)
        emb = emb.transpose(1, 2)        # (B, E, L)
        feats = []
        for conv in self.convs:
            c = torch.relu(conv(emb))    # (B, F, L')
            feats.append(c.max(dim=2).values)  # (B, F) 最大池化
        out = torch.cat(feats, dim=1)    # (B, F*K)
        return self.dropout(out)


class MultiTaskTextCNN(nn.Module):
    """方向分类 + 题型分类 多任务模型。"""

    def __init__(self, vocab_size, num_categories=8, num_types=7,
                 embed_dim=128, num_filters=256, dropout=0.5):
        super().__init__()
        self.encoder = TextCNNEncoder(
            vocab_size, embed_dim, num_filters, dropout=dropout
        )
        self.cat_head = nn.Linear(self.encoder.out_dim, num_categories)
        self.type_head = nn.Linear(self.encoder.out_dim, num_types)

    def forward(self, x):
        h = self.encoder(x)
        return self.cat_head(h), self.type_head(h)


class AnswerScorer(nn.Module):
    """作答质量回归模型，输出 1~5 分。"""

    def __init__(self, vocab_size, embed_dim=128, num_filters=256, dropout=0.5):
        super().__init__()
        self.encoder = TextCNNEncoder(
            vocab_size, embed_dim, num_filters, dropout=dropout
        )
        self.head = nn.Sequential(
            nn.Linear(self.encoder.out_dim, 128),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(128, 1),
        )

    def forward(self, x):
        h = self.encoder(x)
        return self.head(h).squeeze(-1)
