"""
stats_utils.py — 科研数据统计分析的稳健辅助函数（无状态、可复现）。

设计约定：
- 所有随机/重采样需要种子的函数都接受 seed 参数，默认 42。
- 输入约定：连续数据用 numpy 数组；分组比较用两个数组或多个数组列表。
- 返回值统一为 dict，便于直接写入 result.json。
- 仅依赖 numpy / scipy / pandas（运行时预装）；若缺少某个库，import 失败会给出清晰提示。

这是辅助工具，不是答案。具体分析脚本（analysis.py）应调用这些函数，
并把返回值连同检验结论一并写入 /app/output/result.json。
"""

from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

try:
    from scipy import stats
    from scipy.optimize import brentq
    _HAS_SCIPY = True
except Exception as _e:  # pragma: no cover
    stats = None
    brentq = None
    _HAS_SCIPY = False
    _SCIPY_ERR = str(_e)

try:
    import pandas as pd
    _HAS_PANDAS = True
except Exception as _e:  # pragma: no cover
    pd = None
    _HAS_PANDAS = False
    _PANDAS_ERR = str(_e)


def _require_scipy():
    if not _HAS_SCIPY:
        raise RuntimeError(f"scipy 不可用（{_SCIPY_ERR}）；本函数需要 scipy.stats")


def _require_pandas():
    if not _HAS_PANDAS:
        raise RuntimeError(f"pandas 不可用（{_PANDAS_ERR}）；本函数需要 pandas")


def _as_float_array(x, name: str = "x") -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    arr = arr[~np.isnan(arr)]
    if arr.size == 0:
        raise ValueError(f"{name} 不含任何有效数值")
    return arr


def format_p(p: float, digits: int = 3) -> str:
    """p 值格式化：<0.001 写 '<0.001'，否则保留指定小数位。"""
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "NA"
    if p < 10 ** (-digits):
        return f"<{10 ** (-digits):.{digits}f}".rstrip("0").rstrip(".")
    return f"{p:.{digits}f}"


# ---------------------------------------------------------------- 数据加载 ----

def load_table(path: str, **kwargs) -> "pd.DataFrame":
    """按扩展名加载 csv/tsv/xlsx/sqlite 表。SQLite 时 kwargs.table 指定表名。"""
    _require_pandas()
    p = str(path).lower()
    if p.endswith((".csv", ".tsv")):
        sep = "\t" if p.endswith(".tsv") else ","
        kwargs.setdefault("na_values", ["", "NA", "NaN", "null", "NULL", "N/A", "unknown", "Unknown", "未知"])
        return pd.read_csv(path, sep=sep, **kwargs)
    if p.endswith((".xlsx", ".xls")):
        return pd.read_excel(path, **kwargs)
    if p.endswith((".db", ".sqlite", ".sqlite3")):
        import sqlite3
        table = kwargs.pop("table", None)
        query = kwargs.pop("query", None)
        con = sqlite3.connect(path)
        if query:
            df = pd.read_sql_query(query, con, **kwargs)
        else:
            if table is None:
                tables = pd.read_sql_query("SELECT name FROM sqlite_master WHERE type='table'", con)
                names = tables["name"].tolist()
                if len(names) != 1:
                    raise ValueError(f"数据库含多个表，请指定 table：{names}")
                table = names[0]
            df = pd.read_sql_query(f"SELECT * FROM {table}", con, **kwargs)
        con.close()
        return df
    raise ValueError(f"不支持的文件类型：{path}")


def sqlite_schema(path: str) -> List[Dict[str, str]]:
    """读取 SQLite 各表的列名与声明类型，用于字段口径核查。"""
    import sqlite3
    con = sqlite3.connect(path)
    cur = con.cursor()
    rows = cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
    out = []
    for (name,) in rows:
        cols = cur.execute(f"PRAGMA table_info({name})").fetchall()
        out.append({
            "table": name,
            "columns": [{"name": c[1], "type": c[2], "notnull": bool(c[3])} for c in cols],
        })
    con.close()
    return out


# ---------------------------------------------------------------- 数据质量 ----

def missing_report(df) -> Dict:
    """按列统计缺失数/比例与整体缺失行数。"""
    _require_pandas()
    n_rows = len(df)
    per_col = []
    for col in df.columns:
        n_missing = int(df[col].isna().sum())
        per_col.append({"column": str(col), "n_missing": n_missing,
                        "rate": round(n_missing / n_rows, 4) if n_rows else 0.0})
    listwise = int(df.isna().any(axis=1).sum())
    return {"n_rows": n_rows, "columns": per_col, "rows_with_any_missing": listwise}


