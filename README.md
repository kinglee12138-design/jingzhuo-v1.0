# 精琢 V1.2.5（Jingzhuo V1.2.5）

**紫微斗数（天地人三盘）× 子平八字双盘合参 · 经大样本统计校准的命理推演引擎**

[![License](https://img.shields.io/badge/License-PolyForm_Noncommercial_1.0.0-red.svg)](LICENSE)
[![Docs License](https://img.shields.io/badge/Rules_%26_Charts-CC_BY--NC_4.0-orange.svg)](LICENSE-CONTENT.md)
[![Tests](https://img.shields.io/badge/Tests-162_total_(161_pass_%2B_1_optional)-brightgreen.svg)](#4-运行自动化单测162-项)
[![V1.0 Historical Unseen 80Q](https://img.shields.io/badge/V1.0_Historical_Unseen_80Q-43.8%25_Top1_%7C_73.8%25_Top2-blue.svg)](#二公开基准评测六届-240-题--v10-未学题时期历史成绩)

> ## ⚠️ 版权与非商业使用严正声明 / Copyright & Non-Commercial Use Notice
> **使用前必读 / Read before use**
>
> **中文：**
> - 本项目（**精琢 V1.0**）**仅供个人兴趣、学习、研究自用**（含非营利性学术/技术复现），不得用于任何商业目的。
> - **禁止任何商业用途**：包括但不限于付费算命/咨询服务、SaaS 托管、商业 App/小程序/网站/API 封装、广告变现与流量导流、转售、嵌入商业产品、付费课程/训练营打包售卖。未经作者书面授权，一律禁止。
> - **再分发必须保留署名「精琢 V1.0」、全部许可文本（[`LICENSE`](LICENSE)、[`LICENSE-CONTENT.md`](LICENSE-CONTENT.md)）与 [`NOTICE.md`](NOTICE.md) 声明**；禁止去除署名、冒充官方或闭源商用。
> - 代码适用 [PolyForm Noncommercial License 1.0.0](LICENSE)；文档、规则结论、校准参数与图表适用 [CC BY-NC 4.0](LICENSE-CONTENT.md)。违反非商业条款即构成著作权侵权，作者保留依法追责的一切权利。
> - **术语诚实**：本包为 **source-available（源码公开、非商业许可）**，**不是 OSI 认证的开源软件**。
>
> **English:**
> - This project (**Jingzhuo V1.0**) is for **personal interest, study and research self-use ONLY** (including non-profit academic/technical reproduction).
> - **ANY commercial use is prohibited**: paid fortune-telling/consulting services, SaaS hosting, commercial apps/mini-programs/websites/APIs, ad monetization or lead-generation, resale, embedding into commercial products, paid courses/bootcamps, etc., without prior written authorization from the author.
> - **Redistribution must retain attribution ("Jingzhuo V1.0"), all license texts ([`LICENSE`](LICENSE), [`LICENSE-CONTENT.md`](LICENSE-CONTENT.md)) and the [`NOTICE.md`](NOTICE.md) statements.** No attribution removal, no impersonation of official releases, no closed-source commercial repackaging.
> - Code: [PolyForm Noncommercial License 1.0.0](LICENSE); docs, rule conclusions, calibration parameters and charts: [CC BY-NC 4.0](LICENSE-CONTENT.md). Breach of the non-commercial terms constitutes copyright infringement; all rights reserved.
> - **Honest terminology**: this package is **source-available under non-commercial licenses**, **NOT OSI-approved open source**.

---

## ⬇️ 免安装桌面整合版下载（V1.2.5 · Mac & Windows x64）

不想折腾 Python 环境？直接下载**无密钥干净免安装整合版**（基于 **精琢 V1.2.5** 最新源码构建，完整内置八字 + 4×4 环形紫微天地人三盘、大白话岁运时间轴、通讯录与 AI 回答收藏；不含任何私人 API Key，离线排盘零费用）：

| 平台 | 一键下载 | 大小 | SHA-256 | 首次打开提示 |
| --- | --- | --- | --- | --- |
| **macOS**（Apple Silicon，macOS 13.0+） | [V1.2.5-Mac.zip](https://github.com/kinglee12138-design/jingzhuo-v1.0/releases/download/v1.2.5/V1.2.5-Mac.zip) | 20.9 MB | `ce1b5536...a7dd4fb2` | 解压双击 `精琢 V1.0.app`；若被拦截点「完成」→ 系统设置 → 隐私与安全性 →「仍要打开」 |
| **Windows 10 / 11**（x64 便携版） | [V1.2.5-Windows-x64.zip](https://github.com/kinglee12138-design/jingzhuo-v1.0/releases/download/v1.2.5/V1.2.5-Windows-x64.zip) | 15.1 MB | `77c05619...326290b1` | **务必右键「全部解压缩」**再双击 `精琢V1.0.exe`；若弹 SmartScreen 点「更多信息 → 仍要运行」 |

- 完整校验与更新说明：[`v1.2.5 Release`](https://github.com/kinglee12138-design/jingzhuo-v1.0/releases/tag/v1.2.5)（历史旧版 [`v1.1.0`](https://github.com/kinglee12138-design/jingzhuo-v1.0/releases/tag/v1.1.0) / [`v1.0.0`](https://github.com/kinglee12138-design/jingzhuo-v1.0/releases/tag/v1.0.0) 仍保留归档）。
- 如需 AI 解盘，打开后在右上角「API 设置」填写自己的 API Key 即可（仅限个人兴趣与非商业研究）。
- 提示：Windows x64 整合版在 macOS 上交叉编译并完成 PE32+ / 依赖 / 后端冒烟校验，尚未在真实 Windows 10/11 实机双击实测。

---

## 🆕 最新版本更新：精琢 V1.2.5（2026-12-28）

在完整保留核心排盘算法、冻结校准权重（`calibration_params.json`）与紫微斗数规则（`ziwei_rules.md`）的基础上，V1.2.5（含 V1.2.0–V1.2.5 连续打磨）完成了桌面与 Web 前后端的体验与诚实表达全面升级：

1. **全时间轴自然大白话表达**：将时间轴主卡改为自然直白的人话（「往好里看 / 要留心」），去掉主卡百分比与晦涩统计术语，把具体干支十神与跨库统计依据收入折叠区按需查看。
2. **十年大运底色与未知时辰严格隔离**：新增十年大运视觉底色与温和节奏摘要；未提供出生时辰（`hour_known=false`）时严格隔离时柱，不再误按 12:00 推算或泄露时柱。
3. **3 张静态实证辟谣安抚卡**：针对「命里带三刑」「比劫穿夫妻宫」「命里没财库」提供基于自建干净样本的实证辟谣卡，并如实补充外部公开研究对照（按实际样本量标注「上万人 / 五千多人 / 三千多份」，明确注明**「对方原始数据暂未复核」**）。
4. **细问 AI 先写实际经历**：点击时间轴任意年份可一键带入大白话追问草稿，提示先填写当年真实发生的事，再结合排盘客观对照，不硬圆、好坏都讲。
5. **交互与性能打磨**：新增出生时间滚轮选择、四柱逐字点选；外链字体改为异步加载，首屏响应更轻快；新增 `pytest.ini`，自动化回归单测扩充至 162 项（161 必过 + 1 可选外部数据集）。

### 此前引擎增量：V5.4 / V5.5（2026-12-25）

在不改动原有校准权重、紫微斗数规则及核心排盘逻辑的前提下，`bazi_calibration.py` 与 `evidence.md` 已合入 5 条经跨库 BH 校正（`q <= 0.05`）的八字流年辅助风险信号（均带共振去重与非铁断护栏，详见 [`evidence.md`](evidence.md)）：
- **V5.4-B1（`day_branch_xing`）**：流年地支刑日支（严格 7 组异支相刑，显式排除 `辰/午/酉/亥` 自刑；灾病/外伤/交通出行辅助提示）；
- **V5.4-B9（`male_rob_wealth_year`）**：男命流年天干劫财（仅男命适用；合作分财/破财轻提示，跨三套独立样本同向通过）；
- **V5.5-S1（`day_branch_chong_xing_hai`）**：流年支对日支冲/刑/害（6 冲 + 7 组异支相刑 + 6 害，排除自刑；灾病/手术/意外辅助提示，与 B1/三刑/K9 共振不叠算）；
- **V5.5-S2（`strong_bijie_loss_year`）**：身强（独立扶抑实证口径 `compute_s56max_strength > 0`）逢流年天干或地支本气比肩/劫财（破财/意外支出辅助提示，与 B9 共振不叠算）；
- **V5.5-K9（`male_day_branch_po`）**：男命流年支破日支（6 对相破，仅男命适用；事业波动/破财辅助提示，巳申与 B1 共振不叠算）；
- 同期一次性预注册检验的 **V2.1 20 条复合规则结果 0/20 未过硬线**，未合入正式引擎；多项年龄周期假象及未过线口诀已记入 [`evidence.md`](evidence.md) 打假黑名单；历史同模型受控回归统计见 [`benchmarks/V5.5_2021_2024_summary.md`](benchmarks/V5.5_2021_2024_summary.md)。

---

## 一、项目初心

**所有人都应该有资格、也有靠谱的工具去探究自己的命——君子应该知命。**

市面上不少算命 AI 为了跑分好看，专门拿比赛题库反复刷题调参（工程上叫**过拟合**），导致表面分数高得吓人、一到真实看盘却一塌糊涂。为了杜绝这种情况，**精琢 V1.0** 的核心规则与概率校准全部基于**数千个真实命例与上万人年流年样本**提炼，并刻意将最新的 **2023、2024 两届共 80 题完全留作 100% 纯未见盲测**——先公开封存 SHA-256 再核对官答，核分后绝不回头调参，用真未见成绩接受实战检验。

---

## 二、公开基准评测（六届 240 题 · V1.0 未学题时期历史成绩）

> **⚠️ 评测口径更新说明（2026-12-28）**：
> 以下六届 240 题跑分均为 **精琢 V1.0 未学题时期的历史成绩**（原始封存预测 JSON 与 SHA-256 保持原样不篡改，仅作历史归档与公开复核），**不再作为 V1.2.5 及后续新版本的能力证明**。后续版本的迭代验收改以**真实干净样本库与独立封存批次**为准，不再以历届算命师大赛成绩打分。

> **历史评测口径声明**：
> 1. 以下成绩均基于 **精琢 V1.0 冻结版引擎 + Gemini 底座模型**（切换不同底座模型会导致得分浮动，见下方多模型对照表）。
> 2. **严格分栏**：2018–2021（160 题）为历史开发集统一回归；**2023–2024（80 题）为 100% 纯未见留出盲测**（先封存预测 JSON 与 SHA-256 后首次核分，核分后零调参）。
> 3. **版权尊重**：全球算命师大赛原题与官方答案图版权归主办方 HKJFMA 所有，本仓库**不二次分发原题文本与答案图**，仅公开本引擎的 6 届封存预测 JSON、SHA-256、聚合指标汇总与评分脚本供独立复核（见 [`NOTICE.md`](NOTICE.md)）。
> 4. **数字一致性**：本节全部命中数与 p 值以 [`benchmarks/benchmark_summary.json`](benchmarks/benchmark_summary.json) 为准；p 值为精确二项分布单边检验（Top-1 基线 0.25、Raw Top-2 基线 0.5），可用 [`benchmarks/score_benchmark.py`](benchmarks/score_benchmark.py) 自备官答独立重算。
> 5. **与实测基线代码一致性**：本发布包全部核心排盘、校准与规则文件（`bazi_pan.py` SHA-256 `d8ed3b11bd7f8ceb...`、`bazi_calibration.py`、`calibration_params.json`、`sizhu_reverse.py`、`ziwei_rules.md`、`evidence.md`、`spec/`）与封存评测基线 **100% 字节完全一致**；`app.py` 仅将文件头注释与启动横幅中的内部代号改为「精琢 V1.0」（+10B），另加前端展示名与单测自包含路径调整，**零排盘算法、零规则、零提示词逻辑改动**（完整差异清单见 [`benchmarks/README.md`](benchmarks/README.md#六与实测基线代码一致性说明)）。

![精琢 V1.0 六届 240 题跑分 vs 当年人类冠军线](docs/charts/01_benchmark_6editions_vs_champion.png)

### 1. 六届 240 题完整成绩表（对照当年人类全球冠军线）

2018–2024 年 6 届公开完整题面（不含官网未留题的 2022）中，**人类全球冠军平均跳水分为 `15.7 / 30`（得分率 `52.2%`）**：

| 赛事与数据属性 | 题数 | 精琢 Top-1 | 精确 `p` 值 | 精琢跳水 (`/30`) | 当年人类冠军线 (`/30`) | 相对表现 | Raw Top-2 (`/40`) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2018 第 9 届（开发集回归） | 40 | **23/40 (57.5%)** | `1.23e-5` | **18/30 (60.0%)** | 15/30 (50.0%) | 🥇 **超越冠军 +10.0pp** | 29/40 (72.5%) |
| 2019 第 10 届（开发集回归） | 40 | **21/40 (52.5%)** | `1.75e-4` | **16/30 (53.3%)** | 15/30 (50.0%) | 🥇 **超越冠军 +3.3pp** | 30/40 (75.0%) |
| 2020 第 11 届（开发集回归） | 40 | **18/40 (45.0%)** | `4.65e-3` | **13/30 (43.3%)** | 13/30 (43.3%) | 🥇 **并列全球冠军** | 22/40 (55.0%) |
| 2021 第 12 届（开发集回归） | 40 | **16/40 (40.0%)** | `2.62e-2` | **12/30 (40.0%)** | 16/30 (53.3%) | 历史旧版最佳曾平冠 `16/30` | 27/40 (67.5%) |
| **▶ 开发集 4 届汇总** | **160** | **78/160 (48.75%)** | **`8.29e-11`** | 均 14.8/30 | 均 14.8/30 | **3 冠 / 4 届** | **108/160 (67.50%)** |
| ★ 2023 第 14 届（100% 纯未见） | 40 | **15/40 (37.5%)** | `0.0544` | **11/30 (36.7%)** | 15/30 (季军 13/30) | 距季军线差 2 分 | **30/40 (75.0%)** |
| ★ 2024 第 15 届（100% 纯未见） | 40 | **20/40 (50.0%)** | `0.00057` | **16/30 (53.3%)** | 20/30 (季军 18/30) | 距季军线差 2 分 | **29/40 (72.5%)** |
| **★ 纯未见 2 届汇总（80 题）** | **80** | **35/80 (43.75%)** | **`1.96e-4`** | 均 13.5/30 | 均 17.5/30 | *(严剔 2024 Q1: 34/79=43.0%)* | **59/80 (73.75%)** |
| *(参考) 六届 240 题合计* | *240* | *113/240 (47.08%)* | *`1.21e-13`* | *均 14.3/30* | *均 15.7/30* | *开发 vs 纯未见 p=0.464 无过拟合* | *167/240 (69.58%)* |

- **封存预测与 SHA-256 独立复核**：见 [`benchmarks/README.md`](benchmarks/README.md)、[`benchmarks/SHA256SUMS.txt`](benchmarks/SHA256SUMS.txt) 与 [`benchmarks/benchmark_summary.json`](benchmarks/benchmark_summary.json)。

### 2. 六大领域能力画像 & 同八字双分支覆盖

同一个八字在不同出身与人生选择下，完全可能走入**同源的另一种人生分支**。在 2023–2024 两届纯未见 80 题中：
- **单选 Top-1**：**`43.8%`**（35/80，`p = 0.0002`）
- **严格同源 Top-2**（人工逐题剔除思路相反或跨度过大选项）：**`60.0%`**（48/80）
- **宽口径 Raw Top-2**：**`73.8%`**（59/80，`p = 1.26e-5`）
- **非锁年综合断事**（出身、学历、婚恋、事业、性格、健康，n=45）：Top-1 **`55.6%`** / Top-2 **`82.2%`**；诚实披露短板为**单年精准锁年**（Top-1 `28.6%` / Top-2 `62.9%`），将作为后续版本重点攻关方向。

![精琢 V1.0 六大领域能力画像与双分支覆盖](docs/charts/02_domains_and_same_source_top2.png)

### 3. 多底座模型镜像对照（同一引擎输入 · 2018 40 题）

| 组合（精琢引擎 + 底座模型） | Top-1 | 官方跳水总分 | Raw Top-2 |
| --- | --- | --- | --- |
| `精琢 V1.0 引擎 + Gemini` | 19/40 *(冻结版 23/40)* | 14/30 *(冻结版 18/30)* | 26/40 *(冻结版 29/40)* |
| `精琢 V1.0 引擎 + Qwen4-Max` | **17/40 (42.5%)** | **13/30（🥉 季军线）** | **29/40 (72.5%)** |
| `精琢 V1.0 引擎 + DeepSeek V4.1-Flash` | **15/40 (37.5%)** | 11/30 | **28/40 (70.0%)** |

---

## 三、去伪存真：紫微与八字实证「真秘籍 vs 伪口诀」

通过数千个真实命例与上万人年流年样本的统计学交叉验证，本项目沉淀出了一批经得起留出集考验的真规律，并彻底淘汰了二十余条流传甚广却在大数据中归零或反向的伪口诀：

![紫微斗数实证真秘籍与伪口诀](docs/charts/03_ziwei_verified_rules_vs_myths.png)

![子平八字实证真秘籍与伪口诀](docs/charts/04_bazi_verified_rules_vs_myths.png)

### 公开脱敏研究包（[`research/`](research/README.md)）

为了方便社区公开复核统计方法、预注册过程与形式化规则检验，本仓库自 2026-12-28 起同步公开脱敏研究包 [`research/`](research/README.md)（**不含任何原始命例文本、他人隐私生辰、原书 OCR 或大赛题库**，同样仅限个人兴趣与非商业研究、禁止商用、不得侵权）：

- **大样本预注册检验**：深度挖掘 C1–C6（5 项主检验 0 过线、4 项样本不足降级，[`deep_mining_C1_C6/`](research/deep_mining_C1_C6/)）、入职/升职/考上 R1–R7（0/21 过硬线，[`jobentry_R1_R7/`](research/jobentry_R1_R7/)）、外部公开实证复核 A1–A9（0/9 过线，[`a7plus1_study/`](research/a7plus1_study/)）及早期多轮挖掘报告（[`mining_reports/`](research/mining_reports/)）。
- **吕氏封存考场唯一一次开封**：18 项预注册主检验中仅 2 项同源重洗复核过筛（`S2`/`K9`）、7 项未过、9 项因样本不足降级，`L-16` 实测 `0.684` 全线落空（[`lvshi_seal_and_confirm/`](research/lvshi_seal_and_confirm/)）。
- **公版古籍笔记与 V3 形式化原型**：公版古籍研习笔记（[`classics_study_notes/`](research/classics_study_notes/)）及可独立复现的 V3 规则检查原型（《穷通宝鉴》120 格 6 错 5 偏提案、紫微 259,200 组穷举与戊癸合相神消融，[`v3_lean_core/`](research/v3_lean_core/)）。

---

## 四、快速开始

### 1. 安装依赖（需要 Python 3.9+）

```bash
pip install -r requirements.txt
```

### 2. 配置大模型 API Key（可选；不配置也可使用全部排盘、双盘精算与提示词预览）

```bash
cp .env.example .env
# 方式 A：启动后在浏览器右上角设置页直接填入任意 OpenAI 兼容 Base URL 与 API Key
# 方式 B：设置环境变量 AIXIANGFA_EVAL_ENV 指向你的本地密钥文件
```

### 3. 启动本地 Web 服务

```bash
python3 app.py
# 浏览器访问 http://127.0.0.1:5050
# 如需更换端口（例如避开已占用的 5050）：PORT=5051 python3 app.py
```

### 4. 运行自动化单测（162 项）

162 项用例中 161 项为包内必过用例（含 V5.4/V5.5 风险信号、V1.2.1–V1.2.5 大白话时间轴与辟谣卡、日期校验、通讯录与桌面环境隔离等专项回归）；另 1 项为可选的外部实盘数据集往返验证，未配置数据集时自动跳过（不影响发布包自包含性）。

```bash
python3 -m pip install pytest   # 如尚未安装
PYTHONPATH=".:tests" python3 -m pytest tests/ --import-mode=importlib -q
# 预期：161 passed, 1 skipped
# 或使用标准库：python3 -m unittest discover -s tests -v
```

---

## 五、项目目录结构

```text
jingzhuo-v1.0/
├── app.py                      # Flask 服务、双盘合参提示词组装、ECE 校准与流式 AI 解读
├── bazi_pan.py                 # 子平八字排盘、节气交节、十神旺衰、大运流年精算
├── bazi_calibration.py         # 外折概率校准（ECE）与特征信号打分器
├── calibration_params.json     # 冻结统计校准参数
├── sizhu_reverse.py            # 四柱干支反推公历日期
├── ziwei_rules.md              # 紫微斗数天地人三盘实证断命规则书
├── evidence.md                 # 规则统计倍率与证据归档
├── pytest.ini                  # pytest 测试发现配置（仅扫描 tests/）
├── requirements.txt            # Python 依赖（flask、lunar-python）
├── .env.example                # 可选 API Key 环境变量模板（切勿提交真实密钥）
├── .gitignore                  # 忽略缓存、密钥、私有数据集与本地备份
├── spec/                       # 结构化规则注册表（rules.json）、提示词编译器与核对清单
├── static/                     # 前端零构建页面脚本、样式与离线 iztro.min.js
├── templates/index.html        # 单页交互排盘界面
├── tests/                      # 162 项自动化回归与不变性单元测试（161 必过 + 1 可选）
├── benchmarks/                 # V1.0 未学题时期六届封存预测 JSON、SHA256SUMS.txt、历史汇总与评分脚本
├── docs/charts/                # 精琢 V1.0 四张 2x Retina 高清发布图（PNG + SVG）
├── research/                   # 公开脱敏研究包（预注册统计汇总、吕氏一次开封报告、古籍笔记与 V3 形式化原型；不含原始命例与隐私生辰）
├── LICENSE                     # PolyForm Noncommercial License 1.0.0 全文（代码，严禁商用）
├── LICENSE-CONTENT.md          # CC BY-NC 4.0 中文说明 + 英文原文指引（文档/规则/参数/图表）
├── NOTICE.md                   # 侵权边界与免责声明（再分发必须保留）
└── THIRD_PARTY_NOTICES.md      # 第三方组件原许可全文（iztro MIT / lunar-python MIT / Flask BSD-3）
```

*引擎代码文件保持顶层相对路径布局（`BASE_DIR` 相对寻址），请勿移动 `app.py`、`bazi_pan.py`、`bazi_calibration.py`、`sizhu_reverse.py`、`calibration_params.json`、`spec/`、`static/`、`templates/`、`ziwei_rules.md` 的相对位置。*

---

## 六、侵权边界与免责声明（专节摘要，全文见 [`NOTICE.md`](NOTICE.md)）

1. **包内不含**：原始命例与个人出生数据、扫描古籍 PDF 与书籍原文、公众号案例、大赛题面与官答全文。`benchmarks/` 仅含聚合指标、本引擎封存预测 JSON、SHA-256 与评分脚本。
2. **规则原创性**：规则文本为作者基于自有大样本统计的**自研实证表述**；致谢传统典籍与公开社区的灵感来源，但不复制任何受版权保护的原文。
3. **使用者义务**：不得用本包侵犯第三方版权/隐私，**尤其禁止未经同意收集他人出生数据或拿他人出生数据牟利**；再分发必须保留署名、许可与声明。
4. **免责**：输出仅供**命理研究/娱乐参考**，不构成任何医疗、法律、投资或人生重大决策建议；软件按「现状」提供，无任何担保。
5. **第三方组件**（iztro、lunar-python、Flask）按其原许可授权；**整体组合包**按本包非商业许可分发。

---

## 七、许可协议

- **源代码**：[PolyForm Noncommercial License 1.0.0](LICENSE) —— 标准非商业许可，**仅限个人兴趣、学习与非商业研究，严禁任何商业用途**。本包为 source-available，非 OSI 认证开源。
- **文档、规则结论、校准参数与图表**：[CC BY-NC 4.0（署名-非商业性使用 4.0 国际）](LICENSE-CONTENT.md)，中文说明 + 英文原文指引。
- **第三方组件声明**：[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)（含 iztro/lunar-python MIT 原文许可与版权行）。
- **侵权边界与免责声明**：[`NOTICE.md`](NOTICE.md)。
- **商业授权**：任何商业使用须事先联系作者签署书面许可；未经授权商用即构成侵权，许可自动终止，作者保留依法追责的一切权利。