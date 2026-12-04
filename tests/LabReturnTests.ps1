$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content -LiteralPath (Join-Path $root 'src/ea/LabReplay.mqh') -Raw
$close=$source.Substring($source.IndexOf('bool CloseLabReplay()'),$source.IndexOf('void FlushLabControl()')-$source.IndexOf('bool CloseLabReplay()'))
$controls=$source.Substring($source.IndexOf('void PollLabControls()'),$source.IndexOf('string LabFramePath()')-$source.IndexOf('void PollLabControls()'))
$code=$close+$controls
$code=$code.Replace('(bool)SymbolInfoInteger(symbol,SYMBOL_CUSTOM)','(SymbolInfoInteger(symbol,SYMBOL_CUSTOM)!=0)').Replace('(bool)ChartGetInteger(labChart,CHART_BRING_TO_TOP)','(ChartGetInteger(labChart,CHART_BRING_TO_TOP)!=0)')
$code=[regex]::Replace($code,'string (labels|actions)\[\]','string[] $1')
$code=[regex]::Replace($code,'(?m)^(bool|void) ','static $1 ')
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
public static class LabReturnFixture {
const int SYMBOL_CUSTOM=1,SYMBOL_TRADE_MODE=2,SYMBOL_TRADE_MODE_DISABLED=0,CHART_BRING_TO_TOP=3,OBJPROP_STATE=4;
const int FILE_READ=1,FILE_TXT=2,FILE_ANSI=4,FILE_COMMON=8,FILE_SHARE_READ=16,CP_UTF8=65001,INVALID_HANDLE=-1;
static long labChart,labReturnChart,labRevision=1,selected;
static string labRun,labClosedRun,labPendingControl,labAckStatus,labLeaseValue,sidebarSession="session",labPlayback="playing";
static int labInterval=500,closed,raised,acks;
static ulong labLeaseSeen,clock;
static bool rejectClose,stopPressed,transportFailed;
static string lease;
static Dictionary<long,string> charts=new Dictionary<long,string>();
static string ChartSymbol(long id){return charts.ContainsKey(id)?charts[id]:"";}
static long ChartID(){return 1;}
static long SymbolInfoInteger(string symbol,int prop){return prop==SYMBOL_CUSTOM?(symbol.StartsWith("AGLAB_")?1:0):0;}
static long ChartGetInteger(long id,int prop){return selected==id?1:0;}
static bool ChartClose(long id){if(rejectClose)return false;closed++;charts.Remove(id);return true;}
static bool ChartSetInteger(long id,int prop,bool value){raised++;selected=id;return true;}
static string StringSubstr(string value,int start,int count){return value.Substring(start,count);}
static int StringFind(string value,string part){return value.IndexOf(part,StringComparison.Ordinal);}
static string IntegerToString(long value){return value.ToString();}
static ulong GetTickCount64(){return clock;}
static ulong GetMicrosecondCount(){return clock*1000;}
static int FileOpen(string p,int flags,int delimiter,int encoding){return lease==null?INVALID_HANDLE:1;}
static string FileReadString(int f){return lease;}
static void FileClose(int f){}
static void FlushLabControl(){if(!transportFailed)labPendingControl="";}
static void LabAck(string run,long revision,string status){acks++;}
static void CleanupLabSymbol(string symbol,long closedChart=0){}
static bool ObjectGetInteger(long chart,string name,int property){return stopPressed&&name=="AGReplay_Stop";}
static void ObjectSetInteger(long chart,string name,int property,bool value){stopPressed=false;}
static int MathMin(int a,int b){return Math.Min(a,b);}
static int MathMax(int a,int b){return Math.Max(a,b);}
$code
static void Reset(){charts.Clear();labRun=new string('a',32);charts[1]="EURUSD";charts[2]="AGLAB_"+labRun.Substring(0,20);charts[3]="XAUUSD";labChart=2;labReturnChart=1;selected=2;closed=raised=acks=0;clock=100;labLeaseSeen=100;lease=null;labLeaseValue=labClosedRun=labPendingControl=labAckStatus="";rejectClose=stopPressed=transportFailed=false;}
static void Check(bool value,string message){if(!value)throw new Exception(message);}
public static void Run(){
 Reset();labAckStatus="OK";Check(CloseLabReplay()&&closed==1&&selected==1,"Restore original live chart");Check(charts.Count==2&&labAckStatus=="","Only replay closed; closure acknowledgement refreshed");
 Reset();selected=3;CloseLabReplay();Check(selected==3&&raised==0,"Preserve user-selected other live chart");
 Reset();charts[2]="EURUSD";CloseLabReplay();Check(closed==0&&charts.Count==3,"Never close a changed broker chart");
 Reset();rejectClose=true;Check(!CloseLabReplay()&&labChart==2,"Retain handle on rejected close");rejectClose=false;Check(CloseLabReplay(),"Retry close");
 Reset();stopPressed=true;transportFailed=true;PollLabControls();Check(labChart==0&&selected==1&&labClosedRun==labRun,"Stop closes locally even when transport is blocked");Check(labPendingControl.Contains("\tstop\t"),"Stop command retained for retry");
 Reset();clock=3101;CheckLabLease();Check(labChart==0&&labClosedRun==labRun&&acks==1,"Forced tracker death closes replay and acknowledges");
 Reset();clock=3101;lease=labRun+"\tsession\tnew";CheckLabLease();Check(labChart==2,"Fresh paused lease survives");clock=6102;CheckLabLease();Check(labChart==0,"Unchanged stale lease cannot revive tracker");
 Reset();clock=3101;lease=new string('b',32)+"\tsession\tnew";CheckLabLease();Check(labChart==0,"Other run lease cannot preserve dead replay");
 Reset();clock=3101;lease=labRun+"\tother-session\tnew";CheckLabLease();Check(labChart==0,"Other session lease cannot preserve dead replay");
}
}
"@
[LabReturnFixture]::Run()
Write-Output 'PASS: native source lifecycle tests: direct stop, transport failure, watchdog, stale leases, exact chart ownership, close retry and selection preservation. No MT5 input or broker actions.'
