$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content -LiteralPath (Join-Path $root 'src\ea\Sidebar.mqh') -Raw
$code=$source.Substring($source.IndexOf('void PollSidebarCommands()')).Replace('void PollSidebarCommands()', 'static void PollSidebarCommands()')
$code=$code.Replace('string found;','string found="";').Replace(',found,FILE_COMMON)',',ref found,FILE_COMMON)').Replace('FileFindNext(search,found)','FileFindNext(search,ref found)')
$code=$code.Replace('string fields[];','string[] fields=null;').Replace("StringSplit(instrument,'|',fields)","StringSplit(instrument,'|',ref fields)").Replace('ENUM_TIMEFRAMES ','int ')
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
public static class SidebarBridgeFixture {
const string AUTOGUARD_PROTOCOL_VERSION="2",AUTOGUARD_RULES_VERSION="2026-10-23.1";
static bool InpDockSidebar=true; const int FILE_COMMON=1,FILE_READ=2,FILE_TXT=4,FILE_ANSI=8,CP_UTF8=65001,INVALID_HANDLE=-1;
static string sidebarSession="session-A",sidebarReviewKey="review-A",sidebarDraftKey="draft-A",prefix="AutoGuard_";
static bool confirmPending=true,deleted,confirmBuy=true;
static int reviews,confirms,cancels,switches,line,index;
static string _Symbol="XAUUSD",panelMessage=""; const int SYMBOL_SELECT=1,_Period=60,CHART_BRING_TO_TOP=100;
const int PERIOD_M1=1,PERIOD_M5=5,PERIOD_M15=15,PERIOD_M30=30,PERIOD_H1=60,PERIOD_H4=240,PERIOD_D1=1440,PERIOD_W1=10080,PERIOD_MN1=43200;
static string switchedSymbol=""; static int switchedPeriod=0; static bool broughtToTop=false;
static bool SymbolSelect(string symbol,bool select){return symbol=="EURUSD"||symbol=="XAUUSD"||symbol=="GBPUSD";}
static bool ChartSetInteger(long chart,int prop,bool val){if(prop==CHART_BRING_TO_TOP&&val)broughtToTop=true;return true;}
const int SYMBOL_TRADE_TICK_SIZE=2;
static double SymbolInfoDouble(string symbol,int property){return .01;}
static bool PriceIsOnTick(double price,double tick){return price==Math.Round(Math.Floor(price/tick+.5)*tick,2);}
static double confirmLots=1; static double MathMin(double a,double b){return Math.Min(a,b);} static double manualBuySL=0,manualSellSL=0,manualRiskPercent=1;
static void SaveManualRiskPercent(double r){}
static int StringSplit(string value,char sep,ref string[] fields){fields=value.Split(sep);return fields.Length;}
static double StringToDouble(string value){return double.Parse(value,System.Globalization.CultureInfo.InvariantCulture);}
static bool MathIsValidNumber(double value){return !double.IsNaN(value)&&!double.IsInfinity(value);}
static bool FileIsEnding(int f){return line>=requests[index].Length;}
static bool SymbolInfoInteger(string symbol,int property){return symbol=="EURUSD"||symbol=="XAUUSD";}
static bool ChartSetSymbolPeriod(long chart,string symbol,int period){if(chart!=0)throw new Exception("Wrong chart");switchedSymbol=symbol;switchedPeriod=period;switches++;return true;}
static List<string[]> requests=new List<string[]>();
static long ChartID(){return 42;} static long GetTickCount64(){return 10000;}
static string IntegerToString(long v){return v.ToString();} static long StringToInteger(string v){long n;return long.TryParse(v,out n)?n:0;}
static long FileFindFirst(string mask,ref string name,int flags){index=0;name="cmd-42-0.txt";return requests.Count>0?1:-1;}
static bool FileFindNext(long search,ref string name){index++;name="cmd-42-"+index+".txt";return index<requests.Count;}
static void FileFindClose(long search){}
static int FileOpen(string path,int flags,int delim,int cp){line=0;deleted=false;return 1;}
static string FileReadString(int f){return requests[index][line++];}
static void FileClose(int f){} static bool FileDelete(string path,int flags){deleted=true;return true;}
static void ReviewEntry(bool buy,bool recommend=false){if(!deleted)throw new Exception("Request not consumed first");reviews++;confirmPending=true;sidebarReviewKey="new-review";}
static void CancelEntryConfirmation(){cancels++;confirmPending=false;} static void ClearBlockedEntry(){} static void UpdatePanel(){}
static bool HandleEntryConfirmation(string name,double acknowledgedLots=0){if(!deleted)throw new Exception("Request not consumed first");if(MathIsValidNumber(acknowledgedLots)&&acknowledgedLots>0&&acknowledgedLots<confirmLots)confirmLots=acknowledgedLots;confirms++;confirmPending=false;return true;}
$code
static void Check(bool value,string name){if(!value)throw new Exception(name);Console.WriteLine("PASS "+name);}
static void Reset(){requests.Clear();reviews=confirms=cancels=switches=0;confirmPending=true;sidebarReviewKey="review-A";switchedSymbol="";switchedPeriod=0;broughtToTop=false;}
static void Add(string action,string session="session-A",string review="review-A",string stamp="10000",string symbol="0.25",string protocol="2",string rules="2026-10-23.1"){requests.Add(new[]{action,session,review,stamp,symbol,protocol,rules});}
public static void Run(){
Reset();Add("confirm",protocol:"1");PollSidebarCommands();Check(confirms==0&&panelMessage.Contains("mismatch"),"Incompatible protocol cannot confirm");
Reset();Add("confirm",rules:"old");PollSidebarCommands();Check(confirms==0,"Incompatible rule contract cannot confirm");
Reset();manualBuySL=96;manualSellSL=104;Add("parameters",symbol:"96.0000000001|104|1");PollSidebarCommands();Check(manualBuySL==96.0000000001&&manualSellSL==104&&confirmPending&&reviews==1&&confirms==0,"Off-tick draft retained exactly for validation; never submits or rounds it");
Reset();Add("parameters",symbol:"95.25|104.75|0.5");PollSidebarCommands();Check(manualBuySL==95.25&&manualSellSL==104.75&&manualRiskPercent==.5&&reviews==1&&confirms==0,"User parameters recalculate a fresh review without sending");
Reset();sidebarReviewKey="market-revision-B";Add("parameters",review:"draft-A",symbol:"96.25|104.75|1");PollSidebarCommands();Check(manualBuySL==96.25&&reviews==1&&confirms==0,"Current draft edit survives a newer market revision");
Reset();Add("parameters",review:"old-draft",symbol:"92|105|1");PollSidebarCommands();Check(reviews==0,"Different draft cannot replace current chosen stop");
Reset();Add("confirm",review:"draft-A");PollSidebarCommands();Check(confirms==0,"Stable edit identity cannot authorize submission of a market revision");
Reset();Add("review_buy");PollSidebarCommands();Check(reviews==1&&confirms==0,"Manual review request cannot submit an order");
Reset();Add("confirm",review:"wrong");PollSidebarCommands();Check(confirms==0,"Different review token cannot confirm");
Reset();Add("confirm",session:"old-session");PollSidebarCommands();Check(confirms==0,"EA/account/timeframe restart invalidates old requests");
Reset();Add("confirm",stamp:"4999");PollSidebarCommands();Check(confirms==0,"Request older than five seconds is discarded");
Reset();Add("confirm",stamp:"10001");PollSidebarCommands();Check(confirms==0,"Future snapshot is rejected");
Reset();Add("confirm");Add("confirm");PollSidebarCommands();Check(confirms==1,"Duplicate confirmation requests are consumed only once");
Reset();confirmLots=.33;Add("confirm",symbol:"0.25");PollSidebarCommands();Check(confirms==1&&confirmLots==.25,"Quote-driven lot increase cannot exceed acknowledged volume");
Reset();confirmLots=.18;Add("confirm",symbol:"0.25");PollSidebarCommands();Check(confirms==1&&confirmLots==.18,"Current lower reviewed volume is preserved");
Reset();Add("confirm",symbol:"0");PollSidebarCommands();Check(confirms==0,"Missing acknowledged volume cannot submit");
Reset();Add("cancel");Add("confirm");PollSidebarCommands();Check(cancels==1&&confirms==0,"Cancelled review cannot submit");
Reset();Add("review_sell");Add("confirm");PollSidebarCommands();Check(reviews==1&&confirms==0,"Fresh review invalidates an earlier confirmation token");
Reset();Add("open_order");PollSidebarCommands();Check(reviews==0&&confirms==0,"Unknown request actions cannot trade");
Reset();Add("switch_symbol",symbol:"EURUSD");Add("confirm");PollSidebarCommands();Check(switches==1&&cancels==1&&confirms==0&&reviews==0,"Switch changes the same chart/timeframe, cancels review and stops processing old-session commands");
Reset();Add("switch_symbol",symbol:"invalid");PollSidebarCommands();Check(switches==0&&cancels==0,"Unknown instrument cannot switch chart");
Reset();Add("switch_symbol",session:"old-session",symbol:"EURUSD");PollSidebarCommands();Check(switches==0,"Stale chart binding cannot switch instrument");
Reset();Add("switch_symbol",stamp:"4999",symbol:"EURUSD");PollSidebarCommands();Check(switches==0,"Expired switch request is discarded");
Reset();Add("switch_symbol",symbol:"XAUUSD");PollSidebarCommands();Check(switches==0&&cancels==1,"Selecting current instrument cancels review without reinitializing chart");
Reset();Add("switch_chart",symbol:"EURUSD|H4");Add("confirm");PollSidebarCommands();Check(switches==1&&switchedSymbol=="EURUSD"&&switchedPeriod==PERIOD_H4&&broughtToTop&&cancels==1&&confirms==0,"switch_chart changes symbol and timeframe, brings chart to top, cancels review, and never submits");
Reset();Add("switch_chart",symbol:"EURUSD|BADTF");PollSidebarCommands();Check(switches==0&&cancels==0,"switch_chart rejects unsupported timeframe");
Reset();Add("switch_chart",symbol:"invalid|D1");PollSidebarCommands();Check(switches==0&&cancels==0,"switch_chart rejects unknown instrument");
Reset();Add("switch_chart",symbol:"XAUUSD|H1");PollSidebarCommands();Check(switches==0&&broughtToTop&&cancels==1,"switch_chart on same symbol/timeframe brings chart to top without reloading");
}
}
"@
[SidebarBridgeFixture]::Run()

