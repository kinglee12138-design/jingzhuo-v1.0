# NOTICE · 侵权边界与免责声明（精琢 V1.0）

本文件与 [`README.md`](README.md) 顶部声明、[`LICENSE`](LICENSE)（代码：PolyForm Noncommercial 1.0.0）、[`LICENSE-CONTENT.md`](LICENSE-CONTENT.md)（内容：CC BY-NC 4.0）共同构成本发布包的完整授权与边界条款。**再分发本包（全部或部分）时，必须原样保留本文件、上述许可全文与署名。**

## 一、包内不含什么（版权边界）

为避免侵犯任何第三方著作权，本发布包**刻意不包含**以下内容，任何人不得要求作者提供，也不得自行向包内添加后再分发：

1. **原始命例数据**：数千个真实命例与上万人年流年样本仅用于作者本地统计提炼，包内不含任何可识别个人的原始命例、出生数据或案例库；
2. **扫描古籍 PDF 与书籍原文**：不含任何第三方版权书籍、古籍扫描件、OCR 全文（如《滴天髓阐微》《千里命稿》等仅作灵感来源，见下）；
3. **公众号案例与网络文章**：不含任何微信公众号、博客、论坛的案例原文或截图；
4. **大赛题面与官答全文**：全球算命师大赛（HKJFMA）原题文本、官方答案图版权归主办方所有，本包**不二次分发**。`benchmarks/` 目录仅包含：**聚合指标汇总（benchmark_summary.json）、六届封存预测 JSON（本引擎自己的输出）、SHA-256 校验清单与评分脚本**。研究者可自行对照主办方公开渠道的答案独立复核。

## 二、规则文本的原创性与致谢

- `ziwei_rules.md`、`evidence.md`、`spec/` 规则注册表中的全部规则表述，均为作者基于自有大样本统计**自研的实证表述**（含倍率、留出集验证与伪口诀淘汰结论），不是对任何古籍、书籍或他人文章的抄录。
- 衷心致谢传统命理典籍与公开研究社区提供的**灵感与思路**（如子平格局法、紫微天地人三盘体系、6tail/lunar-python 与 SylarLong/iztro 开源历法/排盘实现等）。致谢不等于复制：包内不复制任何受版权保护的原文段落；第三方代码组件按其原许可授权，见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
- 若您发现包内任何内容涉嫌侵犯您的合法权益，请通过发布渠道联系作者，核实后将立即移除或更正。

## 三、使用者义务（不得侵权）

使用本包即表示您承诺：

1. **仅限非商业**：仅供个人兴趣、学习、研究自用；禁止任何商业用途（付费算命服务、SaaS、广告变现、转售、嵌入商业产品、付费课程打包等），详见 [`LICENSE`](LICENSE) 与 README 顶部声明。
2. **不得侵犯第三方版权**：不得将本包与任何盗版书籍、扫描古籍、他人案例库、赛题官答全文合并分发；不得利用本包批量抓取、复现或售卖受版权保护的内容。
3. **不得侵犯他人隐私**：不得未经本人同意收集、存储、分析他人出生数据，**尤其禁止拿他人出生数据牟利**；对他人命盘的任何讨论须遵守当地个人信息保护法律。
4. **保留署名与声明**：再分发（含修改版）必须保留「精琢 V1.0」署名、全部许可文本与本 NOTICE；不得去除署名后闭源商用或冒充官方版本。

## 四、免责声明（No Warranty / Not Advice）

- 本包为传统文化结构化计算、统计验证与个人兴趣研究工具，输出结果仅供**命理研究与娱乐参考**。
- 输出**不构成任何医疗、法律、投资、婚姻、生育或其他人生重大决策建议**；请勿以输出替代专业机构意见。
- 软件与内容按「现状（AS IS）」提供，不含任何明示或暗示担保；在法律允许的最大范围内，作者不对因使用本包产生的任何直接或间接损失承担责任。
- 本包为 **source-available（源码公开、非商业许可）**，**不是 OSI 认证的开源软件**。

## 五、商业授权

任何形式的商业使用、企业内部集成或定制授权，均须事先联系作者签署书面商业许可协议。未经授权的商业使用构成著作权侵权，非商业许可自动终止，作者保留依法追责的一切权利。

---

## English Summary (non-binding; Chinese text above and LICENSE govern)

- **What is NOT included**: raw personal case data, scanned copyrighted books/PDFs, WeChat/blog case articles, and full contest question texts or official answer images (HKJFMA copyright remains with the organizer). `benchmarks/` ships only aggregate metrics, the engine's own sealed prediction JSONs, SHA-256 checksums and a scoring script.
- **Originality**: all rule texts are the author's own empirical formulations derived from private large-sample statistics; inspiration sources are acknowledged but no copyrighted text is copied. Third-party components remain under their own licenses (see THIRD_PARTY_NOTICES.md).
- **User obligations**: non-commercial personal study/research use only; no infringement of third-party copyright or privacy (including profiting from other people's birth data); redistribution must retain attribution, all license texts and this NOTICE.
- **Disclaimer**: outputs are for cultural research and entertainment reference only; they are NOT medical, legal, investment or life-decision advice. Provided "AS IS", without warranty of any kind.
- This package is **source-available under non-commercial licenses**, **not OSI-approved open source**. Commercial use requires prior written authorization from the author.