$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$source = Get-Content -LiteralPath (Join-Path $root 'src\ea\LiquiditySwings.mqh') -Raw
$source = $source.Substring(0,$source.IndexOf('void UpdateLiquiditySwings'))
$source = [regex]::Replace($source,'(?m)^#define (\w+) (\d+)','const int $1 = $2;')
$source = $source.Replace('struct LiquiditySwing','public struct LiquiditySwing')
$source = [regex]::Replace($source,'(double|bool|int) (low|high|support|formedBar|touches|volume);','public $1 $2;')
$source = $source.Replace('const MqlRates &rates[]','MqlRates[] rates').Replace('LiquiditySwing &zones[]','ref LiquiditySwing[] zones')
$source = $source.Replace('ArraySize(zones)','zones.Length').Replace('ArrayResize(zones,','Array.Resize(ref zones,')
$source = $source.Replace('MathMin(','Math.Min(').Replace('MathMax(','Math.Max(').Replace('void LiquidityBuild(', 'static void LiquidityBuild(')
$code = @"
using System;
public static class LiquidityParity {
public struct MqlRates { public double open,high,low,close; public long tick_volume; }
$source
public static LiquiditySwing[] Run(MqlRates[] rates,int length,bool fullRange,bool volumeFilter,double threshold) {
LiquiditySwing[] zones=new LiquiditySwing[0];
LiquidityBuild(rates,rates.Length,length,fullRange,volumeFilter,threshold,true,true,ref zones);
return zones;
}
}
"@
Add-Type -TypeDefinition $code
$cases = Get-Content -LiteralPath (Join-Path $root 'build-output\swings-parity-fixtures.json') -Raw | ConvertFrom-Json
$checks=0
foreach ($case in $cases) {
    $rates = New-Object 'LiquidityParity+MqlRates[]' $case.bars.Count
    for ($i=0;$i -lt $rates.Length;$i++) {
        $b=$case.bars[$rates.Length-1-$i]
        $r=New-Object 'LiquidityParity+MqlRates'
        $r.open=$b.open; $r.high=$b.high; $r.low=$b.low; $r.close=$b.close; $r.tick_volume=$b.tick_volume; $rates[$i]=$r
    }
    $s=$case.settings
    $actual = [LiquidityParity]::Run($rates,$s.length,$s.full_range,$s.volume_filter,$s.threshold)
    if ($actual.Length -ne $case.zones.Count) { throw "Case $checks count mismatch" }
    for($i=0;$i -lt $actual.Length;$i++) {
        foreach($property in $case.zones[$i].PSObject.Properties) {
            $a=$actual[$i].($property.Name); $e=$property.Value
            if($property.Name -in @('low','high','volume')) { if([Math]::Abs([double]$a-[double]$e) -gt 0.00000001) { throw "Case $checks float mismatch" } }
            elseif($a -ne $e) { throw "Case $checks $($property.Name) mismatch" }
        }
    }
    $checks++
}
Write-Output "PASS $checks actual MQL / Python liquidity swing parity cases"