def outlier_flags(x, seed: int = 42) -> Dict:
    """IQR 与 MAD 两种口径识别统计异常值；返回命中下标与上下界。"""
    arr = _as_float_array(x)
    q1, q3 = np.percentile(arr, [25, 75])
    iqr = q3 - q1
    lo_iqr, hi_iqr = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med)))
    lo_mad, hi_mad = med - 3 * 1.4826 * mad, med + 3 * 1.4826 * mad
    iqr_idx = np.where((arr < lo_iqr) | (arr > hi_iqr))[0].tolist()
    mad_idx = np.where((arr < lo_mad) | (arr > hi_mad))[0].tolist()
    return {
        "n": int(arr.size),
        "iqr": {"bounds": [float(lo_iqr), float(hi_iqr)], "n_flagged": len(iqr_idx), "index": iqr_idx},
        "mad": {"bounds": [float(lo_mad), float(hi_mad)], "n_flagged": len(mad_idx), "index": mad_idx},
    }


def duplicate_report(df, subset: Optional[Sequence[str]] = None) -> Dict:
    """精确重复行报告；subset 指定主键时统计近似重复（ID 重复但其他列不同）。"""
    _require_pandas()
    n_before = len(df)
    exact = int(df.duplicated(keep="first").sum())
    near = None
    if subset is not None:
        sub = list(subset)
        exact_key = int(df.duplicated(subset=sub, keep=False).sum())
        dup_rows = df[df.duplicated(subset=sub, keep=False)]
        # 主键相同但整行不完全相同的行数
        near = int(dup_rows[~dup_rows.duplicated(keep=False)].shape[0]) if len(dup_rows) else 0
        n_key_dup = exact_key
    else:
        n_key_dup = exact
    return {"n_before": n_before, "n_exact_duplicates": exact,
            "n_after_drop_exact": n_before - exact,
            "key_duplicate_rows": n_key_dup,
            "near_duplicates_for_review": near,
            "rule": "精确重复保留首次"}


# ---------------------------------------------------------------- 描述统计 ----

def describe_continuous(x) -> Dict:
    """连续变量描述：n、缺失、均值、SD、中位数、IQR、分位数、范围、偏度峰度。"""
    arr = np.asarray(x, dtype=float)
    n_missing = int(np.isnan(arr).sum())
    valid = arr[~np.isnan(arr)]
    out = {"n_raw": int(arr.size), "n_missing": n_missing, "n": int(valid.size)}
    if valid.size == 0:
        return out
    out.update({
        "mean": float(np.mean(valid)),
        "sd": float(np.std(valid, ddof=1)) if valid.size > 1 else None,
        "median": float(np.median(valid)),
        "q1": float(np.percentile(valid, 25)),
        "q3": float(np.percentile(valid, 75)),
        "iqr": float(np.percentile(valid, 75) - np.percentile(valid, 25)),
        "min": float(np.min(valid)),
        "max": float(np.max(valid)),
        "skewness": float(stats.skew(valid)) if (_HAS_SCIPY and valid.size > 2) else None,
        "kurtosis": float(stats.kurtosis(valid)) if (_HAS_SCIPY and valid.size > 3) else None,
    })
    return out


# ---------------------------------------------------------------- 假设检验 ----

def normality_test(x, method: str = "auto") -> Dict:
    """正态性检验。n<3 返回不可做；否则 Shapiro-Wilk（n<=5000）或 Anderson-Darling。"""
    arr = _as_float_array(x)
    n = arr.size
    if n < 3:
        return {"n": n, "method": method, "testable": False, "reason": "n<3 无法检验正态性"}
    use_shapiro = (method == "auto" and n <= 5000) or method == "shapiro"
    if use_shapiro:
        _require_scipy()
        w, p = stats.shapiro(arr)
        return {"n": n, "method": "Shapiro-Wilk", "testable": True, "statistic": float(w), "p": float(p)}
    _require_scipy()
    res = stats.anderson(arr, dist="norm")
    return {"n": n, "method": "Anderson-Darling", "testable": True,
            "statistic": float(res.statistic),
            "critical_values": {f"{lv:.0f}%": float(cv) for lv, cv in zip(res.significance_level, res.critical_values)},
            "note": "统计量超过某显著性水平临界值则拒绝正态"}


