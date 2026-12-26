"""Phase 3 (v1.1 Swing 지원): Alpaca Paper Trading 전략 시뮬레이션.

주요 개선 사항:
- 매수 조건 충족 후보를 `drawdown_52w_pct` 오름차순(가장 낙폭이 깊은 종목 우선)으로 정렬한 뒤
  `max_orders_per_day` 제한을 적용합니다. (기존 알파벳 순 캡으로 인한 깊은 낙폭 종목 누락 해결)
- `client_order_id` 생성 시 영숫자 외 문자(예: `BRK.B`의 점 `.`)를 제거하여
  `sr-YYYYMMDD-BRKB-BUY` 형식으로 만들고, 실제 API 요청 `symbol` 값은 `BRK.B` 그대로 유지합니다.
- `--rules`, `--out-prefix` 옵션을 통해 기존 11종목 설정을 건드리지 않고 중단타(Swing) 규칙을
  별도 실행·저장할 수 있습니다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pandas as pd
import requests
from dotenv import load_dotenv

PAPER_HOST = "paper-api.alpaca.markets"
DEFAULT_PAPER_BASE_URL = f"https://{PAPER_HOST}"

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_RULES_PATH = ROOT_DIR / "config" / "strategy_rules.json"
DEFAULT_INDICATORS_PATH = ROOT_DIR / "data" / "processed" / "indicators_latest.csv"
DEFAULT_FILINGS_PATH = ROOT_DIR / "data" / "processed" / "filings_latest.csv"
AUDIT_DB_PATH = ROOT_DIR / "data" / "raw" / "paper_sim.db"


def resolve_output_paths(out_prefix: str = "") -> tuple[Path, Path]:
    prefix = re.sub(r"[^a-zA-Z0-9_-]", "", (out_prefix or "").strip())
    if prefix:
        plan_path = ROOT_DIR / "data" / "processed" / f"paper_plan_{prefix}_latest.json"
        audit_jsonl_path = ROOT_DIR / "data" / "raw" / f"paper_audit_{prefix}.jsonl"
    else:
        plan_path = ROOT_DIR / "data" / "processed" / "paper_plan_latest.json"
        audit_jsonl_path = ROOT_DIR / "data" / "raw" / "paper_audit.jsonl"
    return plan_path, audit_jsonl_path


def abort(message: str, code: int = 1) -> None:
    print(f"[중단] {message}", file=sys.stderr)
    sys.exit(code)


def validate_paper_base_url(raw_url: str) -> str:
    """Alpaca Paper 전용 URL 하드 가드."""
    url = (raw_url or "").strip().rstrip("/")
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() != PAPER_HOST
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/v2")
    ):
        abort(
            "보안 차단: ALPACA_PAPER_BASE_URL 은 반드시 "
            f"'{DEFAULT_PAPER_BASE_URL}' 이어야 합니다. (실거래/비인가 URL 거부)"
        )
    return DEFAULT_PAPER_BASE_URL


def get_paper_config() -> tuple[str, dict[str, str]]:
    """환경변수 로드 및 Paper 전용 URL 검증 (시크릿 값은 절대 출력하지 않음)."""
    load_dotenv(ROOT_DIR / ".env")
    raw_base = os.getenv("ALPACA_PAPER_BASE_URL") or os.getenv("APCA_API_BASE_URL") or DEFAULT_PAPER_BASE_URL
    base_url = validate_paper_base_url(raw_base)

    key_id = (os.getenv("APCA-API-KEY-ID") or os.getenv("APCA_API_KEY_ID") or "").strip()
    secret_key = (os.getenv("APCA-API-SECRET-KEY") or os.getenv("APCA_API_SECRET_KEY") or "").strip()
    if not key_id or not secret_key:
        abort(
            "Alpaca Paper API 키가 .env 또는 환경변수에 설정되어 있지 않습니다. "
            "(APCA_API_KEY_ID / APCA_API_SECRET_KEY 확인)"
        )

    headers = {
        "APCA-API-KEY-ID": key_id,
        "APCA-API-SECRET-KEY": secret_key,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    return base_url, headers


def load_rules(path: Path) -> dict[str, Any]:
    if not path.exists():
        abort(f"규칙 파일을 찾을 수 없습니다: {path}")
    with path.open("r", encoding="utf-8") as f:
        rules = json.load(f)
    if rules.get("paper_only") is not True:
        abort(f"보안 차단: {path.name} 의 paper_only 값이 true 가 아닙니다.")
    return rules


def sha256_json(obj: Any) -> str:
    payload = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def make_client_order_id(trade_date: str, symbol: str, side: str = "BUY") -> str:
    """client_order_id 생성 시 점(.) 등 비영숫자 문자 제거 (예: BRK.B -> BRKB)."""
    ymd = trade_date.replace("-", "")
    sym_clean = re.sub(r"[^A-Z0-9]", "", symbol.upper())
    side_clean = re.sub(r"[^A-Z]", "", side.upper())
    cid = f"sr-{ymd}-{sym_clean}-{side_clean}"
    return cid[:128]


def _pick_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    lower_map = {c.lower().strip(): c for c in df.columns}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None


def _to_bool_history_ok(value: Any) -> bool:
    if pd.isna(value):
        return False
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "1", "yes", "ok", "valid", "history_ok"):
        return True
    if text in ("false", "0", "no", "short_history", "insufficient", "blocked"):
        return False
    return False


def load_recent_filing_flags(
    filings_path: Path,
    as_of_date: dt.date,
    review_days: int,
    allowed_forms: list[str],
) -> dict[str, list[str]]:
    """SEC EDGAR 최근 공시(8-K/10-Q/10-K)를 읽기 전용 검토 플래그로 반환. 절대 매매 트리거로 사용하지 않음."""
    if not filings_path.exists():
        return {}

    df = pd.read_csv(filings_path)
    if df.empty:
        return {}

    sym_col = _pick_column(df, ["symbol", "ticker"])
    form_col = _pick_column(df, ["form", "form_type", "filing_type"])
    date_col = _pick_column(df, ["filing_date", "filed_at", "date", "report_date"])
    if not sym_col or not form_col or not date_col:
        return {}

    cutoff = as_of_date - dt.timedelta(days=review_days)
    allowed_set = {f.upper().strip() for f in allowed_forms}
    flags: dict[str, list[str]] = {}

    for _, row in df.iterrows():
        sym = str(row[sym_col]).strip().upper()
        form = str(row[form_col]).strip().upper()
        if not sym or form not in allowed_set:
            continue
        parsed_date = pd.to_datetime(row[date_col], errors="coerce")
        if pd.isna(parsed_date):
            continue
        f_date = parsed_date.date()
        if cutoff <= f_date <= as_of_date:
            tag = f"{form}({f_date.isoformat()})"
            flags.setdefault(sym, [])
            if tag not in flags[sym]:
                flags[sym].append(tag)

    return flags


def append_audit_jsonl(entry: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def record_audit_sqlite(entry: dict[str, Any], db_path: Path = AUDIT_DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS paper_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp_utc TEXT NOT NULL,
                mode TEXT NOT NULL,
                plan_date TEXT,
                plan_hash TEXT,
                rules_hash TEXT,
                planned_count INTEGER NOT NULL DEFAULT 0,
                submitted_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                note TEXT
            )
            """
        )
        conn.execute(
            """
            INSERT INTO paper_audit (
                timestamp_utc, mode, plan_date, plan_hash, rules_hash,
                planned_count, submitted_count, status, note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry.get("timestamp_utc", ""),
                entry.get("mode", ""),
                entry.get("plan_date", ""),
                entry.get("plan_hash", ""),
                entry.get("rules_hash", ""),
                int(entry.get("planned_count", 0)),
                int(entry.get("submitted_count", 0)),
                entry.get("status", ""),
                entry.get("note", ""),
            ),
        )
        conn.commit()


def count_submitted_today(plan_date: str, path: Path) -> int:
    if not path.exists():
        return 0
    count = 0
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("mode") == "submit_order" and row.get("plan_date") == plan_date:
                if row.get("status") in ("submitted", "accepted", "new", "filled", "partially_filled"):
                    count += 1
    return count


def print_table(rows: list[dict[str, Any]]) -> None:
    if not rows:
        print("(표시할 종목 데이터가 없습니다.)")
        return

    headers = ["종목", "종가", "52주낙폭", "RSI14", "이력", "공시검토(참고)", "판정", "금액($)", "client_order_id", "사유"]
    table_data = []
    for r in rows:
        close_s = f"{r['close']:.2f}" if r.get("close") is not None else "-"
        dd_s = f"{r['drawdown_52w_pct']:.1f}%" if r.get("drawdown_52w_pct") is not None else "-"
        rsi_s = f"{r['rsi_14']:.1f}" if r.get("rsi_14") is not None else "-"
        hist_s = "OK" if r.get("history_ok") else "SHORT"
        filings_s = ", ".join(r.get("filing_flags") or []) or "-"
        amt_s = f"{r['notional_usd']:.2f}" if r.get("notional_usd") else "-"
        cid_s = r.get("client_order_id") or "-"
        table_data.append(
            [r["symbol"], close_s, dd_s, rsi_s, hist_s, filings_s, r["decision"], amt_s, cid_s, r["reason"]]
        )

    widths = [len(h) for h in headers]
    for row in table_data:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def fmt_line(cells: list[str]) -> str:
        return " | ".join(cells[i].ljust(widths[i]) for i in range(len(cells)))

    sep = "-+-".join("-" * w for w in widths)
    print(fmt_line(headers))
    print(sep)
    for row in table_data:
        print(fmt_line(row))


def cmd_check_account() -> None:
    base_url, headers = get_paper_config()
    print(f"[Paper 연결 확인] {base_url} (읽기 전용)")

    acc_resp = requests.get(f"{base_url}/v2/account", headers=headers, timeout=15)
    if acc_resp.status_code != 200:
        abort(f"계정 조회 실패 (HTTP {acc_resp.status_code})")
    acc = acc_resp.json()

    pos_resp = requests.get(f"{base_url}/v2/positions", headers=headers, timeout=15)
    if pos_resp.status_code != 200:
        abort(f"포지션 조회 실패 (HTTP {pos_resp.status_code})")
    positions = pos_resp.json()

    print(f"- 상태(status): {acc.get('status')}")
    print(f"- 거래차단(trading_blocked): {acc.get('trading_blocked')}")
    print(f"- 매수가능액(buying_power): ${acc.get('buying_power')}")
    print(f"- 현금(cash): ${acc.get('cash')}")
    print(f"- 보유 포지션 수: {len(positions)}")
    for p in positions:
        print(
            f"  * {p.get('symbol')}: qty={p.get('qty')}, "
            f"market_value=${p.get('market_value')}, unrealized_pl=${p.get('unrealized_pl')}"
        )


def build_dry_run_plan(
    rules: dict[str, Any],
    indicators_path: Path,
    filings_path: Path,
) -> dict[str, Any]:
    if not indicators_path.exists():
        abort(f"지표 파일을 찾을 수 없습니다: {indicators_path}")

    df = pd.read_csv(indicators_path)
    if df.empty:
        abort(f"{indicators_path.name} 가 비어 있습니다.")

    sym_col = _pick_column(df, ["symbol", "ticker"])
    close_col = _pick_column(df, ["close", "last_close", "price"])
    dd_col = _pick_column(df, ["drawdown_52w_pct", "dd_52w_pct", "drawdown_from_52w_high_pct"])
    rsi_col = _pick_column(df, ["rsi_14", "rsi14", "rsi"])
    hist_col = _pick_column(df, ["history_ok", "history_status", "data_status"])
    if not sym_col:
        abort(f"{indicators_path.name} 에 symbol 또는 ticker 컬럼이 없습니다.")

    today_str = dt.date.today().isoformat()
    as_of_date = dt.date.today()
    review_days = int(rules.get("recent_filing_review_days", 7))
    review_forms = list(rules.get("review_filing_forms", ["8-K", "10-Q", "10-K"]))
    filing_flags = load_recent_filing_flags(filings_path, as_of_date, review_days, review_forms)

    require_history_ok = bool(rules.get("require_history_ok", True))
    max_order_notional = float(rules.get("max_order_notional_usd", 10.0))
    min_order_notional = float(rules.get("min_order_notional_usd", 1.0))
    max_orders_per_day = int(rules.get("max_orders_per_day", 3))

    order_defaults = rules.get("order_defaults", {})
    notional_usd = min(float(order_defaults.get("notional_usd", max_order_notional)), max_order_notional)
    time_in_force = str(order_defaults.get("time_in_force", "day")).lower()
    order_type = str(order_defaults.get("type", "market")).lower()
    side = str(order_defaults.get("side", "buy")).lower()
    if time_in_force != "day":
        abort("notional/소수점 주문은 Alpaca 규정상 time_in_force='day' 만 지원합니다.")

    entry_rules = rules.get("entry_rules", {})
    max_dd_threshold = float(entry_rules.get("max_drawdown_52w_pct", -15.0))
    max_rsi_threshold = float(entry_rules.get("max_rsi_14", 40.0))

    allowlist = {str(s).upper().strip() for s in rules.get("universe_allowlist", []) if str(s).strip()}
    blocklist = {str(s).upper().strip() for s in rules.get("universe_blocklist", []) if str(s).strip()}

    evaluation_rows: list[dict[str, Any]] = []
    eligible_candidates: list[dict[str, Any]] = []

    # 1단계: 전 종목 규칙 평가 (주문 수 제한 적용 전)
    for _, row in df.iterrows():
        symbol = str(row[sym_col]).strip().upper()
        if not symbol:
            continue
        if allowlist and symbol not in allowlist:
            continue
        if symbol in blocklist:
            continue

        close_val = float(row[close_col]) if close_col and pd.notna(row[close_col]) else None
        dd_val = float(row[dd_col]) if dd_col and pd.notna(row[dd_col]) else None
        rsi_val = float(row[rsi_col]) if rsi_col and pd.notna(row[rsi_col]) else None
        history_ok = _to_bool_history_ok(row[hist_col]) if hist_col else True
        recent_filings = filing_flags.get(symbol, [])

        eval_row: dict[str, Any] = {
            "symbol": symbol,
            "close": close_val,
            "drawdown_52w_pct": dd_val,
            "rsi_14": rsi_val,
            "history_ok": history_ok,
            "filing_flags": recent_filings,
            "decision": "SKIP",
            "notional_usd": None,
            "client_order_id": None,
            "reason": "조건 미충족",
        }

        if require_history_ok and not history_ok:
            eval_row["decision"] = "BLOCKED"
            eval_row["reason"] = "short_history 차단 (52W 낙폭 트리거 불가)"
        elif dd_val is None:
            eval_row["decision"] = "SKIP"
            eval_row["reason"] = "drawdown_52w_pct 없음"
        elif dd_val <= max_dd_threshold and (rsi_val is None or rsi_val <= max_rsi_threshold):
            eligible_candidates.append(eval_row)

        evaluation_rows.append(eval_row)

    # 2단계: 매수 후보를 52주 낙폭 오름차순(가장 깊은 낙폭 우선)으로 정렬 후 일일 주문 상한 적용
    eligible_candidates.sort(key=lambda r: (r["drawdown_52w_pct"], r["symbol"]))

    planned_orders: list[dict[str, Any]] = []
    for eval_row in eligible_candidates:
        symbol = eval_row["symbol"]
        rsi_val = eval_row["rsi_14"]
        recent_filings = eval_row["filing_flags"]

        if len(planned_orders) >= max_orders_per_day:
            eval_row["decision"] = "CAPPED"
            eval_row["reason"] = f"일일 최대 주문 수({max_orders_per_day}건) 초과 (낙폭 우선순위 후순위)"
            continue

        if notional_usd < min_order_notional:
            eval_row["decision"] = "CAPPED"
            eval_row["reason"] = f"최소 주문 금액(${min_order_notional:.2f}) 미만"
            continue

        reason = f"52주낙폭<={max_dd_threshold:.1f}%"
        if rsi_val is not None:
            reason += f", RSI<={max_rsi_threshold:.1f}"
        if recent_filings:
            reason += " [공시확인필요]"

        client_order_id = make_client_order_id(today_str, symbol, side.upper())
        order_notional = round(notional_usd, 2)

        eval_row["decision"] = "PLAN_BUY"
        eval_row["notional_usd"] = order_notional
        eval_row["client_order_id"] = client_order_id
        eval_row["reason"] = reason

        planned_orders.append(
            {
                "symbol": symbol,
                "side": side,
                "type": order_type,
                "time_in_force": time_in_force,
                "notional": f"{order_notional:.2f}",
                "client_order_id": client_order_id,
                "drawdown_52w_pct": eval_row["drawdown_52w_pct"],
                "filing_review_flags": recent_filings,
                "rule_reason": reason,
            }
        )

    # 터미널 가독성: 낙폭이 깊은 순으로 정렬(None은 하단)
    evaluation_rows.sort(
        key=lambda r: (
            r["drawdown_52w_pct"] is None,
            r["drawdown_52w_pct"] if r["drawdown_52w_pct"] is not None else 0.0,
            r["symbol"],
        )
    )

    plan_hash = sha256_json(planned_orders)
    rules_hash = sha256_json(rules)

    return {
        "schema_version": "1.1",
        "disclaimer": rules.get("_disclaimer", "교육/모의투자 시뮬레이션 전용, 투자 자문 아님"),
        "paper_only": True,
        "paper_base_url": DEFAULT_PAPER_BASE_URL,
        "plan_date": today_str,
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "priority_sort": "drawdown_52w_pct_asc",
        "rules_hash": rules_hash,
        "plan_hash": plan_hash,
        "limits": {
            "max_order_notional_usd": max_order_notional,
            "max_orders_per_day": max_orders_per_day,
            "require_history_ok": require_history_ok,
            "recent_filing_review_days": review_days,
        },
        "planned_orders": planned_orders,
        "evaluations": evaluation_rows,
        "orders_submitted": 0,
    }


def cmd_dry_run(rules_path: Path, indicators_path: Path, filings_path: Path, plan_path: Path, audit_jsonl_path: Path) -> None:
    rules = load_rules(rules_path)
    plan = build_dry_run_plan(rules, indicators_path, filings_path)

    plan_path.parent.mkdir(parents=True, exist_ok=True)
    with plan_path.open("w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)

    audit_entry = {
        "timestamp_utc": plan["generated_at_utc"],
        "mode": "dry_run",
        "plan_date": plan["plan_date"],
        "plan_hash": plan["plan_hash"],
        "rules_hash": plan["rules_hash"],
        "planned_count": len(plan["planned_orders"]),
        "submitted_count": 0,
        "status": "ok",
        "note": f"dry-run ({rules_path.name}); zero orders submitted",
    }
    append_audit_jsonl(audit_entry, audit_jsonl_path)
    record_audit_sqlite(audit_entry)

    print(f"[DRY-RUN 완료] 기준일: {plan['plan_date']} | 제출된 주문: 0건 (Paper 전용, 깊은 낙폭 우선 정렬)")
    print(f"- 규칙 파일: {rules_path}")
    print(f"- 계획 저장: {plan_path}")
    print(f"- 감사 로그: {audit_jsonl_path}")
    print()
    print_table(plan["evaluations"])
    print()
    print(f"총 평가 종목: {len(plan['evaluations'])}개 | 계획 주문: {len(plan['planned_orders'])}건")
    print("※ 참고: 최근 SEC 공시(8-K/10-Q/10-K)는 검토용 플래그이며 매매 트리거로 사용하지 않습니다.")


def cmd_submit(rules_path: Path, plan_path: Path, audit_jsonl_path: Path) -> None:
    rules = load_rules(rules_path)
    base_url, headers = get_paper_config()

    if not plan_path.exists():
        abort(f"{plan_path.name} 이 없습니다. 먼저 --dry-run 을 실행하세요.")

    with plan_path.open("r", encoding="utf-8") as f:
        plan = json.load(f)

    if plan.get("paper_only") is not True:
        abort("보안 차단: 계획 파일의 paper_only 값이 true 가 아닙니다.")

    planned_orders = plan.get("planned_orders", [])
    if not planned_orders:
        print("[안내] 제출할 계획 주문이 0건입니다.")
        return

    today_str = dt.date.today().isoformat()
    max_orders_per_day = int(rules.get("max_orders_per_day", 3))
    max_order_notional = float(rules.get("max_order_notional_usd", 10.0))
    already_submitted = count_submitted_today(today_str, audit_jsonl_path)
    remaining = max_orders_per_day - already_submitted

    if remaining <= 0:
        abort(f"일일 주문 한도 초과: 오늘 이미 {already_submitted}건 제출됨 (최대 {max_orders_per_day}건)")

    if len(planned_orders) > remaining:
        abort(
            f"일일 주문 한도 초과: 계획 {len(planned_orders)}건 > 잔여 가능 {remaining}건 "
            f"(기존 제출 {already_submitted}건 / 최대 {max_orders_per_day}건)"
        )

    print("=== [Paper 주문 제출 전 최종 확인] ===")
    print(f"대상 서버: {base_url} (모의투자 전용)")
    print(f"계획 날짜: {plan.get('plan_date')} | 계획 해시: {str(plan.get('plan_hash'))[:12]}...")
    for idx, order in enumerate(planned_orders, 1):
        notional = float(order["notional"])
        if notional > max_order_notional:
            abort(f"주문 금액 한도 초과: {order['symbol']} ${notional:.2f} > 최대 ${max_order_notional:.2f}")
        if order.get("time_in_force") != "day":
            abort(f"허용되지 않은 time_in_force: {order.get('time_in_force')} (notional 주문은 day 필수)")
        flags = ", ".join(order.get("filing_review_flags") or []) or "없음"
        print(
            f"  {idx}. {order['side'].upper()} {order['symbol']} | "
            f"notional=${notional:.2f} | type={order['type']} | tif={order['time_in_force']} | "
            f"client_order_id={order['client_order_id']} | 공시참고={flags}"
        )

    confirm = input("\n위 모의투자(Paper) 주문을 제출하려면 정확히 YES 를 입력하세요: ").strip()
    if confirm != "YES":
        print("[취소] 사용자가 YES 를 입력하지 않아 주문을 제출하지 않았습니다.")
        return

    submitted_count = 0
    for order in planned_orders:
        verified_url = validate_paper_base_url(base_url)
        payload = {
            "symbol": order["symbol"],  # 예: BRK.B 원본 유지
            "side": order["side"],
            "type": order["type"],
            "time_in_force": order["time_in_force"],
            "notional": str(order["notional"]),
            "client_order_id": order["client_order_id"],  # 예: sr-YYYYMMDD-BRKB-BUY
        }
        resp = requests.post(f"{verified_url}/v2/orders", headers=headers, json=payload, timeout=15)
        req_id = resp.headers.get("X-Request-ID", "")
        now_utc = dt.datetime.now(dt.timezone.utc).isoformat()

        if resp.status_code in (200, 201):
            data = resp.json()
            status = data.get("status", "submitted")
            order_id = data.get("id", "")
            print(f"[제출 완료] {order['symbol']} | order_id={order_id} | status={status} | req_id={req_id}")
            submitted_count += 1
            entry = {
                "timestamp_utc": now_utc,
                "mode": "submit_order",
                "plan_date": today_str,
                "plan_hash": plan.get("plan_hash", ""),
                "rules_hash": plan.get("rules_hash", ""),
                "symbol": order["symbol"],
                "client_order_id": order["client_order_id"],
                "order_id": order_id,
                "request_id": req_id,
                "planned_count": len(planned_orders),
                "submitted_count": 1,
                "status": status,
                "note": f"notional=${order['notional']}",
            }
        else:
            print(f"[제출 실패] {order['symbol']} | HTTP {resp.status_code} | req_id={req_id}")
            entry = {
                "timestamp_utc": now_utc,
                "mode": "submit_order",
                "plan_date": today_str,
                "plan_hash": plan.get("plan_hash", ""),
                "rules_hash": plan.get("rules_hash", ""),
                "symbol": order["symbol"],
                "client_order_id": order["client_order_id"],
                "request_id": req_id,
                "planned_count": len(planned_orders),
                "submitted_count": 0,
                "status": f"http_{resp.status_code}",
                "note": "order rejected by paper api",
            }
        append_audit_jsonl(entry, audit_jsonl_path)
        record_audit_sqlite(entry)

    print(f"\n[완료] 총 {submitted_count}/{len(planned_orders)}건 모의투자 주문 제출 완료.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Phase 3: Alpaca Paper Trading 전략 시뮬레이션 (기본값: --dry-run)"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check-account", action="store_true", help="Paper 계좌/포지션 읽기 전용 확인")
    group.add_argument("--dry-run", action="store_true", help="주문 전송 없이 시뮬레이션 계획 및 감사 로그 생성 (기본)")
    group.add_argument("--submit", action="store_true", help="계획된 주문을 사용자 YES 확인 후 Paper API로 제출")
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES_PATH, help="전략 규칙 JSON 경로")
    parser.add_argument("--indicators", type=Path, default=DEFAULT_INDICATORS_PATH, help="일봉 지표 CSV 경로")
    parser.add_argument("--filings", type=Path, default=DEFAULT_FILINGS_PATH, help="SEC 공시 CSV 경로")
    parser.add_argument("--out-prefix", type=str, default="", help="출력 파일 접두사 (예: swing -> paper_plan_swing_latest.json)")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    plan_path, audit_jsonl_path = resolve_output_paths(args.out_prefix)

    if args.check_account:
        cmd_check_account()
    elif args.submit:
        cmd_submit(args.rules, plan_path, audit_jsonl_path)
    else:
        cmd_dry_run(args.rules, args.indicators, args.filings, plan_path, audit_jsonl_path)


if __name__ == "__main__":
    main()
