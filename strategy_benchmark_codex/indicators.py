"""All features at index i end at the preceding bar's close."""
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Features:
    atr: float
    impulse: float
    hour: int


def features(bars, lookback=16, momentum=4):
    values = [None] * len(bars)
    ranges = [0] + [max(b.high - b.low, abs(b.high - a.close), abs(b.low - a.close))
                    for a, b in zip(bars, bars[1:])]
    for i in range(max(lookback, momentum) + 1, len(bars)):
        prev = bars[i-1]
        if bars[i].time != prev.time + 3600:
            continue
        atr = math.fsum(ranges[i-lookback:i]) / lookback
        if atr > 0:
            values[i] = Features(atr, (prev.close-bars[i-1-momentum].close)/atr,
                                 ((prev.time + 3600)//3600) % 24)
    return values