def variance_homogeneity(groups: Sequence[Sequence[float]], method: str = "levene") -> Dict:
    """方差齐性检验：默认 Levene(median)，可传 bartlett。组内常数列返回不可比。"""
    cleaned = []
    for g in groups:
        arr = _as_float_array(g)
        if np.std(arr, ddof=1) == 0:
            return {"testable": False, "reason": "存在组内方差为 0 的常数列，方差齐性检验无意义"}
        cleaned.append(arr)
    _require_scipy()
    if method == "bartlett":
        st, p = stats.bartlett(*cleaned)
        return {"method": "Bartlett", "testable": True, "statistic": float(st), "p": float(p)}
    st, p = stats.levene(*cleaned, center="median")
    return {"method": "Levene(median)", "testable": True, "statistic": float(st), "p": float(p)}


# ---------------------------------------------------------------- 推断统计 ----

def two_group_test(x1, x2, paired: bool = False) -> Dict:
    """两组连续比较：正态性+方差齐性引导方法选择，返回检验与效应量。"""
    a, b = _as_float_array(x1), _as_float_array(x2)
    _require_scipy()
    if paired:
        if a.size != b.size:
            raise ValueError("配对数据两组长度必须一致")
        diff = a - b
        norm = normality_test(diff)
        if norm.get("testable") and norm["p"] >= 0.05:
            t, p = stats.ttest_rel(a, b)
            d = float(np.mean(diff) / np.std(diff, ddof=1)) if np.std(diff, ddof=1) else None
            ci = mean_ci(diff)
            return {"design": "paired", "test_used": "paired t-test", "statistic": float(t),
                    "df": int(a.size - 1), "p_value": float(p),
                    "effect_size": {"measure": "Cohen's dz", "value": d},
                    "mean_diff_ci": ci, "normality": norm}
        w, p = stats.wilcoxon(a, b)
        return {"design": "paired", "test_used": "Wilcoxon signed-rank", "statistic": float(w),
                "df": None, "p_value": float(p),
                "effect_size": {"measure": "matched-pairs rank-biserial r",
                                "value": matched_pairs_rank_biserial(a - b),
                                "median_difference": float(np.median(a - b))},
                "normality": norm, "note": "差值不满足正态，改用 Wilcoxon"}
    norm1, norm2 = normality_test(a), normality_test(b)
    normal = (norm1.get("p", 0) >= 0.05) and (norm2.get("p", 0) >= 0.05)
    hom = variance_homogeneity([a, b])
    if normal:
        eq = hom.get("testable") and hom["p"] >= 0.05
        t, p = stats.ttest_ind(a, b, equal_var=bool(eq))
        d_measure, d_val, d_ci = cohens_d(a, b, hedges=True)
        return {"design": "independent", "test_used": ("Student t (equal var)" if eq else "Welch t"),
                "statistic": float(t), "df": (float(a.size + b.size - 2) if eq else welch_df(a, b)),
                "p_value": float(p),
                "effect_size": {"measure": d_measure, "value": d_val, "ci": d_ci},
                "mean_diff_ci": mean_diff_ci(a, b, welch=not eq),
                "normality": {"x1": norm1, "x2": norm2}, "variance_homogeneity": hom}
    u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
    r = rank_biserial(u, a.size, b.size)
    return {"design": "independent", "test_used": "Mann-Whitney U", "statistic": float(u),
            "df": None, "p_value": float(p),
            "effect_size": {"measure": "rank-biserial r", "value": r,
                            "hodges_lehmann_median_difference": hodges_lehmann_point(a, b)},
            "normality": {"x1": norm1, "x2": norm2},
            "note": "至少一组不满足正态，改用 Mann-Whitney U；中位差的置信区间需 bootstrap，见 SKILL.md"}


def k_group_test(groups: Sequence[Sequence[float]]) -> Dict:
    """≥3 组独立比较：ANOVA 或 Kruskal-Wallis，附效应量。"""
    cleaned = [_as_float_array(g) for g in groups]
    _require_scipy()
    k = len(cleaned)
    n_total = sum(g.size for g in cleaned)
    norms = [normality_test(g) for g in cleaned]
    all_normal = all(n.get("testable") and n["p"] >= 0.05 for n in norms)
    hom = variance_homogeneity(cleaned)
    if all_normal and hom.get("testable") and hom["p"] >= 0.05:
        f, p = stats.f_oneway(*cleaned)
        df_eff, df_err = k - 1, n_total - k
        return {"test_used": "one-way ANOVA", "statistic": float(f),
                "df": [df_eff, df_err], "p_value": float(p),
                "effect_size": {"eta_squared": eta_squared(f, df_eff, df_err),
                                "omega_squared": omega_squared(f, df_eff, df_err)},
                "normality": norms, "variance_homogeneity": hom}
    h, p = stats.kruskal(*cleaned)
    return {"test_used": "Kruskal-Wallis", "statistic": float(h),
            "df": k - 1, "p_value": float(p),
            "effect_size": {"epsilon_squared": kw_epsilon_squared(h, n_total)},
            "normality": norms, "variance_homogeneity": hom,
            "note": "不满足方差分析假设，改用 Kruskal-Wallis"}


