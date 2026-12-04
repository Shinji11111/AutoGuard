"""Generate independently specified intact/retired multi-pattern parity cases."""
import copy
import json
from pathlib import Path
from test_structure import StructureTests

flat = lambda n,p: [dict(open=p,close=p,high=p+1,low=p-1) for _ in range(n)]
bars = (flat(40,95.) + StructureTests.pattern() + flat(40,75.) +
        [{k:v-20 for k,v in c.items()} for c in StructureTests.pattern()] + flat(1850,80.))
bars[110].update(open=70.,close=70.,high=71.,low=69.)
cases = []
for inverse in (False, True):
    candles = copy.deepcopy(bars)
    if inverse:
        candles = [dict(open=200-c['open'],close=200-c['close'],high=200-c['low'],low=200-c['high']) for c in candles]
    edges = [200-x if inverse else x for x in (90.,91.,110.,111.)]
    cases.append(dict(bars=copy.deepcopy(candles), atr=10., width=.25,
                      zones=[dict(low=x-.25,high=x+.25,support=inverse) for x in edges]))
    price = 88. if inverse else 112.
    candles[-1].update(open=price,close=price,high=price+1,low=price-1)
    cases.append(dict(bars=candles,atr=10.,width=.25,zones=[]))
target = Path(__file__).resolve().parents[1]/'build-output'/'precision-shoulder-history-fixtures.json'
target.write_text(json.dumps(cases), encoding='utf-8')
