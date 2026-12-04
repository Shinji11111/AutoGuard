"""Fit hour and directional rule on IS, refine exits on validation, and seal the experiment."""
import itertools
import json
from dataclasses import asdict, replace
from statistics import fmean

from backtest_engine import Costs, metrics, simulate
from data_loader import ROOT, development, digest, save_json
from indicators import features
from strategy import Rule

ART = ROOT / "results"
FROZEN_FILES = ("data_loader.py", "indicators.py", "strategy.py", "backtest_engine.py",
                "develop.py", "validate_oos.py", "data/manifest.json", "SessionBenchmark.mq5",
                "results/development.json", "results/BenchmarkRules.mqh", "PROTOCOL.md")


def discover(bars):
    feat = features(bars)
    candidates = []
    for hour, mode in itertools.product(range(1, 15), ("fade", "follow")):
        rule = Rule(hour, mode, threshold=1.5, stop_atr=2, reward=2, hold=6)
        run = simulate(bars, rule, feat=feat)
        thirds = [[], [], []]
        for trade in run.trades:
            span = bars[-1].time - bars[0].time + 1
            fold = 3*(trade["time"]-bars[0].time)//span
            thirds[fold].append(trade["r"])
        if min(map(len, thirds)) < 25:
            continue
        means = list(map(fmean, thirds))
        score = (min(means) + fmean(means))/2
        candidates.append(dict(hour=hour, mode=mode, score=score, thirds=means))
    ranked = sorted(candidates, key=lambda x: -x["score"])
    return Rule(ranked[0]["hour"], ranked[0]["mode"], threshold=1.5, stop_atr=2, reward=2, hold=6), ranked


def refine(bars, base):
    feat = features(bars)
    trials = []
    for stop, reward, hold in itertools.product((1.75, 2, 2.25), (1.75, 2, 2.25), (5, 6, 7)):
        rule = replace(base, stop_atr=stop, reward=reward, hold=hold)
        m = metrics(simulate(bars, rule, feat=feat))
        trials.append((rule, m))
    # Rank neighborhoods to discourage choosing an isolated maximum.
    def score(item):
        r, m = item
        nearby = [v["expectancy"] for s, v in trials if
                  abs(s.stop_atr-r.stop_atr)/0.25 + abs(s.reward-r.reward)/0.25 + abs(s.hold-r.hold) <= 1]
        return (m["dd_pct"] < 8 and m["daily_loss_pct"] < 4 and m["trades"] >= 30,
                fmean(nearby), m["expectancy"])
    selected = max(trials, key=score)[0]
    return selected, [dict(rule=asdict(r), metrics=m, neighborhood=score((r,m))[1]) for r,m in trials]


def sensitivity(bars, rule):
    fields = ["hour", "atr_bars", "stop_atr", "reward", "hold", "risk"]
    if rule.mode in ("fade", "follow"):
        fields.extend(["impulse_bars", "threshold"])
    cases = {}
    for factor in (0.85, 1.15):
        changes = {}
        for field in fields:
            old = getattr(rule, field)
            value = old*factor
            if field in ("hour", "atr_bars", "impulse_bars", "hold"):
                value = max(1, round(value))
            changes[field] = value
            variant = replace(rule, **{field: value})
            cases[f"{field} x {factor}"] = dict(value=value, metrics=metrics(simulate(bars, variant)))
        cases[f"joint x {factor}"] = dict(value=changes, metrics=metrics(simulate(bars, replace(rule, **changes))))
    cases["cost stress"] = dict(value="double floor, commission, and slippage",
                                metrics=metrics(simulate(bars, rule, cost=Costs(floor=12, slip=4, commission=14))))
    return cases


def fit():
    if (ART/"frozen.json").exists():
        raise SystemExit("Experiment already frozen")
    train, valid = development("train"), development("validation")
    base, ranked = discover(train)
    rule, trials = refine(valid, base)
    sensitivities = sensitivity(valid, rule)
    first = simulate(train, rule)
    second = simulate(valid, rule, initial=first.final)
    ART.mkdir(exist_ok=True)
    pending = ART/"development.pending.json"
    save_json(pending, dict(rule=asdict(rule), training_candidates=ranked,
              validation_candidates=trials, sensitivity=sensitivities, training=metrics(first),
              validation=metrics(second), holdout_initial=second.final))
    pending.replace(ART/"development.json")
    params = dict(Hour=rule.hour, Mode=["long","short","fade","follow"].index(rule.mode),
                  AtrBars=rule.atr_bars, ImpulseBars=rule.impulse_bars, Threshold=rule.threshold,
                  StopATR=rule.stop_atr, Reward=rule.reward, Hold=rule.hold, Risk=rule.risk)
    with (ART/"BenchmarkRules.mqh").open("w") as stream:
        for name, value in params.items():
            stream.write(f"const {'int' if isinstance(value,int) else 'double'} Bench{name}={value};\n")
    print(json.dumps(dict(rule=asdict(rule), training=metrics(first), validation=metrics(second)), indent=2))


def freeze():
    dev = json.loads((ART/"development.json").read_text())
    ea = (ROOT/"SessionBenchmark.mq5").read_text()
    if any(line not in ea.splitlines() for line in (ART/"BenchmarkRules.mqh").read_text().splitlines()):
        raise ValueError("EA defaults differ from selected parameters")
    save_json(ART/"frozen.json", dict(rule=dev["rule"], iterations=1000, seed=20261130,
              files={f:digest(ROOT/f) for f in FROZEN_FILES}))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["fit","freeze"])
    stage = parser.parse_args().stage
    fit() if stage == "fit" else freeze()
