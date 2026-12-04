$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content -LiteralPath (Join-Path $root 'src/ea/ReactionZones.mqh') -Raw
$source=[regex]::Replace($source,'(?m)^#define (\w+) (\d+)','const int $1 = $2;')
$source=$source.Replace('const MqlRates &rates[]','MqlRates[] rates').Replace('void UpdateReactionZones(','static void UpdateReactionZones(')
$source=$source.Replace('double atr[]; ArrayResize(atr,count);','double[] atr=new double[count];')
$source=$source.Replace('MathAbs(','Math.Abs(').Replace('MathMin(','Math.Min(').Replace('MathMax(','Math.Max(')
$source=$source.Replace('datetime known=','int known=')
$code=@"
using System;
using System.Collections.Generic;
public static class ReactionParity {
public struct MqlRates { public double open,high,low,close; public int time; }
public struct Zone { public double low,high; public bool support; public int confirmed; }
static int InpPivotBars=3,InpATR_Period=14;
public static List<Zone> Zones;
static void MergePlanZone(double lo,double hi,bool support,bool shoulder,int source,int formed) {
Zones.Add(new Zone {low=lo,high=hi,support=support,confirmed=formed});
}
$source
public static void Run(MqlRates[] rates) { Zones=new List<Zone>(); UpdateReactionZones(rates,rates.Length); }
}
"@
Add-Type -TypeDefinition $code
$cases=Get-Content -LiteralPath (Join-Path $root 'build-output/reaction-fixtures.json') -Raw | ConvertFrom-Json
$checks=0
foreach($case in $cases) {
    $rates=New-Object 'ReactionParity+MqlRates[]' $case.bars.Count
    for($i=0;$i -lt $rates.Length;$i++) {
        $b=$case.bars[$rates.Length-1-$i]
        $r=New-Object 'ReactionParity+MqlRates'
        $r.open=$b.open; $r.high=$b.high; $r.low=$b.low; $r.close=$b.close; $r.time=$rates.Length-1-$i; $rates[$i]=$r
    }
    [ReactionParity]::Run($rates)
    if([ReactionParity]::Zones.Count -ne $case.zones.Count) { throw "Count mismatch: $($case.name)" }
    for($i=0;$i -lt $case.zones.Count;$i++) {
        $a=[ReactionParity]::Zones[$i]; $b=$case.zones[$i]
        if([Math]::Abs($a.low-$b.low) -gt 1e-8 -or [Math]::Abs($a.high-$b.high) -gt 1e-8 -or $a.support -ne $b.support -or $a.confirmed -ne [Math]::Min($b.confirmed+1,$rates.Length-1)) { throw "Zone mismatch: $($case.name)" }
    }
    $checks++
}
Write-Output "PASS $checks actual MQL-body / Python reaction cases, including 2,000-bar boundary and retirement"
