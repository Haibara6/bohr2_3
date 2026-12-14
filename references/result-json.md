# result.json 字段说明与示例

> 示例中的所有数字都是示意值，仅说明结构，不冒充任何正式案例答案。

## 1. 必填与建议字段

- 必填：`case_id`，以及 `/input/case.json` 的 `output_contract` 声明的全部字段（原样覆盖）。
- 建议：以下自描述字段保证“输入标识、主结果、证据/来源、运行状态、不确定性、修改记录”六项齐全。

## 2. 字段含义

| 字段 | 含义 | 备注 |
|---|---|---|
| `case_id` | 案例标识 | 与输入一致 |
| `status` | `success` / `partial` / `failed` | 诚实标注；partial/failed 写原因 |
| `input` | 输入文件、数据字典、单位与字段口径 | 记录来源定位 |
| `data_quality` | 缺失/异常/重复/类型修正 | 每个处置有数字+规则 |
| `descriptive` | 描述统计 | 统计量带单位与 n |
| `assumption_checks` | 正态性、方差齐性、设计结构 | 配对按差值检验 |
| `inference` | 检验方法、统计量、df、p、α、多重比较 | 方法选择说明理由 |
| `effect_size` | 效应量口径、值、CI、方向 | 与检验绑定 |
| `confidence_intervals` | 关键估计的区间 | 写 level（默认 0.95） |
| `interpretation` | 结论、实际意义、限制、需人工确认 | 不写“证明” |
| `evidence` | 代码、图、日志、清洗表路径 | 相对 `/app/output` 或绝对路径 |
| `uncertainty` | 剩余不确定性与假设 | 具体、可操作 |
| `change_log` | 修改记录 | 按时间/版本 |

## 3. 完整示例（示意）

```json
{
  "case_id": "demo-002",
  "status": "success",
  "input": {
    "files": ["/input/data.csv", "/input/task.md", "/input/case.json"],
    "data_dictionary": {
      "group": "分类，取值 A/B",
      "score": "数值，单位：mg/L，缺失编码 NA"
    }
  },
  "data_quality": {
    "missing": { "score": { "n_missing": 3, "rate": 0.05 }, "listwise_rows_dropped": 3, "rule": "complete-case，主分析 n=57" },
    "outliers": { "method": "IQR", "n_flagged": 2, "action": "保留，改用稳健检验" },
    "duplicates": { "n_before": 60, "n_after": 57, "rule": "精确重复保留首次" },
    "type_fixes": ["score 原为文本 '12.5 mg/L'，解析为 12.5，单位 mg/L"]
  },
  "descriptive": {
    "A": { "n": 28, "mean": 5.1, "sd": 1.2, "median": 4.9, "q1": 4.2, "q3": 5.8, "unit": "mg/L" },
    "B": { "n": 29, "mean": 4.4, "sd": 1.1, "median": 4.3, "q1": 3.7, "q3": 5.1, "unit": "mg/L" }
  },
  "assumption_checks": {
    "design": { "type": "independent", "groups": 2, "outcome": "continuous" },
    "normality": { "A": { "p": 0.42, "method": "Shapiro-Wilk" }, "B": { "p": 0.35, "method": "Shapiro-Wilk" } },
    "variance_homogeneity": { "p": 0.61, "method": "Levene(median)" }
  },
  "inference": {
    "test_used": "Welch t-test",
    "reason": "正态满足、方差齐性 p=0.61，等方差 t 亦可；报告 Welch 以稳健",
    "statistic": 2.31,
    "df": 54.1,
    "p_value": 0.024,
    "alpha": 0.05,
    "multiple_comparison": null
  },
  "effect_size": {
    "measure": "Hedges' g",
    "value": 0.61,
    "ci": [0.08, 1.13],
    "direction": "A > B"
  },
  "confidence_intervals": {
    "level": 0.95,
    "items": [
      { "quantity": "mean difference (A-B)", "estimate": 0.70, "ci": [0.09, 1.31], "unit": "mg/L" }
    ]
  },
  "interpretation": {
    "conclusion": "A 组均值高于 B 组（差值 0.70 mg/L，95% CI [0.09,1.31]，g=0.61），证据在 α=0.05 下支持存在差异；效应中等但 CI 下界接近 0，实际意义需结合最小重要差值判断",
    "practical_significance": "0.70 mg/L 的差值是否具有临床/实际意义需领域阈值确认",
    "limitations": ["小样本，功效有限", "缺失按 complete-case 处理，若缺失非随机结论可能偏移"],
    "needs_human_confirmation": []
  },
  "evidence": {
    "code_files": ["/app/output/analysis.py"],
    "plot_files": ["/app/output/plots/boxplot.png"],
    "log_files": ["/app/output/run.log"],
    "cleaned_table": "/app/output/cleaned_data.csv"
  },
  "uncertainty": ["效应量 CI 较宽", "缺失机制未判定"],
  "change_log": ["v1: 初版", "v2: 效应量改为 Hedges' g 并补 CI"]
}
```

## 4. partial / failed 的写法

- `status="partial"`：写清完成部分与未完成部分及原因，如 `"未能完成：正态性检验因某组 n=2 不可做，改为描述性结论"`。
- `status="failed"`：写清失败步骤、实际错误信息、已保留的证据路径；不编造结果。

## 5. 一致性检查

- result.json 中的每个数值必须能由 `analysis.py` 重算；CI 端点与点估计同精度；单位一致。
- `evidence` 中列出的文件必须真实存在，不存在的不写。
