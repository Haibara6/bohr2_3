---
name: stat-analysis
description: >-
  科研数据的统计分析与结果解读。当任务要求对一份或多份实验/临床/组学/问卷/数据库导出的
  数据做描述统计、组间比较、相关性或回归，并输出 p 值、效应量、置信区间与可复核的结果时使用。
  覆盖缺失值、异常值、重复记录、统计假设检验、图表选择、代码复现与数据库字段七类情形。
  不用于实验方案设计、样本量估算或论文正文撰写；也不用于非统计的通用数据处理任务。
---

# 科研数据统计分析与结果解读 Skill

本 Skill 让 Agent 把“一份不干净的数据”处理成“可复核的统计结论”。核心原则：**先读契约，再读数据字典，先查质量，再选方法；每个数字都要能由代码重算，每个结论都要绑定效应量与不确定性。**

## 1. 硬性运行约定（Harbor runtime）

- 输入：`/input/case.json`（本案例数据与 `output_contract` 契约）、`/input/task.md`（本案例任务说明）。
- 资源清单：`environment/resources.yaml` 或 `/input/environment/resources.yaml`（先定位再读；列出数据文件、预装工具与版本）。
- 工作目录：`/app/work`（写分析脚本与中间文件）。
- 输出目录：`/app/output`（最终结果与可复核证据）。**必须产出 `/app/output/result.json`**，其中包含 `case_id` 与 `case.json` 里 `output_contract` 声明的全部字段。
- 事实依据是实际输入文件；不得依据文件名/领域标签猜测内容，不得补造数据。PDF 若有，只解析真实 PDF 原文。
- 预算：约 64 次模型请求、900 秒、单次响应约 16384 token。**不要反复试错**：目标步数约为——读取输入（task.md / case.json / resources.yaml / 数据字典）合并 ≤4 次请求；写分析脚本 1 次；运行脚本 ≤2 次（出错先读报错再修最小改动）；写 result.json 1 次；最后小步补正。先读完输入，一次写全脚本，一次运行，再写 result.json。
- 每步先落盘，再继续。失败也保留部分交付物，并在 result.json 中说明限制。

## 2. 总流程（按顺序执行，每步可独立落盘）

0. 读契约 → 1. 读数据字典 → 2. 加载与字段语义 → 3. 数据质量 → 4. 描述统计 → 5. 选检验方法 → 6. 推断统计+效应量+置信区间 → 7. 图表 → 8. 解释 → 9. 输出与复现。

## 3. 步骤细则

### 步骤 0：读契约
1. 读 `/input/task.md`：明确要回答的问题（比较哪几组、检验什么、要什么效应量、是否要区间、数据来源）。
2. 读 `/input/case.json`：找到 `output_contract`（若有），它定义 result.json 的必填字段；把这些字段名原样记下来，最终结果必须逐字段覆盖。
3. 读 `resources.yaml`：记录数据文件路径、字段字典、单位说明、预装工具（Python 版本、numpy/scipy/pandas/statsmodels/matplotlib、sqlite3）。

### 步骤 1：读数据字典
- 逐字段记录，模板（写进 result.json 的 `input.data_dictionary`）：`字段名 | 含义 | 类型(数值/分类/日期/文本) | 单位 | 缺失编码 | 取值/组别含义`。
- 特别确认：单位（μg 还是 mg）、字符串还是数值、`0`/空串是否表示缺失、组别编码含义。
- 字段口径不明（例如单位缺省）时：**不硬算**。按最可能口径执行并在 result.json 的 `uncertainty` 与 `interpretation.needs_human_confirmation` 中显式标注“假设了 X 单位，需人工确认”。

### 步骤 2：加载与字段语义
- CSV/TSV：优先 `pandas.read_csv`，显式指定 `na_values`；报告行数、列数、dtype。
- Excel：`pandas.read_excel`，逐个 sheet 检查。
- SQLite：先 `PRAGMA table_info(t)` 读 schema 与列类型，再 `SELECT`；字段类型（TEXT 存数值）与单位从 schema 注释或数据字典确认。数据库连接失败时：如实记录错误，不静默跳过。
- 数值以字符串出现（`"1,234"`、`"12.5 mg"`、`"μg"`）：写解析规则，保留**原始值列**和**解析值列**，单位换算显式写规则（如 `μg→mg：除以 1000`），不得悄悄改单位。
- 固定 `random_state`（如 `42`），所有随机/重采样步骤可复现。

### 步骤 3：数据质量（七类情形之一：缺失、异常、重复）
**先报告，后处置；任何删除/替换都要记录数量和规则，不许静默。**

