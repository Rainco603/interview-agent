# Interview-Agent · 计算机岗位笔试面试智能体

> 基于「西瓜书」机器学习课程的综合项目：融合**自训练 TextCNN 深度学习模型**、题库检索增强（RAG-lite）、
> SQLite 长期记忆与面试规划状态机，面向计算机相关岗位笔试 / 面试的一站式智能体。
> 不是简单调用大模型 API 聊天，而是把深度学习模型与「出题—作答—评分—反馈—错题—报告」业务闭环深度结合。

## 一、功能一览

| 模块 | 说明 | 背后的 AI / 数据能力 |
| --- | --- | --- |
| 智能问答 | 输入任意面试题，自动识别方向/题型并检索参考答案，展示思考轨迹与来源 | TextCNN 多任务分类 + TF-IDF 检索增强 |
| 模拟面试 | 选方向/难度/题量，逐题作答、AI 评分、要点级反馈、自动总结报告 | 面试状态机 + 评分模型 + 长期记忆 |
| 智能评分 | 对任意作答打 1–5 分，给出等级、建议与遗漏要点 | TextCNN 回归评分模型 + 评分要点覆盖率分析 |
| 题库检索 | 192 道高频真题，覆盖 8 大方向，支持方向/难度/关键词筛选 | 字符 n-gram TF-IDF 余弦检索 |
| 错题本 | 低于 3 分自动收录，可标记掌握，形成个性化复习清单 | SQLite 长期记忆 |
| 学习报告 | 8 方向掌握度雷达图、平均分/练习次数柱状图、最近练习记录 | 练习记录聚合统计 |
| 代码库 | 12 段算法/ML 模板，可在线运行（限时、危险调用拦截） | 受限 Python 子进程运行器 |

## 二、技术栈

- **深度学习**：PyTorch（CPU 即可）、字符级 TextCNN（多任务分类 + 回归评分）
- **机器学习**：scikit-learn（TF-IDF、余弦相似度、分类报告/混淆矩阵）
- **后端**：Flask（REST API + 托管前端）
- **前端**：原生 HTML/CSS/JavaScript（无 CDN、无构建、可离线），SVG 手绘雷达图
- **存储**：SQLite（会话、消息、练习记录、错题本、学习画像）
- **数据**：192 道人工整理高频面试题 + 3080 条领域模板合成题 + 1920 条仿真评分作答（训练 1440 / 验证 240 / 测试 240）

## 三、快速开始（Windows）

### 方式 A：双击运行（推荐）

双击项目根目录下的 **`run.bat`**，脚本会自动创建虚拟环境、安装依赖并启动服务，
随后自动打开浏览器访问 <http://127.0.0.1:5000>。

### 方式 B：命令行运行

```powershell
cd D:\interview-agent
py -3.14 -m venv --system-site-packages venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe run.py
```

> 若本机没有 PyTorch，先安装 CPU 版：
> `.\venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu`

启动后浏览器打开 <http://127.0.0.1:5000> 即可。

### 运行注意事项与常见问题（重要）

- **黑色命令行窗口要一直开着**：双击 `run.bat` 后弹出的黑窗口就是后端服务，**可以最小化，但不要点右上角 × 关闭**；一旦关闭，服务停止，已打开的网页再点提问 / 提交就会提示 `Failed to fetch`，或在页面顶部出现红色“无法连接本地服务”横幅。
- **网页提示 `Failed to fetch` / “无法连接本地服务”**：说明后端当前没在运行。请重新双击 `run.bat`，等它自动打开浏览器；若用的是之前留下的旧标签页，按 **Ctrl + F5** 强制刷新以加载最新前端脚本。
- **首次运行**会自动创建 `venv` 并安装依赖（约几分钟，取决于网络），看到黑窗口出现 `Running on http://127.0.0.1:5000` 后再操作网页；之后再次双击通常几秒即可启动。
- **端口被占用**（提示 5000 无法监听）：说明已有一个本系统在运行，先关闭旧的黑窗口；或换端口启动：`set PORT=5001 && run.bat`，再访问 <http://127.0.0.1:5001>。
- 前端内置连接状态守护：后端断开时页面顶部会出现红色提示条，后端恢复后自动消失。

## 四、重新训练模型（可选）

仓库已附带训练好的模型 `app/models/classifier.pt`、`scorer.pt` 与词表 `vocab.json`，
**直接运行无需训练**。如需复现训练过程：

```powershell
# 1. 重建数据集（人工题库增强 + 合成数据 + 仿真评分数据）
.\venv\Scripts\python.exe -m app.ml.build_data
# 2. 训练多任务分类模型（方向 8 类 + 题型 7 类）
.\venv\Scripts\python.exe -m app.ml.train_classifier
# 3. 训练作答评分回归模型
.\venv\Scripts\python.exe -m app.ml.train_scorer
```

训练曲线、混淆矩阵与指标输出在 `outputs/` 目录。

## 五、公网部署

