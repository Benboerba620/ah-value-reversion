"""估值分位和现金流指标的计算。全部是纯函数，每次只用「截至某一天」能看到的数据。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

STALE_DAYS = 30  # 最新估值数据比参考日期早超过这么多天，就当作没有数据


@dataclass
class MetricView:
    metric: str
    ok: bool                       # 能不能算出分位
    note: str = ""                 # 算不出时的原因
    value: Optional[float] = None  # 当前值
    date: Optional[pd.Timestamp] = None
    percentile: Optional[float] = None  # 0~100，当前值在自身历史中的分位
    median: Optional[float] = None
    p10: Optional[float] = None
    p90: Optional[float] = None
    robust_z: Optional[float] = None    # (当前 − 中位数) ÷ (1.4826 × 中位数绝对偏差)
    history_years: Optional[float] = None
    low: Optional[float] = None         # 比较窗口里的最低值和最高值（看板画区间用）
    high: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        d = dict(self.__dict__)
        d["date"] = self.date.strftime("%Y-%m-%d") if self.date is not None else None
        return d


def metric_view(df: pd.DataFrame, metric: str, as_of: pd.Timestamp,
                lookback_years: float, min_history_years: float) -> MetricView:
    """某个估值指标在 as_of 这天的分位。只用 as_of 当天及以前的数据。"""
    if df is None or df.empty:
        return MetricView(metric, False, "没有估值数据")
    hist = df[df["date"] <= as_of]
    if hist.empty:
        return MetricView(metric, False, "参考日期之前没有估值数据")
    last = hist.iloc[-1]
    if (as_of - last["date"]).days > STALE_DAYS:
        return MetricView(metric, False, f"最新估值停在 {last['date']:%Y-%m-%d}，数据过旧")
    cur = float(last["value"])
    if cur <= 0:
        note = "当前亏损，PE 没有意义" if metric == "pe_ttm" else "净资产为负，PB 没有意义"
        return MetricView(metric, False, note, value=cur, date=last["date"])
    hist = hist[hist["value"] > 0]  # 亏损或资不抵债时期的估值没有可比性
    first_date = hist["date"].iloc[0]
    years = (as_of - first_date).days / 365.25
    if years < min_history_years:
        return MetricView(metric, False, f"历史只有 {years:.1f} 年，不足 {min_history_years} 年",
                          value=cur, date=last["date"], history_years=round(years, 2))
    window = hist[hist["date"] > as_of - pd.DateOffset(years=int(lookback_years))]["value"].to_numpy(dtype=float)
    pct = float((window <= cur).mean() * 100)
    med = float(np.median(window))
    mad = float(np.median(np.abs(window - med)))
    rz = (cur - med) / (1.4826 * mad) if mad > 0 else None
    return MetricView(metric, True, "", cur, last["date"], round(pct, 2), med,
                      float(np.percentile(window, 10)), float(np.percentile(window, 90)),
                      round(rz, 2) if rz is not None else None, round(min(years, lookback_years), 2),
                      float(window.min()), float(window.max()))


def combine(views: List[MetricView], mode: str) -> Optional[float]:
    """把几个指标的分位合成一个数。

    any 模式取最低的分位（只要有一个指标便宜就算便宜），
    all 模式取最高的分位（每个指标都要便宜）。
    这样「合成分位 ≤ 门槛」正好等于 any/all 的含义，卖出时也用同一个数。
    """
    pcts = [v.percentile for v in views if v.ok and v.percentile is not None]
    if not pcts:
        return None
    if mode == "all" and len(pcts) < len(views):
        return None
    return min(pcts) if mode == "any" else max(pcts)


def percentile_path(df: pd.DataFrame, metric: str, lookback_years: float,
                    min_history_years: float, start: Optional[pd.Timestamp] = None) -> pd.DataFrame:
    """每个估值观测日当天的分位、中位数、10/90 分位（都只用当天及以前的数据）。

    返回列：date, value, percentile, median, p10, p90（历史不够时为 NaN）。
    """
    cols = ["date", "value", "percentile", "median", "p10", "p90"]
    if df is None or df.empty:
        return pd.DataFrame(columns=cols)
    full = df.sort_values("date").reset_index(drop=True)
    # 估值 ≤ 0（亏损、资不抵债）的点不参与历史比较，当天的分位记为空，回放里就不会沿用之前的分位
    d = full[full["value"] > 0].reset_index(drop=True)
    dates = d["date"].to_numpy()
    vals = d["value"].to_numpy(dtype=float)
    out = []
    lb = pd.DateOffset(years=int(lookback_years))
    first = d["date"].iloc[0] if len(d) else None
    pos = 0
    for t, v in zip(full["date"], full["value"].to_numpy(dtype=float)):
        if v > 0:
            i = pos
            pos += 1
        else:
            i = None
        if start is not None and t < start:
            continue
        row = {"date": t, "value": v, "percentile": np.nan, "median": np.nan, "p10": np.nan, "p90": np.nan}
        if i is not None and (t - first).days / 365.25 >= min_history_years:
            lo = np.searchsorted(dates, np.datetime64(t - lb), side="right")
            w = vals[lo:i + 1]
            row.update(percentile=float((w <= vals[i]).mean() * 100), median=float(np.median(w)),
                       p10=float(np.percentile(w, 10)), p90=float(np.percentile(w, 90)))
        out.append(row)
    return pd.DataFrame(out, columns=cols)


# ---------------- 现金流 ----------------

@dataclass
class CashView:
    ok: bool
    passed: Optional[bool] = None
    note: str = ""
    checks: List[Dict[str, Any]] = field(default_factory=list)
    years: List[Dict[str, Any]] = field(default_factory=list)
    fcf_to_profit: Optional[float] = None
    net_debt_to_ocf: Optional[float] = None
    latest_year: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.__dict__)


def availability_dates(fin: pd.DataFrame, lag_days: int) -> pd.Series:
    """每份年报对外可用的日期：有公告日用公告日；没有的按财年结束日 + lag_days 估。

    财年结束日优先用 period_end 列（港股有 3 月、6 月结束的财年），没有就按当年 12 月 31 日。
    """
    year_end = pd.to_datetime(fin["fiscal_year"].astype(str) + "-12-31")
    if "period_end" in fin.columns:
        year_end = pd.to_datetime(fin["period_end"], errors="coerce").fillna(year_end)
    return fin["available_date"].where(fin["available_date"].notna(), year_end + pd.Timedelta(days=lag_days))


def available_financials(fin: pd.DataFrame, as_of: pd.Timestamp, lag_days: int) -> pd.DataFrame:
    """as_of 这天已经公布的年报。"""
    if fin is None or fin.empty:
        return pd.DataFrame(columns=fin.columns if fin is not None else [])
    return fin[availability_dates(fin, lag_days) <= as_of].sort_values("fiscal_year")


def _num(x: Any) -> Optional[float]:
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(f) else f


def cash_view(fin: pd.DataFrame, params: Dict[str, Any], as_of: pd.Timestamp, lag_days: int) -> CashView:
    """按 rules.yaml 的 cashflow 规则判断现金流质量。"""
    n = int(params["years"])
    avail = available_financials(fin, as_of, lag_days)
    avail = avail[avail["ocf"].notna() & avail["net_profit"].notna()]
    if len(avail) < n:
        return CashView(False, None, f"能用的年报只有 {len(avail)} 年，规则要求 {n} 年")
    last = avail.tail(n)
    latest_year = int(last["fiscal_year"].iloc[-1])
    if as_of.year - latest_year > 2:
        return CashView(False, None, f"最新年报是 {latest_year} 年，太旧")
    if last["capex"].isna().any():
        return CashView(False, None, "资本开支数据缺失，算不出自由现金流")
    ocf = last["ocf"].astype(float).to_numpy()
    capex = last["capex"].astype(float).abs().to_numpy()
    np_ = last["net_profit"].astype(float).to_numpy()
    fcf = ocf - capex
    years = [{"fiscal_year": int(y), "ocf": float(o), "capex": float(c), "fcf": float(f), "net_profit": float(p)}
             for y, o, c, f, p in zip(last["fiscal_year"], ocf, capex, fcf, np_)]
    ocf_pos = int((ocf > 0).sum())
    fcf_pos = int((fcf > 0).sum())
    profit_sum = float(np_.sum())
    ratio = float(fcf.sum() / profit_sum) if profit_sum > 0 else None
    debt = _num(last["debt"].iloc[-1])
    if debt is None:
        return CashView(False, None, f"{latest_year} 年的有息负债数据缺失，算不出净负债")
    cash = _num(last["cash"].iloc[-1]) or 0.0  # 现金缺失按 0 算：只会让净负债偏高，不会放过坏公司
    net_debt = debt - cash
    latest_ocf = float(ocf[-1])
    if net_debt <= 0:
        nd_ratio: Optional[float] = 0.0
        nd_text = "净现金"
    elif latest_ocf > 0:
        nd_ratio = net_debt / latest_ocf
        nd_text = f"{nd_ratio:.2f} 倍"
    else:
        nd_ratio = None
        nd_text = "有净负债且最近一年经营现金流为负"
    checks = [
        {"item": "经营现金流为正的年数", "value": f"{ocf_pos}/{n}",
         "threshold": f"≥ {params['ocf_positive_min_years']}", "ok": ocf_pos >= params["ocf_positive_min_years"]},
        {"item": "自由现金流为正的年数", "value": f"{fcf_pos}/{n}",
         "threshold": f"≥ {params['fcf_positive_min_years']}", "ok": fcf_pos >= params["fcf_positive_min_years"]},
        {"item": "累计自由现金流 ÷ 累计净利润", "value": f"{ratio:.2f}" if ratio is not None else "累计净利润 ≤ 0",
         "threshold": f"≥ {params['fcf_to_profit_min']}", "ok": ratio is not None and ratio >= params["fcf_to_profit_min"]},
        {"item": "净负债 ÷ 经营现金流", "value": nd_text,
         "threshold": f"≤ {params['net_debt_to_ocf_max']}", "ok": nd_ratio is not None and nd_ratio <= params["net_debt_to_ocf_max"]},
    ]
    passed = all(c["ok"] for c in checks)
    return CashView(True, passed, "", checks, years, ratio, nd_ratio, latest_year)


NOT_GENERAL = {"bank", "insurance", "securities"}


def roic_by_year(fin: pd.DataFrame) -> List[Dict[str, Any]]:
    """每个财年的 ROIC（看板画图用；第 4 步「赚钱能力稳定」也用它）。

    ROIC = 税后经营利润 ÷ 投入资本
      税后经营利润 = (税前利润 + 利息支出) × (1 − 有效税率)，有效税率 = 所得税 ÷ 税前利润
      投入资本     = 股东权益合计（含少数股东）+ 有息负债
    分子分母都含少数股东，口径一致。有效税率限制在 0~50%；税前亏损的年份不扣税。
    银行、保险、券商不算；投入资本 ≤ 0 不算。
    """
    need = {"pretax_profit", "interest_expense", "income_tax", "equity", "debt"}
    if fin is None or fin.empty or not need <= set(fin.columns):
        return []
    fin = fin.sort_values("fiscal_year")
    # 金融公司早年的报表有时没标类型：按最新一年的类型判断整家公司
    if str(fin["statement_type"].iloc[-1]) in NOT_GENERAL:
        return []
    out = []
    for _, r in fin.iterrows():
        if str(r.get("statement_type")) in NOT_GENERAL:
            continue
        pre, inte, tax, eq, debt = (_num(r.get(k)) for k in ("pretax_profit", "interest_expense", "income_tax", "equity", "debt"))
        if pre is None or eq is None or debt is None:
            continue
        inte = inte or 0.0
        rate = min(max(tax / pre, 0.0), 0.5) if (tax is not None and pre > 0) else 0.0
        ebit = pre + inte
        capital = eq + debt
        if capital <= 0:
            continue
        nopat = ebit * (1 - rate) if ebit > 0 else ebit
        out.append({"fiscal_year": int(r["fiscal_year"]), "roic": round(nopat / capital * 100, 2),
                    "nopat": nopat, "capital": capital})
    return out


def roic_view(fin: pd.DataFrame, as_of: pd.Timestamp, lag_days: int) -> Optional[Dict[str, Any]]:
    """as_of 这天能看到的最新一份年报的 ROIC（%）。算不出返回 None。"""
    avail = available_financials(fin, as_of, lag_days)
    if avail.empty or str(avail["statement_type"].iloc[-1]) in NOT_GENERAL:
        return None
    rows = roic_by_year(avail)
    # 只认最新那一年：最新年报算不出时不拿更早的年份充数
    return rows[-1] if rows and rows[-1]["fiscal_year"] == int(avail["fiscal_year"].iloc[-1]) else None


def correlation_groups(prices: Dict[str, pd.DataFrame], window_days: int, threshold: float) -> List[List[str]]:
    """按最近 window_days 个交易日的日涨跌相关性分组：两只的相关系数 > threshold 就连在一起，连通的算一组。
    只返回两只以上的组。行情不足 window_days 一半的股票不参与。"""
    rets = {}
    for sym, df in prices.items():
        if df is None or df.empty:
            continue
        s = df.set_index("date")["close"].astype(float).pct_change().dropna().iloc[-window_days:]
        if len(s) >= window_days // 2:
            rets[sym] = s
    if len(rets) < 2:
        return []
    corr = pd.DataFrame(rets).corr(min_periods=window_days // 2)
    syms = list(corr.columns)
    parent = {s: s for s in syms}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, a in enumerate(syms):
        for b in syms[i + 1:]:
            v = corr.loc[a, b]
            if pd.notna(v) and v > threshold:
                parent[find(a)] = find(b)
    groups: Dict[str, List[str]] = {}
    for s_ in syms:
        groups.setdefault(find(s_), []).append(s_)
    return sorted((sorted(g) for g in groups.values() if len(g) > 1), key=lambda g: (-len(g), g))
