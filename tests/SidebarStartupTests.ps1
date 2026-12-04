$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$ea=Get-Content (Join-Path $root 'src/ea/AutoGuard.mq5') -Raw
$sessions=Get-Content (Join-Path $root 'src/ea/Sessions.mqh') -Raw
function Body([string]$source,[string]$name) {
    $start=$source.IndexOf($name)
    if($start -lt 0){throw ('Missing function '+$name)}
    $start=$source.IndexOf('{',$start);$depth=1;$end=$start+1
    while($depth -gt 0 -and $end -lt $source.Length){if($source[$end] -eq '{'){$depth++};if($source[$end] -eq '}'){$depth--};$end++}
    return $source.Substring($start,$end-$start)
}
function Check($ok,$name){if(!$ok){throw $name};Write-Output ('PASS '+$name)}
$init=Body $ea 'int OnInit()'
Check ($init -notmatch '\b(UpdateZones|iATR|iTime|CopyRates|CopyBuffer)\(') 'Startup does not wait for optional chart history or indicators'
Check ($init.Contains('UpdatePanel();') -and $init.Contains('EventSetMillisecondTimer(100)')) 'Startup publishes presentation and arms the protection timer'
$zones=Body $ea 'void UpdateZones()'
Check ($zones.IndexOf('iATR(') -lt $zones.IndexOf('SERIES_SYNCHRONIZED') -and
    $zones.Contains('if(!synced) requested=MathMin(requested,historyBars-1);')) 'ATR starts preparing before broker synchronization and offline reads stay within local history'
Check ($zones -notmatch '\biTime\(' -and $zones.Contains('InpZoneLookback+confirmationBars') -and
    $zones.Contains('CopyRates(_Symbol,timeframe,1,requested,rates)')) 'Overlay retries use series metadata and preserve the full closed-candle history request'
$timeline=Body $sessions 'void DrawSessionTimeline(datetime utc)'
Check ($timeline.IndexOf('SERIES_SYNCHRONIZED') -lt $timeline.IndexOf('datetime left=iTime')) 'Session timeline does not request time series before chart history is ready'
$deinit=Body $ea 'void OnDeinit(const int reason)'
Check ($deinit.Contains('zoneATRHandle=INVALID_HANDLE;') -and $deinit.Contains('panelHandle=INVALID_HANDLE;') -and $deinit.Contains('zoneSymbol="";')) 'Deinit resets released indicator handles and symbol cache across chart changes'
Check ($zones.Contains('ChartSymbol(0)!=_Symbol || ChartPeriod(0)!=timeframe') -and
    $zones.IndexOf('zoneSymbol!=_Symbol || zoneTimeframe!=timeframe') -lt $zones.IndexOf('iATR(')) 'A chart switch invalidates old zones before preparing the new ATR'
Check ($zones.Contains('synced==zoneHistorySynced') -and $ea.Contains('zonesReady && zoneHistorySynced && zoneATRHandle')) 'Reconnection refreshes cached overlays and cached history does not seed a stop recommendation'
$timer=Body $ea 'void OnTimer()'
Check ($timer.Contains('if(!zonesReady)') -and $timer.Contains('UpdateZones();')) 'The timer retries missing overlays without waiting for broker ticks'
$runProt=Body $ea 'void RunProtection()'
Check ($runProt.IndexOf('if(blockedReason!="")') -lt $runProt.IndexOf('Report("blocked",blockedReason)') -and $runProt.Substring($runProt.IndexOf('if(blockedReason!="")'), $runProt.IndexOf('Report("blocked",blockedReason)') - $runProt.IndexOf('if(blockedReason!="")')).Contains('UpdateZones();')) 'Informational chart overlays still update when trading permissions are blocked'

