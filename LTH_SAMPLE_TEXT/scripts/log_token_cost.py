#!/usr/bin/env python3
"""Token/cost logger for Codex sessions and API response logs.

Outputs:
- per_turn_usage.csv
- per_session_usage.csv
- per_month_usage.csv
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_PRICING = {
    # USD per 1M tokens (edit to match your billed model rates)
    "gpt-5": {"input": 5.0, "cached_input": 0.5, "output": 15.0},
    "gpt-5.1": {"input": 5.0, "cached_input": 0.5, "output": 15.0},
    "gpt-5-mini": {"input": 0.25, "cached_input": 0.025, "output": 2.0},
    "gpt-5-nano": {"input": 0.05, "cached_input": 0.005, "output": 0.4},
}


@dataclass
class UsageRow:
    source_system: str
    source: str  # exact|estimated
    session_id: str
    timestamp: str
    model: str
    project: str
    turn_index: int
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    reasoning_output_tokens: int
    total_tokens: int
    estimated_cost_usd: float | None
    note: str = ""


def load_pricing(path: str | None) -> dict[str, dict[str, float]]:
    if not path:
        return DEFAULT_PRICING
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def model_prices(model: str, pricing: dict[str, dict[str, float]]) -> dict[str, float] | None:
    if model in pricing:
        return pricing[model]
    for key, val in pricing.items():
        if model.startswith(key):
            return val
    return None


def estimate_cost(model: str, input_tokens: int, cached_input_tokens: int, output_tokens: int, pricing: dict[str, dict[str, float]]) -> float | None:
    prices = model_prices(model, pricing)
    if not prices:
        return None
    return round(
        (input_tokens / 1_000_000.0) * prices.get("input", 0.0)
        + (cached_input_tokens / 1_000_000.0) * prices.get("cached_input", prices.get("input", 0.0))
        + (output_tokens / 1_000_000.0) * prices.get("output", 0.0),
        8,
    )


def parse_codex_sessions(codex_sessions_dir: Path, pricing: dict[str, dict[str, float]]) -> list[UsageRow]:
    rows: list[UsageRow] = []
    files = sorted(codex_sessions_dir.rglob("*.jsonl"))

    for p in files:
        session_id = p.stem
        model = "unknown"
        project = ""
        turn_index = 0
        prev_total = -1

        try:
            with p.open("r", encoding="utf-8") as f:
                for line in f:
                    obj = json.loads(line)
                    typ = obj.get("type")
                    payload = obj.get("payload", {})

                    if typ == "turn_context":
                        model = payload.get("model", model)
                        cwd = payload.get("cwd", "")
                        if cwd:
                            project = Path(cwd).name

                    if typ != "event_msg" or payload.get("type") != "token_count":
                        continue

                    info = payload.get("info") or {}
                    last = info.get("last_token_usage")
                    total = info.get("total_token_usage")
                    if not last or not total:
                        continue

                    total_tokens = int(total.get("total_tokens", 0))
                    if total_tokens <= prev_total:
                        continue
                    prev_total = total_tokens
                    turn_index += 1

                    in_tok = int(last.get("input_tokens", 0))
                    cache_tok = int(last.get("cached_input_tokens", 0))
                    out_tok = int(last.get("output_tokens", 0))
                    reason_tok = int(last.get("reasoning_output_tokens", 0))
                    row_total = int(last.get("total_tokens", in_tok + out_tok))

                    cost = estimate_cost(model, in_tok, cache_tok, out_tok, pricing)
                    rows.append(
                        UsageRow(
                            source_system="codex_session",
                            source="exact",
                            session_id=session_id,
                            timestamp=obj.get("timestamp", ""),
                            model=model,
                            project=project,
                            turn_index=turn_index,
                            input_tokens=in_tok,
                            cached_input_tokens=cache_tok,
                            output_tokens=out_tok,
                            reasoning_output_tokens=reason_tok,
                            total_tokens=row_total,
                            estimated_cost_usd=cost,
                        )
                    )
        except Exception as exc:
            rows.append(
                UsageRow(
                    source_system="codex_session",
                    source="estimated",
                    session_id=session_id,
                    timestamp="",
                    model=model,
                    project=project,
                    turn_index=0,
                    input_tokens=0,
                    cached_input_tokens=0,
                    output_tokens=0,
                    reasoning_output_tokens=0,
                    total_tokens=0,
                    estimated_cost_usd=None,
                    note=f"parse_error:{exc}",
                )
            )

    return rows


def maybe_tiktoken_encode(model: str, text: str) -> int:
    try:
        import tiktoken  # type: ignore

        enc = tiktoken.encoding_for_model(model)
        return len(enc.encode(text))
    except Exception:
        return max(1, len(text) // 4)


def parse_api_jsonl(path: Path, pricing: dict[str, dict[str, float]]) -> list[UsageRow]:
    rows: list[UsageRow] = []
    session_id = path.stem

    with path.open("r", encoding="utf-8") as f:
        for idx, line in enumerate(f, start=1):
            obj = json.loads(line)
            model = obj.get("model", "unknown")
            timestamp = obj.get("created_at") or obj.get("timestamp") or ""
            usage = obj.get("usage")
            source = "exact"

            if usage:
                in_tok = int(usage.get("input_tokens", usage.get("prompt_tokens", 0)))
                cache_tok = int(usage.get("cached_input_tokens", 0))
                out_tok = int(usage.get("output_tokens", usage.get("completion_tokens", 0)))
                reason_tok = int(usage.get("reasoning_output_tokens", 0))
                total = int(usage.get("total_tokens", in_tok + out_tok))
            else:
                source = "estimated"
                in_text = json.dumps(obj.get("input", ""), ensure_ascii=False)
                out_text = json.dumps(obj.get("output", ""), ensure_ascii=False)
                in_tok = maybe_tiktoken_encode(model, in_text)
                cache_tok = 0
                out_tok = maybe_tiktoken_encode(model, out_text)
                reason_tok = 0
                total = in_tok + out_tok

            cost = estimate_cost(model, in_tok, cache_tok, out_tok, pricing)
            rows.append(
                UsageRow(
                    source_system="openai_api",
                    source=source,
                    session_id=session_id,
                    timestamp=timestamp,
                    model=model,
                    project=path.parent.name,
                    turn_index=idx,
                    input_tokens=in_tok,
                    cached_input_tokens=cache_tok,
                    output_tokens=out_tok,
                    reasoning_output_tokens=reason_tok,
                    total_tokens=total,
                    estimated_cost_usd=cost,
                )
            )

    return rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def to_dict(row: UsageRow) -> dict[str, Any]:
    return {
        "source_system": row.source_system,
        "source": row.source,
        "session_id": row.session_id,
        "timestamp": row.timestamp,
        "model": row.model,
        "project": row.project,
        "turn_index": row.turn_index,
        "input_tokens": row.input_tokens,
        "cached_input_tokens": row.cached_input_tokens,
        "output_tokens": row.output_tokens,
        "reasoning_output_tokens": row.reasoning_output_tokens,
        "total_tokens": row.total_tokens,
        "estimated_cost_usd": "" if row.estimated_cost_usd is None else row.estimated_cost_usd,
        "note": row.note,
    }


def summarize_sessions(rows: list[UsageRow]) -> list[dict[str, Any]]:
    acc: dict[tuple[str, str], dict[str, Any]] = {}

    for r in rows:
        key = (r.source_system, r.session_id)
        item = acc.setdefault(
            key,
            {
                "source_system": r.source_system,
                "session_id": r.session_id,
                "project": r.project,
                "model": r.model,
                "turns": 0,
                "input_tokens": 0,
                "cached_input_tokens": 0,
                "output_tokens": 0,
                "reasoning_output_tokens": 0,
                "total_tokens": 0,
                "estimated_cost_usd": 0.0,
                "sources": set(),
                "first_timestamp": r.timestamp,
                "last_timestamp": r.timestamp,
            },
        )
        item["turns"] += 1
        item["input_tokens"] += r.input_tokens
        item["cached_input_tokens"] += r.cached_input_tokens
        item["output_tokens"] += r.output_tokens
        item["reasoning_output_tokens"] += r.reasoning_output_tokens
        item["total_tokens"] += r.total_tokens
        if r.estimated_cost_usd is not None:
            item["estimated_cost_usd"] += r.estimated_cost_usd
        item["sources"].add(r.source)

        if not item["first_timestamp"] or (r.timestamp and r.timestamp < item["first_timestamp"]):
            item["first_timestamp"] = r.timestamp
        if not item["last_timestamp"] or (r.timestamp and r.timestamp > item["last_timestamp"]):
            item["last_timestamp"] = r.timestamp

    out = []
    for v in acc.values():
        v["estimated_cost_usd"] = round(v["estimated_cost_usd"], 8)
        v["source"] = "exact" if v["sources"] == {"exact"} else "mixed"
        v.pop("sources", None)
        out.append(v)

    out.sort(key=lambda x: (x["source_system"], x["session_id"]))
    return out


def summarize_month(rows: list[UsageRow]) -> list[dict[str, Any]]:
    buckets: dict[tuple[str, str], dict[str, Any]] = defaultdict(
        lambda: {
            "month": "",
            "project": "",
            "turns": 0,
            "input_tokens": 0,
            "cached_input_tokens": 0,
            "output_tokens": 0,
            "reasoning_output_tokens": 0,
            "total_tokens": 0,
            "estimated_cost_usd": 0.0,
        }
    )

    for r in rows:
        ts = r.timestamp
        month = "unknown"
        if ts:
            try:
                month = datetime.fromisoformat(ts.replace("Z", "+00:00")).strftime("%Y-%m")
            except Exception:
                month = "unknown"
        key = (month, r.project or "unknown")
        b = buckets[key]
        b["month"] = month
        b["project"] = r.project or "unknown"
        b["turns"] += 1
        b["input_tokens"] += r.input_tokens
        b["cached_input_tokens"] += r.cached_input_tokens
        b["output_tokens"] += r.output_tokens
        b["reasoning_output_tokens"] += r.reasoning_output_tokens
        b["total_tokens"] += r.total_tokens
        if r.estimated_cost_usd is not None:
            b["estimated_cost_usd"] += r.estimated_cost_usd

    out = list(buckets.values())
    for x in out:
        x["estimated_cost_usd"] = round(x["estimated_cost_usd"], 8)
    out.sort(key=lambda x: (x["month"], x["project"]))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Build token/cost logs from Codex sessions and API logs")
    parser.add_argument("--codex-sessions-dir", default=str(Path.home() / ".codex" / "sessions"))
    parser.add_argument("--api-jsonl", nargs="*", default=[])
    parser.add_argument("--pricing-json", default=None, help="Optional pricing map JSON")
    parser.add_argument("--out-dir", default="usage_logs")
    args = parser.parse_args()

    pricing = load_pricing(args.pricing_json)

    all_rows: list[UsageRow] = []

    codex_dir = Path(args.codex_sessions_dir)
    if codex_dir.exists():
        all_rows.extend(parse_codex_sessions(codex_dir, pricing))

    for api_path in args.api_jsonl:
        p = Path(api_path)
        if p.exists():
            all_rows.extend(parse_api_jsonl(p, pricing))

    all_rows.sort(key=lambda r: (r.timestamp, r.session_id, r.turn_index))

    out_dir = Path(args.out_dir)
    write_csv(out_dir / "per_turn_usage.csv", [to_dict(r) for r in all_rows])
    write_csv(out_dir / "per_session_usage.csv", summarize_sessions(all_rows))
    write_csv(out_dir / "per_month_usage.csv", summarize_month(all_rows))

    print(f"wrote {out_dir / 'per_turn_usage.csv'}")
    print(f"wrote {out_dir / 'per_session_usage.csv'}")
    print(f"wrote {out_dir / 'per_month_usage.csv'}")
    print(f"rows={len(all_rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
