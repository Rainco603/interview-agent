# -*- coding: utf-8 -*-
"""训练作答质量评分模型（TextCNN 回归，输出 1~5 分）。

运行：python -m app.ml.train_scorer
产物：
- app/models/scorer.pt
- outputs/scorer_curve.png / scorer_scatter.png
- outputs/scorer_metrics.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np  # noqa: E402
import torch  # noqa: E402
import torch.nn as nn  # noqa: E402
from torch.utils.data import DataLoader  # noqa: E402

from app.config import DATA_DIR, MODEL_DIR, OUTPUT_DIR  # noqa: E402
from app.ml.vocab import CharVocab  # noqa: E402
from app.ml.model import AnswerScorer  # noqa: E402
from app.ml.dataset import ScoreDataset  # noqa: E402
from app.ml.train_classifier import build_or_load_vocab  # noqa: E402
from app.ml.plot_utils import plot_training_curve, plot_score_scatter  # noqa: E402

SEED = 42
BATCH_SIZE = 64
EPOCHS = 40
LR = 8e-4
EMBED_DIM = 128
NUM_FILTERS = 256
DROPOUT = 0.5
MAX_LEN = 320
PATIENCE = 8

torch.manual_seed(SEED)
np.random.seed(SEED)
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


def evaluate(model, loader):
    model.eval()
    ys, ps = [], []
    total_loss = 0.0
    criterion = nn.MSELoss()
    with torch.no_grad():
        for x, y in loader:
            x, y = x.to(DEVICE), y.to(DEVICE)
            pred = model(x)
            loss = criterion(pred, y)
            total_loss += loss.item() * x.size(0)
            ys += y.cpu().tolist()
            ps += pred.cpu().tolist()
    ys = np.array(ys)
    ps = np.clip(np.array(ps), 1.0, 5.0)
    mae = float(np.mean(np.abs(ys - ps)))
    rmse = float(np.sqrt(np.mean((ys - ps) ** 2)))
    within05 = float(np.mean(np.abs(ys - ps) <= 0.5))
    within10 = float(np.mean(np.abs(ys - ps) <= 1.0))
    return {"loss": total_loss / len(loader.dataset), "mae": mae, "rmse": rmse,
            "within05": within05, "within10": within10, "y": ys, "p": ps}


def main():
    os.makedirs(MODEL_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    vocab = build_or_load_vocab()

    train_ds = ScoreDataset("train", vocab, MAX_LEN)
    val_ds = ScoreDataset("val", vocab, MAX_LEN)
    test_ds = ScoreDataset("test", vocab, MAX_LEN)
    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE)
    test_loader = DataLoader(test_ds, batch_size=BATCH_SIZE)
    print(f"评分样本 train={len(train_ds)} val={len(val_ds)} test={len(test_ds)}")

    model = AnswerScorer(len(vocab), EMBED_DIM, NUM_FILTERS, DROPOUT).to(DEVICE)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"模型参数量：{n_params:,}，设备：{DEVICE}")

    optimizer = torch.optim.Adam(model.parameters(), lr=LR)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="min", factor=0.5, patience=3, min_lr=1e-5)
    criterion = nn.MSELoss()

    history = {"epoch": [], "train_loss": [], "val_loss": [], "val_mae": []}
    best_val_mae = float("inf")
    best_state = None
    bad = 0

    for epoch in range(1, EPOCHS + 1):
        model.train()
        running = 0.0
        for x, y in train_loader:
            x, y = x.to(DEVICE), y.to(DEVICE)
            optimizer.zero_grad()
            pred = model(x)
            loss = criterion(pred, y)
            loss.backward()
            optimizer.step()
            running += loss.item() * x.size(0)
        train_loss = running / len(train_ds)
        val = evaluate(model, val_loader)
        scheduler.step(val["mae"])
        history["epoch"].append(epoch)
        history["train_loss"].append(round(train_loss, 4))
        history["val_loss"].append(round(val["loss"], 4))
        history["val_mae"].append(round(val["mae"], 4))
        print(f"Epoch {epoch:02d} | train_mse={train_loss:.4f} val_mse={val['loss']:.4f} "
              f"val_mae={val['mae']:.4f} lr={optimizer.param_groups[0]['lr']:.2e}")

        if val["mae"] < best_val_mae - 1e-4:
            best_val_mae = val["mae"]
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            bad = 0
        else:
            bad += 1
            if bad >= PATIENCE:
                print(f"验证 MAE 连续 {PATIENCE} 轮未下降，提前停止。")
                break

    if best_state is not None:
        model.load_state_dict(best_state)
    torch.save({
        "state_dict": model.state_dict(),
        "vocab_size": len(vocab),
        "embed_dim": EMBED_DIM,
        "num_filters": NUM_FILTERS,
        "dropout": DROPOUT,
        "max_len": MAX_LEN,
        "n_params": n_params,
        "best_val_mae": best_val_mae,
    }, os.path.join(MODEL_DIR, "scorer.pt"))
    print("模型已保存：app/models/scorer.pt")

    test = evaluate(model, test_loader)
    plot_training_curve(history, os.path.join(OUTPUT_DIR, "scorer_curve.png"),
                       title="作答评分模型 TextCNN 训练曲线")
    plot_score_scatter(test["y"], test["p"],
                       os.path.join(OUTPUT_DIR, "scorer_scatter.png"))

    metrics = {
        "model": "AnswerScorer(TextCNN-Regression)",
        "n_params": n_params,
        "epochs_run": len(history["epoch"]),
        "best_val_mae": round(best_val_mae, 4),
        "test": {
            "mae": round(test["mae"], 4),
            "rmse": round(test["rmse"], 4),
            "within_0.5": round(test["within05"], 4),
            "within_1.0": round(test["within10"], 4),
        },
        "history": history,
    }
    with open(os.path.join(OUTPUT_DIR, "scorer_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    print("\n===== 测试集结果 =====")
    print(f"MAE={test['mae']:.4f} RMSE={test['rmse']:.4f} "
          f"|误差≤0.5占比={test['within05']:.4f} |误差≤1.0占比={test['within10']:.4f}")
    print("指标与图表已输出到 outputs/")


if __name__ == "__main__":
    main()
