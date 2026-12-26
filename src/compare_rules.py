#!/usr/bin/env python3
"""Extension 1: 규칙 비교·Paper 시뮬레이션 실험기 (읽기 전용 / 주문 제출 없음).

기존 stock-radar/data/processed/indicators_latest.csv 및
config/tickers_swing.json(13개 스윙 종목)만 읽어 3개 규칙 프리셋을
나란히 결정론적으로 비교합니다.

- conservative : drawdown_52w_pct <= -20.0, max_orders_per_day = 2
- baseline     : drawdown_52w_pct <= -15.0, max_orders_per_day = 3
- active       : drawdown_52w_pct <= -10.0, max_orders_per_day = 4

정렬 및 차단 규칙은 paper_sim.py와 동일합니다:
- history_status가 short_history 등 부적격이면 BLOCKED
- 조건 충족 후보를 drawdown_52w_pct 오름차순(가장 깊은 낙폭 우선), symbol 오름차순으로 정렬
- 일일 최대 주문 수 초과분은 CAPPED

면책: 본 스크립트는 교육·검증용 시뮬레이션 비교 전용이며 주문을 제출하지 않습니다.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INDICATORS_PATH = ROOT_DIR / "data" / "processed" / "indicators_latest.csv"
DEFAULT_SWING_CONFIG_PATH = ROOT_DIR / "config" / "tickers_swing.json"
DEFAULT_OUT_CSV = ROOT_DIR / "data" / "processed" / "rule_comparison_latest.csv"
DEFAULT_OUT_JSON = ROOT_DIR / "data" / "processed" / "rule_comparison_latest.json"

PRESETS: list[dict[str, Any]] = [
    {
        "name": "conservative",
        "label_ko": "보수적",
        "max_drawdown_52w_pct": -20.0,
        "max_orders_per_day": 2,
    },
    {
        "name": "baseline",
        "label_ko": "기준(swing_v1)",
        "max_drawdown_52w_pct": -15.0,
        "max_orders_per_day": 3,
    },
    {
        "name": "active",
        "label_ko": "적극적",
        "max_drawdown_52w_pct": -10.0,
        "max_orders_per_day": 4,
    },
]

DISCLAIMER_KO = "교육·검증용 시뮬레이션 비교 전용(주문 미제출, 투자 자문 아님)"


def _configure_utf8_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _parse_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.lower() in {"nan", "none", "null", "-"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _is_history_ok(value: Any) -> bool:
    if value is None:
        return True
    text = str(value).strip().lower()
    if text in {"false", "0", "no", "short_history", "insufficient", "blocked"}:
        return False
    return True


def _pick_key(fieldnames: list[str], candidates: list[str]) -> str | None:
    lower_map = {name.strip().lower().lstrip("\ufeff"): name for name in fieldnames}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None


def load_swing_symbols(config_path: Path) -> list[str]:
    if not config_path.exists():
        raise FileNotFoundError(f"스윙 종목 설정 파일을 찾을 수 없습니다: {config_path}")
    data = json.loads(config_path.read_text(encoding="utf-8-sig"))
    raw_items: list[Any] = []
    if isinstance(data, list):
        raw_items = data
    elif isinstance(data, dict):
        for key in ("tickers", "symbols", "watchlist", "items"):
            if isinstance(data.get(key), list):
                raw_items = data[key]
                break
    seen: set[str] = set()
    symbols: list[str] = []
    for item in raw_items:
        sym: str | None = None
        if isinstance(item, str):
            sym = item
        elif isinstance(item, dict):
            for key in ("symbol", "ticker"):
                if isinstance(item.get(key), str):
                    sym = item[key]
                    break
        if sym:
            cleaned = sym.strip().upper()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                symbols.append(cleaned)
    return symbols


def load_indicators(indicators_path: Path) -> tuple[list[dict[str, Any]], str | None]:
    if not indicators_path.exists():
        raise FileNotFoundError(f"지표 파일을 찾을 수 없습니다: {indicators_path}")

    with indicators_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        sym_key = _pick_key(fieldnames, ["symbol", "ticker"])
        if not sym_key:
            raise ValueError(f"indicators CSV에 symbol/ticker 컬럼이 없습니다: {fieldnames}")
        dd_key = _pick_key(fieldnames, ["drawdown_52w_pct", "dd_52w_pct", "drawdown_from_52w_high_pct"])
        hist_key = _pick_key(fieldnames, ["history_ok", "history_status", "data_status"])
        close_key = _pick_key(fieldnames, ["close", "last_close"])
        date_key = _pick_key(fieldnames, ["as_of_date", "date"])
        vol_key = _pick_key(fieldnames, ["vol_20d_ann_pct"])

        rows: list[dict[str, Any]] = []
        as_of_date: str | None = None
        for raw in reader:
            sym = str(raw.get(sym_key, "")).strip().upper()
            if not sym:
                continue
            row_date = str(raw.get(date_key, "")).strip() if date_key else ""
            if row_date and (as_of_date is None or row_date > as_of_date):
                as_of_date = row_date
            rows.append(
                {
                    "symbol": sym,
                    "as_of_date": row_date or None,
                    "close": _parse_float(raw.get(close_key)) if close_key else None,
                    "drawdown_52w_pct": _parse_float(raw.get(dd_key)) if dd_key else None,
                    "vol_20d_ann_pct": _parse_float(raw.get(vol_key)) if vol_key else None,
                    "history_status": str(raw.get(hist_key, "ok")).strip() if hist_key else "ok",
                    "history_ok": _is_history_ok(raw.get(hist_key)) if hist_key else True,
                }
            )
    return rows, as_of_date


def evaluate_preset(
    preset: dict[str, Any],
    swing_symbols: list[str],
    indicator_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    threshold = float(preset["max_drawdown_52w_pct"])
    max_orders = int(preset["max_orders_per_day"])

    decisions: dict[str, dict[str, Any]] = {}
    eligible: list[tuple[float, str]] = []
    missing_symbols: list[str] = []

    for sym in swing_symbols:
        row = indicator_map.get(sym)
        if row is None:
            missing_symbols.append(sym)
            decisions[sym] = {
                "symbol": sym,
                "drawdown_52w_pct": None,
                "history_status": "missing",
                "decision": "MISSING",
                "reason": "indicators_latest.csv 누락",
            }
            continue

        dd_val = row["drawdown_52w_pct"]
        hist_status = row["history_status"]
        if not row["history_ok"]:
            decisions[sym] = {
                "symbol": sym,
                "drawdown_52w_pct": dd_val,
                "history_status": hist_status,
                "decision": "BLOCKED",
                "reason": "short_history 차단 (52W 낙폭 트리거 불가)",
            }
            continue

        if dd_val is None:
            decisions[sym] = {
                "symbol": sym,
                "drawdown_52w_pct": None,
                "history_status": hist_status,
                "decision": "SKIP",
                "reason": "drawdown_52w_pct 없음",
            }
            continue

        if dd_val <= threshold:
            eligible.append((dd_val, sym))
            decisions[sym] = {
                "symbol": sym,
                "drawdown_52w_pct": dd_val,
                "history_status": hist_status,
                "decision": "PENDING",
                "reason": "",
            }
        else:
            decisions[sym] = {
                "symbol": sym,
                "drawdown_52w_pct": dd_val,
                "history_status": hist_status,
                "decision": "SKIP",
                "reason": f"조건 미충족 (>{threshold:.1f}%)",
            }

    # paper_sim.py와 동일: 가장 깊은 낙폭 우선(오름차순), 동률 시 심볼 오름차순
    eligible.sort(key=lambda item: (item[0], item[1]))

    plan_buy: list[str] = []
    capped: list[str] = []
    for dd_val, sym in eligible:
        if len(plan_buy) < max_orders:
            plan_buy.append(sym)
            decisions[sym]["decision"] = "PLAN_BUY"
            decisions[sym]["reason"] = f"52W낙폭<={threshold:.1f}% (우선순위 {len(plan_buy)}/{max_orders})"
        else:
            capped.append(sym)
            decisions[sym]["decision"] = "CAPPED"
            decisions[sym]["reason"] = f"일일 최대 주문 수({max_orders}건) 초과 (후순위)"

    blocked = [s for s in swing_symbols if decisions[s]["decision"] == "BLOCKED"]
    skipped = [s for s in swing_symbols if decisions[s]["decision"] == "SKIP"]

    return {
        "preset": preset["name"],
        "label_ko": preset["label_ko"],
        "max_drawdown_52w_pct": threshold,
        "max_orders_per_day": max_orders,
        "eligible_count": len(eligible),
        "plan_buy_count": len(plan_buy),
        "capped_count": len(capped),
        "blocked_count": len(blocked),
        "skip_count": len(skipped),
        "missing_count": len(missing_symbols),
        "plan_buy_symbols": plan_buy,
        "capped_symbols": capped,
        "blocked_symbols": blocked,
        "missing_symbols": missing_symbols,
        "decisions": decisions,
    }


def build_symbol_matrix(
    swing_symbols: list[str],
    indicator_map: dict[str, dict[str, Any]],
    preset_results: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for sym in swing_symbols:
        ind = indicator_map.get(sym)
        dd_val = ind["drawdown_52w_pct"] if ind else None
        hist_status = ind["history_status"] if ind else "missing"
        close_val = ind["close"] if ind else None
        row: dict[str, Any] = {
            "symbol": sym,
            "close": close_val,
            "drawdown_52w_pct": dd_val,
            "history_status": hist_status,
        }
        for res in preset_results:
            pname = res["preset"]
            row[f"{pname}_decision"] = res["decisions"][sym]["decision"]
        rows.append(row)

    rows.sort(
        key=lambda r: (
            r["drawdown_52w_pct"] is None,
            r["drawdown_52w_pct"] if r["drawdown_52w_pct"] is not None else 0.0,
            r["symbol"],
        )
    )
    return rows


def save_csv(out_csv: Path, matrix_rows: list[dict[str, Any]], preset_names: list[str]) -> None:
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["symbol", "close", "drawdown_52w_pct", "history_status"] + [
        f"{p}_decision" for p in preset_names
    ]
    with out_csv.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in matrix_rows:
            writer.writerow(row)


def save_json(out_json: Path, payload: dict[str, Any]) -> None:
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def print_comparison_table(
    as_of_date: str | None,
    preset_results: list[dict[str, Any]],
    matrix_rows: list[dict[str, Any]],
) -> None:
    preset_names = [p["preset"] for p in preset_results]
    print("=" * 84)
    print(f"[stock-radar] 규칙 비교·Paper 시뮬레이션 실험 (기준일: {as_of_date or 'N/A'})")
    print(f"안내: {DISCLAIMER_KO}")
    print("=" * 84)

    # 프리셋 요약 표
    print(
        f"{'Preset':<14} {'DD Thresh':>10} {'Cap':>4} {'Eligible':>8} "
        f"{'BUY':>4} {'CAP':>4} {'BLK':>4}  {'PLAN_BUY Symbols'}"
    )
    print("-" * 84)
    for res in preset_results:
        buy_str = ", ".join(res["plan_buy_symbols"]) if res["plan_buy_symbols"] else "-"
        print(
            f"{res['preset']:<14} {res['max_drawdown_52w_pct']:>9.1f}% {res['max_orders_per_day']:>4} "
            f"{res['eligible_count']:>8} {res['plan_buy_count']:>4} {res['capped_count']:>4} "
            f"{res['blocked_count']:>4}  {buy_str}"
        )

    print("-" * 84)
    header = f"{'Symbol':<7} {'DD_52W':>8} {'History':<14}"
    for pname in preset_names:
        header += f" {pname:<13}"
    print(header)
    print("-" * 84)
    for row in matrix_rows:
        dd_str = f"{row['drawdown_52w_pct']:.2f}%" if row["drawdown_52w_pct"] is not None else "N/A"
        line = f"{row['symbol']:<7} {dd_str:>8} {row['history_status']:<14}"
        for pname in preset_names:
            line += f" {row[f'{pname}_decision']:<13}"
        print(line)
    print("=" * 84)


def run_comparison(
    indicators_path: Path,
    swing_config_path: Path,
    out_csv: Path,
    out_json: Path,
) -> dict[str, Any]:
    swing_symbols = load_swing_symbols(swing_config_path)
    indicator_rows, as_of_date = load_indicators(indicators_path)
    indicator_map = {r["symbol"]: r for r in indicator_rows}

    preset_results = [evaluate_preset(preset, swing_symbols, indicator_map) for preset in PRESETS]
    matrix_rows = build_symbol_matrix(swing_symbols, indicator_map, preset_results)
    preset_names = [p["preset"] for p in preset_results]

    save_csv(out_csv, matrix_rows, preset_names)

    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "disclaimer": DISCLAIMER_KO,
        "orders_submitted": 0,
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "as_of_date": as_of_date,
        "priority_sort": "drawdown_52w_pct_asc",
        "universe_name": "swing_v1",
        "universe_count": len(swing_symbols),
        "presets": [
            {k: v for k, v in res.items() if k != "decisions"}
            for res in preset_results
        ],
        "symbol_matrix": matrix_rows,
    }
    save_json(out_json, payload)

    print_comparison_table(as_of_date, preset_results, matrix_rows)
    print(f"[OK] CSV 저장:  {out_csv}")
    print(f"[OK] JSON 저장: {out_json}")
    return payload


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="stock-radar 스윙 규칙 프리셋 비교기 (읽기 전용)")
    parser.add_argument("--indicators", type=Path, default=DEFAULT_INDICATORS_PATH, help="indicators_latest.csv 경로")
    parser.add_argument("--swing-config", type=Path, default=DEFAULT_SWING_CONFIG_PATH, help="tickers_swing.json 경로")
    parser.add_argument("--out-csv", type=Path, default=DEFAULT_OUT_CSV, help="비교 CSV 출력 경로")
    parser.add_argument("--out-json", type=Path, default=DEFAULT_OUT_JSON, help="비교 JSON 출력 경로")
    return parser.parse_args()


def main() -> int:
    _configure_utf8_stdout()
    args = parse_args()
    try:
        run_comparison(args.indicators, args.swing_config, args.out_csv, args.out_json)
    except Exception as exc:
        print(f"[오류] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
