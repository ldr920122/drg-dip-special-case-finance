# Source Manifest

## Source 1：2025年特例单议省级工作推进情况

- 发布机构：国家医疗保障局
- 页面标题：2025年特例单议工作显实效
- 页面日期：2026-05-21
- 省级表口径：截至2026-05-08
- 页面：https://www.nhsa.gov.cn/art/2026/5/21/art_14_20582.html
- 原始图片：https://www.nhsa.gov.cn/picture/0/0446618dafa74c098add2243ca4666fe.png
- 本地文件：`data/raw/nhsa_2025_special_case_progress_asof_2026-05-08.png`
- 文件规格：PNG，1293 × 3513，RGB
- SHA-256：`b1d228a975dce7d5d29a98fa37a34659c50cf4d3dcde92aa3894ddc67afb1232`
- 字段：省份、申请病例数、审核通过病例数、通过率、医保基金结算追加金额（亿元）、审核通过病例医保基金支出金额（亿元）
- 行数：32个省级单位＋1行合计
- 未决口径：官方页未明确“审核通过病例医保基金支出金额”是否已经包含“医保基金结算追加金额”；在取得明确说明前只计算中性金额比，不称追加份额、成本覆盖率或风险分担率。

## Source 2：2026年7月全国汇总更新

- 发布机构：国家医疗保障局
- 页面标题：医保支付方式改革有关情况介绍（第8期）
- 页面日期：2026-07-13
- 页面：https://www.nhsa.gov.cn/art/2026/7/13/art_14_21395.html
- 可用字段：全国申请病例、审核通过病例、通过率、基金支出、DRG/DIP全国申报比例背景
- 限制：没有新版省级分项和追加补偿总额，不能进入省级主分析，也不能用于比例缩放旧表。

## Source 3：DRG/DIP 2.0政策文件

- 发布机构：国家医疗保障局
- 页面日期：2024-07-23
- 页面：https://www.nhsa.gov.cn/art/2024/7/23/art_104_13313.html
- 用途：界定特例单议在按病种付费中的制度位置和分组背景。

## Data gate

### Data 1：国家医保局省级结果表（已通过）

- 独立转录：`data/transcription_a.csv`、`data/transcription_b.csv`
- 一致性记录：`data/transcription_reconciliation.md`
- 冻结原始CSV：`data/raw_v1.csv`
- 校验脚本：`scripts/validate_raw_v1.py`
- `raw_v1.csv` SHA-256：`5517d4f840cd6b265a46e2455644c4aa07447d218dfa9b12416716e5473e2dc1`
- 结果：两份转录的32行、160个原表数值格完全一致；11项自动校验全部通过。
- 舍入说明：省级基金支出显示值求和为612.65亿元，官方合计行是612.64亿元，差0.01亿元，在32格两位小数逐格舍入的0.16亿元最大理论容差内；不修改任何省份原值凑合计。

### Data 2：国家统计局2025年《中国统计年鉴》中的2024年省级基线（已通过）

- 官方年鉴说明：https://www.stats.gov.cn/sj/ndsj/2025/html/note.htm
- 年末人口：https://www.stats.gov.cn/sj/ndsj/2025/html/C02-05.jpg
- 65岁及以上人口结构：https://www.stats.gov.cn/sj/ndsj/2025/html/C02-11.jpg
- 人均地区生产总值：https://www.stats.gov.cn/sj/ndsj/2025/html/C03-09.jpg
- 医疗卫生机构床位：https://www.stats.gov.cn/sj/ndsj/2025/html/C22-06.jpg
- 医疗卫生服务量（含出院/住院服务口径）：https://www.stats.gov.cn/sj/ndsj/2025/html/C22-10.jpg
- 基本医疗保险参保人数：https://www.stats.gov.cn/sj/ndsj/2025/html/C24-29.jpg
- 基本医疗保险基金收支：https://www.stats.gov.cn/sj/ndsj/2025/html/C24-30.jpg
- 官方原图及配套说明清单：`data/nbs_raw_manifest.md`
- 独立主转录：`data/nbs_transcription_a.csv`、`data/nbs_transcription_b.csv`
- 主转录一致性：31省、279/279个预设原始数值格一致，0缺失。
- 语义审计：`data/nbs_semantic_audit.md`
- 语义裁决：`data/data2_semantic_adjudication.md`
- 官方老年人口抚养比补充转录：`data/nbs_elderly_dependency_a.csv`、`data/nbs_elderly_dependency_b.csv`；31/31数值格一致。
- 国家统计局冻结原始CSV：`data/nbs_raw_v1.csv`，SHA-256 `3bb2b0f642cba243f1f3450afdc7a8f7a1fde41decb3fe2ed10e50a7202dd749`。
- 老年人口抚养比冻结CSV：`data/nbs_elderly_dependency_raw_v1.csv`，SHA-256 `35ce5b37f6d736d8a8a543566afeb71e7355e4c30c686a9c57b2f7e6c7f8be0e`。
- 31省最终链接原始输入：`data/linked_raw_v2.csv`，SHA-256 `3ece573c82d7ad1b4bf40aa67c6e39e0fc091740ceb5c95aeb78ab5ea725e942`。
- 链接结果：31/31省一对一、0缺失、无行扩张；兵团只保留在32单位描述集，不复制新疆宏观值。
- 边界：2024年数据只作为2025年结果的滞后基线；出院人次是服务容量代理，参保人数只作敏感性分母，基金总收支不进入模型。
