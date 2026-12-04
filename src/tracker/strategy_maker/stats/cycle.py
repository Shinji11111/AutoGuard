from collections import defaultdict
from datetime import datetime, timezone
from statistics import fmean


def session(hour):
    names = [name for name,start,end in [('Asia',0,9),('London',8,17),('New York',13,22)] if start<=hour<end]
    return ' / '.join(names) or 'Outside core hours'


def readings(s):
    def grouped(field):
        groups = defaultdict(list)
        for bar,r in zip(s.bars[1:],s.returns):
            dt = datetime.fromtimestamp(bar['time'],timezone.utc)
            key = {'weekday':dt.strftime('%a'),'hour':str(dt.hour),'session':session(dt.hour)}[field]
            groups[key].append(r)
        return {k:dict(bars=len(v),mean_log_return=fmean(v)) for k,v in sorted(groups.items())},0
    for field in ('weekday','hour','session'):
        yield 'UTC '+field+' returns',2,lambda field=field:grouped(field)
    def seasonality():
        years = defaultdict(set)
        months = defaultdict(list)
        for bar,r in zip(s.bars[1:],s.returns):
            dt = datetime.fromtimestamp(bar['time'],timezone.utc)
            years[dt.month].add(dt.year)
            months[dt.month].append(r)
        if len(years)!=12 or min(map(len,years.values()))<3:
            raise ValueError('Requires all 12 months in at least three separate years.')
        return {str(k):dict(years=len(years[k]),bars=len(v),mean_bar_log_return=fmean(v))
                for k,v in sorted(months.items())},0
    yield 'UTC calendar-month seasonality',2,seasonality
