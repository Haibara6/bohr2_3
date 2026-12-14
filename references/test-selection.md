# 检验方法选择与假设检验细则

> 使用前提：先完成步骤 3（数据质量）与步骤 4（描述统计），再按“设计结构 → 结局类型 → 假设检验 → 方法”四步选择。任何表格都只是默认建议；当数据明显偏离假设时，降级为稳健/非参数方法并说明。

## 1. 先定设计结构

- **独立 vs 配对**：同一受试/样本前后测量、配对样本（左右眼、同窝、匹配病例对照）为配对；两批互不相关的样本为独立。
- **组数**：1 组（与已知值比）、2 组、≥3 组。
- **结局类型**：连续（正态/偏态）、有序分类、无序分类、二分类、时间-事件（本题不要求生存分析，遇到则说明超出范围并给描述性结论）。

## 2. 假设检验

### 正态性
- 单组/每组 n：
  - `n < 3`：无法检验，不做参数推断。
  - `3 ≤ n ≤ 5000`：Shapiro-Wilk（scipy `shapiro`）。
  - `n > 5000`：用 Anderson-Darling（scipy `anderson`）+ QQ 图 + 偏度/峰度；经验阈值 |偏度|>2 或 |峰度|>7 视为明显非正态。
- 配对数据：对**差值**做正态性，不是对两组各自做。
- 回归：对**残差**做正态性（QQ 图 + 检验），不是对原始结局。

### 方差齐性
- 首选 Levene（scipy `levene`，默认 `center='median'` 更稳健）。
- 只有各组明显正态时才用 Bartlett（scipy `bartlett`）；它对非正态过度敏感。
- 两组 F 检验（`F = s1²/s2²`）不推荐作为唯一依据。
- 组内方差为 0（常数）→ 方差齐性检验无意义，按“不可比”处理并说明。

### 显著性水平与报告
- 默认 α=0.05，写清；需要时报告精确 p（保留 3 位小数，`p<0.001` 写 `p<0.001`）。
- 多重比较：见第 6 节。未校正的多次两两比较不得当作独立结论。

## 3. 连续结局 · 两组

| 条件 | 方法 | scipy/statsmodels 实现 |
|---|---|---|
| 两组正态且方差齐 | Student t（等方差） | `scipy.stats.ttest_ind(a, b, equal_var=True)` |
| 两组正态但方差不齐 | Welch t | `scipy.stats.ttest_ind(a, b, equal_var=False)` |
| 非正态/偏态/小样本偏态 | Mann-Whitney U | `scipy.stats.mannwhitneyu(a, b, alternative='two-sided')` |

- 非正态时**中心位置用中位数[IQR]**，效应量用 rank-biserial 相关 `r=1-2U/(n1·n2)` 或 `r=Z/√N`。
- 配对：差值正态 → `ttest_rel`；否则 `wilcoxon`（注意 Wilcoxon 要求配对，符号秩）。

## 4. 连续结局 · ≥3 组独立

| 条件 | 方法 | 事后比较 |
|---|---|---|
| 各组正态且方差齐 | one-way ANOVA（`scipy.stats.f_oneway` 或 `statsmodels`） | Tukey HSD |
| 方差不齐（正态） | Welch ANOVA（statsmodels `AnovaRM`/`welch` 或 Pingouin） | Games-Howell |
| 非正态 | Kruskal-Wallis（`scipy.stats.kruskal`） | Dunn + Bonferroni/Holm |

- 三组及以上**不得**拆成多个两样本 t 检验代替整体检验（会膨胀 I 类错误）。
- 报告整体检验 + 事后两两（含校正）两层结果。

## 5. 分类结局 / 关联

### 2×2 表
- 所有格期望频数 ≥5：Pearson χ²（用 Yates 连续性校正，`scipy.stats.chi2_contingency(correction=True)`）。
- 任一格期望 <5：Fisher 精确检验（`scipy.stats.fisher_exact`，报告 OR 与 CI）。

### r×c 表
- 期望 <5 的格 ≤20% 且最小期望 ≥1：Pearson χ²。
- 否则：Fisher-Freeman-Halton（scipy 无内建，写蒙特卡洛精确或降级用描述 + Cramér's V 谨慎解释）。
- 效应量：Cramér's V `sqrt(χ²/(N·min(r-1,c-1)))`。

## 6. 相关与回归

- 两连续相关：正态/大样本 → Pearson r；非正态/单调 → Spearman ρ（`scipy.stats.spearmanr`）。
- 线性回归：先查残差正态、残差异方差（Breusch-Pagan 或残差散点）、共线性（VIF>10 提示）。整体 F + 各系数 CI + 标准化系数 β。
- 回归系数本身是效应量（原始单位 + 标准化 β），同时报告 R²（方差解释比例）。

## 7. 多重比较校正

| 场景 | 推荐 |
|---|---|
| 预先指定的少数计划比较 | Bonferroni 或 Holm-Bonferroni（Holm 更高效） |
| ANOVA 事后所有两两 | Tukey HSD（等方差）/ Games-Howell（不齐） |
| Kruskal-Wallis 事后 | Dunn + Bonferroni 或 Holm |
| 大量探索性检验 | Benjamini-Hochberg（FDR） |

- 写清“对哪个族做了校正、用了哪种方法、校正后 α/显著阈值”。
- 显著性**不得**靠换方法反复凑；选择依据写进 `inference`。

## 8. 样本量与边界

- 单组 n<3：不做推断。
- 小样本（n<8）：参数检验可做但必须标注统计功效低、结论应谨慎。
- 极端偏态 + 小样本：优先非参数，并给中位数/分位数而非均值±SD。