- 缺失值：按列统计 `n_missing` 与比例。规则：
  - 不把缺失当 0 参与均值/检验（除非数据字典明确 0=缺失且按缺失处理）。
  - 分析用“可用样本”口径时写明每步的 n；成对删除与列表删除都要写明删了多少行、理由。
  - 缺失比例 >20% 的字段：标记，纳入敏感性说明，不擅自删除整个变量。
- 异常值：用 IQR（`Q1-1.5·IQR`、`Q3+1.5·IQR`）与/或 MAD（`median±3·MAD`；正态时 `|z|>3`）识别。规则：
  - 只报告“统计异常”，不自动删除；先判断是否物理不可能（如负年龄）——若是，标数据错误并附证据。
  - 处置仅限：保留并改用稳健方法、winsorize（写明上下界与受影响样本数）、或按明确规则剔除（写明依据）；**不得为了显著而删异常值**。
- 重复记录：精确重复行计数 → 保留首次（写明保留规则）；近似重复（同一 ID/主键）→ 标注人工确认，不自动合并。报告去重前后 n。
- 每一步质量处置都写入 result.json 的 `data_quality`，并输出清洗后数据文件（如 `cleaned_data.csv`）。

### 步骤 4：描述统计
- 连续变量：`n`、缺失数、`mean±SD`、`median[IQR]`、分位数、`min`/`max`、偏度/峰度；分布明显偏态时以中位数+分位数为主。
- 分类变量：各级频数与百分比。
- 分组后按组给描述；**每个统计量写清口径（谁、什么单位、n 是多少）**。
- 判断分布形态（直方图 + QQ 图 + 偏度/峰度），为下一步选方法提供依据。

### 步骤 5：选检验方法（先做假设检验，再选参数/非参数）
先记录设计结构：**独立/配对、组数、结局类型（连续/分类）、样本量**。

假设检验（写进 `assumption_checks`）：
- 正态性：n<3 无法检验，说明；3≤n≤5000 用 Shapiro-Wilk；n 很大或疑似离群时结合 QQ 图与偏度峰度（经验阈值 |偏度|>2、|峰度|>7 视为明显非正态）。**先按组/按差值（配对）检验**。
- 方差齐性：Levene（默认中位数变体，较稳健）；仅当明显正态才可用 Bartlett。组内方差为 0（常数）时按“方差齐性假设不成立/样本不可比”处理并说明。

方法选择（完整决策表见 `references/test-selection.md`）：
- 两组独立·连续：正态且方差齐 → Student t；正态但方差不齐 → Welch t；非正态/小样本偏态 → Mann-Whitney U。
- 两组配对·连续：差值正态 → 配对 t；否则 → Wilcoxon signed-rank。
- ≥3 组独立·连续：正态且方差齐 → one-way ANOVA + 事后比较（方差齐用 Tukey HSD，不齐用 Games-Howell）；否则 → Kruskal-Wallis + Dunn 事后（含校正）。
- 分类×分类：期望频数不足（<5 的格 >20%）→ Fisher 精确（2×2）或其推广；否则 Pearson χ²（2×2 用 Yates 校正）。
- 两连续变量相关：正态/大样本 → Pearson r；否则/单调 → Spearman ρ。
- 连续结局 vs 多个预测：线性回归。先做残差诊断（残差 QQ/正态性、残差 vs 拟合值看异方差、VIF>10 提示共线性），再报整体 F、各系数及 CI、标准化系数 β、R²/调整 R²。残差异方差明显时用稳健标准误或注明限制。

### 步骤 6：推断统计 + 效应量 + 置信区间（三者绑定，缺一不可）
- 报告 `test_used`、检验统计量、自由度、精确 p（3 位小数，`p<0.001` 写小于）、显著性水平 α（默认 0.05）。
- 效应量（口径+方向+CI，公式见 `references/effect-sizes.md`）：
  - 独立两组：Cohen's d（用合并 SD）或小样本 Hedges' g；Welch 用合并 SD 的 d 并注明；非参数用 rank-biserial r（`1 - 2U/(n1·n2)`）。
  - 配对：Cohen's dz（`mean_diff/SD_diff`）。
  - ≥3 组：η²（偏大）与 ω²（偏小更保守），写清哪个；事后两两给 d 或秩差。
  - 分类关联：Cramér's V；2×2 同时给 OR 及其 CI。
  - 相关：r 或 ρ（本身即标准效应量）。
  - 回归：R²、各系数、标准化 β 作为效应量。

  关键公式（务必用这些口径，不得换其它定义）：
  - 合并 SD：`s_p = sqrt(((n1-1)·s1² + (n2-1)·s2²) / (n1+n2-2))`；`d = (M1-M2)/s_p`；`g = d·(1 - 3/(4(n1+n2)-9))`。
  - 独立均值差 95% CI：`(M1-M2) ± t_{0.975,df}·s_p·sqrt(1/n1+1/n2)`，df=n1+n2-2；Welch 用 Welch df 与 `SE=sqrt(s1²/n1+s2²/n2)`。
  - 配对：`dz = mean(diff)/SD(diff)`；CI 用差值的 `mean ± t_{0.975,n-1}·SD/√n`。
  - 非参数两独立组：`r_rank = 1 - 2U/(n1·n2)`（rank-biserial）；同时给 Hodges-Lehmann 中位差作为原始尺度效应量。
  - 相关 r 的 95% CI：Fisher z（`z=atanh(r)`，`SE=1/√(n-3)`，再 `tanh` 回去）。
  - 比例 CI 用 Wilson；d 的更精确 CI 用非中心 t（`references/effect-sizes.md` 与脚本已实现）。

