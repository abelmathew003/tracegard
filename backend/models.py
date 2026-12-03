"""Domain constants, enums, and table metadata for TraceGuard."""

from enum import Enum
from typing import Dict, List


class SessionType(str, Enum):
    HUMAN_COLLECTION = "HUMAN_COLLECTION"
    AUTOMATED_BOT = "AUTOMATED_BOT"


class SessionLabel(str, Enum):
    HUMAN = "HUMAN"
    BOT = "BOT"


class DataOrigin(str, Enum):
    REAL_HUMAN = "REAL_HUMAN"
    SCRIPTED_BOT = "SCRIPTED_BOT"
    SYNTHETIC = "SYNTHETIC"


class CompletionStatus(str, Enum):
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    INCOMPLETE = "INCOMPLETE"
    WITHDRAWN = "WITHDRAWN"


class QualityStatus(str, Enum):
    PENDING = "PENDING"
    VALID = "VALID"
    LOW_QUALITY = "LOW_QUALITY"
    INVALID = "INVALID"


class BotSimulationType(str, Enum):
    STRAIGHT_LINE = "straight_line"
    BEZIER_CURVE = "bezier_curve"
    RANDOM_JITTER = "random_jitter"
    CONSTANT_SPEED = "constant_speed"
    AUTOMATED_CLICKING = "automated_clicking"
    REPLAY_BASED = "replay_based"
    AUTOMATED_KEYBOARD = "automated_keyboard"


BOT_SIMULATION_DESCRIPTIONS: Dict[str, str] = {
    BotSimulationType.STRAIGHT_LINE.value: "Linear point-to-point interpolation with zero organic curvature.",
    BotSimulationType.BEZIER_CURVE.value: "Parametric cubic Bezier trajectory mimicking smooth curved paths.",
    BotSimulationType.RANDOM_JITTER.value: "Linear path perturbed with uniform synthetic micro-jitter noise.",
    BotSimulationType.CONSTANT_SPEED.value: "Uniform-step velocity bot maintaining near-zero speed variance.",
    BotSimulationType.AUTOMATED_CLICKING.value: "High-precision fixed-cadence target clicking automation.",
    BotSimulationType.REPLAY_BASED.value: "Deterministic replay of pre-recorded coordinate trajectories.",
    BotSimulationType.AUTOMATED_KEYBOARD.value: "Fixed-hold and fixed-interval automated typing timing bot.",
}

PRACTICE_TEXT_PROMPTS: List[str] = [
    "Network telemetry confirms all encrypted channels remain stable across nodes.",
    "Behavioural biometrics evaluate timing cadence without inspecting typed words.",
    "Adaptive anomaly filters inspect velocity curves and micro pause patterns.",
    "Security researchers validate datasets using reproducible session identifiers.",
]

DATASET_VERSION = "1.0.0"
