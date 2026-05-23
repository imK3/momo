# momo — 墨墨英语陪练

一个小工具：从**墨墨开放 API** 拉今日单词 → 估算每个词的**成熟度** → 把薄弱词喂给 Claude 做**英文对话 + 考研例句精讲**。

不再单独背词。背完之后看你**能不能用**。

---

## 学习闭环

1. 在墨墨 App 完成今天的复习（必须，否则 API 当日无数据）
2. 在终端跑：
   ```bash
   momo session --limit 10
   ```
3. 把输出贴给 Claude
4. Claude 会基于今天最薄弱的词，给你 **3–5 段考研真题 / 外刊节选**（含出处）
5. 你读 → 不懂的句子 / 表达直接问 → Claude 拆解 → 反复

---

## 命令

| 命令 | 作用 |
|---|---|
| `momo progress` | 今日完成数 / 总数 / 学习时长 |
| `momo today` | 今日所有词 + 成熟度（按 order） |
| `momo weak --limit N` | 最薄弱的 N 个词（成熟度升序） |
| `momo stuck` | 顽固词（`STICKING` 标签） |
| `momo session --limit N` | 给 Claude 的对话简报（Markdown） |

任何列表命令加 `--json` 输出机器可读 JSON。

示例：
```bash
$ momo weak --limit 5
word                 mat   band       cnt  last                   tags
--------------------------------------------------------------------------
ostensible          0.10  weak         4  FORGET                 STICKING
vex                 0.20  weak         2  VAGUE                  -
preclude            0.32  fragile      3  VAGUE                  -
...
```

---

## 成熟度算法（`momo/study.py`）

墨墨 API 不直接给成熟度，所以基于 `tags / last_response / study_count` 推算 0–1 分：

| 情况 | 成熟度 |
|---|---|
| 含 `WELL_FAMILIAR` 标签 | 1.0（用户已标注熟知） |
| 含 `STICKING` 标签 | 0.1（顽固词，最该练） |
| 其他 | 60% × `last_response` 分 + 40% × `min(study_count, 6)/6` |

`last_response` 映射：`WELL_FAMILIAR=1.0 / FAMILIAR=0.75 / VAGUE=0.35 / FORGET=0.0 / CANCEL_WELL_FAMILIAR=0.5`。

band 分档：`mature ≥0.80` · `developing ≥0.50` · `fragile ≥0.25` · `weak <0.25`。

要调，改 `RESPONSE_SCORE` 和 `STUDY_COUNT_CAP` 即可。

---

## 安装

要求 Python 3.10+。

```bash
pip install -e .
cp .env.example .env       # 编辑填入 MAIMEMO_TOKEN
momo today
```

`.env` 已 gitignore。CLI 自动加载它，不需要额外 `source`。

---

## 文件

```
.
├── README.md
├── pyproject.toml
├── .env.example
└── momo/
    ├── __init__.py
    ├── client.py   # API 客户端 + 数据类
    ├── study.py    # 成熟度评分 / 薄弱词筛选
    └── cli.py      # 命令行入口
```

每个文件 < 200 行。仅一个外部依赖：`httpx`。

---

## API 参考

- Base: `https://open.maimemo.com/open`
- Auth: `Authorization: Bearer {MAIMEMO_TOKEN}`
- 频控: 10s/20 · 60s/40 · 5h/2000
- 前提: App 开启自动同步，且当日打开过 App 触发初始化

本工具只用了三个公测接口：
- `POST /api/v1/study/get_study_progress`
- `POST /api/v1/study/get_today_items`
- `POST /api/v1/study/query_study_records`
