# 吕氏一次性外部确认套件

**交付状态为盲态待复核。** 本目录只包含研究规格、代码、校验值和合成测试。没有真实运行结果、开封决定、记录副本、密钥或对外请求。正式命盘引擎只读调用。

| 文件 | 用途 |
|---|---|
| [PREREG.md](PREREG.md) | 主分析、终点、换盘、校正、样本门槛和解释边界 |
| [FEATURES.md](FEATURES.md) | 逐项条件、正反例与错配对照 |
| scripts/lvshi_confirm_features.py | 只从四柱、性别、出生年与起运岁数计算特征 |
| scripts/cohort.py | 受试者过滤、确年与大运核对、12 种分层口径 |
| scripts/confirm_stats.py | 标准化、500 次换盘、区间、固定家族 BH |
| scripts/seal_guard.py | 输入锁、审批核对、一次性目录和逐文件校验 |
| scripts/run_lvshi_confirm.py | 互斥命令行模式，输出 JSON |
| tests/ | 合成四柱、合成结局、伪造的小型测试文件系统和拒绝路径 |

## 无开封自检

在精琢项目根目录执行。开发环境 Python 3.9.6，版本见 requirements.txt。无需联网。测试中真实项目只读指定校准源码，开封路径只在 pytest 建立的虚构目录中以替代哈希演练。合成模式只校验 13 份非封存文件与两项**声明值**，不读取真实封存清单及其条目。合成结果仅说明程序是否正常。

```sh
python3 -B -m pytest -p no:cacheprovider -q jz_lvshi_confirm_v1/tests
python3 -B jz_lvshi_confirm_v1/scripts/run_lvshi_confirm.py --dry-run-synthetic
```

锁文件路径相对项目根。盲态下禁止用通用工具对整个 locked_inputs.sha256 执行逐文件检查，那样会提前访问受保护数据。合成模式会打印 locked_inputs_sha256。测试输出仅用内存或隔离临时样本，不在库内写缓存。

## 封存交接

1. 本套件整体单独提交本地 Git，包括预注册、特征、统计、运行器、核验逻辑、测试、说明和 locked_inputs.sha256。两项封存摘要来自保管方。复核人须核对本地提交、规则与门槛、合成自测、封存版本和批次。既有 51 项数据完整性复核与本次程序复核分开记录。
2. 复核通过后，由保管方在该目录独立存入 review_approval.json，字段须含 custodian 为 Gemini、reviewer 为 DeepSeek、decision 为 approved_once、review_ref 为真实的复核记录定位，以及 locked_inputs_sha256、sealed_sha256、data_sha256 三个精确摘要。本次未提供批准文件。它是可审计的工作流记录，不能替代签名或权限控制。
3. 唯一保管副本才可在明确放行后使用 --confirm-sealed。缺参、混用、路径传参、摘要不符、未复核、未提交代码锁均拒绝。真实入口先复查本套件与引擎哈希、环境版本、批准绑定及 Git HEAD 内锁文件，再验封存清单自身 SHA-256、主数据声明、51 项路径与分类数。核验通过后独占创建 results_once/，写 OPENED.json。随后先验证 50 项附属文件，最后只读一次主文件，验证哈希后复用同一份字节解析。入口无路径、种子、阈值或重跑开关。
4. 真实运行将聚合结果和哈希写至 results_once/results.json、results_once/results.sha256。开封后即便损坏、中断或统计失败也保留目录、拒绝再次运行。判定以目录存在为准。不得删回执、复制到新路径绕过或在不同克隆中重复运行。此限制在同一保管副本生效，跨副本靠保管方登记。逐条审计原始资料留在原封存位置。

## 读表

每个 subsets 条目有 tests 和 descriptive_controls。先看 B/all 的主表和 gate_reasons，再核对其他 11 张表。样本不足或缺字段时保留预定位置。A1 另列父母轨迹和交叉错配，C5 另列四格及差值。原书选择性记载且部分规则曾参考吕氏，所有结果限于群体关联研究，不能转成个人建议。
