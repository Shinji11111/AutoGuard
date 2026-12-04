"""One-shot frozen strategy evaluation, conditional random entries and order shuffles."""
import csv
import json
import math
import random
from collections import defaultdict
from datetime import datetime, timezone
from statistics import median

from backtest_engine import metrics, simulate, stitch
from data_loader import ROOT, _load, development, digest, save_json
from develop import ART, FROZEN_FILES
from indicators import features
from strategy import Rule


def quantile(values, q):
    a = sorted(values)
    x = (len(a)-1)*q
    return a[math.floor(x)] + (x % 1)*(a[math.ceil(x)]-a[math.floor(x)])


def shuffle_dd(fractions):
    peak = equity = 1.0
    drawdown = 0.0
    for f in fractions:
        equity *= 1+f
        peak = max(peak, equity)
        drawdown = max(drawdown, 1-equity/peak)
    return 100*drawdown


def holm(pvals):
    adjusted = {}
    bound = 0.0
    for i, (k, p) in enumerate(sorted(pvals.items(), key=lambda item: item[1])):
        bound = max(bound, min(1, (len(pvals)-i)*p))
        adjusted[k] = bound
    return adjusted


def monte_carlo(bars, rule, observed, iterations, seed):
    feat = features(bars, rule.atr_bars, rule.impulse_bars)
    observed_metrics = metrics(observed)
    slots = defaultdict(list)
    for i, f in enumerate(feat[:-1]):
        if f is not None and 1 <= f.hour <= 14:
            slots[bars[i].time//86400].append(i)
    dates = [t["time"]//86400 for t in observed.trades]
    if len(dates) != len(set(dates)):
        raise ValueError("Matched-day null requires at most one entry per date")
    sides = [t["side"] for t in observed.trades]
    fractions = [t["fraction"] for t in observed.trades]
    order_rng, entry_rng = random.Random(seed), random.Random(seed+1)
    keys = ("sharpe","pf","expectancy")
    nulls = {k:[] for k in keys}
    draws, counts = [], []
    for _ in range(iterations):
        order_rng.shuffle(fractions)
        draws.append(shuffle_dd(fractions))
        entry_rng.shuffle(sides)
        schedule = {entry_rng.choice(slots[d]):s for d,s in zip(dates, sides)}
        trial = metrics(simulate(bars, rule, initial=observed.initial, signals=schedule, feat=feat))
        counts.append(trial["trades"])
        for key in keys:
            # Undefined null statistics count against the strategy.
            nulls[key].append(trial[key])
    pvals = {k:(1+sum(v is None or observed_metrics[k] is None or v >= observed_metrics[k]
                       for v in vals))/(1+iterations) for k,vals in nulls.items()}
    finite = {k:[v for v in vs if v is not None] for k,vs in nulls.items()}
    return dict(iterations=iterations, seed=seed, p_raw=pvals, p_holm=holm(pvals),
                random_entries_min_max=[min(counts),max(counts)],
                baseline={k:dict(median=median(vs) if vs else None,
                                 p95=quantile(vs,0.95) if vs else None) for k,vs in finite.items()},
                shuffled_dd_pct=dict(median=median(draws), p95=quantile(draws,0.95),
                                     worst=max(draws), fraction_ge_8=sum(d>=8 for d in draws)/iterations),
                actual_closed_dd_pct=shuffle_dd([t["fraction"] for t in observed.trades]))


def validate():
    if (ART/"holdout_consumed.json").exists():
        raise SystemExit("Holdout already consumed")
    frozen_path = ART/"frozen.json"
    frozen = json.loads(frozen_path.read_text())
    if set(frozen["files"]) != set(FROZEN_FILES) or any(
            digest(ROOT/f) != expected for f,expected in frozen["files"].items()):
        raise SystemExit("Frozen experiment changed")
    rule = Rule(**frozen["rule"])
    dev = json.loads((ART/"development.json").read_text())
    train = simulate(development("train"), rule)
    valid = simulate(development("validation"), rule, initial=train.final)
    if valid.final != dev["holdout_initial"]:
        raise SystemExit("Development replay mismatch")
    # Exclusive creation consumes this experiment before the holdout loader is called.
    save_json(ART/"holdout_consumed.json", dict(freeze_sha256=digest(frozen_path),
              utc=datetime.now(timezone.utc).isoformat()))
    holdout = _load("holdout")
    oos = simulate(holdout, rule, initial=valid.final)
    runs = dict(train=train, validation=valid, holdout=oos)
    breakdown = {k:metrics(v) for k,v in runs.items()}
    full = metrics(stitch(list(runs.values())))
    with (ART/"trades.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["segment", *train.trades[0]])
        writer.writeheader()
        for name,run in runs.items():
            for t in run.trades:
                writer.writerow(dict(segment=name, **t))
    mc = monte_carlo(holdout, rule, oos, frozen["iterations"], frozen["seed"])
    m = breakdown["holdout"]
    sensitivity = dev["sensitivity"]
    checks = dict(sample=full["trades"]>=150 and m["trades"]>=30,
                  drawdown=full["dd_pct"]<8 and full["daily_loss_pct"]<4,
                  positive_oos=m["expectancy"]>0 and m["net_pct"]>0 and (m["pf"] or 0)>1,
                  statistical=all(p<0.05 for p in mc["p_holm"].values()),
                  stable_validation=breakdown["validation"]["expectancy"]>0 and
                  all(v["metrics"]["expectancy"]>0 for k,v in sensitivity.items() if k!="cost stress"))
    save_json(ART/"benchmark.json", dict(segments=breakdown, combined=full, monte_carlo=mc,
              checks=checks, passed=all(checks.values())))
    print(json.dumps(dict(combined=full, oos=m, checks=checks), indent=2))


if __name__ == "__main__":
    validate()