GitHub Pages 仅用于静态展示，不能运行 Flask 后端。完整应用可使用仓库根目录的
`render.yaml` 在 Render 上创建 Web Service：

1. 打开 <https://render.com/deploy?repo=https://github.com/Rainco603/interview-agent> 并登录 Render；
2. 选择 Blueprint，确认 `interview-agent` 服务并部署；
3. 部署完成后 Render 会提供公开的 `https://*.onrender.com` 地址。

公网环境会设置 `PUBLIC_DEPLOY=1`，此时在线代码执行接口会关闭，避免在公共服务器上运行任意用户代码；
本地运行时该变量默认关闭，代码库的完整运行功能仍然可用。

## 六、目录结构

```
interview-agent/
├── run.py                     # 启动入口（Flask + 自动开浏览器）
├── run.bat                    # Windows 一键运行脚本
├── seed_demo.py               # 演示数据播种 + 端到端冒烟测试（可选）
├── requirements.txt
├── app/
│   ├── config.py              # 路径、8 方向 / 7 题型 / 3 难度标签体系
│   ├── server.py              # Flask REST API
│   ├── data_loader.py         # 题库 / 代码片段 / jsonl 加载
│   ├── data/
│   │   ├── bank/*.json        # 8 个方向共 192 道面试题
│   │   ├── code_snippets.json # 12 段代码模板
│   │   ├── classifier_*.jsonl # 分类数据集
│   │   ├── scorer_*.jsonl     # 评分数据集
│   │   ├── dataset_stats.json
│   │   └── interview_agent.db # SQLite（运行后生成）
│   ├── ml/                    # 深度学习与数据构建
│   │   ├── vocab.py           # 字符级词表
│   │   ├── model.py           # MultiTaskTextCNN / AnswerScorer
│   │   ├── dataset.py         # PyTorch Dataset
│   │   ├── synth.py           # 领域术语 + 题型模板合成器
│   │   ├── qtype.py           # 题型规则标注（标签口径）
│   │   ├── build_data.py      # 数据集构建 / 增强 / 划分
│   │   ├── train_classifier.py
│   │   └── train_scorer.py
│   ├── agent/                 # 智能体
│   │   ├── memory.py          # SQLite 短期/长期记忆
│   │   ├── tools.py           # 检索 / 分类 / 评分 / 代码工具
│   │   └── core.py            # 编排：感知-记忆-规划-工具-行动
│   ├── models/                # 训练好的模型权重与词表
│   ├── templates/index.html
│   └── static/{css,js}/
├── outputs/                   # 训练曲线、混淆矩阵、指标 JSON
└── docs/                      # 项目说明文档(md/docx)、screenshots 软件截图、images 训练图表
```

## 六、REST API 速览

| 方法 | 路径 | 功能 |
| --- | --- | --- |
| GET | `/api/health` | 服务与模型加载状态 |
| GET | `/api/meta` | 方向/题型/难度标签 |
| GET | `/api/questions?category=&difficulty=&q=&top_k=` | 题库列表/检索 |
| POST | `/api/classify` | 文本方向+题型分类 |
| POST | `/api/score` | 作答评分 |
| POST | `/api/interview/start` | 开始模拟面试 |
| POST | `/api/interview/<sid>/answer` | 提交答案并评分 |
| POST | `/api/interview/<sid>/end` | 结束并生成报告 |
| GET | `/api/wrongbook` | 错题本 |
| POST | `/api/wrongbook/<qid>/master` | 标记掌握 |
| GET | `/api/report` | 学习报告 |
| GET/POST | `/api/code/list`、`/api/code/run` | 代码库与运行 |
| POST | `/api/chat` | 统一对话入口（意图路由） |

## 七、演示数据与截图

- 首次启动会自动建库；`app/data/interview_agent.db` 已附带一份演示数据（23 条练习、7 道错题、8 方向掌握度），
  打开「学习报告 / 错题本」即可看到完整效果。删除该 db 文件后重启会自动重建为空库。
- 想重新播种演示数据，可在服务启动后运行：`.\venv\Scripts\python.exe seed_demo.py`（走真实 HTTP 接口，
  自动完成 8 个方向的分层模拟面试并打印报告）。
- 前端支持演示深链，便于一键复现截图：`/?demo=qa#qa`、`/?demo=score#score`、
  `/?demo=interview#interview`、`/?demo=interview_done#interview`、`/?demo=bank&q=HashMap#bank`、`/?demo=code#code`。
- 全套软件截图见 `docs/screenshots/`，训练曲线与混淆矩阵见 `docs/images/` 与 `outputs/`。

## 八、说明

- 所有数据、模型、数据库均保存在项目目录 `D:\interview-agent` 内，不向系统目录写入。
- 代码运行器仅用于教学演示，带 5 秒超时与危险调用拦截，请勿运行不可信代码。
- 详细设计、数据与实验结果见 `docs/项目说明文档.md`（同名 `.docx` 为可提交的 Word 版本）。