def correlation(x, y, method: str = "pearson") -> Dict:
    """Pearson 或 Spearman 相关，附 Pearson r 的 Fisher-z 95% CI。"""
    a, b = _as_float_array(x), _as_float_array(y)
    if a.size != b.size:
        raise ValueError("两变量长度必须一致")
    _require_scipy()
    if method == "spearman":
        rho, p = stats.spearmanr(a, b)
        return {"method": "Spearman", "statistic": float(rho), "p_value": float(p), "n": int(a.size)}
    r, p = stats.pearsonr(a, b)
    return {"method": "Pearson", "statistic": float(r), "p_value": float(p),
            "n": int(a.size), "ci": pearson_ci(r, a.size)}


def chi_square(table: np.ndarray, correction: bool = True) -> Dict:
    """列联表 χ² 或 Fisher 精确（自动判断），附 Cramér's V / OR。"""
    tbl = np.asarray(table, dtype=float)
    _require_scipy()
    n = float(tbl.sum())
    r, c = tbl.shape
    expected = np.outer(tbl.sum(axis=1), tbl.sum(axis=0)) / n
    small = np.sum(expected < 5)
    cells = expected.size
    if small / cells > 0.2 or (expected < 1).any():
        if tbl.shape == (2, 2):
            orv, p = stats.fisher_exact(tbl)
            return {"test_used": "Fisher exact", "odds_ratio": float(orv),
                    "odds_ratio_ci": odds_ratio_ci(tbl), "p_value": float(p), "n": int(n)}
        return {"test_used": "Fisher-Freeman-Halton (需精确计算，此处仅提示)",
                "note": "r×c 且期望频数不足，建议用精确检验或降级为描述性结论", "n": int(n)}
    chi2, p, _dof, _exp = stats.chi2_contingency(tbl, correction=correction)
    out = {"test_used": "Pearson chi-square", "statistic": float(chi2),
           "df": int((r - 1) * (c - 1)), "p_value": float(p), "n": int(n),
           "effect_size": {"cramers_v": cramers_v(chi2, n, r, c)}}
    if tbl.shape == (2, 2):
        out["odds_ratio"] = odds_ratio(tbl)
        out["odds_ratio_ci"] = odds_ratio_ci(tbl)
    return out


# ---------------------------------------------------------------- 效应量 ----

def cohens_d(x1, x2, hedges: bool = False, conf: float = 0.95) -> Tuple[str, float, List[float]]:
    """两组独立 Cohen's d（或 Hedges' g）与非中心 t 95% CI。返回 (measure, value, [lo, hi])。"""
    a, b = _as_float_array(x1), _as_float_array(x2)
    _require_scipy()
    n1, n2 = a.size, b.size
    s1, s2 = np.std(a, ddof=1), np.std(b, ddof=1)
    sp = math.sqrt(((n1 - 1) * s1 ** 2 + (n2 - 1) * s2 ** 2) / (n1 + n2 - 2))
    d = (np.mean(a) - np.mean(b)) / sp
    # 非中心 t 置信区间（对 d 计算，再统一应用 Hedges 校正因子）
    t_obs = d * math.sqrt(n1 * n2 / (n1 + n2))
    df = n1 + n2 - 2
    alpha = 1 - conf
    try:
        lo_nc = brentq(lambda nc: stats.nct.ppf(alpha / 2, df, nc) - t_obs, -50, 50)
        hi_nc = brentq(lambda nc: stats.nct.ppf(1 - alpha / 2, df, nc) - t_obs, -50, 50)
        scale = math.sqrt((n1 + n2) / (n1 * n2))
        ci = [lo_nc * scale, hi_nc * scale]
    except Exception:
        se = math.sqrt((n1 + n2) / (n1 * n2) + d ** 2 / (2 * (n1 + n2)))
        z = stats.norm.ppf(1 - alpha / 2)
        ci = [d - z * se, d + z * se]
    measure = "Cohen's d"
    if hedges:
        j = 1 - 3 / (4 * (n1 + n2) - 9)
        d, ci = d * j, [c * j for c in ci]
        measure = "Hedges' g"
    return measure, float(d), [float(c) for c in ci]


