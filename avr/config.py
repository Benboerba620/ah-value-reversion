"""读取并检查 config/rules.yaml 和 config/settings.yaml。

数值只写在 YAML 里；这里只写「每一项应该是什么类型、取值范围多少」，
配置写错时给出能看懂的中文提示。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from . import TextEncodingError, load_yaml, read_user_text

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
    "quality": {
        "years": ("int", 1, 20),
        "min_good_years": ("int", 0, 20),
        "roic_min": ("num", -100, 100),
    },
    "buy": {
        "entry": ("choice", ["left", "right"]),
        "right_ma_days": ("int", 2, 250),
        "step_pct": ("num", 0.1, 90),
        "max_lots": ("int", 1, 100),
    },
    "position": {
        "observe_pct": ("num", 0, 100),
        "research_pct": ("num", 0, 100),
        "confirmed_pct": ("num", 0, 100),
        "max_single_pct": ("num", 0, 100),
        "max_positions": ("int", 1, 1000),
        "correlation_group": ("dict_or_null", {
            "window_days": ("int", 20, 1000),
            "threshold": ("num", 0, 1),
            "max_group_pct": ("num", 0, 100),
        }),
    },
    "respond": {
        "exit_percentile": ("num", 0, 100),
        "stop_loss_pct": ("num_or_null", 0.1, 100),
        "halt_on_fundamental_break": ("bool",),
        "cooldown_days": ("int", 0, 3650),
        "take_profit_half_percentile": ("num_or_null", 0, 100),
        "sell_on_fundamental_break": ("bool",),
        "max_hold_years": ("num_or_null", 0.1, 30),
    },
    "risk": ("dict_or_null", {
        "drawdown_steps": ("pair_list",),
        "recover_within_pct": ("num", 0, 100),
        "wait_days": ("int", 0, 3650),
    }),
    "replay": {
        "replay_years": ("int", 1, 30),
        "report_lag_days": ("int", 0, 730),
        "cost_pct": ("num", 0, 10),
    },
    "charts": {
        "quadrant_pe": ("num_or_null", 0.1, 10000),
        "quadrant_pb": ("num_or_null", 0.01, 1000),
        "quadrant_roic": ("num", -100, 100),
    },
}

# 0.2 版的写法：网格回放的参数都放在 grid 一段。还认，读进来后拆成 buy / respond / replay。
OLD_GRID_SCHEMA: Dict[str, Any] = {
        "replay_years": ("int", 1, 30),
        "step_pct": ("num", 0.1, 90),
        "max_lots": ("int", 1, 100),
        "exit_percentile": ("num", 0, 100),
        "stop_loss_pct": ("num_or_null", 0.1, 100),
        "halt_on_fundamental_break": ("bool",),
        "cooldown_days": ("int", 0, 3650),
        "report_lag_days": ("int", 0, 730),
}

# 这几段在 0.2 版的规则文件里没有，不写也行：仓位、风控、策略名；quality 只在 pipeline 用到时才要
OPTIONAL_SECTIONS = {"strategy", "position", "risk", "quality"}

def _check_watch(w: Any, errors: List[str]) -> None:
    """settings.ai_watch（每天检查，可选）：enabled 开关、states 查哪些状态、sources 找资料的顺序，search 放最后。"""
    if w is None:
        return
    if not isinstance(w, dict):
        errors.append("settings.ai_watch 应该是一段设置（enabled / states / sources），或者不写")
        return
    for k in w:
        if k not in ("enabled", "states", "sources"):
            errors.append(f"settings.ai_watch.{k} 不认识，只能写 enabled、states、sources")
    if "enabled" in w and not isinstance(w["enabled"], bool):
        errors.append("settings.ai_watch.enabled 只能是 true 或 false")
    states = w.get("states", ["确认可买"])
    if not isinstance(states, list) or not states or any(s not in ("研究中", "确认可买") for s in states):
        errors.append("settings.ai_watch.states 是一个列表，只能写 研究中、确认可买")
    src = w.get("sources", ["search"])
    if not isinstance(src, list) or not src or not all(isinstance(x, str) and x.strip() for x in src):
        errors.append("settings.ai_watch.sources 是一个列表，比如 [search]")
    elif src[-1] != "search":
        errors.append("settings.ai_watch.sources 最后一项要是 search（上网搜，用来兜底）")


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
    elif kind == "dict_or_null":
        if value is not None:
            _check(value, spec[1], path, errors)
    elif kind == "pair_list":
        ok = isinstance(value, list) and value and all(
            isinstance(p, list) and len(p) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) and 0 < x <= 100 for x in p)
            for p in value)
        if not ok:
            errors.append(f"{path} 应该写成 [[回撤%, 降到几成仓位%], ...]，例如 [[10, 70], [15, 50]]，现在是 {value!r}")
    elif kind == "list":
        if not isinstance(value, list) or not value:
            errors.append(f"{path} 应该是非空列表，现在是 {value!r}")


def _load_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"找不到配置文件 {path}")
    try:
        data = load_yaml(read_user_text(path))
    except TextEncodingError as exc:
        raise ConfigError(str(exc)) from exc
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
    where = "grid" if "buy" not in rules else "respond"
    if isinstance(val, dict) and isinstance(grid, dict):
        mp, ep = val.get("max_percentile"), grid.get("exit_percentile")
        if isinstance(mp, (int, float)) and isinstance(ep, (int, float)) and ep <= mp:
            errors.append(f"{where}.exit_percentile = {ep} 要大于 valuation.max_percentile = {mp}，否则回放会刚买就卖、来回交易")
        tp = grid.get("take_profit_half_percentile")
        if isinstance(tp, (int, float)) and isinstance(mp, (int, float)) and isinstance(ep, (int, float)) and not (mp < tp < ep):
            errors.append(f"{where}.take_profit_half_percentile = {tp} 要在买入门槛 {mp} 和全部卖出 {ep} 之间")
    q = rules.get("quality")
    if isinstance(q, dict) and isinstance(q.get("years"), int) and isinstance(q.get("min_good_years"), int) and q["min_good_years"] > q["years"]:
        errors.append(f"quality.min_good_years = {q['min_good_years']} 不能大于 quality.years = {q['years']}")
    if isinstance(pipe, list) and "quality" in pipe and not isinstance(q, dict):
        errors.append("pipeline 里有 quality，但没有 quality 这一段参数")
    cf = rules.get("cashflow")
    if isinstance(cf, dict):
        yrs = cf.get("years")
        for k in ("ocf_positive_min_years", "fcf_positive_min_years"):
            v = cf.get(k)
            if isinstance(yrs, int) and isinstance(v, int) and v > yrs:
                errors.append(f"cashflow.{k} = {v} 不能大于 cashflow.years = {yrs}")


def _check_rules(rules: Dict[str, Any], errors: List[str], custom: set) -> None:
    """新写法（buy / respond / replay 分段）和 0.2 版写法（grid 一段）都认。"""
    schema = dict(RULES_SCHEMA)
    if "grid" in rules and not any(k in rules for k in ("buy", "respond", "replay")):
        for k in ("buy", "respond", "replay"):
            schema.pop(k)
        schema["grid"] = OLD_GRID_SCHEMA
    for k in OPTIONAL_SECTIONS:
        if k not in rules:
            schema.pop(k, None)
    if "strategy" in rules:
        schema["strategy"] = ("str",)
    _check(rules, schema, "rules", errors, extra_ok=custom)


# 0.2 版写法里没有的新项：不写就是「不用这一项」，和 0.2 版的行为一样
_NEW_OFF = {"take_profit_half_percentile": None, "sell_on_fundamental_break": False, "max_hold_years": None}


def normalize_rules(rules: Dict[str, Any]) -> Dict[str, Any]:
    """读进来以后统一成新写法，并合成一份 grid 给回放代码用（回放只读 grid）。"""
    r = dict(rules)
    if "grid" in r and "buy" not in r:
        g = r.pop("grid")
        r["buy"] = {"entry": "left", "right_ma_days": 20, "step_pct": g["step_pct"], "max_lots": g["max_lots"]}
        r["respond"] = {k: g[k] for k in ("exit_percentile", "stop_loss_pct", "halt_on_fundamental_break", "cooldown_days")}
        r["respond"].update(_NEW_OFF)
        r["replay"] = {"replay_years": g["replay_years"], "report_lag_days": g["report_lag_days"], "cost_pct": 0}
    r.setdefault("strategy", "价值回归")
    r.setdefault("position", None)
    r.setdefault("risk", None)
    grid: Dict[str, Any] = {}
    for k in ("buy", "respond", "replay"):
        grid.update(r[k])
    r["grid"] = grid
    return r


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
    _check_rules(rules, errors, set(available_rules()))
    # hub_workspace 可选：本项目装在 Hub 工作区外时，写 Hub 工作区路径（见 avr/hub.py）
    _check(settings, SETTINGS_SCHEMA, "settings", errors, extra_ok={"hub_workspace", "ai_watch"})
    _check_watch(settings.get("ai_watch"), errors)
    if settings.get("hub_workspace") is not None and not isinstance(settings.get("hub_workspace"), str):
        errors.append("settings.hub_workspace 应该是一个文件夹路径（文字），或者不写")
    _check_universe(settings.get("universe"), errors)
    if not errors:
        rules = normalize_rules(rules)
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
