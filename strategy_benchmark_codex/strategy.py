"""Candidate rules and frozen strategy representation."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    hour: int
    mode: str
    atr_bars: int = 16
    impulse_bars: int = 4
    threshold: float = 0.35
    stop_atr: float = 1.5
    reward: float = 1.5
    hold: int = 4
    risk: float = 0.0025


def direction(rule, f):
    if f is None or f.hour != rule.hour:
        return 0
    if rule.mode in ("long", "short"):
        return 1 if rule.mode == "long" else -1
    if abs(f.impulse) < rule.threshold or f.impulse == 0:
        return 0
    sign = 1 if f.impulse > 0 else -1
    return sign if rule.mode == "follow" else -sign
