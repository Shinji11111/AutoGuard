$ErrorActionPreference = 'Stop'
# Execute the actual pure MQL geometry function bodies in C#; no duplicated algorithm.
$root = Split-Path -Parent $PSScriptRoot
$source = Get-Content -LiteralPath (Join-Path $root 'src\ea\Patterns.mqh') -Raw
$shape = [regex]::Match($source, '(?s)bool HeadShouldersShape\((.*?)\)\s*\{(.*?)\n\}').Groups
$neck = [regex]::Match($source, '(?s)double PatternNeckline\((.*?)\)\s*\{(.*?)\n\}').Groups
if (!$shape[2].Success -or !$neck[2].Success) { throw 'Geometry functions missing' }
$body = $shape[2].Value.Replace('MathMax(', 'Math.Max(').Replace('MathMin(', 'Math.Min(').Replace('MathAbs(', 'Math.Abs(')
$code = @"
using System;
public static class PatternGeometryTests {
static bool Shape($($shape[1].Value)) { $body }
static double Neck($($neck[1].Value)) { $($neck[2].Value) }
static void Check(bool pass, string name) { if(!pass) throw new Exception(name); Console.WriteLine("PASS " + name); }
public static void Run() {
Check(Shape(110,100,120,101,111,10,12,10), "balanced H&S accepted");
Check(Shape(-90,-100,-80,-99,-89,10,12,10), "inverse H&S accepted after price reflection");
Check(!Shape(110,100,114,101,111,10,12,10), "head lacks prominence");
Check(!Shape(110,100,130,101,119,10,12,10), "unequal shoulders rejected");
Check(!Shape(110,107,120,108,111,10,12,10), "shallow neckline rejected");
Check(!Shape(110,90,125,102,111,10,12,10), "excessively sloped neckline rejected");
Check(!Shape(110,100,120,101,111,4,13,10), "asymmetric timing rejected");
Check(!Shape(110,100,120,101,111,0,12,10), "zero time span rejected");
Check(!Shape(110,100,120,101,111,10,12,0), "missing ATR rejected");
Check(Shape(110,100,115,100,110,4,12,10), "threshold equality accepted");
Check(Math.Abs(Neck(15,20,100,10,110)-105)<0.000001, "neckline interpolates series indices");
Check(Math.Abs(Neck(0,20,100,10,110)-120)<0.000001, "neckline extrapolates to latest closed bar");
Check(Math.Abs(Neck(0,20,100,10,100)-100)<0.000001, "flat neckline remains flat");
}
}
"@
Add-Type -TypeDefinition $code
[PatternGeometryTests]::Run()