- 置信区间（默认 95%，写清水平；解释见步骤 8）：
  - 均值 `M ± t_{α/2,n-1}·s/√n`；独立均值差用合并 SE 与对应 df（Welch 用 Welch df）；配对用差值 SD。
  - 比例用 Wilson 区间（不用 Wald）。
  - **区间含义**：估计量的取值区间，不是“个体取值区间”，不得这样表述。
- 多重比较：若做多次两两/多次检验，必须校正并写明族（Bonferroni/Holm 用于计划比较，Tukey/Dunn 用于事后，FDR=BH 用于探索）。不校正等于错误，明确说明。

### 步骤 7：图表（按数据类型选图，标单位与 n）
- 两组/多组连续：箱线图或小提琴图 + 抖动散点；分布形态看直方图/QQ。
- 两连续：散点 +（适用时）回归线。
- 分类：堆积/分组条形或马赛克图。
- 每个图：轴标签带单位、标题、各组 n、保存为 PNG（如 `/app/output/plots/*.png`）。图表只作证据，结论以数字为准。

### 步骤 8：结果解释（区分统计显著与实际意义）
- 结论用“证据支持/不支持差异”而非“证明”；不把 p=0.04 写成“有效”。
- 每个关键结论同时给出：估计量、CI、效应量大小（0.2/0.5/0.8 仅作惯例参考）、n、检验前提是否满足。
- 明确写：适用条件、剩余不确定性、需要人工确认的环节（单位不明、异常值裁决、多重比较选择等）。
- 若数据不支持所选方法（假设不成立、组内零方差、样本量不足、缺失过多），**说明限制并改用稳健方法或降级为描述性结论**，不得硬套参数检验。

### 步骤 9：输出与复现
在 `/app/output/` 落盘：`result.json`、`analysis.py`（完整可重跑脚本）、`cleaned_data.csv`、`plots/*.png`、`run.log`（含 `python --version` 与 `numpy/scipy/pandas/statsmodels/matplotlib` 版本）。脚本内固定随机种子。result.json 数字必须与 `analysis.py` 输出一致。

## 4. result.json 结构

必须包含 `case_id`、`status`（`success`/`partial`/`failed`）、以及 `case.json` 的 `output_contract` 声明的全部字段。若 `case.json` 没有 `output_contract` 或该字段为空，则以下方自描述字段为准，并额外确保 `case_id`、`status`、主结果、证据/来源定位、不确定性、修改记录六项齐全（详细模板见 `references/result-json.md`）：

```json
{
  "case_id": "…",
  "status": "success|partial|failed",
  "input": { "files": [], "data_dictionary": {} },
  "data_quality": { "missing": {}, "outliers": {}, "duplicates": {}, "type_fixes": [] },
  "descriptive": {},
  "assumption_checks": { "normality": {}, "variance_homogeneity": {}, "design": {} },
  "inference": { "test_used": "…", "statistic": null, "df": null, "p_value": null, "alpha": 0.05, "multiple_comparison": {} },
  "effect_size": { "measure": "…", "value": null, "ci": [], "direction": "…" },
  "confidence_intervals": { "level": 0.95, "items": [] },
  "interpretation": { "conclusion": "…", "practical_significance": "…", "limitations": [], "needs_human_confirmation": [] },
  "evidence": { "code_files": [], "plot_files": [], "log_files": [], "cleaned_table": "…" },
  "uncertainty": [],
  "change_log": []
}
```

- `status` 诚实标注；`partial` 必须写明缺失了哪部分及其原因。
- `change_log` 记录本案例运行中的修改（如“v1 初版；v2 修正效应量自由度”）。
- `uncertainty` 与 `interpretation.limitations` 写具体限制，不写空话。

