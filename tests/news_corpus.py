"""Hand-labelled headlines in the style of the nine AutoGuard feeds.

Labels are the conventional *immediate* market reading for a LONG position in each
instrument (+1 favourable, -1 unfavourable). Anything absent is 0 = no tradable signal
(irrelevant, hypothetical, scheduled-only or genuinely ambiguous). The labels were written
from market logic, not from any rule engine. This is a small indicative sample, NOT a
substitute for outcome calibration against real price moves.
"""
EURUSD, USDJPY, XAUUSD, USOIL, US500, AUDUSD, AAPL = 'EURUSD', 'USDJPY', 'XAUUSD', 'USOIL', 'US500', 'AUDUSD', 'AAPL'

def usd(e, equities=None):
    """A USD-driven story reads the same way across every dollar-sensitive instrument."""
    out = {EURUSD: e, AUDUSD: e, USDJPY: -e, XAUUSD: e}
    if equities: out[US500] = equities
    return out


# (source, title, summary, {instrument: label})
CORPUS = [
    # --- FX / dollar -----------------------------------------------------------------
    ('FXStreet', 'EUR/USD climbs toward 1.1800 as US Dollar weakens after soft jobs data', '',
     {EURUSD: 1, USDJPY: -1, XAUUSD: 1, AUDUSD: 1}),
    ('FXStreet', 'US Dollar Index slips to two-week low as Treasury yields drop', '',
     {EURUSD: 1, USDJPY: -1, XAUUSD: 1, AUDUSD: 1}),
    ('FXStreet', 'Gold falls as stronger dollar weighs on bullion', '',
     {XAUUSD: -1, EURUSD: -1, USDJPY: 1, AUDUSD: -1}),
    ('FXStreet', 'Yen weakens past 150 per dollar as BoJ stays patient', '',
     {USDJPY: 1}),
    ('FXStreet', 'Australian dollar slumps as China data disappoints', '',
     {AUDUSD: -1}),
    ('FXStreet', 'Euro slides to three-month low against the dollar', '',
     {EURUSD: -1, USDJPY: 0}),
    ('FXStreet', 'EUR/USD holds gains above 1.1700 ahead of US NFP', '', {EURUSD: 1}),
    ('FXStreet', 'EUR/USD Forecast: Euro consolidates ahead of US data', '', {}),
    ('FXStreet', 'Japan intervention fears grow as yen slides', '', {}),
    # --- Central banks ---------------------------------------------------------------
    ('Federal Reserve', 'Fed holds rates steady, signals fewer cuts this year', '',
     usd(-1, -1)),
    ('CNBC Economy', 'Powell says Fed is in no hurry to cut rates', '',
     usd(-1, -1)),
    ('CNBC Economy', "Fed's Waller backs rate cut in September as labor market cools", '',
     usd(1, 1)),
    ('ECB', 'ECB leaves rates unchanged, Lagarde keeps door open to further easing', '',
     {EURUSD: -1}),
    ('CNBC Economy', "ECB's Schnabel says the rate-cutting cycle is over", '',
     {EURUSD: 1}),
    ('CNBC Economy', 'Bank of Japan holds rates, Ueda signals more hikes ahead', '',
     {USDJPY: -1}),
    ('Reuters-like', 'RBA holds cash rate, flags persistent inflation risks', '',
     {AUDUSD: 1}),
    ('Federal Reserve', 'Federal Reserve issues FOMC statement', '', {}),
    ('ECB', 'ECB publishes account of the monetary policy meeting', '', {}),
    ('CNBC Economy', "Fed's Powell to speak on Thursday", '', {}),
    # --- Data surprises --------------------------------------------------------------
    ('CNBC Economy', 'US CPI rises 3.1% year over year, above forecasts', '',
     {EURUSD: -1, USDJPY: 1, XAUUSD: -1, US500: -1, AUDUSD: -1}),
    ('FXStreet', 'US nonfarm payrolls add 250,000 jobs, well above the 180,000 expected', '',
     {EURUSD: -1, USDJPY: 1, XAUUSD: -1, AUDUSD: -1}),
    ('CNBC Economy', 'US jobless claims rise to 260,000, highest since 2021', '',
     usd(1)),
    ('CNBC Economy', 'US retail sales miss expectations, fall 0.3% in September', '',
     usd(1)),
    ('FXStreet', 'Eurozone inflation comes in hotter than expected at 2.6%', '',
     {EURUSD: 1}),
    ('BBC Business', 'UK house prices rise 0.4% in September', '', {}),
    ('CNBC Economy', 'US consumer confidence rebounds more than expected', '',
     usd(-1)),
    # --- Risk sentiment / geopolitics ------------------------------------------------
    ('CNBC Markets', 'Stocks tumble as tariff fears return', '',
     {US500: -1, XAUUSD: 1, USDJPY: -1, AUDUSD: -1}),
    ('CNBC Markets', 'Dow jumps 500 points as Fed rate-cut bets build', '',
     dict(usd(1), **{US500: 1})),
    ('CNBC Markets', 'Wall Street closes higher as Nvidia leads tech rally', '',
     {US500: 1}),
    ('CNBC Markets', 'S&P 500 falls 1.5% as bond yields surge', '',
     {US500: -1}),
    ('BBC Business', 'Trump threatens new tariffs on European goods', '',
     {EURUSD: -1, US500: -1}),
    ('OilPrice', 'Middle East tensions flare, oil climbs', '',
     {USOIL: 1, XAUUSD: 1}),
    ('FXStreet', 'Gold price rallies above $3,900 on safe-haven demand', '',
     {XAUUSD: 1}),
    # --- Energy ----------------------------------------------------------------------
    ('OilPrice', 'Oil jumps 3% after OPEC+ agrees deeper output cuts', '', {USOIL: 1}),
    ('OilPrice', 'Crude falls as US inventories rise more than expected', '', {USOIL: -1}),
    ('EIA Energy', 'U.S. crude oil inventories fell by 4.2 million barrels last week', '', {USOIL: 1}),
    ('OilPrice', 'Brent slides as demand worries mount over China slowdown', '', {USOIL: -1}),
    ('OilPrice', 'Iran and US reach deal, oil prices plunge', '', {USOIL: -1}),
    ('OilPrice', 'Russia sanctions tightened, crude supply fears grow', '', {USOIL: 1}),
    ('OilPrice', 'Crude oil may rise if OPEC extends cuts', '', {}),
    ('OilPrice', 'Oil prices expected to rise next week, analysts say', '', {}),
    # --- Companies -------------------------------------------------------------------
    ('CNBC Investing', 'Apple raises quarterly outlook on strong iPhone demand', '', {AAPL: 1}),
    ('CNBC Investing', 'Apple shares slip after analyst downgrade', '', {AAPL: -1}),
    ('CNBC Investing', 'Apple misses profit estimates as China sales fall', '', {AAPL: -1}),
    # --- Noise -----------------------------------------------------------------------
    ('CNBC Investing', 'How to build a retirement portfolio in a volatile market', '', {}),
    ('CNBC Investing', 'Will gold hit $4,000? Analysts weigh in', '', {}),
    ('BBC Business', 'Eurozone economy faces weak outlook, IMF says', '', {}),
]

INSTRUMENTS = {
    EURUSD: dict(name='EURUSD', base='EUR', quote='USD', description='Euro vs US Dollar', path='Forex\\Majors'),
    USDJPY: dict(name='USDJPY', base='USD', quote='JPY', description='US Dollar vs Japanese Yen', path='Forex\\Majors'),
    AUDUSD: dict(name='AUDUSD', base='AUD', quote='USD', description='Australian Dollar vs US Dollar', path='Forex\\Majors'),
    XAUUSD: dict(name='XAUUSD', base='XAU', quote='USD', description='Gold vs US Dollar', path='Metals'),
    USOIL: dict(name='USOIL', base='', quote='USD', description='US Crude Oil', path='Commodities\\Energy'),
    US500: dict(name='US500', base='', quote='USD', description='S&P 500 Index', path='Indices'),
    AAPL: dict(name='AAPL', base='', quote='USD', description='Apple Inc', path='Stocks\\US'),
}
