$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content -LiteralPath (Join-Path $root 'src\ea\Patterns.mqh') -Raw
$shape=$source.Substring($source.IndexOf('bool HeadShouldersShape('),$source.IndexOf('void PatternLine(')-$source.IndexOf('bool HeadShouldersShape('))
$detect=$source.Substring($source.IndexOf('void UpdateHeadShoulders('))
$detect=$detect.Substring(0,$detect.IndexOf('      if(!InpShowZones) continue;'))+"`n      GC.KeepAlive(confirmed); GC.KeepAlive(side); GC.KeepAlive(drawn);`n   }`n}"
$code=$shape+$detect
$code=$code.Replace('drawn[side]=true;','GC.KeepAlive(confirmed); drawn[side]=true;') # Drawing-only state is otherwise unused.
$code=$code.Replace('MqlRates &rates[]','MqlRates[] rates').Replace('PatternSwing swings[];','PatternSwing[] swings=new PatternSwing[0];').Replace('bool drawn[2]={false,false};','bool[] drawn=new[]{false,false};')
$code=$code.Replace('ArraySize(swings)','swings.Length').Replace('ArrayResize(swings,','Array.Resize(ref swings,')
$code=$code.Replace('MathMax(','Math.Max(').Replace('MathMin(','Math.Min(').Replace('MathAbs(','Math.Abs(')
$code=$code.Replace('bool HeadShouldersShape(', 'static bool HeadShouldersShape(').Replace('double PatternNeckline(', 'static double PatternNeckline(').Replace('void UpdateHeadShoulders(', 'static void UpdateHeadShoulders(')
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
public static class ShoulderParity {
public struct MqlRates { public double open,high,low,close; public long time; }
struct PatternSwing { public int bar; public double price; public bool high; }
public struct Zone { public double low,high; public bool support; }
static int InpPivotBars=3;
public static List<Zone> Zones=new List<Zone>();
static void MergePlanZone(double lo,double hi,bool support,bool shoulder,int smc,long time){Zones.Add(new Zone{low=lo,high=hi,support=support});}
$code
public static void Run(MqlRates[] rates,double atr,double width){Zones.Clear();UpdateHeadShoulders(rates,rates.Length,atr,width);}
}
"@
$cases=Get-Content -LiteralPath (Join-Path $root 'build-output\structure-audit-shoulder-fixtures.json') -Raw | ConvertFrom-Json
$historyCases=Get-Content -LiteralPath (Join-Path $root 'build-output\precision-shoulder-history-fixtures.json') -Raw | ConvertFrom-Json
$cases=@($cases)+$historyCases
$checks=0
foreach($case in $cases){
    $rates=New-Object 'ShoulderParity+MqlRates[]' $case.bars.Count
    for($i=0;$i -lt $rates.Length;$i++){
        $b=$case.bars[$rates.Length-1-$i];$r=New-Object 'ShoulderParity+MqlRates'
        $r.open=$b.open;$r.close=$b.close;$r.high=$b.high;$r.low=$b.low;$rates[$i]=$r
    }
    [ShoulderParity]::Run($rates,$case.atr,$case.width)
    if([ShoulderParity]::Zones.Count -ne $case.zones.Count){throw "Shoulder case $checks count mismatch"}
    for($i=0;$i -lt $case.zones.Count;$i++){
        $actual=[ShoulderParity]::Zones[$i];$expected=$case.zones[$i]
        if([Math]::Abs($actual.low-$expected.low) -gt 1e-8 -or [Math]::Abs($actual.high-$expected.high) -gt 1e-8 -or $actual.support -ne $expected.support){throw "Shoulder case $checks zone mismatch"}
    }
    $checks++
}
Write-Output "PASS $checks actual EA / Python shoulder detection cases including boundary and retirement"