# Run the EA scan against a controllable local series, including symbol changes
# while MT5 has no broker connection and a return to the already cached symbol.
$scan=$zones.Replace('ENUM_TIMEFRAMES','int').Replace('datetime','long')
$scan=$scan.Replace('&& SeriesInfoInteger(_Symbol,timeframe,SERIES_SYNCHRONIZED);','&& synchronized;')
$scan=$scan.Replace('MqlRates rates[]; ArraySetAsSeries(rates,true);','MqlRates[] rates;').Replace('requested,rates)','requested,out rates)')
$scan=$scan.Replace('double chartATR[];','double[] chartATR;').Replace('rates[0].time,chartATR)','rates[0].time,out chartATR)')
$scan=$scan.Replace('ArrayResize(planZones,0);','planZones.Clear();').Replace('MathIsValidNumber(chartATR[0])','!double.IsNaN(chartATR[0])')
$scan=$scan.Replace('MathMax(', 'Math.Max(').Replace('MathMin(', 'Math.Min(')
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
public static class OverlayReloadFixture
{
    const int INVALID_HANDLE=-1, PERIOD_CURRENT=0, InpATR_Period=14, InpPivotBars=3, InpZoneLookback=2000;
    const int InpSMCInternalBars=5, InpSMCSwingBars=50, InpLiquidityPivotBars=14, SMC_ROLE=1;
    const int TERMINAL_CONNECTED=1, SERIES_LASTBAR_DATE=1, SERIES_BARS_COUNT=2, SYMBOL_TRADE_TICK_SIZE=1;
    const double InpZoneWidthATR=.25, EMPTY_VALUE=double.MaxValue;
    const bool InpUseSmartMoney=true, InpUseLiquiditySwings=true, InpUseReactionZones=true, InpUseRejectionZones=true, InpUseRoleReversal=true, InpUseHeadShoulders=true;
    static string _Symbol="A", chart="A", zoneSymbol="", prefix="AutoGuard_";
    static int _Period=1, period=1, zoneTimeframe, zoneATRHandle=INVALID_HANDLE, zoneHistoryBars, zoneScannedBars, requestedBars;
    static int atrCreates, scans, releases;
    static long zoneBar, zoneScanStart;
    static double zoneClose, planZoneWidth;
    static bool overlayConfigValid=true, zonesReady, zoneHistorySynced, connected, synchronized, atrReady;
    static MqlRates[] history;
    static List<double> planZones=new List<double>();
    struct MqlRates { public long time; public double low, high, close; }
    static string ChartSymbol(int id) { return chart; }
    static int ChartPeriod(int id) { return period; }
    static bool TerminalInfoInteger(int property) { return connected; }
    static long SeriesInfoInteger(string symbol,int tf,int property) { return property==SERIES_LASTBAR_DATE ? 3000 : history.Length+1; }
    static int iATR(string symbol,int tf,int length) { return ++atrCreates; }
    static void IndicatorRelease(int handle) { releases++; }
    static int BarsCalculated(int handle) { return atrReady ? history.Length : 0; }
    static int CopyRates(string symbol,int tf,int start,int count,out MqlRates[] rates)
    {
        Check(start==1 && symbol==chart && tf==period,"Read completed candles from the selected chart");
        scans++;
        requestedBars=count;
        rates=new MqlRates[Math.Min(count,history.Length)];
        Array.Copy(history,rates,rates.Length);
        return rates.Length;
    }
    static int CopyBuffer(int handle,int buffer,long first,long last,out double[] atr)
    {
        Check(first==history[0].time && last==first,"Use ATR from the exact newest completed candle");
        atr=new[]{1.0};
        return 1;
    }
    static double SymbolInfoDouble(string s,int property) { return .01; }
    static void ObjectsDeleteAll(int id,string name) {}
    static void MergePlanZone(double low,double high,bool support,bool shoulder,int smc,long formed)
    { if(support) planZones.Add((low+high)/2); }
    static int RoleReversalBar(MqlRates[] r,int n,int i,int p,double lo,double hi,bool support) { return -1; }
    static void BeginOverlay(string name) {}
    static void EndOverlay() {}
    static void UpdateHeadShoulders(MqlRates[] r,int n,double a,double w) {}
    static void UpdateSmartMoney(MqlRates[] r,int n,double a,double w) {}
    static void UpdateLiquiditySwings(MqlRates[] r,int n) {}
    static void UpdateReactionZones(MqlRates[] r,int n) {}
    static void UpdateRejectionZones(MqlRates[] r,int n) {}
    static void UpdateZones() $scan
    static void SetHistory(double price,int count)
    {
        history=new MqlRates[count];
        for(int i=0;i<count;i++) history[i]=new MqlRates { time=2999-i, low=price-1, high=price+1, close=price };
        if(count>1999) history[1996].low=price-3;
    }
    static void Check(bool ok,string message) { if(!ok) throw new Exception(message); }
    public static void Run()
    {
        SetHistory(100,2070);
        UpdateZones();
        Check(atrCreates==1 && !zonesReady && scans==0,"Prime the local series and wait for ATR before scanning");
        atrReady=true;
        UpdateZones();
        Check(zonesReady && !zoneHistorySynced && zoneScannedBars==2000 && planZones.Contains(97) && zoneClose==100,"Load cached A and retain the intact boundary level while offline");
        chart="B";
        UpdateZones();
        Check(!zonesReady && scans==1,"Reject chart transition events from the old instrument");
        _Symbol="B";
        SetHistory(200,0);
        UpdateZones();
        Check(!zonesReady && planZones.Count==0 && releases==1,"Clear A as soon as B is selected, even if history is empty");
        SetHistory(200,2070);
        UpdateZones();
        Check(zonesReady && planZones.Contains(197) && !planZones.Contains(97),"Load B when history becomes available");
        _Symbol=chart="A";
        SetHistory(100,2070);
        UpdateZones();
        Check(zonesReady && planZones.Contains(97) && !planZones.Contains(197),"Restore cached A when switching back");
        connected=synchronized=true;
        UpdateZones();
        Check(zoneHistorySynced && scans==4 && requestedBars==2050,"Refresh the full history with confirmation context after reconnect, even if the history count and last bar are unchanged");
        _Period=period=5;
        SetHistory(300,2001);
        connected=synchronized=false;
        history[2].close=295;
        UpdateZones();
        Check(zonesReady && requestedBars==2001 && zoneScannedBars==2000 && !planZones.Contains(297),"Reload for the selected timeframe, cap offline reads at available candles and retire a broken boundary level");
        Console.WriteLine("PASS Cached A to B to A, reconnect, timeframe change and boundary level retirement");
    }
}
"@
[OverlayReloadFixture]::Run()