def rank_biserial(u: float, n1: int, n2: int) -> float:
    """Mann-Whitney U 的 rank-biserial 相关（-1..1）。"""
    return float(1 - 2 * u / (n1 * n2))


def hodges_lehmann_point(x1, x2) -> Optional[float]:
    """两组独立的 Hodges-Lehmann 中位差（原始尺度效应量）= median(a_i - b_j)。"""
    a, b = _as_float_array(x1), _as_float_array(x2)
    n1, n2 = a.size, b.size
    if n1 * n2 > 5_000_000:
        # 大样本分块，避免内存峰值
        meds = []
        for i in range(0, n1, 2000):
            chunk = a[i:i + 2000]
            meds.append(np.median(chunk[:, None] - b[None, :]))
        return float(np.median(np.asarray(meds)))
    return float(np.median(a[:, None] - b[None, :]))


def matched_pairs_rank_biserial(diff: Sequence[float]) -> Optional[float]:
    """配对 Wilcoxon 的 matched-pairs rank-biserial 相关（Kerby 2014），-1..1。

    r = (SR_positive - SR_negative) / (SR_positive + SR_negative)，零差值不参与。
    """
    d = np.asarray(diff, dtype=float)
    d = d[~np.isnan(d)]
    d = d[d != 0]
    if d.size == 0:
        return None
    _require_scipy()
    ranks = stats.rankdata(np.abs(d))
    pos = float(ranks[d > 0].sum())
    neg = float(ranks[d < 0].sum())
    if pos + neg == 0:
        return None
    return float((pos - neg) / (pos + neg))


def eta_squared(f: float, df_effect: int, df_error: int) -> float:
    """由 F 与自由度计算 η²。"""
    return float(df_effect * f / (df_effect * f + df_error))


def omega_squared(f: float, df_effect: int, df_error: int) -> float:
    """由 F 与自由度计算 ω²（偏差校正）。"""
    return float(df_effect * (f - 1) / (df_effect * f + df_error + 1))


def kw_epsilon_squared(h: float, n_total: int) -> float:
    """Kruskal-Wallis 的 epsilon-squared（Tomczak & Tomczak 2014），= H/(n-1)。"""
    return float(h / (n_total - 1)) if n_total > 1 else None


def cramers_v(chi2: float, n: float, r: int, c: int) -> float:
    return float(math.sqrt(chi2 / (n * min(r - 1, c - 1))))


def _or_cells(table: np.ndarray) -> Tuple[float, float, float, float]:
    """返回 2×2 表四格（含 0.5 连续性校正）。"""
    a, b = float(table[0, 0]), float(table[0, 1])
    c, d = float(table[1, 0]), float(table[1, 1])
    if any(v == 0 for v in (a, b, c, d)):
        a, b, c, d = a + 0.5, b + 0.5, c + 0.5, d + 0.5
    return a, b, c, d


def odds_ratio(table: np.ndarray) -> float:
    """2×2 表优势比 OR（含 0.5 连续性校正）。"""
    a, b, c, d = _or_cells(table)
    return float((a * d) / (b * c))


def odds_ratio_ci(table: np.ndarray, conf: float = 0.95) -> List[float]:
    """2×2 表的 OR 的 log-OR 95% CI（含 0.5 连续性校正）。"""
    a, b, c, d = _or_cells(table)
    se = math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
    z = stats.norm.ppf(1 - (1 - conf) / 2) if _HAS_SCIPY else 1.96
    lo, hi = math.log((a * d) / (b * c)) - z * se, math.log((a * d) / (b * c)) + z * se
    return [math.exp(lo), math.exp(hi)]


def pearson_ci(r: float, n: int, conf: float = 0.95) -> List[float]:
    """Pearson r 的 Fisher-z 95% CI。"""
    z = math.atanh(max(-0.999999, min(0.999999, r)))
    se = 1 / math.sqrt(n - 3)
    zc = 1.96 if conf == 0.95 else (stats.norm.ppf(1 - (1 - conf) / 2) if _HAS_SCIPY else 1.96)
    return [math.tanh(z - zc * se), math.tanh(z + zc * se)]


# ---------------------------------------------------------------- 置信区间 ----

