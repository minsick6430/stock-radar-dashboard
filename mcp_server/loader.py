"""Read-only loader for stock-radar-dashboard ``data/cloud/`` snapshots.

Verified snapshot filenames (from ``src/export_cloud_snapshot.py`` and ``src/fetch_research.py``):
  - ``snapshot_meta.json``: as_of_date, generated_at_kst, ticker_count, bar_rows,
    filings_rows, source, usd_krw, fx_date, fx_source
  - ``last_run_status.json``: overall_status, finished_at_utc
  - ``indicators_latest.csv``: symbol, close, daily_return_pct, vol_20d_ann_pct,
    vol_ratio_20d, drawdown_52w_pct, bars_count
  - ``bars_daily_snapshot.csv``: symbol, date, open, high, low, close, volume
  - ``paper_plan_swing_latest.json``: evaluations[{symbol, decision, close, drawdown_52w_pct, reason}]
  - ``rule_comparison_latest.json``: preset rule comparison (conservative/baseline/balanced/active)
  - ``filings_latest.csv``: symbol, entity_type, form, filing_date, report_date, primary_doc, sec_url, items
  - ``morning_brief_latest.md``: markdown daily brief
  - ``research_snapshot.json``: generated_at_utc, source, symbol_count, target_count, symbols{...}

Optional repo metadata (loaded gracefully when present alongside ``data/cloud/``):
  - ``config/tickers_swing.json``: tickers[{symbol, name_ko, sector, role}]
  - ``config/swing_sectors.json``: sector_order, sector_counts, symbol_to_sector
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
from typing import Any

import pandas as pd

KST = timezone(timedelta(hours=9))

CLOUD_FILENAMES: tuple[str, ...] = (
    "snapshot_meta.json",
    "last_run_status.json",
    "indicators_latest.csv",
    "bars_daily_snapshot.csv",
    "paper_plan_swing_latest.json",
    "rule_comparison_latest.json",
    "filings_latest.csv",
    "morning_brief_latest.md",
    "research_snapshot.json",
)


def safe_float(val: Any) -> float | None:
    """Convert numeric values safely, returning None for None/bool/NaN/Inf."""
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if math.isnan(num) or math.isinf(num):
        return None
    return num


def safe_int(val: Any) -> int | None:
    num = safe_float(val)
    return int(round(num)) if num is not None else None


def normalize_symbol(symbol: str) -> str:
    return str(symbol or "").strip().upper()


def _utc_to_kst_str(raw_utc: str | None) -> str | None:
    if not raw_utc:
        return None
    text = str(raw_utc).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(KST).strftime("%Y-%m-%d %H:%M KST")
    except ValueError:
        return None


def resolve_data_dir(data_dir: Path | str | None = None) -> Path:
    """Resolve ``STOCK_DATA_DIR`` (defaults to ``<repo_root>/data/cloud``)."""
    if data_dir is not None:
        return Path(data_dir).expanduser().resolve()
    env_dir = os.getenv("STOCK_DATA_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    repo_root = Path(__file__).resolve().parent.parent
    return (repo_root / "data" / "cloud").resolve()


class StockSnapshotLoader:
    """Strictly read-only loader over a local ``data/cloud/`` snapshot directory."""

    def __init__(self, data_dir: Path | str | None = None) -> None:
        self.data_dir = resolve_data_dir(data_dir)
        self.source_backend = f"local_snapshot:{self.data_dir.name or 'cloud'}"

    def _file_path(self, filename: str) -> Path:
        return self.data_dir / filename

    def _config_candidates(self, filename: str) -> list[Path]:
        """Search optional config metadata without failing if omitted from Docker image."""
        candidates = [self.data_dir / filename]
        # When data_dir is <repo>/data/cloud, repo root is parent.parent
        if self.data_dir.name == "cloud" and self.data_dir.parent.name == "data":
            candidates.append(self.data_dir.parent.parent / "config" / filename)
        candidates.append(Path(__file__).resolve().parent.parent / "config" / filename)
        return candidates

    def list_present_files(self) -> dict[str, bool]:
        return {name: self._file_path(name).is_file() for name in CLOUD_FILENAMES}

    def load_json(self, filename: str) -> dict[str, Any] | list[Any] | None:
        path = self._file_path(filename)
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError, json.JSONDecodeError):
            return None

    def load_snapshot_meta(self) -> dict[str, Any]:
        raw = self.load_json("snapshot_meta.json")
        return raw if isinstance(raw, dict) else {}

    def load_last_run_status(self) -> dict[str, Any]:
        raw = self.load_json("last_run_status.json")
        return raw if isinstance(raw, dict) else {}

    def load_paper_plan(self) -> dict[str, Any]:
        raw = self.load_json("paper_plan_swing_latest.json")
        return raw if isinstance(raw, dict) else {}

    def load_rule_comparison(self) -> dict[str, Any] | list[Any] | None:
        return self.load_json("rule_comparison_latest.json")

    def load_research_snapshot(self) -> dict[str, Any]:
        raw = self.load_json("research_snapshot.json")
        return raw if isinstance(raw, dict) else {}

    def load_morning_brief(self) -> str | None:
        path = self._file_path("morning_brief_latest.md")
        if not path.is_file():
            return None
        try:
            return path.read_text(encoding="utf-8-sig").strip()
        except OSError:
            return None

    def load_csv(self, filename: str) -> pd.DataFrame:
        path = self._file_path(filename)
        if not path.is_file():
            return pd.DataFrame()
        try:
            df = pd.read_csv(path, encoding="utf-8-sig")
        except Exception:
            return pd.DataFrame()
        if "symbol" in df.columns:
            df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
        return df

    def load_indicators(self) -> pd.DataFrame:
        df = self.load_csv("indicators_latest.csv")
        if df.empty:
            return df
        for col in ("close", "daily_return_pct", "vol_20d_ann_pct", "vol_ratio_20d", "drawdown_52w_pct", "bars_count"):
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        return df

    def load_bars(self, symbol: str | None = None) -> pd.DataFrame:
        df = self.load_csv("bars_daily_snapshot.csv")
        if df.empty:
            return df
        if symbol is not None and "symbol" in df.columns:
            norm = normalize_symbol(symbol)
            alt = norm.replace("-", ".") if "-" in norm else norm.replace(".", "-")
            df = df[df["symbol"].isin({norm, alt})].copy()
        if "date" in df.columns:
            df["date"] = df["date"].astype(str).str[:10]
        for col in ("open", "high", "low", "close", "volume"):
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        if "date" in df.columns and not df.empty:
            df = df.sort_values("date", ascending=True).reset_index(drop=True)
        return df

    def load_filings(self, symbol: str | None = None) -> pd.DataFrame:
        df = self.load_csv("filings_latest.csv")
        if df.empty:
            return df
        if symbol is not None and "symbol" in df.columns:
            norm = normalize_symbol(symbol)
            alt = norm.replace("-", ".") if "-" in norm else norm.replace(".", "-")
            df = df[df["symbol"].isin({norm, alt})].copy()
        if "filing_date" in df.columns and not df.empty:
            df = df.sort_values("filing_date", ascending=False).reset_index(drop=True)
        return df

    def load_symbol_metadata(self) -> dict[str, dict[str, str]]:
        """Optional mapping: ``symbol -> {name_ko, sector, role}``."""
        meta: dict[str, dict[str, str]] = {}
        for p in self._config_candidates("tickers_swing.json"):
            if p.is_file():
                try:
                    raw = json.loads(p.read_text(encoding="utf-8-sig"))
                    items = raw.get("tickers", raw) if isinstance(raw, dict) else raw
                    if isinstance(items, list):
                        for item in items:
                            if not isinstance(item, dict):
                                continue
                            sym = normalize_symbol(str(item.get("symbol") or ""))
                            if not sym:
                                continue
                            meta[sym] = {
                                "name_ko": str(item.get("name_ko") or "").strip(),
                                "sector": str(item.get("sector") or "").strip(),
                                "role": str(item.get("role") or "swing").strip(),
                            }
                    break
                except (OSError, ValueError, json.JSONDecodeError):
                    continue

        for p in self._config_candidates("swing_sectors.json"):
            if p.is_file():
                try:
                    raw = json.loads(p.read_text(encoding="utf-8-sig"))
                    mapping = raw.get("symbol_to_sector") if isinstance(raw, dict) else None
                    if isinstance(mapping, dict):
                        for raw_sym, sec in mapping.items():
                            sym = normalize_symbol(str(raw_sym))
                            if not sym:
                                continue
                            entry = meta.setdefault(sym, {"name_ko": "", "sector": "", "role": "swing"})
                            if not entry.get("sector"):
                                entry["sector"] = str(sec or "").strip()
                    break
                except (OSError, ValueError, json.JSONDecodeError):
                    continue
        return meta

    def get_envelope(self, *, truncated: bool = False, extra_caveats: list[str] | None = None) -> dict[str, Any]:
        """Return standard read-only response envelope fields."""
        meta = self.load_snapshot_meta()
        last_run = self.load_last_run_status()
        as_of_date = meta.get("as_of_date")
        if not as_of_date:
            bars_df = self.load_csv("bars_daily_snapshot.csv")
            if not bars_df.empty and "date" in bars_df.columns:
                valid = bars_df["date"].astype(str).str[:10].dropna()
                if not valid.empty:
                    as_of_date = str(valid.max())
        updated_at_kst = meta.get("generated_at_kst") or _utc_to_kst_str(last_run.get("finished_at_utc"))

        caveats: list[str] = [
            "본 데이터는 투자 정보 제공 목적이며 투자 권유·매매 신호·주문 실행 기능이 아닙니다. 투자 판단의 책임은 본인에게 있습니다.",
            "일일 스냅샷(data/cloud/) 기반 읽기 전용 조회이며 실시간 시세가 아닐 수 있습니다.",
        ]
        if extra_caveats:
            for item in extra_caveats:
                if item and item not in caveats:
                    caveats.append(item)

        return {
            "as_of_date": as_of_date,
            "updated_at_kst": updated_at_kst,
            "source_backend": self.source_backend,
            "data_caveats": caveats,
            "truncated": bool(truncated),
        }
