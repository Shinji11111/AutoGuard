"""Versioned, bounded research rules; never executable Python or live orders."""
import math
from news_hierarchy import obj, enum
from research import FRAME_SECONDS

INDICATORS = ['open', 'high', 'low', 'close', 'volume', 'sma_20', 'ema_20',
              'ema_50', 'rsi_14', 'atr_14', 'close_sma_20_pct', 'close_ema_50_pct']
CONDITION = obj(dict(indicator=enum(INDICATORS), timeframe=enum(list(FRAME_SECONDS)),
                     operator=enum(['>', '>=', '<', '<=', '==', 'crosses_above', 'crosses_below']),
                     value=dict(type='number', minimum=-1e12, maximum=1e12)))


def group(minimum):
    return obj(dict(combine=enum(['AND', 'OR']), conditions=dict(
        type='array', minItems=minimum, maxItems=12, items=CONDITION)))


LEVEL = obj(dict(type=enum(['atr', 'price']), value=dict(type='number', exclusiveMinimum=0,
                maximum=1e12), timeframe=enum(list(FRAME_SECONDS))))
SCHEMA = obj(dict(direction=enum(['long', 'short', 'both']), entry=group(1),
                  exit=obj(dict(stop_loss=LEVEL, take_profit=LEVEL, invalidation=group(0)))))
SCHEMA['$schema'] = 'https://json-schema.org/draft/2020-12/schema'

INSTRUCTION = '''Additionally return a top-level "rules" object alongside all free-text fields.
Use the supplied rules schema exactly; never emit executable code. Entry and invalidation
are {combine: "AND"|"OR", conditions: [{indicator, timeframe, operator, value}]}.
Values are numeric thresholds. Supported indicators: open/high/low/close (prices), volume
(tick volume), sma_20, ema_20, ema_50, rsi_14 (0..100), atr_14 (Wilder),
close_sma_20_pct and close_ema_50_pct (100*(close/average-1)). Crosses compare the
latest two closed candles. Empty invalidation conditions mean no invalidation exit.
Stops/targets are {type: "atr"|"price", value: positive number, timeframe: frame}:
ATR means an ATR(14) multiple fixed at entry; price means an absolute level
(timeframe is ignored for price). direction is long|short|both. For both, the shared
conditions apply to both directions and the signal candle body chooses the side:
bullish long, bearish short, doji skipped. Do not pretend this is separate side logic.
Use only timeframes in the report. Rules are hypothetical research only. If the
strategy cannot be represented faithfully, return rules: null and explain in free text.
These rules cannot authorize or alter manual trading.'''


def validate(value, schema=SCHEMA, path='rules'):
    """Validate the JSON Schema subset used here without a new runtime dependency."""
    kind = schema['type']
    if kind == 'object':
        if not isinstance(value, dict) or set(value) != set(schema['required']):
            raise ValueError(path+': missing or unexpected fields')
        for name, child in schema['properties'].items():
            validate(value[name], child, path+'.'+name)
    elif kind == 'array':
        if not isinstance(value, list) or not schema['minItems'] <= len(value) <= schema['maxItems']:
            raise ValueError(path+': invalid condition count')
        for i, child in enumerate(value):
            validate(child, schema['items'], f'{path}[{i}]')
    elif kind == 'string':
        if not isinstance(value, str) or value not in schema['enum']:
            raise ValueError(path+': unsupported value')
    elif kind == 'number':
        if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
            raise ValueError(path+': expected a finite number')
        if (value < schema.get('minimum', -math.inf) or value > schema.get('maximum', math.inf)
                or value <= schema.get('exclusiveMinimum', -math.inf)):
            raise ValueError(path+': number outside supported range')
    return value
