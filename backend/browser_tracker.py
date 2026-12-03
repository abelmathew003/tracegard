"""Browser interaction telemetry ingestion module (clicks, scroll, navigation, form timing)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from schemas import BrowserEventIn


def normalize_browser_events(
    session_id: str,
    events: List[BrowserEventIn],
    base_sequence_index: int = 0,
    last_click_ts: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """Normalize validated browser interaction events without storing browsing history."""
    if not events:
        return []

    sorted_events = sorted(events, key=lambda e: e.timestamp)
    rows: List[Dict[str, Any]] = []

    for idx, ev in enumerate(sorted_events):
        click_interval = ev.click_interval
        if ev.event_type == "button_click":
            if click_interval is None and last_click_ts is not None and ev.timestamp >= last_click_ts:
                click_interval = ev.timestamp - last_click_ts
            last_click_ts = ev.timestamp

        seq = ev.sequence_index if ev.sequence_index else (base_sequence_index + idx + 1)

        rows.append(
            {
                "session_id": session_id,
                "task_id": ev.task_id,
                "timestamp": round(float(ev.timestamp), 3),
                "event_type": ev.event_type,
                "element_type": ev.element_type,
                "scroll_distance": round(float(ev.scroll_distance or 0.0), 3),
                "scroll_speed": round(float(ev.scroll_speed or 0.0), 3),
                "click_interval": (
                    round(float(click_interval), 3)
                    if click_interval is not None
                    else None
                ),
                "interaction_duration": round(float(ev.interaction_duration or 0.0), 3),
                "sequence_index": int(seq),
            }
        )

    return rows
