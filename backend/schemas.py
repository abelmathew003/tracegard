"""Pydantic request and response schemas with strict privacy and input validation."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from models import BotSimulationType, CompletionStatus, DataOrigin, SessionLabel, SessionType


class ConsentSessionCreate(BaseModel):
    participant_id: str = Field(..., min_length=4, max_length=64)
    session_type: SessionType = SessionType.HUMAN_COLLECTION
    simulation_type: Optional[BotSimulationType] = None
    consent_given: bool = False
    age_confirmed: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_session_rules(self) -> "ConsentSessionCreate":
        if self.session_type == SessionType.HUMAN_COLLECTION:
            if not self.consent_given or not self.age_confirmed:
                raise ValueError(
                    "Informed consent and 18+ age confirmation are required before data collection."
                )
            if self.simulation_type is not None:
                raise ValueError("Human collection sessions cannot specify a bot simulation_type.")
        elif self.session_type == SessionType.AUTOMATED_BOT:
            if self.simulation_type is None:
                raise ValueError("Automated bot sessions must specify a simulation_type.")
        return self


class MouseEventIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    task_id: Optional[str] = Field(default=None, max_length=64)
    timestamp: float = Field(..., ge=0.0)
    time_diff: Optional[float] = Field(default=0.0, ge=0.0)
    x_position: float = Field(..., ge=-500.0, le=20000.0)
    y_position: float = Field(..., ge=-500.0, le=20000.0)
    event_type: Literal["mousemove", "mousedown", "mouseup", "click", "wheel"]
    movement_distance: Optional[float] = Field(default=0.0, ge=0.0)
    speed: Optional[float] = Field(default=0.0, ge=0.0)
    acceleration: Optional[float] = 0.0
    jerk: Optional[float] = 0.0
    direction: Optional[float] = 0.0
    curvature: Optional[float] = Field(default=0.0, ge=0.0)
    click_interval: Optional[float] = Field(default=None, ge=0.0)
    scroll_delta_y: Optional[float] = 0.0


class KeyboardEventIn(BaseModel):
    """Privacy-preserving keyboard timing event. Rejects any actual key or text field."""

    model_config = ConfigDict(extra="forbid")

    task_id: Optional[str] = Field(default=None, max_length=64)
    timestamp: float = Field(..., ge=0.0)
    event_type: Literal["keydown", "keyup"]
    key_hold_duration: Optional[float] = Field(default=None, ge=0.0, le=60000.0)
    key_interval: Optional[float] = Field(default=None, ge=0.0, le=120000.0)
    pause_duration: Optional[float] = Field(default=None, ge=0.0, le=120000.0)


class BrowserEventIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    task_id: Optional[str] = Field(default=None, max_length=64)
    timestamp: float = Field(..., ge=0.0)
    event_type: Literal[
        "button_click",
        "navigation",
        "scroll",
        "form_interaction",
        "task_start",
        "task_complete",
    ]
    element_type: str = Field(..., min_length=1, max_length=64)
    scroll_distance: Optional[float] = Field(default=0.0, ge=0.0)
    scroll_speed: Optional[float] = Field(default=0.0, ge=0.0)
    click_interval: Optional[float] = Field(default=None, ge=0.0)
    interaction_duration: Optional[float] = Field(default=0.0, ge=0.0)
    sequence_index: Optional[int] = Field(default=0, ge=0)

    @field_validator("element_type")
    @classmethod
    def sanitize_element_type(cls, v: str) -> str:
        # Ensure no URLs or personal paths are ever stored in element_type
        cleaned = v.strip()[:64]
        if "http://" in cleaned.lower() or "https://" in cleaned.lower():
            return "sanitized_element"
        return cleaned


class EventBatchIn(BaseModel):
    mouse_events: List[MouseEventIn] = Field(default_factory=list)
    keyboard_events: List[KeyboardEventIn] = Field(default_factory=list)
    browser_events: List[BrowserEventIn] = Field(default_factory=list)


class SessionCompleteIn(BaseModel):
    duration: Optional[float] = Field(default=None, ge=0.0)
    completion_status: CompletionStatus = CompletionStatus.COMPLETED
    metadata: Dict[str, Any] = Field(default_factory=dict)


class AdminLoginIn(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class BotSimulationRequest(BaseModel):
    simulation_type: BotSimulationType
    count: int = Field(default=1, ge=1, le=10)
    frontend_url: Optional[str] = None
