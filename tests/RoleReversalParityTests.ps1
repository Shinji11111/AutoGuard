$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content -LiteralPath (Join-Path $root 'src/ea/RoleReversal.mqh') -Raw
$source=[regex]::Replace($source,'(?m)^#define (\w+) (\d+)','const int $1 = $2;')
$source=$source.Replace('const MqlRates &rates[]','MqlRates[] rates').Replace('int RoleReversalBar(','static int RoleReversalBar(')
$code=@"
using System;
public static class RoleParity {
public struct MqlRates { public double open,high,low,close; }
$source
public static int Run(MqlRates[] bars,int pivotBar,int pivot,double low,double high,bool support) {
return RoleReversalBar(bars,bars.Length,pivotBar,pivot,low,high,support);
}
}
"@
Add-Type -TypeDefinition $code
$cases=Get-Content -LiteralPath (Join-Path $root 'build-output/role-reversal-fixtures.json') -Raw | ConvertFrom-Json
$checks=0
foreach($case in $cases) {
    $rates=New-Object 'RoleParity+MqlRates[]' $case.bars.Count
    for($i=0;$i -lt $rates.Length;$i++) {
        $b=$case.bars[$rates.Length-1-$i]
        $r=New-Object 'RoleParity+MqlRates'
        $r.open=$b.open; $r.high=$b.high; $r.low=$b.low; $r.close=$b.close; $rates[$i]=$r
    }
    $actual=[RoleParity]::Run($rates,($rates.Length-1-$case.pivot_bar),$case.pivot,$case.low,$case.high,$case.was_support)
    $expected=if($null -eq $case.expected) {-1} else {$rates.Length-1-$case.expected}
    if($actual -ne $expected) { throw "Case $checks MQL/Python confirmation mismatch: $actual vs $expected" }
    $checks++
}
Write-Output "PASS $checks actual MQL/Python role reversal parity cases"
