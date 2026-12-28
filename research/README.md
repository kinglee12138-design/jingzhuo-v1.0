# 精琢公开脱敏研究包（`research/`）

> **⚠️ 使用边界、版权与隐私声明（使用前必读）**
> - 本目录所有代码适用顶层 [PolyForm Noncommercial License 1.0.0](../LICENSE)，所有文档、研习笔记、统计汇总与参数适用 [CC BY-NC 4.0](../LICENSE-CONTENT.md)，并受 [`NOTICE.md`](../NOTICE.md) 约束：**仅限个人兴趣、学习与非商业研究自用，严禁任何商业用途，不得侵权**。
> - **隐私与版权红线**：本公开研究包**仅包含脱敏后的预注册文档、统计汇总、公版古籍研习笔记、纯形式化检查原型与复现脚本**；**原始命例文本、他人隐私生辰/四柱/个人经历、第三方书籍 OCR 原文与个案摘录、算命师大赛原题与官答均未公开**（详见文末「明确排除项」）。
> - **统计解读红线**：所有群体统计结果（`O/E`、换盘 `p` 值、`BH-q` 值）仅反映历史语料中的群体相关性，**不代表个人绝对概率、因果关系或确定性预言**；亦**绝不因八字/杂源案例库的统计结果否定或削弱紫微斗数体系**。

---

## 一、总目录一览

| 目录 | 主题 | 核心内容与可复核产物 |
| --- | --- | --- |
| [`deep_mining_C1_C6/`](deep_mining_C1_C6/) | 深度挖掘二次探索（C1–C6） | `PREREG.md`、`locked_inputs.sha256`、`outputs/{event_inventory.md,results.md,results.json}`、`scripts/` |
| [`jobentry_R1_R7/`](jobentry_R1_R7/) | 入职 / 升职 / 考上预注册检验（R1–R7） | `PREREG.md`、`results.md`、`run.py` |
| [`a7plus1_study/`](a7plus1_study/) | 外部公开实证研究复核（A1–A9） | `PREREG.md`、`HYPOTHESES_CATALOG.md`、`locked_inputs.sha256`、`outputs/{event_feasibility.md,results.md,results.json}`、`scripts/{a7plus1_features.py,run_a7plus1_eval.py}` |
| [`lvshi_seal_and_confirm/`](lvshi_seal_and_confirm/) | 吕氏封存考场清单与唯一一次正式开封（18 项） | `sealed/{SEAL_MANIFEST.md,SHA256SUMS.txt}`、`PREREG.md`、`FEATURES.md`、`README.md`、`UNSEAL_SUMMARY.md`、`locked_inputs.sha256`、`review_approval.json`、`scripts/`、`results_once/{OPENED.json,results.json,results.sha256}` |
| [`classics_study_notes/`](classics_study_notes/) | 公版古籍经典研习笔记 | `ATTRIBUTION.md`、`00_总纲与冲突对照.md`、`ChatGPT_子平真诠.md`、`DeepSeek_穷通宝鉴.md`、`Gemini_滴天髓.md`、`Kiro_三命渊海与紫微形式化.md` |
| [`v3_lean_core/`](v3_lean_core/) | 精琢 V3 第一阶段形式化规则检查原型 | 藏干底本对照、穷通 120 格审校与补丁提案、紫微 259,200 组穷举、相神戊癸合消融、报告与测试 |
| [`mining_reports/`](mining_reports/) | 早期多轮跨库统计挖掘与独立复核报告 | `independent_checks.md`、`r1.md`、`r2.md`、`r3.md`、`r5.md` |

---

## 二、通俗结论摘要（实事求是，不夸大、不藏短板）

### 1. 深度挖掘 C1–C6（`deep_mining_C1_C6/`）
- 在 2,075 例干净精标库（70/30 命主级切分 + 单岁年龄×出生年代标准化 + 500 次换盘检验）上，先写死预注册公式再开锁：
- 进入主 BH 校正的 **5 条经典组合规则（C1、C2、C3、C4a、C4b）全部未过线（0 过线）**——身旺财弱/官弱取救、原局病药通关以及把盖头/截脚折扣叠到 S1/S2 上，均未能稳赢同龄基线与换盘零分布。
- 另有 **4 条（C5a、C5b、C6a、C6b）因条件过窄、样本量/期望值低于预注册硬门槛自动降级为「不可证伪」**（仅作描述记录，不因单案严丝合缝就外推为普遍规律）。

### 2. 入职 / 升职 / 考上 R1–R7（`jobentry_R1_R7/`）
- 7 条传统事业断法 × 3 类结局（共 21 项预注册检验）：**0 项过硬线**（BH 校正后全部 `q > 0.50`）。
- 仅在升职组发现两条温和线索：**R2 官星年**（`1.16 [1.01, 1.32]`, 换盘 `p = 0.006`）与 **R4 官印相见**（`1.14 [1.00, 1.29]`, 换盘 `p = 0.010`），留待独立外部样本复核，未合入现行引擎。

