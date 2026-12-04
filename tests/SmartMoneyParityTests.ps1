$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$source = Get-Content -LiteralPath (Join-Path $root 'src\ea\SmartMoney.mqh') -Raw
# Execute actual MQL detection bodies under C#, only translating array syntax.
$source = $source.Substring(0,$source.IndexOf('void UpdateSmartMoney'))
$source = [regex]::Replace($source,'(?m)^#define (\w+) (\d+)','const int $1 = $2;')
$source = $source.Replace('struct SMCZone','public struct SMCZone').Replace('struct SMCBreak','public struct SMCBreak')
$source = [regex]::Replace($source,'(double|bool|int) (low|high|support|source|formedBar|pivot|bar|level|bullish|change|tier);','public $1 $2;')
$source = $source.Replace('const MqlRates &rates[]','MqlRates[] rates').Replace('SMCZone &zones[]','ref SMCZone[] zones').Replace('SMCBreak &breaks[]','ref SMCBreak[] breaks')
$source = $source.Replace('int highPivot[2],lowPivot[2],bias[2]; bool highCrossed[2],lowCrossed[2];','int[] highPivot=new int[2],lowPivot=new int[2],bias=new int[2]; bool[] highCrossed=new bool[2],lowCrossed=new bool[2];')
$source = $source.Replace('ArraySize(zones)','zones.Length').Replace('ArraySize(breaks)','breaks.Length')
$source = $source.Replace('ArrayResize(zones,','Array.Resize(ref zones,').Replace('ArrayResize(breaks,','Array.Resize(ref breaks,')
$source = $source.Replace('SMCAdd(zones,','SMCAdd(ref zones,').Replace('MathAbs(','Math.Abs(').Replace('MathMin(','Math.Min(').Replace('MathMax(','Math.Max(')
$source = $source.Replace('void SMCAdd(', 'static void SMCAdd(').Replace('void SMCBuild(', 'static void SMCBuild(')
$code = @"
using System;
public static class SmartMoneyParity {
public struct MqlRates { public double open,high,low,close; }
$source
public static SMCZone[] Zones; public static SMCBreak[] Breaks;
public static void Run(MqlRates[] rates,double atr,double width,int internalBars,int swingBars,double equalATR,double gapATR,bool ob,bool eq,bool gaps,bool close) {
Zones=new SMCZone[0]; Breaks=new SMCBreak[0];
SMCBuild(rates,rates.Length,atr,width,internalBars,swingBars,equalATR,gapATR,ob,eq,gaps,close,ref Zones,ref Breaks);
}
}
"@
Add-Type -TypeDefinition $code
$cases = Get-Content -LiteralPath (Join-Path $root 'build-output\smc-parity-fixtures.json') -Raw | ConvertFrom-Json
$checks=0
foreach ($case in $cases) {
    $rates = New-Object 'SmartMoneyParity+MqlRates[]' $case.bars.Count
    for ($i=0;$i -lt $rates.Length;$i++) {
        $b=$case.bars[$rates.Length-1-$i]
        $r=New-Object 'SmartMoneyParity+MqlRates'
        $r.open=$b.open; $r.high=$b.high; $r.low=$b.low; $r.close=$b.close; $rates[$i]=$r
    }
    $s=$case.settings
    [SmartMoneyParity]::Run($rates,$case.atr,$case.width,$s.internal,$s.swing,$s.equal_atr,$s.gap_atr,$s.order_blocks,$s.equal_levels,$s.gaps,$s.close_mitigation)
    foreach ($pair in @(@([SmartMoneyParity]::Zones,$case.zones),@([SmartMoneyParity]::Breaks,$case.breaks))) {
        if ($pair[0].Length -ne $pair[1].Count) { throw "Case $checks count mismatch" }
        for($i=0;$i -lt $pair[0].Length;$i++) {
            foreach($property in $pair[1][$i].PSObject.Properties) {
                $actual=$pair[0][$i].($property.Name); $expected=$property.Value
                if($property.Name -in @('low','high','level')) { if([Math]::Abs([double]$actual-[double]$expected) -gt 0.00000001) { throw "Case $checks float mismatch" } }
                elseif($actual -ne $expected) { throw "Case $checks $($property.Name) mismatch" }
            }
        }
    }
    $checks++
}
Write-Output "PASS $checks actual MQL / Python detection parity cases"
