#!/usr/bin/env python3
"""Extension 2: 읽기 전용 아침 브리핑 생성기 (오프라인 / API 키 불필요).

로컬에 생성된 처리 산출물만 읽어 한국어 Markdown 브리핑을 생성합니다.
네트워크 호출과 주문 제출은 절대 수행하지 않습니다.

입력 파일 (모두 로컬):
- config/tickers.json (core 11종목)
- config/tickers_swing.json (swing 13종목)
- config/sec_targets.json (선택, umbrella_trust 식별용)
- data/processed/last_run_status.json (선택)
- data/processed/indicators_latest.csv (선택)
- data/processed/filings_latest.csv (선택)
- data/processed/paper_plan_swing_latest.json (선택)
- data/processed/rule_comparison_latest.json (선택)

출력 파일:
- data/processed/morning_brief_latest.md (UTF-8) + stdout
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
DEFAULT_CONFIG_DIR = ROOT_DIR / "config"
DEFAULT_PROCESSED_DIR = ROOT_DIR / "data" / "processed"
DEFAULT_OUT_MD = DEFAULT_PROCESSED_DIR / "morning_brief_latest.md"

DISCLAIMER_KO = "교육·검증용 참고 자료이며 투자 자문이나 매매 권유가 아닙니다. (API 호출·주문 제출 없음)"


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


def _read_json(path: Path) -> Any | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def _extract_symbols(data: Any) -> list[str]:
    if not data:
        return []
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


def _load_umbrella_map(config_dir: Path) -> dict[str, bool]:
    """sec_targets*.json에서 우산 신탁 ETF 여부를 식별합니다."""
    mapping: dict[str, bool] = {}
    for fname in ("sec_targets.json", "sec_targets_swing.json"):
        data = _read_json(config_dir / fname)
        if not isinstance(data, dict):
            continue
        for item in data.get("targets", []):
            if not isinstance(item, dict):
                continue
            sym = str(item.get("symbol", "")).strip().upper()
            if not sym:
                continue
            etype = str(item.get("entity_type", "")).strip().lower()
            if "umbrella_trust" in item:
                mapping[sym] = bool(item["umbrella_trust"])
            elif etype in {"etf", "umbrella_trust"}:
                mapping[sym] = True
            elif etype in {"equity", "operating_company", "grantor_trust"}:
                mapping[sym] = False
    return mapping


def _load_indicators_csv(path: Path) -> tuple[list[dict[str, Any]], str | None]:
    if not path.exists():
        return [], None
    rows: list[dict[str, Any]] = []
    as_of_date: str | None = None
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            sym = str(raw.get("symbol", "")).strip().upper()
            if not sym:
                continue
            d = str(raw.get("as_of_date", "")).strip()
            if d and (as_of_date is None or d > as_of_date):
                as_of_date = d
            rows.append(
                {
                    "symbol": sym,
                    "as_of_date": d or None,
                    "close": _parse_float(raw.get("close")),
                    "daily_return_pct": _parse_float(raw.get("daily_return_pct")),
                    "vol_20d_ann_pct": _parse_float(raw.get("vol_20d_ann_pct")),
                    "drawdown_52w_pct": _parse_float(raw.get("drawdown_52w_pct")),
                    "history_status": str(raw.get("history_status", "ok")).strip(),
                }
            )
    return rows, as_of_date


def _load_filings_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    rows: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            sym = str(raw.get("symbol", "")).strip().upper()
            if not sym:
                continue
            rows.append(
                {
                    "symbol": sym,
                    "entity_type": str(raw.get("entity_type", "")).strip().lower(),
                    "form": str(raw.get("form", "")).strip(),
                    "filing_date": str(raw.get("filing_date", "")).strip(),
                    "items": str(raw.get("items", "")).strip(),
                }
            )
    return rows


def _fmt_pct(val: float | None) -> str:
    return f"{val:.2f}%" if val is not None else "N/A"


def _fmt_elapsed(status_data: dict[str, Any]) -> str:
    steps = status_data.get("steps")
    if isinstance(steps, list) and steps:
        total = sum(float(s.get("elapsed_sec", 0.0) or 0.0) for s in steps if isinstance(s, dict))
        return f"{total:.1f}초"
    started = status_data.get("started_at_utc")
    finished = status_data.get("finished_at_utc")
    if started and finished:
        try:
            t0 = dt.datetime.fromisoformat(str(started).replace("Z", "+00:00"))
            t1 = dt.datetime.fromisoformat(str(finished).replace("Z", "+00:00"))
            return f"{(t1 - t0).total_seconds():.1f}초"
        except Exception:
            pass
    return "N/A"


def _render_pipeline_section(status_data: dict[str, Any] | None) -> list[str]:
    lines = ["## 1. 파이프라인 수집 상태"]
    if not status_data:
        lines.append("- `last_run_status.json` 파일이 없습니다.")
        return lines

    overall = status_data.get("overall_status", "UNKNOWN")
    ok_cnt = status_data.get("bars_ok_count", "N/A")
    fail_syms = status_data.get("bars_fail_symbols") or []
    elapsed_str = _fmt_elapsed(status_data)
    finished = status_data.get("finished_at_utc", "N/A")

    lines.append(f"- **전체 상태**: `{overall}` | 종료(UTC): `{finished}` | 총 소요: `{elapsed_str}`")
    lines.append(f"- **시세 수집**: 성공 `{ok_cnt}`종목 / 실패 `{len(fail_syms)}`종목")
    lines.append(f"- **실패 종목**: {', '.join(fail_syms) if fail_syms else '없음'}")

    steps = status_data.get("steps")
    if isinstance(steps, list) and steps:
        step_parts = []
        for s in steps:
            if not isinstance(s, dict):
                continue
            name = s.get("step", "unknown")
            st = s.get("status", "UNKNOWN")
            sec = s.get("elapsed_sec")
            sec_s = f"{float(sec):.1f}s" if sec is not None else "-"
            step_parts.append(f"`{name}`={st}({sec_s})")
        if step_parts:
            lines.append(f"- **단계별**: {' / '.join(step_parts)}")
    return lines


def _render_rank_group(title: str, rows: list[dict[str, Any]], top_n: int = 5) -> list[str]:
    lines = [f"### {title}"]
    if not rows:
        lines.append("- 데이터 없음")
        return lines

    dd_candidates = [r for r in rows if r["drawdown_52w_pct"] is not None]
    dd_candidates.sort(key=lambda r: (r["drawdown_52w_pct"], r["symbol"]))
    short_hist = [r["symbol"] for r in rows if str(r["history_status"]).lower() == "short_history"]

    lines.append("- **52주 낙폭 상위 (깊은 순)**")
    if dd_candidates:
        for r in dd_candidates[:top_n]:
            lines.append(
                f"  - `{r['symbol']}`: {_fmt_pct(r['drawdown_52w_pct'])} "
                f"(종가 {r['close'] if r['close'] is not None else 'N/A'})"
            )
    else:
        lines.append("  - 52주 낙폭 계산 가능 종목 없음")
    if short_hist:
        lines.append(f"  - `short_history` 제외: {', '.join(sorted(short_hist))}")

    vol_candidates = [r for r in rows if r["vol_20d_ann_pct"] is not None]
    vol_candidates.sort(key=lambda r: (-r["vol_20d_ann_pct"], r["symbol"]))
    lines.append("- **20일 연환산 변동성 상위**")
    if vol_candidates:
        for r in vol_candidates[:top_n]:
            lines.append(f"  - `{r['symbol']}`: {_fmt_pct(r['vol_20d_ann_pct'])}")
    else:
        lines.append("  - 20일 변동성 계산 가능 종목 없음")
    return lines


def _render_indicators_section(
    rows: list[dict[str, Any]],
    core_symbols: list[str],
    swing_symbols: list[str],
) -> list[str]:
    lines = ["## 2. 52주 낙폭 · 20일 연환산 변동성 상위 (Core vs Swing)"]
    if not rows:
        lines.append("- `indicators_latest.csv` 파일이 없습니다.")
        return lines

    core_set = set(core_symbols)
    swing_set = set(swing_symbols)
    core_rows = [r for r in rows if r["symbol"] in core_set]
    swing_rows = [r for r in rows if r["symbol"] in swing_set]

    lines.extend(_render_rank_group(f"Core ({len(core_symbols)}종목)", core_rows))
    lines.append("")
    lines.extend(_render_rank_group(f"Swing ({len(swing_symbols)}종목)", swing_rows))
    return lines


def _render_swing_plan_section(
    plan_data: dict[str, Any] | None,
    compare_data: dict[str, Any] | None,
) -> list[str]:
    lines = ["## 3. 스윙 `--dry-run` 판정 요약"]
    if not plan_data:
        lines.append("- `paper_plan_swing_latest.json` 파일이 없습니다.")
    else:
        evals = plan_data.get("evaluations") or []
        buy_list = [e["symbol"] for e in evals if isinstance(e, dict) and e.get("decision") == "PLAN_BUY"]
        cap_list = [e["symbol"] for e in evals if isinstance(e, dict) and e.get("decision") == "CAPPED"]
        blk_list = [e["symbol"] for e in evals if isinstance(e, dict) and e.get("decision") == "BLOCKED"]
        plan_date = plan_data.get("plan_date", "N/A")
        max_orders = (plan_data.get("limits") or {}).get("max_orders_per_day", "N/A")

        lines.append(f"- 기준일: `{plan_date}` | 일일 최대 주문 제한: `{max_orders}`건 | 제출 주문: `0`건")
        lines.append(f"- **PLAN_BUY ({len(buy_list)})**: {', '.join(buy_list) if buy_list else '없음'}")
        lines.append(f"- **CAPPED ({len(cap_list)})**: {', '.join(cap_list) if cap_list else '없음'}")
        lines.append(f"- **BLOCKED ({len(blk_list)})**: {', '.join(blk_list) if blk_list else '없음'}")

    if compare_data and isinstance(compare_data.get("presets"), list):
        lines.append("")
        lines.append("### 규칙 프리셋 비교 참고 (`rule_comparison_latest.json`)")
        lines.append("| 프리셋 | 낙폭 기준 | 일일 캡 | PLAN_BUY | CAPPED | BLOCKED |")
        lines.append("| --- | ---: | ---: | --- | ---: | ---: |")
        for p in compare_data["presets"]:
            buys = ", ".join(p.get("plan_buy_symbols") or []) or "-"
            lines.append(
                f"| `{p.get('preset')}` | {p.get('max_drawdown_52w_pct')}% | "
                f"{p.get('max_orders_per_day')} | {buys} | {p.get('capped_count', 0)} | {p.get('blocked_count', 0)} |"
            )
    return lines


def _render_filings_section(
    filings: list[dict[str, str]],
    umbrella_map: dict[str, bool],
    max_recent: int = 10,
) -> list[str]:
    lines = ["## 4. 최근 SEC 공시 체크"]
    if not filings:
        lines.append("- `filings_latest.csv` 파일이 없습니다.")
        return lines

    direct_rows: list[dict[str, str]] = []
    umbrella_counts: dict[str, int] = {}

    for row in filings:
        sym = row["symbol"]
        etype = row["entity_type"]
        if sym in umbrella_map:
            is_umbrella = umbrella_map[sym]
        else:
            is_umbrella = etype in {"etf", "umbrella_trust"}

        if is_umbrella:
            umbrella_counts[sym] = umbrella_counts.get(sym, 0) + 1
        else:
            direct_rows.append(row)

    direct_rows.sort(key=lambda r: (r["filing_date"], r["symbol"], r["form"]), reverse=True)

    lines.append("### 개별주 · 실물 신탁(GLD) 우선")
    if direct_rows:
        for r in direct_rows[:max_recent]:
            items_txt = f" (items: {r['items']})" if r["items"] else ""
            lines.append(f"- `{r['filing_date']}` **{r['symbol']}** `{r['form']}`{items_txt}")
        if len(direct_rows) > max_recent:
            lines.append(f"- 외 {len(direct_rows) - max_recent}건 생략 (전체는 `filings_latest.csv` 확인)")
    else:
        lines.append("- 해당 공시 없음")

    lines.append("")
    lines.append("### 우산 신탁 ETF 요약 (건수)")
    if umbrella_counts:
        summary = ", ".join(f"{sym} {cnt}건" for sym, cnt in sorted(umbrella_counts.items()))
        lines.append(f"- 총 {sum(umbrella_counts.values())}건 ({summary})")
    else:
        lines.append("- 해당 없음")
    return lines


def build_brief_markdown(config_dir: Path, processed_dir: Path) -> str:
    core_symbols = _extract_symbols(_read_json(config_dir / "tickers.json"))
    swing_symbols = _extract_symbols(_read_json(config_dir / "tickers_swing.json"))
    umbrella_map = _load_umbrella_map(config_dir)

    status_data = _read_json(processed_dir / "last_run_status.json")
    indicator_rows, as_of_date = _load_indicators_csv(processed_dir / "indicators_latest.csv")
    filings_rows = _load_filings_csv(processed_dir / "filings_latest.csv")
    plan_data = _read_json(processed_dir / "paper_plan_swing_latest.json")
    compare_data = _read_json(processed_dir / "rule_comparison_latest.json")

    now_local = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    parts: list[str] = [
        f"# stock-radar 아침 브리핑 ({as_of_date or now_local[:10]})",
        f"생성 시각: {now_local} | 모드: 오프라인 읽기 전용 | 기준일: `{as_of_date or 'N/A'}`",
        "",
    ]
    parts.extend(_render_pipeline_section(status_data))
    parts.append("")
    parts.extend(_render_indicators_section(indicator_rows, core_symbols, swing_symbols))
    parts.append("")
    parts.extend(_render_swing_plan_section(plan_data, compare_data))
    parts.append("")
    parts.extend(_render_filings_section(filings_rows, umbrella_map))
    parts.append("")
    parts.append("## 5. 참고 표기")
    parts.append(f"- {DISCLAIMER_KO}")
    parts.append("")
    return "\n".join(parts)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="stock-radar 읽기 전용 아침 브리핑 생성기")
    parser.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG_DIR, help="config 디렉터리 경로")
    parser.add_argument("--processed-dir", type=Path, default=DEFAULT_PROCESSED_DIR, help="data/processed 디렉터리 경로")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_MD, help="morning_brief_latest.md 출력 경로")
    return parser.parse_args()


def main() -> int:
    _configure_utf8_stdout()
    args = parse_args()
    try:
        md = build_brief_markdown(args.config_dir, args.processed_dir)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(md, encoding="utf-8")
        print(md)
        print(f"[OK] 브리핑 저장: {args.out}")
    except Exception as exc:
        print(f"[오류] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
