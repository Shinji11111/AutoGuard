$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content -LiteralPath (Join-Path $root 'src/ea/RejectionZones.mqh') -Raw
$source=[regex]::Replace($source,'(?m)^#define (\w+) (\d+)','const int $1 = $2;')
$source=$source.Replace('const MqlRates &rates[]','MqlRates[] rates').Replace('void UpdateRejectionZones(','static void UpdateRejectionZones(')
$source=$source.Replace('double atr[]; ArrayResize(atr,count);','double[] atr=new double[count];')
$source=$source.Replace('MathAbs(','Math.Abs(').Replace('MathMin(','Math.Min(').Replace('MathMax(','Math.Max(')
$source=$source.Replace('datetime known=','int known=')
$ea=Get-Content (Join-Path $root 'src/ea/AutoGuard.mq5') -Raw
$begin=$ea.IndexOf('void MergePlanZone(')
$merge=$ea.Substring($begin,$ea.IndexOf('#include "Patterns.mqh"',$begin)-$begin)
$merge=$merge.Replace('void MergePlanZone(','static void MergeSharedPlanZone(').Replace('datetime','int')
$merge=$merge.Replace('ArraySize(planZones)','planZones.Length').Replace('ArrayResize(planZones,','Array.Resize(ref planZones,').Replace('MathMin(','Math.Min(').Replace('MathMax(','Math.Max(')
$risk=Get-Content (Join-Path $root 'src/ea/RiskModel.mqh') -Raw
$begin=$risk.IndexOf('double PriceOnTick(')
$price=$risk.Substring($begin,$risk.IndexOf('bool FixedTarget(',$begin)-$begin)
$begin=$risk.IndexOf('bool RecommendedStop(')
$recommend=$price+$risk.Substring($begin,$risk.IndexOf('bool RiskVolume(',$begin)-$begin)
$recommend=$recommend.Replace('double PriceOnTick(','static double PriceOnTick(').Replace('bool RecommendedStop(','static bool RecommendedStop(')
$recommend=$recommend.Replace('double &recommended','ref double recommended').Replace('string &reason','ref string reason')
$recommend=$recommend.Replace('ArraySize(planZones)','planZones.Length').Replace('MathAbs(','Math.Abs(').Replace('MathMax(','Math.Max(').Replace('MathFloor(','Math.Floor(').Replace('MathCeil(','Math.Ceiling(')
$code=@"
using System;
using System.Collections.Generic;
public static class RejectionParity {
public struct MqlRates { public double open,high,low,close; public int time; }
public struct Zone { public double low,high; public bool support; public int confirmed; }
struct PlanZone { public double low,high; public bool support,shoulder; public int smc,liquidityTouches,formed; public double liquidityVolume; }
static PlanZone[] planZones;
const int _Digits=2;
static bool MathIsValidNumber(double x) { return !double.IsNaN(x)&&!double.IsInfinity(x); }
static double NormalizeDouble(double x,int digits) { return Math.Round(x,digits); }
$merge
$recommend
static int InpZoneLookback=2000,InpATR_Period=14;
public static List<Zone> Zones;
static void MergePlanZone(double lo,double hi,bool support,bool shoulder,int source,int formed) {
Zones.Add(new Zone {low=lo,high=hi,support=support,confirmed=formed});
MergeSharedPlanZone(lo,hi,support,shoulder,source,formed);
}
$source
public static void Run(MqlRates[] rates) { Zones=new List<Zone>(); planZones=new PlanZone[0]; UpdateRejectionZones(rates,rates.Length); }
public static void CheckRecommendation(bool buy) {
double sl=0; string reason="";
if(!RecommendedStop(buy,buy?100.1:100,2,.01,.1,ref sl,ref reason) || Math.Abs(sl-(buy?96:104.1))>1e-8)
    throw new Exception("Detected band did not reach actual half-ATR recommendation");
if(planZones.Length!=1 || (planZones[0].smc & SMC_REJECTION)==0)
    throw new Exception("Merged overlay lost rejection provenance");
}
}
"@
Add-Type -TypeDefinition $code
$cases=Get-Content -LiteralPath (Join-Path $root 'build-output/rejection-fixtures.json') -Raw | ConvertFrom-Json
$checks=0
foreach($case in $cases) {
    $rates=New-Object 'RejectionParity+MqlRates[]' $case.bars.Count
    for($i=0;$i -lt $rates.Length;$i++) {
        $b=$case.bars[$rates.Length-1-$i]
        $r=New-Object 'RejectionParity+MqlRates'
        $r.open=$b.open; $r.high=$b.high; $r.low=$b.low; $r.close=$b.close; $r.time=$rates.Length-1-$i; $rates[$i]=$r
    }
    [RejectionParity]::Run($rates)
    if($case.name -match '-(intact|boundary)$') { [RejectionParity]::CheckRecommendation($case.name.StartsWith('False')) }
    if([RejectionParity]::Zones.Count -ne $case.zones.Count) { throw "Count mismatch: $($case.name)" }
    for($i=0;$i -lt $case.zones.Count;$i++) {
        $a=[RejectionParity]::Zones[$i]; $b=$case.zones[$i]
        if([Math]::Abs($a.low-$b.low) -gt 1e-8 -or [Math]::Abs($a.high-$b.high) -gt 1e-8 -or $a.support -ne $b.support -or $a.confirmed -ne [Math]::Min($b.confirmed+1,$rates.Length-1)) { throw "Zone mismatch: $($case.name)" }
    }
    $checks++
}
Write-Output "PASS $checks actual MQL-body / Python rejection cases, including 2,000-bar boundary and retirement"

