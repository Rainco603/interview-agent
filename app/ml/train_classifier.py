# -*- coding: utf-8 -*-
"""训练多任务 TextCNN 题目分类模型（岗位方向 8 类 + 题型 7 类）。

运行：python -m app.ml.train_classifier
产物：
- app/models/vocab.json            字符词表（与评分模型共用）
- app/models/classifier.pt         最优模型权重与元信息
- outputs/classifier_curve.png     损失/准确率曲线
- outputs/classifier_cm_category.png / classifier_cm_qtype.png
- outputs/classifier_metrics.json 测试集指标
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np  # noqa: E402
import torch  # noqa: E402
import torch.nn as nn  # noqa: E402
from torch.utils.data import DataLoader  # noqa: E402
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score,  # noqa: E402
                             classification_report)

from app.config import (DATA_DIR, MODEL_DIR, OUTPUT_DIR, CATEGORIES,  # noqa: E402
                       QUESTION_TYPES, CATEGORY_NAME, QUESTION_TYPE_NAME)
from app.data_loader import load_jsonl  # noqa: E402
from app.ml.vocab import CharVocab  # noqa: E402
from app.ml.model import MultiTaskTextCNN  # noqa: E402
from app.ml.dataset import ClassifyDataset  # noqa: E402
from app.ml.plot_utils import plot_training_curve, plot_confusion_matrix  # noqa: E402

# ---------------- 超参数 ----------------
SEED = 42
BATCH_SIZE = 64
EPOCHS = 25
LR = 1e-3
EMBED_DIM = 128
NUM_FILTERS = 256
DROPOUT = 0.5
MAX_LEN = 80
TYPE_LOSS_WEIGHT = 0.5
PATIENCE = 5

torch.manual_seed(SEED)
np.random.seed(SEED)
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


def build_or_load_vocab():
    vocab_path = os.path.join(MODEL_DIR, "vocab.json")
    if os.path.exists(vocab_path):
        return CharVocab.load(vocab_path)
    texts = []
    for split in ("train", "val"):
        for r in load_jsonl(os.path.join(DATA_DIR, f"classifier_{split}.jsonl")):
            texts.append(r["text"])
        for r in load_jsonl(os.path.join(DATA_DIR, f"scorer_{split}.jsonl")):
            texts.append(r["question"] + r["answer"])
    vocab = CharVocab.build(texts, min_freq=2, max_size=8000)
    vocab.save(vocab_path)
    print(f"词表构建完成，大小 {len(vocab)}，已保存 {vocab_path}")
    return vocab


def evaluate(model, loader, cat2idx, type2idx):
    model.eval()
    y_cat, p_cat, y_type, p_type = [], [], [], []
    total_loss = 0.0
    criterion = nn.CrossEntropyLoss()
    with torch.no_grad():
        for x, yc, yt in loader:
            x, yc, yt = x.to(DEVICE), yc.to(DEVICE), yt.to(DEVICE)
            logits_c, logits_t = model(x)
            loss = criterion(logits_c, yc) + TYPE_LOSS_WEIGHT * criterion(logits_t, yt)
            total_loss += loss.item() * x.size(0)
            p_cat += logits_c.argmax(1).cpu().tolist()
            p_type += logits_t.argmax(1).cpu().tolist()
            y_cat += yc.cpu().tolist()
            y_type += yt.cpu().tolist()
    n = len(loader.dataset)
    return {
        "loss": total_loss / n,
        "cat_acc": accuracy_score(y_cat, p_cat),
        "cat_macro_f1": f1_score(y_cat, p_cat, average="macro"),
        "type_acc": accuracy_score(y_type, p_type),
        "type_macro_f1": f1_score(y_type, p_type, average="macro"),
        "y_cat": y_cat, "p_cat": p_cat, "y_type": y_type, "p_type": p_type,
    }


def main():
    os.makedirs(MODEL_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    cat2idx = {cid: i for i, (cid, _) in enumerate(CATEGORIES)}
    type2idx = {tid: i for i, (tid, _) in enumerate(QUESTION_TYPES)}
    idx2cat = {i: cid for cid, i in cat2idx.items()}
    idx2type = {i: tid for tid, i in type2idx.items()}

    vocab = build_or_load_vocab()
    train_ds = ClassifyDataset("train", vocab, cat2idx, type2idx, MAX_LEN)
    val_ds = ClassifyDataset("val", vocab, cat2idx, type2idx, MAX_LEN)
    test_ds = ClassifyDataset("test", vocab, cat2idx, type2idx, MAX_LEN)
    curated_ds = ClassifyDataset("test_curated", vocab, cat2idx, type2idx, MAX_LEN)
    curated_aug_ds = ClassifyDataset("test_curated_aug", vocab, cat2idx, type2idx, MAX_LEN)
    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE)
    test_loader = DataLoader(test_ds, batch_size=BATCH_SIZE)
    curated_loader = DataLoader(curated_ds, batch_size=BATCH_SIZE)
    curated_aug_loader = DataLoader(curated_aug_ds, batch_size=BATCH_SIZE)
    print(f"样本数 train={len(train_ds)} val={len(val_ds)} test={len(test_ds)} "
          f"curated_test={len(curated_ds)} curated_aug={len(curated_aug_ds)}")

    model = MultiTaskTextCNN(
        len(vocab), num_categories=len(CATEGORIES), num_types=len(QUESTION_TYPES),
        embed_dim=EMBED_DIM, num_filters=NUM_FILTERS, dropout=DROPOUT,
    ).to(DEVICE)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"模型参数量：{n_params:,}，设备：{DEVICE}")

    optimizer = torch.optim.Adam(model.parameters(), lr=LR)
    criterion = nn.CrossEntropyLoss()

    history = {"epoch": [], "train_loss": [], "val_loss": [], "val_acc": []}
    best_val_loss = float("inf")
    best_state = None
    bad_epochs = 0

    for epoch in range(1, EPOCHS + 1):
        model.train()
        running = 0.0
        for x, yc, yt in train_loader:
            x, yc, yt = x.to(DEVICE), yc.to(DEVICE), yt.to(DEVICE)
            optimizer.zero_grad()
            logits_c, logits_t = model(x)
            loss = criterion(logits_c, yc) + TYPE_LOSS_WEIGHT * criterion(logits_t, yt)
            loss.backward()
            optimizer.step()
            running += loss.item() * x.size(0)
        train_loss = running / len(train_ds)
        val = evaluate(model, val_loader, cat2idx, type2idx)
        history["epoch"].append(epoch)
        history["train_loss"].append(round(train_loss, 4))
        history["val_loss"].append(round(val["loss"], 4))
        history["val_acc"].append(round((val["cat_acc"] + val["type_acc"]) / 2, 4))
        print(f"Epoch {epoch:02d} | train_loss={train_loss:.4f} val_loss={val['loss']:.4f} "
              f"cat_acc={val['cat_acc']:.4f} type_acc={val['type_acc']:.4f}")

        if val["loss"] < best_val_loss - 1e-4:
            best_val_loss = val["loss"]
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            bad_epochs = 0
        else:
            bad_epochs += 1
            if bad_epochs >= PATIENCE:
                print(f"验证损失连续 {PATIENCE} 轮未下降，提前停止。")
                break

    if best_state is not None:
        model.load_state_dict(best_state)
    ckpt = {
        "state_dict": model.state_dict(),
        "vocab_size": len(vocab),
        "cat2idx": cat2idx,
        "type2idx": type2idx,
        "idx2cat": idx2cat,
        "idx2type": idx2type,
        "embed_dim": EMBED_DIM,
        "num_filters": NUM_FILTERS,
        "dropout": DROPOUT,
        "max_len": MAX_LEN,
        "n_params": n_params,
        "best_val_loss": best_val_loss,
    }
    torch.save(ckpt, os.path.join(MODEL_DIR, "classifier.pt"))
    print("模型已保存：app/models/classifier.pt")

    # 测试集评估：combined = 人工留出增强 + 合成；curated = 24 道干净原题（主口径）
    test = evaluate(model, test_loader, cat2idx, type2idx)
    curated = evaluate(model, curated_loader, cat2idx, type2idx)
    curated_aug = evaluate(model, curated_aug_loader, cat2idx, type2idx)

    # 混合策略评估（与线上 ClassifierTool 同一套逻辑）：
    # 方向 = DL 概率 + 加权词典融合；题型 = DL 高置信采用 DL，否则规则兜底
    from app.ml.qtype import infer_qtype  # noqa: E402
    from app.ml.hybrid import fuse_category  # noqa: E402
    model.eval()
    dl_c_ok = hyb_c_ok = dl_q_ok = hyb_q_ok = n_hyb = 0
    with torch.no_grad():
        for i in range(len(curated_ds)):
            x, yc, yt = curated_ds[i]
            logits_c, logits_t = model(x.unsqueeze(0).to(DEVICE))
            pc = torch.softmax(logits_c, dim=1)[0].cpu().numpy()
            pt = torch.softmax(logits_t, dim=1)[0].cpu().numpy()
            ci, ti = int(pc.argmax()), int(pt.argmax())
            dl_c, dl_t = idx2cat[ci], idx2type[ti]
            true_c, true_t = idx2cat[int(yc)], idx2type[int(yt)]
            rule_t = infer_qtype(curated_ds.rows[i]["text"])
            final_t = dl_t if pt[ti] >= 0.55 else rule_t
            cprobs = {idx2cat[j]: float(pc[j]) for j in range(len(idx2cat))}
            final_c, _, _, _ = fuse_category(cprobs, curated_ds.rows[i]["text"])
            dl_c_ok += int(dl_c == true_c)
            hyb_c_ok += int(final_c == true_c)
            dl_q_ok += int(dl_t == true_t)
            hyb_q_ok += int(final_t == true_t)
            n_hyb += 1
    hybrid = {
        "n": n_hyb,
        "dl_category_acc": round(dl_c_ok / n_hyb, 4),
        "hybrid_category_acc": round(hyb_c_ok / n_hyb, 4),
        "dl_qtype_acc": round(dl_q_ok / n_hyb, 4),
        "hybrid_qtype_acc": round(hyb_q_ok / n_hyb, 4),
        "qtype_conf_threshold": 0.55,
    }

    cat_labels = [CATEGORY_NAME[cid] for cid, _ in CATEGORIES]
    type_labels = [QUESTION_TYPE_NAME[tid] for tid, _ in QUESTION_TYPES]
    cm_cat = confusion_matrix(curated["y_cat"], curated["p_cat"], labels=list(range(len(CATEGORIES))))
    cm_type = confusion_matrix(curated["y_type"], curated["p_type"], labels=list(range(len(QUESTION_TYPES))))

    plot_training_curve(history, os.path.join(OUTPUT_DIR, "classifier_curve.png"),
                         title="题目分类模型 TextCNN 训练曲线")
    plot_confusion_matrix(cm_cat, cat_labels,
                           os.path.join(OUTPUT_DIR, "classifier_cm_category.png"),
                           title="方向分类混淆矩阵（人工题库留出测试集）")
    plot_confusion_matrix(cm_type, type_labels,
                          os.path.join(OUTPUT_DIR, "classifier_cm_qtype.png"),
                          title="题型分类混淆矩阵（人工题库留出测试集）")

    report_cat = classification_report(
        curated["y_cat"], curated["p_cat"], labels=list(range(len(CATEGORIES))),
        target_names=cat_labels, digits=4, zero_division=0, output_dict=True)
    report_type = classification_report(
        curated["y_type"], curated["p_type"], labels=list(range(len(QUESTION_TYPES))),
        target_names=type_labels, digits=4, zero_division=0, output_dict=True)

    metrics = {
        "model": "MultiTaskTextCNN(category+qtype)",
        "n_params": n_params,
        "epochs_run": len(history["epoch"]),
        "best_val_loss": round(best_val_loss, 4),
        "test_curated": {
            "n": len(curated_ds),
            "category_accuracy": round(curated["cat_acc"], 4),
            "category_macro_f1": round(curated["cat_macro_f1"], 4),
            "qtype_accuracy": round(curated["type_acc"], 4),
            "qtype_macro_f1": round(curated["type_macro_f1"], 4),
        },
        "test_curated_aug": {
            "n": len(curated_aug_ds),
            "category_accuracy": round(curated_aug["cat_acc"], 4),
            "category_macro_f1": round(curated_aug["cat_macro_f1"], 4),
            "qtype_accuracy": round(curated_aug["type_acc"], 4),
            "qtype_macro_f1": round(curated_aug["type_macro_f1"], 4),
        },
        "test_combined": {
            "category_accuracy": round(test["cat_acc"], 4),
            "category_macro_f1": round(test["cat_macro_f1"], 4),
            "qtype_accuracy": round(test["type_acc"], 4),
            "qtype_macro_f1": round(test["type_macro_f1"], 4),
        },
        "hybrid_qtype_curated": hybrid,
        "category_report_curated": report_cat,
        "qtype_report_curated": report_type,
        "history": history,
    }
    with open(os.path.join(OUTPUT_DIR, "classifier_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    print("\n===== 人工题库留出原题（主口径，24 题） =====")
    print(f"方向分类 DL Accuracy={curated['cat_acc']:.4f} Macro-F1={curated['cat_macro_f1']:.4f}；"
          f"混合(DL+词典) Accuracy={hybrid['hybrid_category_acc']:.4f}")
    print(f"题型分类 DL Accuracy={curated['type_acc']:.4f} Macro-F1={curated['type_macro_f1']:.4f}；"
          f"混合(DL高置信+规则兜底) Accuracy={hybrid['hybrid_qtype_acc']:.4f}")
    print("===== 人工留出增强版（96 条，稳健性） =====")
    print(f"方向分类 Accuracy={curated_aug['cat_acc']:.4f} 题型分类 Accuracy={curated_aug['type_acc']:.4f}")
    print("===== 合并测试集（人工增强+合成） =====")
    print(f"方向分类 Accuracy={test['cat_acc']:.4f} Macro-F1={test['cat_macro_f1']:.4f}")
    print(f"题型分类 Accuracy={test['type_acc']:.4f} Macro-F1={test['type_macro_f1']:.4f}")
    print("指标与图表已输出到 outputs/")


if __name__ == "__main__":
    main()
