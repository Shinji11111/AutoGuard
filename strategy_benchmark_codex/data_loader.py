"""Split the supplied EURUSD H1 JSON export without computing any returns."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
POINT = 0.00001


class Bar(NamedTuple):
    time: int
    open: int
    high: int
    low: int
    close: int
    spread: int


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path, payload):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, allow_nan=False)
        stream.write("\n")


def prepare(source):
    payload = json.loads(source.read_bytes().decode("utf-8-sig"))
    meta = payload["meta"]
    contract = meta["broker"]
    if (meta["symbol"], meta["timeframe"], meta["spread_units"]) != ("EURUSD", "H1", "points"):
        raise ValueError("Expected EURUSD H1 with spread in points")
    if contract["point"] != POINT or contract["tick_size"] != POINT or contract["currency"] != "USD":
        raise ValueError("Unsupported quote or account currency")
    supported = dict(tick_value=1.0, volume_min=0.01, volume_max=20, volume_step=0.01,
                     margin_per_lot=1091.61)
    if any(contract[k] != v for k,v in supported.items()):
        raise ValueError("Contract differs from the supplied benchmark snapshot")
    raw = sorted(payload["bars"], key=lambda r: r["time"])
    bars = []
    for r in raw:
        if r["time"] + 3600 > meta["saved_at"]:
            continue
        prices = [round(r[key] / POINT) for key in ("open", "high", "low", "close")]
        b = Bar(int(r["time"]), *prices, math.ceil(r["spread"]))
        if (b.time % 3600 or (bars and b.time <= bars[-1].time) or b.spread < 0
                or not 0 < b.low <= min(b.open, b.close) <= max(b.open, b.close) <= b.high):
            raise ValueError("Invalid timestamp, OHLC, or spread")
        bars.append(b)
    n = len(bars)
    if n < 100 or bars[-1].time - bars[0].time < 365 * 3 * 86400:
        raise ValueError("Expected at least three years of closed bars")
    DATA.mkdir(exist_ok=False)
    partitions = {}
    for name, rows in (("train", bars[:3*n//5]), ("validation", bars[3*n//5:4*n//5]),
                       ("holdout", bars[4*n//5:])):
        path = DATA / (name + ".csv")
        with path.open("x", newline="", encoding="ascii") as stream:
            writer = csv.writer(stream)
            writer.writerow(Bar._fields)
            writer.writerows(rows)
        partitions[name] = dict(count=len(rows), first=rows[0].time, last=rows[-1].time,
                                sha256=digest(path))
    save_json(DATA / "manifest.json", dict(source_sha256=digest(source), rows_in=len(raw),
              omitted=len(raw)-n, partitions=partitions, broker={k: contract[k] for k in
              ("tick_value","tick_size","point","volume_min","volume_max","volume_step","margin_per_lot")}))


def _load(name):
    path = DATA / (name + ".csv")
    manifest = json.loads((DATA / "manifest.json").read_text())
    if digest(path) != manifest["partitions"][name]["sha256"]:
        raise ValueError("Partition fingerprint changed")
    with path.open(newline="", encoding="ascii") as stream:
        rows = csv.reader(stream)
        next(rows)
        return [Bar(*map(int, row)) for row in rows]


def development(name):
    if name not in ("train", "validation"):
        raise ValueError("Development loader only accepts train or validation")
    return _load(name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    prepare(parser.parse_args().source)
