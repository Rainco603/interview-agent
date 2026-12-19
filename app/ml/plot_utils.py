# -*- coding: utf-8 -*-
"""绘图与评估公共工具：中文字体、混淆矩阵、训练曲线。"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

# Windows 自带中文字体，保证图中中文正常显示
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun", "Arial Unicode MS"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["text.color"] = "black"
plt.rcParams["axes.labelcolor"] = "black"
plt.rcParams["xtick.color"] = "black"
plt.rcParams["ytick.color"] = "black"
plt.rcParams["axes.edgecolor"] = "black"


def plot_training_curve(history, path, title="训练曲线"):
    """history: dict，键为 epoch/train_loss/val_loss 及可选指标。"""
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    epochs = history["epoch"]
    ax[0].plot(epochs, history["train_loss"], "o-", label="训练损失", color="#f97316")
    ax[0].plot(epochs, history["val_loss"], "s-", label="验证损失", color="#b91c1c")
    ax[0].set_xlabel("Epoch"); ax[0].set_ylabel("Loss"); ax[0].set_title("损失曲线")
    ax[0].legend(); ax[0].grid(alpha=0.3)

    if "val_acc" in history:
        ax[1].plot(epochs, history["val_acc"], "o-", color="#15803d", label="验证准确率")
        ax[1].set_xlabel("Epoch"); ax[1].set_ylabel("Accuracy")
        ax[1].set_title("验证集准确率"); ax[1].legend(); ax[1].grid(alpha=0.3)
    elif "val_mae" in history:
        ax[1].plot(epochs, history["val_mae"], "o-", color="#15803d", label="验证 MAE")
        ax[1].set_xlabel("Epoch"); ax[1].set_ylabel("MAE")
        ax[1].set_title("验证集平均绝对误差"); ax[1].legend(); ax[1].grid(alpha=0.3)
    plt.suptitle(title, fontsize=13)
    plt.tight_layout()
    plt.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_confusion_matrix(cm, labels, path, title="混淆矩阵", normalize=True):
    cm = np.asarray(cm, dtype=float)
    if normalize:
        cm = cm / cm.sum(axis=1, keepdims=True).clip(min=1)
    fig, ax = plt.subplots(figsize=(7.5, 6.2))
    im = ax.imshow(cm, cmap="Oranges", vmin=0, vmax=1 if normalize else cm.max())
    ax.set_xticks(range(len(labels))); ax.set_yticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=40, ha="right", fontsize=9)
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlabel("预测标签"); ax.set_ylabel("真实标签"); ax.set_title(title)
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            val = cm[i, j]
            txt = f"{val:.2f}" if normalize else f"{int(val)}"
            ax.text(j, i, txt, ha="center", va="center",
                    color="white" if val > (0.5 if normalize else cm.max() / 2) else "black",
                    fontsize=8)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    plt.tight_layout()
    plt.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_score_scatter(y_true, y_pred, path, title="评分模型预测 vs 真实"):
    fig, ax = plt.subplots(figsize=(6.2, 5.6))
    ax.scatter(y_true, y_pred, alpha=0.55, s=18, color="#f97316")
    ax.plot([0.5, 5.5], [0.5, 5.5], "--", color="#15803d", label="理想 y=x")
    ax.set_xlim(0.5, 5.5); ax.set_ylim(0.5, 5.5)
    ax.set_xticks([1, 2, 3, 4, 5]); ax.set_yticks([1, 2, 3, 4, 5])
    ax.set_xlabel("真实分数"); ax.set_ylabel("预测分数")
    ax.set_title(title); ax.legend(); ax.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