def mean_ci(x, conf: float = 0.95) -> Dict:
    """均值 95% CI。"""
    arr = _as_float_array(x)
    n = arr.size
    m = float(np.mean(arr))
    se = float(np.std(arr, ddof=1) / math.sqrt(n)) if n > 1 else None
    if se is None:
        return {"estimate": m, "ci": None, "n": n, "note": "n<2 无法给区间"}
    _require_scipy()
    tcrit = stats.t.ppf(1 - (1 - conf) / 2, n - 1)
    return {"estimate": m, "ci": [m - tcrit * se, m + tcrit * se], "level": conf, "n": n}


def welch_df(x1, x2) -> float:
    """Welch-Satterthwaite 自由度。"""
    a, b = _as_float_array(x1), _as_float_array(x2)
    n1, n2 = a.size, b.size
    s1, s2 = np.std(a, ddof=1) ** 2, np.std(b, ddof=1) ** 2
    num = (s1 / n1 + s2 / n2) ** 2
    den = (s1 / n1) ** 2 / (n1 - 1) + (s2 / n2) ** 2 / (n2 - 1)
    return float(num / den)


def mean_diff_ci(x1, x2, welch: bool = False, conf: float = 0.95) -> Dict:
    """两组独立均值差 95% CI。"""
    a, b = _as_float_array(x1), _as_float_array(x2)
    n1, n2 = a.size, b.size
    diff = float(np.mean(a) - np.mean(b))
    _require_scipy()
    if welch:
        s1, s2 = np.std(a, ddof=1) ** 2, np.std(b, ddof=1) ** 2
        se = math.sqrt(s1 / n1 + s2 / n2)
        df = welch_df(a, b)
    else:
        sp = math.sqrt(((n1 - 1) * np.std(a, ddof=1) ** 2 + (n2 - 1) * np.std(b, ddof=1) ** 2) / (n1 + n2 - 2))
        se = sp * math.sqrt(1 / n1 + 1 / n2)
        df = n1 + n2 - 2
    tcrit = stats.t.ppf(1 - (1 - conf) / 2, df)
    return {"estimate": diff, "ci": [diff - tcrit * se, diff + tcrit * se],
            "level": conf, "df": float(df), "method": "Welch" if welch else "pooled"}


def wilson_ci(k: int, n: int, conf: float = 0.95) -> List[float]:
    """比例 Wilson 95% CI。"""
    if n <= 0:
        raise ValueError("n 必须为正")
    z = 1.96 if conf == 0.95 else (stats.norm.ppf(1 - (1 - conf) / 2) if _HAS_SCIPY else 1.96)
    p = k / n
    denom = 1 + z ** 2 / n
    center = (p + z ** 2 / (2 * n)) / denom
    margin = z * math.sqrt((p * (1 - p) + z ** 2 / (4 * n)) / n) / denom
    return [center - margin, center + margin]


# ---------------------------------------------------------------- 多重比较 ----

def holm_bonferroni(pvals: Sequence[float]) -> List[Dict]:
    """Holm-Bonferroni 校正。输入原始 p 值列表，返回每项的校正结果。"""
    ps = list(pvals)
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adjusted = [0.0] * m
    prev = None
    for rank, idx in enumerate(order):
        val = ps[idx] * (m - rank)
        if prev is not None:
            val = max(val, prev)
        adjusted[idx] = min(1.0, val)
        prev = adjusted[idx]
    return [{"p_raw": float(p), "p_holm": float(a), "significant_005": bool(a < 0.05)} for p, a in zip(ps, adjusted)]


def bh_fdr(pvals: Sequence[float]) -> List[Dict]:
    """Benjamini-Hochberg FDR 校正。"""
    ps = list(pvals)
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adjusted = [0.0] * m
    prev = 1.0
    for rank in range(m - 1, -1, -1):
        idx = order[rank]
        val = ps[idx] * m / (rank + 1)
        val = min(val, prev)
        adjusted[idx] = val
        prev = val
    return [{"p_raw": float(p), "p_fdr": float(a), "significant_005": bool(a < 0.05)} for p, a in zip(ps, adjusted)]


# ---------------------------------------------------------------- 自检演示 ----

if __name__ == "__main__":
    rng = np.random.default_rng(42)
    a = rng.normal(5, 1, 30)
    b = rng.normal(4.5, 1.1, 30)
    print("two_group_test:", two_group_test(a, b))
    print("correlation:", correlation(a, a + rng.normal(0, 0.5, 30)))
    print("holm:", holm_bonferroni([0.001, 0.02, 0.2]))
    print("wilson:", wilson_ci(12, 30))
