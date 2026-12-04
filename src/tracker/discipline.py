"""Account-wide gross loss cap and completed-lifecycle discipline; durable history input."""
from dataclasses import dataclass


@dataclass
class DisciplineRules:
    daily_percent: float = 2
    boundary_hour: int = 0  # UTC midnight = 08:00 Philippine time.
    cooldown_minutes: int = 30
    maximum_streak: int = 3
    floating: bool = True


def evaluate(now, balance, equity, deals, completed, rules=DisciplineRules()):
    start = int((now-rules.boundary_hour*3600)//86400)*86400+rules.boundary_hour*3600
    day = [d for d in deals if d['time'] >= start]
    reference = balance-sum(d['net'] for d in day)
    debits = sum(max(0,-d['net']) for d in day if d.get('trade',True))
    if rules.floating: debits += max(0,balance-equity)
    streak, last_loss, streak_locked = 0, 0, False
    for life in sorted(completed,key=lambda t:t['close']):
        if life['close'] >= start:
            if life['net'] < 0: last_loss=life['close']
            streak=streak+1 if life['net']<0 else 0
            streak_locked |= streak >= rules.maximum_streak
    return dict(day_start=start, reference=reference, debits=debits, streak=streak,
                cooldown_until=last_loss+rules.cooldown_minutes*60 if last_loss else 0,
                daily_ok=reference>0 and debits<reference*rules.daily_percent/100,
                cooldown_ok=not last_loss or now>=last_loss+rules.cooldown_minutes*60,
                streak_ok=not streak_locked, reset_at=start+86400)
