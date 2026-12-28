# 吕氏命例库外部独立考场封存清单（SEAL MANIFEST）

- **封存对象**：精琢项目 · 吕氏命例库精标与扫描原图核字重合并最终版
- **封存时间**：2026-12-28 11:45（CST）
- **封存基准 commit**：`bdfff506ec822aaa682be0f963facf4b535ce149`（`bdfff50`，2026-12-28 11:39:53 +0800）
- **复核报告**：`jz_clean_v1/lvshi/sealed/GEMINI_REVIEW.md`（Gemini 独立只读复核通过）
- **完整性校验清单**：`jz_clean_v1/lvshi/sealed/SHA256SUMS.txt`（从项目根目录执行 `shasum -a 256 -c jz_clean_v1/lvshi/sealed/SHA256SUMS.txt` 校验 100% OK）

---

## 一、封存数据规模与外部考场精确可用人数

| 口径层级 | 过滤规则 | 人数 | 总事件 | 带公历年事件 | 本人带年事件 |
|---|---|---:|---:|---:|---:|
| 合并全集 | `lvshi_merged.jsonl` 全部记录（3,755 条输入归并） | 2,693 | 4,253 | 3,065 | 2,986 |
| 硬排除后 | `not exclude_from_sealed`（剔除 3 跨库重人 + 3 双亡年冲突） | 2,687 | 4,243 | 3,055 | 2,976 |
| **Tier A（有效四柱主集）** | 硬排除后 ∧ `bazi_ok == true` ∧ 四柱无 `null` | **2,462** | 3,963 | 3,052 | 2,973 |
| ├─ Tier A 敏感性：去 `identity_uncorroborated` | 剔除 294 人 | 2,168 | 3,086 | 2,277 | 2,223 |
| ├─ Tier A 敏感性：去 `bazi_marked_bad_by_labeler` | 剔除 148 人 | 2,314 | 3,672 | 2,840 | 2,766 |
| └─ Tier A 敏感性：二者双剔除 | 剔除 421 人（重叠 21） | 2,041 | 2,858 | 2,122 | 2,072 |
| **Tier B（流年/控龄主考场）** | Tier A ∧ `birth_year is not None`（`pillars` 1,618 + `pillars_no_dayun` 240 + `text` 1） | **1,859** | 3,204 | 3,040 | 2,961 |
| ├─ Tier B 敏感性：去 `identity_uncorroborated` | 剔除 266 人 | 1,593 | 2,397 | 2,265 | 2,211 |
| ├─ Tier B 敏感性：去 `bazi_marked_bad_by_labeler` | 剔除 99 人 | 1,760 | 2,978 | 2,833 | 2,759 |
| └─ Tier B 敏感性：二者双剔除 | 剔除 345 人（重叠 20） | 1,514 | 2,232 | 2,115 | 2,065 |
| **Tier B-Strict（大运自洽严口径）** | Tier B ∧ `birth_year_source == "pillars"` | **1,618** | 2,569 | 2,440 | 2,376 |
| ├─ Tier B-Strict 敏感性：去 `identity_uncorroborated` | 剔除 211 人 | 1,407 | 1,961 | 1,851 | 1,807 |
| ├─ Tier B-Strict 敏感性：去 `bazi_marked_bad_by_labeler` | 剔除 24 人 | 1,594 | 2,524 | 2,403 | 2,339 |
| └─ Tier B-Strict 敏感性：二者双剔除 | 剔除 230 人（重叠 5） | 1,388 | 1,927 | 1,823 | 1,779 |

> **分性别规则注记**：若待检验规则依赖性别（或大运顺逆），需追加 `gender in ("男", "女")`，对应 Tier A = **2,457** 人（双剔除 2,036 人）、Tier B = **1,856** 人、Tier B-Strict = **1,615** 人。

---

## 二、封存覆盖范围与明确排除项

### 纳入 `SHA256SUMS.txt` 的不可篡改文件组
1. **最终合并交付件（4 份）**：`jz_clean_v1/lvshi/merged/{lvshi_merged.jsonl,stats.json,doubtful_pillars.jsonl,README.md}`
2. **合并确定性脚本（1 份）**：`jz_clean_v1/lvshi/merge.py`
3. **有效标注原料（10 份）**：
   - `jz_clean_v1/lvshi/labels/shard_1.jsonl` ~ `shard_6.jsonl`（6 份）
   - `jz_clean_v1/lvshi/v2/{cases_v2.json,labels_7.jsonl,labels_8.jsonl,labels_children.jsonl}`（4 份）
4. **扫描原图逐例核字更正（5 份）**：`jz_clean_v1/lvshi/scan/{fix_1.jsonl,fix_2.jsonl,fix_3.jsonl,fix_4.jsonl,missed_labels.jsonl}`
5. **封存复核与清单文档（2 份）**：`jz_clean_v1/lvshi/sealed/{GEMINI_REVIEW.md,SEAL_MANIFEST.md}`
6. **ChatGPT 独立盲标质检只读档案（29 份）**：`jz_lvshi_clean_v1/qa_chatgpt/*`（含顶层 8 份 0400 只读盲标文件及 `compare_43579ec/` 21 份双盲对照文件，均未改动原权限与内容）

### 明确不纳入封存的作废/禁区文件
- **已作废关键词脚本草稿（严禁使用、严禁入清单）**：`jz_clean_v1/lvshi/labels/shard_7.jsonl`、`jz_clean_v1/lvshi/labels/shard_8.jsonl`（已被 `v2/labels_7.jsonl` 与 `v2/labels_8.jsonl` 彻底替代）。
- **版权与隔离红线**：本封存批次不含任何 `jz_contest/` 算命师大赛题面/官答、不含任何 `.env`/密钥/`contacts.json`。

---

## 三、外部独立考场纪律（不可违背）

1. **严禁用于挖掘、探索或调参**：本封存批次定位为**外部独立考场（Sealed Out-of-Sample Benchmark）**，严禁在其上反推特征、调整阈值、筛选规则变体或做探索性数据挖掘。所有假设、特征公式、纳入过滤口径与多重检验家族必须**事先在外部预注册文件（PREREG）中写死并锁定 SHA-256** 后，方可开锁跑分。
2. **校验先行**：任何正式开锁评估脚本启动前，必须先运行 `shasum -a 256 -c jz_clean_v1/lvshi/sealed/SHA256SUMS.txt` 并确认 100% `OK`，并将本次 `SHA256SUMS.txt` 指纹与评估日志永久留档。
3. **双敏感性强制并报**：任何开锁报告均须同时给出主口径（带标记）与剔除 `identity_uncorroborated`、剔除 `bazi_marked_bad_by_labeler`、二者双剔除的敏感性结果（以及必要时 `Tier B-Strict` 结果），不得挑选最有利口径单报。
4. **单次开锁原则与紫微独立原则**：单批次预注册家族一次性开锁，无论是否过线均须完整留档，绝不静默重跑；本库仅检验八字/流年规则，**绝不因本库统计结果否定或削弱紫微斗数体系**。
5. **只读不可篡改**：自封存 commit 起，不得原地覆盖或修改本清单锁定的任何文件；若未来确有新的核图纠错需求，必须单开新版本目录（如 `v2`）并保留本批次原封不动。
