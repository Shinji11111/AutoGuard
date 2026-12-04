$ErrorActionPreference='Stop'
$code=Get-Content (Join-Path $PSScriptRoot '../src/ea/SpreadProfile.mqh') -Raw
$code=$code.Replace('bool SpreadAllowed(', 'static bool SpreadAllowed(').Replace('string &reason','ref string reason')
$code=$code.Replace('string rows[];','string[] rows=null;').Replace('string v[];','string[] v=null;').Replace(',rows)',',ref rows)').Replace(',v)',',ref v)')
Add-Type -TypeDefinition @"
using System;
public static class SpreadFixture {
static string InpSpreadProfiles="",_Symbol="XAUUSD";const int ACCOUNT_SERVER=1;
static double InpMaxSpreadPoints=50,InpMaxSpreadStopPercent=20;
static string AccountInfoString(int k){return "Demo";}
static int StringSplit(string s,char c,ref string[] v){v=s.Split(c);return v.Length;}
static double StringToDouble(string s){double v;return double.TryParse(s,out v)?v:0;}
static string DoubleToString(double v,int digits){return v.ToString();}
static bool MathIsValidNumber(double v){return !double.IsNaN(v)&&!double.IsInfinity(v);}
$code
static void Check(bool ok,string label){if(!ok)throw new Exception(label);Console.WriteLine("PASS "+label);}
public static void Run(){string reason="";
Check(SpreadAllowed(50,20,ref reason)&&reason.Contains("default"),"Default spread boundary included");
Check(!SpreadAllowed(50.000001,20,ref reason),"Default boundary exceeded blocks");
InpSpreadProfiles="Demo|XAUUSD|70|10";
Check(SpreadAllowed(70,10,ref reason)&&reason.Contains("override"),"Exact server symbol override included");
Check(!SpreadAllowed(70,10.000001,ref reason),"Stop percentage boundary enforced independently");
_Symbol="EURUSD";Check(!SpreadAllowed(70,10,ref reason),"Unmatched symbol retains default");
_Symbol="XAUUSD";InpSpreadProfiles="Other|XAUUSD|70|10";Check(!SpreadAllowed(70,10,ref reason),"Another broker cannot supply override");
InpSpreadProfiles="Demo|XAUUSD|70|10;Demo|XAUUSD|80|20";Check(!SpreadAllowed(1,1,ref reason),"Duplicate overrides fail closed");
InpSpreadProfiles="Demo|XAUUSD|NaN|10";Check(!SpreadAllowed(1,1,ref reason),"Invalid profile fails closed");
}}
"@
[SpreadFixture]::Run()
