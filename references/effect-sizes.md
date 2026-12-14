# 效应量与置信区间公式

> 每个效应量都要带：**口径（基于谁）、方向、置信区间**。惯例阈值（0.2/0.5/0.8 等）只是粗略参考，不要当作“强/弱”的唯一判据；应结合领域背景与 CI 解释。

## 1. 两组独立 · 连续（均值差）

设两组的均值、SD、样本量为 (M1, s1, n1)、(M2, s2, n2)。

- 合并标准差：

$$
s_p = \sqrt{\frac{(n_1-1)s_1^2 + (n_2-1)s_2^2}{n_1+n_2-2}}
$$

- Cohen's d：

$$
d = \frac{M_1 - M_2}{s_p}
$$

- Hedges' g（小样本无偏校正，n<20 时优先）：

$$
g = d \left(1 - \frac{3}{4(n_1+n_2)-9}\right)
$$

- 方向约定：报告 d 时写清“正号表示 M1 > M2”。
- 均值差的 95% CI（等方差，df=n1+n2-2）：

$$
(M_1-M_2) \pm t_{0.975,df} \cdot s_p \sqrt{\frac{1}{n_1}+\frac{1}{n_2}}
$$

Welch 情形用 Welch df 与各自 SE：`SE = sqrt(s1²/n1 + s2²/n2)`。

- d 的近似 95% CI（方差近似，样本中等以上可用）：

$$
SE_d = \sqrt{\frac{n_1+n_2}{n_1 n_2} + \frac{d^2}{2(n_1+n_2)}},\quad d \pm 1.96 \cdot SE_d
$$

更精确用非中心 t 法（见 `scripts/stats_utils.py`）。

## 2. 两组配对 · 连续

设差值的均值与 SD 为 `dbar`、`s_diff`，n 为对数。

- Cohen's dz：

$$
d_z = \frac{\bar d}{s_{diff}}
$$

- 均值差 95% CI：`dbar ± t_{0.975,n-1}·s_diff/√n`。

## 3. 非参数（Mann-Whitney U / Wilcoxon）

- rank-biserial 相关（推荐，-1 到 1）：

$$
r_{rb} = 1 - \frac{2U}{n_1 n_2}
$$

- 或由标准正态近似统计量换算：`r = Z / √(n1+n2)`（近似，注明）。
- 两组的秩均值差可用 Cliff's delta 或 `P(X1>X2)` 补充说明方向。

## 4. ≥3 组（ANOVA / Kruskal-Wallis）

- 方差分析解释比例 η²：

$$
\eta^2 = \frac{SS_{effect}}{SS_{total}}
$$

- ω²（偏差更小，报告时优先并注明）：

$$
\omega^2 = \frac{SS_{effect} - (k-1)\,MS_{error}}{SS_{total} + MS_{error}}
$$

- 事后两两的效应量：用第 1 节的 d/g（均值差/合并 SD）。
- Kruskal-Wallis 的效应量：`ε² = H/( (n²-1)/(n+1) )`，其中 H 为 KW 统计量，n 为总样本量（引用 Tomczak & Tomczak 2014 的 epsilon-squared 口径）。

## 5. 分类关联

- 2×2：优势比 OR 及 95% CI（用 log-OR 正态近似或 Fisher 精确区间）。

$$
OR = \frac{a\,d}{b\,c},\quad
\ln(OR) \pm 1.96\sqrt{\frac1a+\frac1b+\frac1c+\frac1d}
$$

- r×c：Cramér's V：

$$
V = \sqrt{\frac{\chi^2}{N \cdot \min(r-1, c-1)}}
$$

## 6. 相关

- Pearson r 与 Spearman ρ 本身即标准化效应量。
- r 的 95% CI 用 Fisher z 变换：

$$
z = \frac12 \ln\frac{1+r}{1-r},\quad SE_z=\frac{1}{\sqrt{n-3}},\quad CI = \tanh(z \pm 1.96\,SE_z)
$$

## 7. 回归

- 每个系数的效应量 = 原始系数（带单位）+ 标准化系数 β。
- R² = 方差解释比例；调整 R²（adj R²）用于模型比较。

## 8. 置信区间的正确解释

- CI 是“在重复抽样下，按该流程构造的区间有 95% 包含真值”，实际使用时表述为“真值落在该区间内与数据一致”。
- **禁止**把 CI 说成“95% 的个体取值落在此区间”（那是预测区间）。
- 区间跨越 0（或 OR 跨越 1）：说明效应方向与大小尚不确定，即使 p<0.05 也应同时报告区间宽窄与 n。

## 9. 有效数字与单位

- p 值：3 位小数，`p<0.001` 写小于；不写 `p=0.000`。
- 效应量/统计量：2–3 位小数。
- 均值、SD、CI：与原始数据精度一致 + 单位；CI 端点与点估计同精度。
- 换算单位时写规则，报告时统一到同一单位。
