$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$ea=Get-Content (Join-Path $root 'src/ea/AutoGuard.mq5') -Raw
$a=$ea.IndexOf('bool LockNativeTradeLines()');$b=$ea.IndexOf('int OnInit()',$a)
$method=$ea.Substring($a,$b-$a).Replace('bool LockNativeTradeLines()','static bool LockNativeTradeLines()')
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
public static class TradeLineLockFixture {
const int CHART_DRAG_TRADE_LEVELS=1;
static List<bool> charts=new List<bool>{true,false,true};
static int writes,redraws;static long fail=-1,ignored=-1;
static long ChartFirst(){return charts.Count==0?-1:0;}
static long ChartNext(long chart){return chart+1<charts.Count?chart+1:-1;}
static bool ChartGetInteger(long chart,int property){return charts[(int)chart];}
static bool ChartSetInteger(long chart,int property,bool value){writes++;if(chart==fail)return false;if(chart!=ignored)charts[(int)chart]=value;return true;}
static void ChartRedraw(long chart){redraws++;}
$method
static void Check(bool b,string s){if(!b)throw new Exception(s);Console.WriteLine("PASS "+s);}
public static void Run(){
Check(LockNativeTradeLines()&&charts.TrueForAll(v=>!v)&&writes==2&&redraws==2,"All terminal charts locked; already locked charts untouched");
Check(LockNativeTradeLines()&&writes==2,"Repeated ticks do not rewrite locked charts");
charts.Add(true);Check(LockNativeTradeLines()&&!charts[3],"New chart locked on next protection pass");
charts[0]=true;Check(LockNativeTradeLines()&&!charts[0],"Re-enabled native dragging is locked again");
charts[1]=true;fail=1;Check(!LockNativeTradeLines(),"Setter failure is reported");
fail=-1;ignored=1;Check(!LockNativeTradeLines(),"Synchronous read catches setting not applied");
ignored=-1;Check(LockNativeTradeLines()&&!charts[1],"Lock retries after failure");
}
}
"@
[TradeLineLockFixture]::Run()
$run=$ea.Substring($ea.IndexOf('void RunProtection()'),$ea.IndexOf('#include "Sidebar.mqh"')-$ea.IndexOf('void RunProtection()'))
if($run.IndexOf('LockNativeTradeLines()') -gt $run.IndexOf('lastRun>0') -or $run.IndexOf('LockNativeTradeLines()') -gt $run.IndexOf('InpDemoOnly')){throw 'Lock must run before throttle and permission gates'}
if($ea -notmatch 'int OnInit\(\)\s*\{[\s\S]{0,400}?if\(!LockNativeTradeLines\(\)\)'){throw 'Initialization must attempt the chart lock'}
if($ea -notmatch 'CHARTEVENT_CHART_CHANGE\) \{ LockNativeTradeLines\(\)'){throw 'Chart changes must reapply lock'}
$review=Get-Content (Join-Path $root 'src/ea/ManualConfirm.mqh') -Raw
if($review -notmatch 'OBJPROP_SELECTABLE,i==1' -or $ea -notmatch 'Review_Level1" && confirmPending'){throw 'Pre-entry SL review must remain editable only while pending'}
if($ea -match 'CHART_SHOW_TRADE_LEVELS,false|CHART_DRAG_TRADE_LEVELS,true'){throw 'Do not hide trade levels or unlock dragging'}
Write-Output 'PASS lock runs before execution gates; pre-entry SL object stays editable; broker levels stay visible'

