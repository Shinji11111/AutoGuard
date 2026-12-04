$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content -LiteralPath (Join-Path $root 'src/ea/LabReplay.mqh') -Raw
$code=$source.Substring($source.IndexOf('bool IsLabDisplay('),$source.IndexOf('bool CloseLabReplay()')-$source.IndexOf('bool IsLabDisplay('))
$code=$code.Replace('(bool)SymbolInfoInteger(symbol,SYMBOL_CUSTOM)','(SymbolInfoInteger(symbol,SYMBOL_CUSTOM)!=0)').Replace('(bool)ChartGetInteger(chart,CHART_BRING_TO_TOP)','(ChartGetInteger(chart,CHART_BRING_TO_TOP)!=0)')
$code=$code.Replace('static ulong last=0;','').Replace('const string ','string ').Replace('string owner[];','string[] owner=new string[0];').Replace("'\t',owner)","'\t',out owner)")
$code=[regex]::Replace($code,'ArrayResize\((labObserved\w+),','Array.Resize(ref $1,')
$code=[regex]::Replace($code,'(?m)^(bool|void) ','static $1 ')
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Linq;
public static class LabStartupFixture {
const int SYMBOL_CUSTOM=1,SYMBOL_TRADE_MODE=2,SYMBOL_TRADE_MODE_DISABLED=0,CHART_BRING_TO_TOP=3,OBJPROP_TEXT=4;
const int FILE_READ=1,FILE_TXT=2,FILE_ANSI=4,FILE_COMMON=8,FILE_SHARE_READ=16,CP_UTF8=65001,INVALID_HANDLE=-1;
static long labChart,selected;
static long[] labObservedCharts=new long[0];
static string[] labObservedLeases=new string[0];
static ulong[] labObservedAt=new ulong[0];
static ulong clock,last;
static bool rejectClose;
static int closed,raised;
static string lease,owner;
static string run=new string('a',32);
static Dictionary<long,string> charts=new Dictionary<long,string>();
static HashSet<string> broker=new HashSet<string>();
static string ChartSymbol(long id){return charts.ContainsKey(id)?charts[id]:"";}
static long ChartFirst(){return charts.Keys.OrderBy(x=>x).FirstOrDefault();}
static long ChartNext(long id){return charts.Keys.Where(x=>x>id).OrderBy(x=>x).DefaultIfEmpty(-1).First();}
static long ChartID(){return 1;}
static long SymbolInfoInteger(string s,int p){return p==SYMBOL_CUSTOM?(broker.Contains(s)?0:1):0;}
static long ChartGetInteger(long id,int prop){return selected==id?1:0;}
static bool ChartClose(long id){if(rejectClose)return false;closed++;charts.Remove(id);return true;}
static bool ChartSetInteger(long id,int prop,bool value){raised++;selected=id;return true;}
static string StringSubstr(string value,int start,int count){return value.Length>=start+count?value.Substring(start,count):value.Substring(start);}
static int StringFind(string value,string part){return value.IndexOf(part,StringComparison.Ordinal);}
static int StringLen(string s){return s.Length;}
static ushort StringGetCharacter(string s,int i){return s[i];}
static long StringToInteger(string s){long n;long.TryParse(s,out n);return n;}
static string IntegerToString(long n){return n.ToString();}
static ulong GetTickCount64(){return clock;}
static int ArraySize<T>(T[] a){return a.Length;}
static string ObjectGetString(long id,string name,int prop){return owner;}
static int StringSplit(string s,char sep,out string[] parts){parts=s.Split(sep);return parts.Length;}
static int FileOpen(string p,int flags,int delimiter,int encoding){return lease==null?INVALID_HANDLE:1;}
static string FileReadString(int f){return lease;}
static void FileClose(int f){}
static void SymbolSelect(string symbol,bool select){}
static void CustomSymbolDelete(string symbol){}
$code
static void Reset(){charts.Clear();broker.Clear();charts[1]="EURUSD";charts[2]="AGLAB_"+run.Substring(0,20);charts[3]="XAUUSD";broker.Add("EURUSD");broker.Add("XAUUSD");labChart=0;selected=2;closed=raised=0;clock=100;last=0;lease=null;owner="";rejectClose=false;labObservedCharts=new long[0];labObservedLeases=new string[0];labObservedAt=new ulong[0];}
static void Check(bool v,string m){if(!v)throw new Exception(m);}
static void Sweep(){RecoverOrphanLabCharts();clock+=5500;RecoverOrphanLabCharts();}
public static void Run(){
 Reset();Sweep();Check(closed==1&&selected==1&&charts.Count==2,"Saved legacy orphan returns to broker chart");
 Reset();selected=3;Sweep();Check(closed==1&&selected==3&&raised==0,"Do not switch user's selected broker chart");
 Reset();labChart=2;Sweep();Check(closed==0,"Current replay is handled by its own lifecycle");
 Reset();broker.Add(charts[2]);Sweep();Check(closed==0,"Never close broker symbol using reserved-looking name");
 Reset();charts[2]="AGLAB_user_notes";Sweep();Check(closed==0,"Only exact generated names qualify");
 Reset();owner=run+"\t1\tsession\t3";lease=run+"\tsession\tone";RecoverOrphanLabCharts();clock+=5500;lease=run+"\tsession\ttwo";RecoverOrphanLabCharts();Check(closed==0,"Other live EA lease preserves running replay");clock+=5500;RecoverOrphanLabCharts();Check(closed==1&&selected==3,"Stale saved lease eventually restores saved return chart");
 Reset();owner=run+"\t1\tsession\t3";lease=run+"\tother-session\tone";Sweep();Check(closed==1,"Mismatched lease cannot preserve orphan");
 Reset();rejectClose=true;Sweep();Check(closed==0,"Rejected close retained for retry");rejectClose=false;clock+=1000;RecoverOrphanLabCharts();Check(closed==1,"Retry failed chart cleanup");
}
}
"@
[LabStartupFixture]::Run()
'PASS: saved replay restart recovery, legacy orphan, healthy owner lease, wrong lease, failed-close retry, broker chart protection and selected-chart preservation.'
