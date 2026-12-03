"""Unit and API validation tests for TraceGuard backend modules."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from feature_extraction import extract_session_features  # noqa: E402
from models import BotSimulationType, SessionLabel, SessionType  # noqa: E402
from mouse_tracker import normalize_mouse_events  # noqa: E402
from preprocessing import (  # noqa: E402
    preprocess_keyboard_dataframe,
    preprocess_mouse_dataframe,
    validate_session_quality,
)
from schemas import ConsentSessionCreate, KeyboardEventIn, MouseEventIn  # noqa: E402


def test_consent_required_for_human_session():
    with pytest.raises(ValidationError):
        ConsentSessionCreate(
            participant_id="P-TEST1234",
            session_type=SessionType.HUMAN_COLLECTION,
            consent_given=False,
            age_confirmed=True,
        )
    with pytest.raises(ValidationError):
        ConsentSessionCreate(
            participant_id="P-TEST1234",
            session_type=SessionType.HUMAN_COLLECTION,
            consent_given=True,
            age_confirmed=False,
        )
    ok = ConsentSessionCreate(
        participant_id="P-TEST1234",
        session_type=SessionType.HUMAN_COLLECTION,
        consent_given=True,
        age_confirmed=True,
    )
    assert ok.session_type == SessionType.HUMAN_COLLECTION


def test_bot_session_requires_simulation_type():
    with pytest.raises(ValidationError):
        ConsentSessionCreate(
            participant_id="BOT-TEST",
            session_type=SessionType.AUTOMATED_BOT,
            simulation_type=None,
        )
    ok = ConsentSessionCreate(
        participant_id="BOT-TEST",
        session_type=SessionType.AUTOMATED_BOT,
        simulation_type=BotSimulationType.BEZIER_CURVE,
    )
    assert ok.simulation_type == BotSimulationType.BEZIER_CURVE


def test_keyboard_schema_forbids_actual_key_or_text():
    with pytest.raises(ValidationError):
        KeyboardEventIn(
            timestamp=120.0,
            event_type="keydown",
            key="a",  # forbidden!
        )
    with pytest.raises(ValidationError):
        KeyboardEventIn(
            timestamp=120.0,
            event_type="keydown",
            text="secret",  # forbidden!
        )
    ev = KeyboardEventIn(
        timestamp=120.0,
        event_type="keyup",
        key_hold_duration=82.5,
    )
    assert ev.key_hold_duration == 82.5


def test_mouse_kinematics_and_preprocessing():
    events = [
        MouseEventIn(timestamp=0.0, x_position=100.0, y_position=100.0, event_type="mousemove"),
        MouseEventIn(timestamp=100.0, x_position=200.0, y_position=100.0, event_type="mousemove"),
        MouseEventIn(timestamp=200.0, x_position=200.0, y_position=200.0, event_type="click"),
    ]
    rows = normalize_mouse_events("TG-TEST", events)
    assert len(rows) == 3
    assert rows[1]["movement_distance"] == pytest.approx(100.0)
    assert rows[1]["speed"] == pytest.approx(1000.0)
    assert rows[2]["curvature"] > 0.0

    # Inject duplicate & out-of-bounds record to verify preprocessing cleans without modifying raw list
    dirty_rows = list(rows) + [
        dict(rows[1]),
        {
            "session_id": "TG-TEST",
            "timestamp": -5.0,
            "x_position": 10.0,
            "y_position": 10.0,
            "event_type": "mousemove",
        },
    ]
    clean_df = preprocess_mouse_dataframe(dirty_rows)
    assert len(clean_df) == 3
    assert (clean_df["timestamp"] >= 0).all()


def test_quality_validation_and_feature_extraction():
    session = {
        "session_id": "TG-TEST001",
        "participant_id": "P-TEST1",
        "session_type": SessionType.HUMAN_COLLECTION.value,
        "session_label": SessionLabel.HUMAN.value,
        "simulation_type": None,
        "data_origin": "REAL_HUMAN",
        "duration": 10.0,
        "completion_status": "COMPLETED",
    }
    mouse_rows = [
        {
            "session_id": "TG-TEST001",
            "timestamp": float(i * 50),
            "x_position": float(100 + i * 15),
            "y_position": float(100 + (i % 3) * 10),
            "event_type": "click" if i == 11 else "mousemove",
        }
        for i in range(12)
    ]
    kbd_rows = [
        {"session_id": "TG-TEST001", "timestamp": 100.0, "event_type": "keydown"},
        {"session_id": "TG-TEST001", "timestamp": 180.0, "event_type": "keyup", "key_hold_duration": 80.0},
        {"session_id": "TG-TEST001", "timestamp": 320.0, "event_type": "keydown"},
        {"session_id": "TG-TEST001", "timestamp": 410.0, "event_type": "keyup", "key_hold_duration": 90.0},
    ]
    browser_rows = [
        {"session_id": "TG-TEST001", "timestamp": 50.0, "event_type": "task_start", "element_type": "task_view", "sequence_index": 1},
        {"session_id": "TG-TEST001", "timestamp": 500.0, "event_type": "scroll", "element_type": "box", "scroll_distance": 120.0, "scroll_speed": 240.0, "sequence_index": 2},
    ]

    status, warnings = validate_session_quality(session, mouse_rows, kbd_rows, browser_rows)
    assert status == "VALID"
    assert warnings == []

    feats = extract_session_features(session, mouse_rows, kbd_rows, browser_rows)
    assert feats["label"] == "HUMAN"
    assert feats["average_speed"] > 0.0
    assert feats["average_key_hold_duration"] == pytest.approx(85.0)
    assert feats["average_typing_interval"] == pytest.approx(220.0)
    assert feats["mouse_event_count"] == 12
    assert feats["keyboard_event_count"] == 4
    assert feats["browser_event_count"] == 2
