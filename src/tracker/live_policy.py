"""Read-only policy from a fresh identity-matched EA report; never infer missing settings."""
import math
import time
from pathlib import Path
from live_rules import SPEC


def read(mt5, account, now=None):
    now=time.time() if now is None else now
    terminal=mt5.terminal_info()
    if not terminal or not getattr(terminal,'data_path',None):
        raise ValueError('EA policy unavailable: connect the matching AutoGuard session')
    path=Path(terminal.data_path)/'MQL5/Files/AutoGuard-status.ini'
    try:
        age=now-path.stat().st_mtime
        rows=dict(line.split('=',1) for line in path.read_text(encoding='utf-8-sig').splitlines() if '=' in line)
        if not 0<=age<=10 or rows.get('Login')!=str(account.login) or rows.get('Server')!=account.server or rows.get('Session','')=='':
            raise ValueError('EA policy stale or account/session mismatch')
        if rows.get('Protocol')!=SPEC['protocol_version'] or rows.get('Rules')!=SPEC['rules_version']:
            raise ValueError('EA policy version mismatch; install matching package')
        if Path(rows.get('DataPath','')).resolve()!=Path(terminal.data_path).resolve():
            raise ValueError('EA policy belongs to another terminal')
        fields={key:float(rows[key]) for key in ('ExecutionAllowancePerLot','MaxSpreadPoints','MaxSpreadStopPercent','FirstWinNet','RuleDayUTC')}
        if not all(math.isfinite(v) and v>=0 for v in fields.values()):raise ValueError('Invalid EA policy')
        if fields['RuleDayUTC']!=int(now//86400)*86400:raise ValueError('EA daily rules not refreshed for this UTC day')
        return dict(fields,SpreadProfiles=rows.get('SpreadProfiles',''),Symbol=rows.get('Symbol',''),
                    CommissionPerLot=float(rows.get('CommissionPerLot',-1)),CommissionBasis=rows.get('CommissionBasis',''))
    except (OSError,KeyError,UnicodeError) as exc:
        raise ValueError('Fresh EA policy unavailable; open the current AutoGuard EA before estimating') from exc


def spread(policy,server,symbol):
    points,percent=policy['MaxSpreadPoints'],policy['MaxSpreadStopPercent'];basis='default';matched=False
    for raw in policy.get('SpreadProfiles','').split(';'):
        if not raw:continue
        fields=raw.split('|')
        if len(fields)!=4:raise ValueError('Invalid spread profile')
        if fields[:2]!=[server,symbol]:continue
        if matched:raise ValueError('Duplicate spread profile')
        matched=True;points,percent=map(float,fields[2:]);basis='broker/symbol override'
    if not all(math.isfinite(v) and v>0 for v in (points,percent)):raise ValueError('Invalid spread profile')
    return points,percent,basis
