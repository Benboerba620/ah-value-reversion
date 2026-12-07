"""读取并检查 config/rules.yaml 和 config/settings.yaml。

数值只写在 YAML 里；这里只写「每一项应该是什么类型、取值范围多少」，
配置写错时给出能看懂的中文提示。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


class ConfigError(ValueError):
    """配置写错。message 是给人看的中文说明。"""


# 类型说明：("num", 最小, 最大) / ("int", 最小, 最大) / ("bool",) / ("str_list",) /
#          ("choice", [...]) / ("num_or_null", 最小, 最大) / ("dict",) / ("list",)
RULES_SCHEMA: Dict[str, Any] = {
    "pipeline": ("str_list",),
    "on_missing": ("choice", ["fail", "pass"]),
    "valuation": {
        "metrics": ("choice_list", ["pb", "pe_ttm"]),
        "mode": ("choice", ["any", "all"]),
        "lookback_years": ("int", 1, 30),
        "min_history_years": ("int", 1, 30),
        "max_percentile": ("num", 0, 100),
        "cyclical_keywords": ("str_list",),
    },
    "sector": {
        "exclude_keywords": ("str_list",),
    },
    "cashflow": {
        "years": ("int", 1, 20),
        "ocf_positive_min_years": ("int", 0, 20),
        "fcf_positive_min_years": ("int", 0, 20),
        "fcf_to_profit_min": ("num", -100, 100),
        "net_debt_to_ocf_max": ("num", 0, 1000),
    },
    "ranking": {
        "weight_valuation_depth": ("num", 0, 100),
        "weight_cash_quality": ("num", 0, 100),
        "weight_reason": ("num", 0, 100),
        "top_n": ("int", 0, 10000),
    },
    "grid": {
        "replay_years": ("int", 1, 30),
        "step_pct": ("num", 0.1, 90),
        "max_lots": ("int", 1, 100),
        "exit_percentile": ("num", 0, 100),
        "stop_loss_pct": ("num_or_null", 0.1, 100),
        "halt_on_fundamental_break": ("bool",),
        "cooldown_days": ("int", 0, 3650),
        "report_lag_days": ("int", 0, 730),
    },
    "charts": {
        "quadrant_pe": ("num_or_null", 0.1, 10000),
        "quadrant_pb": ("num_or_null", 0.01, 1000),
        "quadrant_roic": ("num", -100, 100),
    },
}

SETTINGS_SCHEMA: Dict[str, Any] = {
    "universe": ("list",),
    "sources": ("str_list",),
    "sample": ("str_list",),
    "cache_hours": {
        "universe": ("num", 0, 100000),
        "valuation": ("num", 0, 100000),
        "price": ("num", 0, 100000),
        "financials": ("num", 0, 100000),
        "profile": ("num", 0, 100000),
    },
    "workers": ("int", 1, 16),
    "server": {
        "host": ("str",),
        "port": ("int", 1, 65535),
    },
}


def _check(value: Any, spec: Any, path: str, errors: List[str], extra_ok: Optional[set] = None) -> None:
    if isinstance(spec, dict):
        if not isinstance(value, dict):
            errors.append(f"{path} 应该是一组设置（缩进的子项），现在是 {value!r}")
            return
        for key, sub in spec.items():
            if key not in value:
                errors.append(f"缺少 {path}.{key}")
            else:
                _check(value[key], sub, f"{path}.{key}", errors)
        for key in value:
            if key not in spec and not str(key).startswith("x_") and key not in (extra_ok or set()):
                errors.append(f"{path}.{key} 不认识（拼错了？自定义项请用 x_ 开头）")
        return
    kind = spec[0]
    is_num = isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "num":
        if not is_num:
            errors.append(f"{path} 应该是数字，现在是 {value!r}")
        elif not (spec[1] <= value <= spec[2]):
            errors.append(f"{path} = {value} 超出范围 {spec[1]}~{spec[2]}")
    elif kind == "num_or_null":
        if value is None:
            return
        if not is_num:
            errors.append(f"{path} 应该是数字或 null，现在是 {value!r}")
        elif not (spec[1] <= value <= spec[2]):
            errors.append(f"{path} = {value} 超出范围 {spec[1]}~{spec[2]}")
    elif kind == "int":
        if not (isinstance(value, int) and not isinstance(value, bool)):
            errors.append(f"{path} 应该是整数，现在是 {value!r}")
        elif not (spec[1] <= value <= spec[2]):
            errors.append(f"{path} = {value} 超出范围 {spec[1]}~{spec[2]}")
    elif kind == "bool":
        if not isinstance(value, bool):
            errors.append(f"{path} 应该是 true 或 false，现在是 {value!r}")
    elif kind == "str":
        if not isinstance(value, str) or not value:
            errors.append(f"{path} 应该是一段文字，现在是 {value!r}")
    elif kind == "str_list":
        if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
            errors.append(f"{path} 应该是文字列表，例如 [a, b]，现在是 {value!r}")
    elif kind == "choice":
        if value not in spec[1]:
            errors.append(f"{path} 只能是 {spec[1]} 之一，现在是 {value!r}")
    elif kind == "choice_list":
        if not isinstance(value, list) or not value:
            errors.append(f"{path} 应该是非空列表，可选 {spec[1]}，现在是 {value!r}")
        else:
            bad = [v for v in value if v not in spec[1]]
            if bad:
                errors.append(f"{path} 里的 {bad} 不认识，可选 {spec[1]}")
    elif kind == "list":
        if not isinstance(value, list) or not value:
            errors.append(f"{path} 应该是非空列表，现在是 {value!r}")


def _load_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"找不到配置文件 {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path.name} 格式写错了（多半是缩进或冒号）：{exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name} 是空的或格式不对")
    return data


def _check_universe(items: Any, errors: List[str]) -> None:
    if not isinstance(items, list):
        return
    for i, item in enumerate(items):
        where = f"settings.universe[{i}]"
        if not isinstance(item, dict) or item.get("type") not in ("index", "list"):
            errors.append(f"{where} 的 type 只能是 index 或 list")
            continue
        if item["type"] == "index":
            code = item.get("code")
            if not isinstance(code, str) or not code.strip():
                errors.append(f"{where}.code 要写指数代码，并加引号，例如 \"000300\"")
        else:
            syms = item.get("symbols")
            if not isinstance(syms, list) or not syms or not all(isinstance(s, str) for s in syms):
                errors.append(f"{where}.symbols 要写股票代码列表，并加引号，例如 [\"600519\", \"00700\"]")


def _cross_checks(rules: Dict[str, Any], errors: List[str]) -> None:
    from .rules import available_rules

    pipe = rules.get("pipeline")
    if isinstance(pipe, list):
        known = available_rules()
        for name in pipe:
            if name not in known:
                errors.append(f"rules.pipeline 里的 {name!r} 找不到对应文件 avr/rules/{name}.py（已有：{sorted(known)}）")
            else:
                problem = _import_problem(f"avr.rules.{name}", "evaluate")
                if problem:
                    errors.append(f"avr/rules/{name}.py 加载不了：{problem}")
        if len(set(pipe)) != len(pipe):
            errors.append("rules.pipeline 里有重复的步骤")
    val = rules.get("valuation")
    if isinstance(val, dict):
        lb, mh = val.get("lookback_years"), val.get("min_history_years")
        if isinstance(lb, int) and isinstance(mh, int) and mh > lb:
            errors.append("valuation.min_history_years 不能大于 lookback_years")
    grid = rules.get("grid")
    if isinstance(val, dict) and isinstance(grid, dict):
        mp, ep = val.get("max_percentile"), grid.get("exit_percentile")
        if isinstance(mp, (int, float)) and isinstance(ep, (int, float)) and ep <= mp:
            errors.append(f"grid.exit_percentile = {ep} 要大于 valuation.max_percentile = {mp}，否则回放会刚买就卖、来回交易")
    cf = rules.get("cashflow")
    if isinstance(cf, dict):
        yrs = cf.get("years")
        for k in ("ocf_positive_min_years", "fcf_positive_min_years"):
            v = cf.get(k)
            if isinstance(yrs, int) and isinstance(v, int) and v > yrs:
                errors.append(f"cashflow.{k} = {v} 不能大于 cashflow.years = {yrs}")


def _import_problem(module: str, attr: str) -> str:
    """试着加载一个规则或数据源文件；有问题返回中文说明，没问题返回空字符串。"""
    import importlib

    try:
        mod = importlib.import_module(module)
    except SyntaxError as exc:
        return f"第 {exc.lineno} 行语法错误：{exc.msg}"
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}"
    if not hasattr(mod, attr):
        return f"里面要有 {attr}"
    return ""


@dataclass
class Config:
    rules: Dict[str, Any]
    settings: Dict[str, Any]
    root: Path = ROOT
    config_dir: Path = CONFIG_DIR

    @property
    def data_dir(self) -> Path:
        return self.root / "data"


def load(config_dir: Optional[Path] = None, root: Optional[Path] = None) -> Config:
    """读配置并检查。有错时抛 ConfigError，列出全部问题。"""
    cdir = Path(config_dir) if config_dir else CONFIG_DIR
    rules = _load_yaml(cdir / "rules.yaml")
    settings = _load_yaml(cdir / "settings.yaml")
    errors: List[str] = []
    from .rules import available_rules

    # 自己加的规则可以在 rules.yaml 顶层放一段同名参数
    _check(rules, RULES_SCHEMA, "rules", errors, extra_ok=set(available_rules()))
    # hub_workspace 可选：价值回归装在 Hub 工作区外时，写 Hub 工作区路径（见 avr/hub.py）
    _check(settings, SETTINGS_SCHEMA, "settings", errors, extra_ok={"hub_workspace"})
    if settings.get("hub_workspace") is not None and not isinstance(settings.get("hub_workspace"), str):
        errors.append("settings.hub_workspace 应该是一个文件夹路径（文字），或者不写")
    _check_universe(settings.get("universe"), errors)
    _cross_checks(rules, errors)
    if isinstance(settings.get("sources"), list):
        from .sources import available_sources

        known = available_sources()
        for name in settings["sources"]:
            if name not in known:
                errors.append(f"settings.sources 里的 {name!r} 找不到对应文件 avr/sources/{name}_source.py（已有：{sorted(known)}）")
            else:
                problem = _import_problem(f"avr.sources.{name}_source", "Source")
                if problem:
                    errors.append(f"avr/sources/{name}_source.py 加载不了：{problem}")
    if errors:
        raise ConfigError("配置有 %d 处问题：\n  - " % len(errors) + "\n  - ".join(errors))
    return Config(rules=rules, settings=settings, root=Path(root) if root else ROOT, config_dir=cdir)
