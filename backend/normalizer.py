# normalizer.py
from typing import Any, Dict, List, Union
import json

VALID_TYPES = {"text", "table", "chart", "multi", "error"}

def _is_echarts_option(d: Dict) -> bool:
    # loose heuristic for ECharts: common option fields
    return any(k in d for k in ["series", "xAxis", "yAxis", "legend", "tooltip", "dataset", "visualMap"])

def _normalize_table_from_records(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    # Turn list[dict] into columns+rows
    cols = []
    seen = set()
    # Keep stable column order by first-seen
    for r in records:
        for k in r.keys():
            if k not in seen:
                seen.add(k)
                cols.append(k)
    return {
        "response_type": "table",
        "columns": cols,
        "rows": records
    }

def _coerce_single(payload: Any) -> Dict[str, Any]:
    # Already in standard shape?
    if isinstance(payload, dict) and payload.get("response_type") in VALID_TYPES:
        # Small chart key unification: prefer "options" for echarts
        if payload["response_type"] == "chart":
            chart = payload.get("chart") or payload.get("echarts") or {}
            options = chart.get("options") or chart.get("option") or {k: v for k, v in payload.items() if k not in ["response_type","chart","echarts","content","text","items"]}
            return {
                "response_type": "chart",
                "library": payload.get("library", "echarts"),
                "options": options
            }
        return payload

    # Strings → text
    if isinstance(payload, str):
        return {"response_type": "text", "content": payload}

    # Dicts → detect chart/table/text
    if isinstance(payload, dict):
        # 1) Chart: accept keys like 'echarts', 'chart', or raw options-looking dict
        if "echarts" in payload or "chart" in payload or _is_echarts_option(payload):
            # Support both {echarts:{options}} and raw options dicts
            raw = payload.get("echarts") or payload.get("chart") or payload
            options = raw.get("options") or raw.get("option") or raw
            return {"response_type": "chart", "library": "echarts", "options": options}

        # 2) Table: accept {columns, rows} or list-of-records under 'data'
        if "columns" in payload and "rows" in payload and isinstance(payload["rows"], list):
            return {"response_type": "table", "columns": payload["columns"], "rows": payload["rows"]}

        if "data" in payload and isinstance(payload["data"], list) and all(isinstance(r, dict) for r in payload["data"]):
            return _normalize_table_from_records(payload["data"])

        # 3) If dict is simple scalar-ish → text
        try:
            return {"response_type": "text", "content": json.dumps(payload, ensure_ascii=False, default=str)}
        except Exception:
            return {"response_type": "text", "content": str(payload)}

    # Lists shouldn’t reach here (handled in wrapper), but just in case:
    if isinstance(payload, list):
        items = [_coerce_single(x) for x in payload]
        return {"response_type": "multi", "items": items}

    # Fallback
    return {"response_type": "text", "content": str(payload)}


def normalize_to_standard_messages(result: Any) -> Dict[str, Any]:
    """
    Ensures the output is ALWAYS one of:
      - {response_type: 'text', content}
      - {response_type: 'table', columns, rows}
      - {response_type: 'chart', library: 'echarts', options}
      - {response_type: 'multi', items: [<one of the above>...]}
      - {response_type: 'error', content}
    """
    if isinstance(result, list):
        # IMPORTANT: allow tools that return multiple payloads (e.g., text + table + chart)
        items = [_coerce_single(x) for x in result]
        return {"response_type": "multi", "items": items}
    return _coerce_single(result)