### 3. 外部公开实证研究复核 A1–A9（`a7plus1_study/`）
- 对照外部公开实证文集构造 **A1–A9** 九项预注册检验（Discovery 1,454 例 / Holdout 621 例 + 500 次同性别同年换盘）：**0 / 9 过线**（未过或复现黑名单无显著效应 8 项；`A4` 夫妻宫一冲一合因覆盖率仅 1.53%、期望 `E < 15` 自动降级 1 项）。
- 同步复核旧证据册 `[L-16]`（大运父财墓/母印墓与丧亲）：在 2,075 例干净精标库双轨控龄重算后，由早期高估的 `2.14x` 回归至 `1.31x`（Full `p_pois = 0.2451`、`p_swap = 0.0739`），主检验 `A1` Discovery 仅 `0.95` 未过。

### 4. 吕氏封存考场唯一一次正式开封（`lvshi_seal_and_confirm/`）
- 在核原图重合并封存库（2,693 人归并，主分析唯一口径 `Tier B / all` `N = 1,859` 人，并列报告 12 个分层×敏感性子集）上，经 15/15 锁定输入 + 51/51 封存校验放行后，完成一次性正式开封（`results_once/OPENED.json` 永久锁定，禁二次调参重跑）：
  - **2 项通过预定筛查（均属同源重洗复核，非全新独立样本）**：组 A 的 **`S2`**（身强流年比劫 × 破财，`O/E = 1.551, p = 0.0040, q = 0.0240`）与 **`K9`**（男命流年破日支 × 离职/失业/破财，`O/E = 1.660, p = 0.0140, q = 0.0419`），且在更严敏感性子集中显著性减弱或因 `E < 15` 降级。
  - **7 项达门槛但未通过 BH 筛查（`not_passed`）**：`S1`（同源重洗，边缘 `O/E = 1.161, p = 0.0279, q = 0.0559`）、`B9`（同源重洗，`1.354, p = 0.2096`）、`M-02`（`1.004`）、`liunian_cai_branch`（`1.037`）、`R2`（`1.103, q = 0.2735`）、`R4`（`1.032, q = 0.2735`）、`A1`（双线合计 `1.169, p = 0.0160, q = 0.1597`）。
  - **9 项因样本或期望不足自动降级（`downgraded`，不可判证实或证伪）**：财坏印四格 × 入狱全部 4 格、`A1_mother`、`A4`、`C5a`、`C5b`、`A2`。
  - **关键描述对照**：`L-16`（大运星墓双线合计）在吕氏实测 **`O/E = 0.684`（`p = 0.8703`）全线落空**（父 `0.445` / 母 `0.987`）；安慰剂 `A1_cross` 在严子集升至 `1.115–1.170`，显示伏吟共线较强。

### 5. 精琢 V3 第一阶段形式化规则检查原型（`v3_lean_core/`）
- 不读命例、不改正式引擎，仅用 Python 标准库通过有限枚举与依赖图检验三条基础命题（可直接在 `research/v3_lean_core/` 运行复现与单测）：
  - **《穷通宝鉴》120 格调候表审计**：自动复现公版原文核对中发现的 **6 处确凿错漏**（甲酉、甲丑、乙戌、乙酉、己酉、庚亥）与 **5 处条件/次序偏差**（壬寅、甲戌、癸巳、癸丑、辛辰），生成只读提案 `data/qiongtong_patch_proposal.json`。
  - **紫微格局可满足性穷举**：对全书口径（`ZW_BOOK`）与现行口径（`ZW_PROJECT`）各完整枚举 **259,200 组**排盘参数，证明 **5 项格局两版共同无解**，并定位「贪火相逢」在仅用年支时无解、加时支后有 **216 个见证解**。
  - **相神依存与戊癸合消融**：依赖图反事实消融严格证明同一「戊癸合」在乙日制煞例中是**必要条件**、在甲日护官例中反而**妨碍护官**，并给出 5 组单路/另路解冲反事实对照。

---

## 三、明确排除项与脱敏说明

为严守个人隐私保护与版权边界，以下内容**未收入本公开仓库**：
1. **全部原始命例库与个人隐私数据**：包括但不限于 `core_corpus_raw.json`、`all_2075_labels.json`、`lvshi_merged.jsonl`、`cases_v2.json`、`doubtful_pillars.jsonl`、各类标注分片 `labels/shard_*.jsonl`、`v2/labels_*.jsonl`、`scan/fix_*.jsonl`、`qa_chatgpt/*.jsonl`、用户通讯录 `contacts.json` 以及所有原始书籍 OCR 全文或个案 `quote`。
2. **含个案四柱/日期摘录的内部复核稿**：`GEMINI_REVIEW.md` 因包含抽样核对的个案四柱与事件原文摘录，已从公开包 `lvshi_seal_and_confirm/sealed/` 中排除（仅保留不含个案隐私的 `SEAL_MANIFEST.md` 与 `SHA256SUMS.txt`）。
3. **第三方站点抓取脚本与原文索引**：`jz_a7plus1_study_v1` 中的 `fetch_catalog.py`、`sources_index.json`、`check_event_feasibility.py` 及含绝对路径的 `event_feasibility.json` 均已排除。
4. **受版权保护的历届大赛题库与密钥**：历届算命师大赛题面与官方答案、所有 `.env` 及真实 API Key 均严禁入仓。
5. **宿主机路径脱敏**：`classics_study_notes/Gemini_滴天髓.md` 与 `mining_reports/r3.md` 中的本地绝对路径已在公开副本中替换为占位符；其余已锁定 SHA-256 的预注册与封存文件保持原样以便核验。