## 5. 异常处理表

| 情况 | 处置 |
|---|---|
| 样本量不足（如单组 n<3） | 不做推断检验，只给描述统计并说明；n<8 的 t 检验标注小样本风险 |
| 组内方差为 0（常数列） | 该组无法做方差相关检验；说明并降级处理，不强行算 d |
| 缺失比例过高（>20% 字段或 >40% 整体） | 停止静默建模，报告缺失结构与可分析子集，标注结论受限 |
| 统计假设不成立 | 改用非参数/稳健方法，并写明假设检验结果 |
| 字段单位/语义不明 | 按最可能口径执行并显式标注假设，列入人工确认 |
| 数据库连接失败 / 文件缺失 | 如实记录错误信息，不编造；能定位则定位到具体文件/表 |
| 脚本运行报错 | 保留报错与脚本，重试一次并修最小改动；两次同策略失败即停止并报告 |
| 结果无法解释/互相矛盾 | 保留原始证据，写明“无法解释”，不挑选“好看”的结果 |

## 6. 自查清单（输出前逐项过）

- [ ] result.json 含 `case_id` 与 `output_contract` 全部字段
- [ ] 缺失/异常/重复都有数字记录（删了几行、依据什么规则）
- [ ] 检验方法之前做了正态性与方差齐性（配对按差值），方法选择与设计匹配
- [ ] 三组没有误用两样本 t；多重比较有校正
- [ ] p 值、df、效应量、CI 齐全且单位/有效数字正确
- [ ] CI 未被解释成个体取值范围；未用“证明”
- [ ] 代码可重跑：种子固定、版本记录、`analysis.py` 与 result.json 数字一致
- [ ] 失败/限制如实写入 status/uncertainty/change_log

## 7. 最小示例（示意，非正式案例答案）

输入 `/input/task.md`：比较 A、B 两独立组某连续指标是否有差异并给出效应量与 95% CI。`/input/case.json` 提供两列数据与 `output_contract: {case_id, result}`。

调用：Agent 按步骤 0→9 执行，产出 `/app/output/result.json`（示意，值仅为示例）：

```json
{
  "case_id": "demo-001",
  "status": "success",
  "descriptive": { "A": { "n": 30, "mean": 5.1, "sd": 1.2 }, "B": { "n": 30, "mean": 4.6, "sd": 1.1 } },
  "assumption_checks": { "normality": { "A": {"p": 0.41}, "B": {"p": 0.38}, "method": "Shapiro-Wilk" }, "variance_homogeneity": { "p": 0.62, "method": "Levene" } },
  "inference": { "test_used": "Welch t-test", "statistic": 1.74, "df": 57.4, "p_value": 0.088, "alpha": 0.05 },
  "effect_size": { "measure": "Cohen's d", "value": 0.43, "ci": [-0.07, 0.93], "direction": "A > B" },
  "interpretation": { "conclusion": "证据不足以在 α=0.05 下判断 A、B 存在差异；点估计与 CI 提示效应可能为中小正效应，需更大样本确认", "needs_human_confirmation": [] },
  "uncertainty": ["d 的 CI 跨越 0，精度有限"],
  "change_log": ["v1: 初版"]
}
```

> 以上所有数字均为示例，仅说明接口与流程，不是任何正式案例的答案。

## 8. 随附资源与脚本用法

本 Skill 安装后通常位于 `/skills/weekly-skill/`，以下文件即在该目录下：

- `references/test-selection.md`：方法选择决策表与假设检验细节。
- `references/effect-sizes.md`：效应量与置信区间公式。
- `references/data-quality.md`：缺失/异常/重复的判定与处置细则。
- `references/result-json.md`：result.json 完整字段说明与示例。
- `scripts/stats_utils.py`：可复用的稳健统计辅助函数（效应量、CI、多重比较校正等，均已实现并带自检演示）。

脚本用法（若该目录可访问）：在分析脚本中

```python
import sys
sys.path.insert(0, "/skills/weekly-skill/scripts")
import stats_utils as su
```

然后调用 `su.two_group_test(a, b)`、`su.k_group_test([a,b,c])`、`su.cohens_d(a, b)`、`su.correlation(x, y)`、`su.holm_bonferroni(ps)` 等。**必须先自行运行一次验证输出的合理性，再写入 result.json**。若 `/skills/weekly-skill` 不可访问，按本文件正文与 references 中的公式自行实现，确保口径与公式一致，并把实现保存到 `/app/output/analysis.py` 供复核。
