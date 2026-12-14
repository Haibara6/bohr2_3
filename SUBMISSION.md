# SUBMISSION — 统计分析与结果解读 Skill

## 好任务：这道题解决什么真实问题

科研人员拿到的大多是“不干净”的表——实验记录、临床随访表、问卷导出或数据库查询结果，而不是现成的干净数据。要回答的问题却很具体：两组有没有差异、差异多大、结论多确定、能不能写进报告。

现有 Agent 或统计脚本能在几分钟内算出数字，问题出在数字之外：缺失值被当 0 参与计算，异常值未识别直接进均值，重复记录未去重使样本量虚高，三组数据被塞进两样本 t 检验，正态性与方差齐性从未检验，报告只有 p 值而没有效应量与置信区间，p=0.04 被写成“证明有效”，多重比较不校正，代码换台机器就因包版本不同而报错，字段单位（μg/mg、字符串/数值）全程没人交代。结果是任务边界不清、过程不可复核、关键证据缺失、失败无法定位。

本作品把“从原始科研数据到可复核的统计结论”这一真实、高频、可检查的任务，做成一个可被 Agent 调用的 Skill，固定覆盖七类情形（缺失值、异常值、重复记录、统计假设、图表选择、代码运行、数据库字段）与五个方向（描述统计、推断统计、效应量、置信区间、结果解释）。

## 好作品：Skill 怎么用

**一句话**：本 Skill 是一套可复跑的统计分析与结果解读协议，Agent 加载后按“读契约 → 读数据字典 → 数据质量 → 描述统计 → 选方法 → 推断+效应量+CI → 图表 → 解释 → 输出复现”的顺序执行。

**关键流程**（详见 `SKILL.md`）：

1. 先读 `/input/task.md` 与 `/input/case.json`，找到 `output_contract` 声明的全部必填字段，再读 `environment/resources.yaml` 的数据字典与预装工具。
2. 数据质量前置：缺失（逐列计数、不静默填 0/删行）、异常（IQR/MAD 识别、先判物理不可能再处置）、重复（精确去重保留首次、近似重复标注人工确认）、字段类型与单位（保留原始值、显式换算）。
3. 假设检验在前：正态性（Shapiro-Wilk/Anderson-Darling，配对按差值）、方差齐性（Levene/Bartlett），据此选择参数或非参数方法。
4. 三组及以上不误用两样本 t；多重比较必校正（Holm/Tukey/Dunn/FDR）。
5. 每个结论绑定效应量（Cohen's d / Hedges' g / dz / rank-biserial r / η²·ω² / Cramér's V / OR / r）+ 置信区间（默认 95%）。
6. 结果解释区分统计显著与实际意义，不写“证明”，标注限制与需人工确认项。
7. 落盘 `/app/output/result.json`（含 `case_id` 与契约字段）、`analysis.py`、`cleaned_data.csv`、`plots/*.png`、`run.log`，随机种子固定、版本记录齐全，数字可复算。

**输入**：`/input/case.json` + `/input/task.md` + 资源文件（CSV/Excel/SQLite 等）。

**输出**：`/app/output/result.json`（结构化结果：case_id、status、data_quality、descriptive、assumption_checks、inference、effect_size、confidence_intervals、interpretation、evidence、uncertainty、change_log）+ 可复核代码/图/日志。

**适用条件**：两组/多组比较、相关性、回归、分类关联等常规科研统计；不用于实验设计、样本量估算、生存分析或论文正文撰写。

**依赖与版本**：Python 3 + numpy/scipy/pandas/matplotlib（见 `scripts/requirements.txt`）；SQLite 查询用标准库 `sqlite3`。

## 好效果：与基础方案对照

- **质量增益**：把“先检验假设再选方法、效应量与 CI 绑定结论、数据质量先报告后处置、多重比较校正”固化为强制步骤，避免基础 Agent 常见的“三组塞进 t 检验”“只有 p 值”“缺失当 0”等误用。
- **效率增益**：给出 8 步固定流程与 `scripts/stats_utils.py` 可复用函数（效应量、CI、多重比较校正均已实现），Agent 一次写脚本一次运行即可产出完整结果，减少反复重算与人工核对。
- **可核验**：result.json 每个数字都能由 `analysis.py` 重算；随机种子与版本记录保证换环境复跑得到同一组数字；失败与限制如实写入 status/uncertainty/change_log。

> 说明：正式案例、白板与测评结果由平台统一提供；本提交只含 Skill 及其必要资源，不含预制答案。`references/result-json.md` 中的示例数值均为示意，仅说明接口与流程。
