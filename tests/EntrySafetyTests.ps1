$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$quoteClock=(Get-Content (Join-Path $root 'src/ea/QuoteClock.mqh') -Raw).Replace('long QuoteClock(', 'static long QuoteClock(')
$source=Get-Content -LiteralPath (Join-Path $root 'src/ea/EntrySafety.mqh') -Raw
$source=$source.Replace('(datetime)','(long)')
$source=[regex]::Replace($source,'(?m)^(string|bool|void) (\w+)\(','static $1 $2(')
$source=$source.Replace('int entryFileLock=', 'static int entryFileLock=').Replace('string entryRequestToken=', 'static string entryRequestToken=')
$source=$source.Replace('string &reason','ref string reason').Replace('string parts[];', 'string[] parts=null;')
$source=$source.Replace(",'|',parts)",",'|',ref parts)").Replace('AcquireEntryFileLock(reason)','AcquireEntryFileLock(ref reason)').Replace('ReconcileEntryIntent(reason)','ReconcileEntryIntent(ref reason)')
$rejects=@([regex]::Matches($source,'TRADE_RETCODE_\w+') | ForEach-Object {$_.Value} | Select-Object -Unique)
$constants='';$number=100
foreach($name in $rejects){$constants+='const uint '+$name+'='+$number+';';$number++}
Add-Type -TypeDefinition @"
using System; using System.Collections.Generic; using System.Globalization;
public static class EntrySafetyFixture {
const int INVALID_HANDLE=-1,FILE_READ=1,FILE_WRITE=2,FILE_BIN=4,FILE_TXT=8,FILE_ANSI=16,FILE_COMMON=32,FILE_REWRITE=64,CP_UTF8=65001;
const int ACCOUNT_LOGIN=1,ACCOUNT_SERVER=2,ORDER_COMMENT=3,ORDER_SYMBOL=4,ORDER_TYPE=5,ORDER_TIME_SETUP=6,ORDER_STATE=7,ORDER_POSITION_ID=8;
const int ORDER_VOLUME_INITIAL=9,ORDER_VOLUME_CURRENT=10;
const int ORDER_TYPE_BUY=0,ORDER_TYPE_SELL=1,ORDER_STATE_FILLED=1,ORDER_STATE_CANCELED=2,ORDER_STATE_REJECTED=3,ORDER_STATE_EXPIRED=4,ORDER_STATE_PARTIAL=5;
const int DEAL_TYPE=1,DEAL_ENTRY=2,DEAL_VOLUME=3,DEAL_TYPE_BUY=0,DEAL_TYPE_SELL=1,DEAL_ENTRY_IN=0,DEAL_ENTRY_OUT=1,POSITION_IDENTIFIER=1;
$constants
static string _Symbol="TEST",server="Broker",comment="",historicalSymbol="TEST";
static long login=123,now=1000,guardChecked=1000;
static bool persist=true,moveOK=true,deleteOK=true,history=true,otherOwner=false,propertyError=false,commitOK=true;
static int lastError=0,selected,closes=0;static long state=ORDER_STATE_FILLED;static double remainder=0;
static ulong historicalOrder=0,activeOrder=0;static int livePositions=0,dealCount=1;
static bool badOrderTicket=false,badDealTicket=false,badPositionTicket=false;
static Dictionary<string,string> files=new Dictionary<string,string>();
static Dictionary<int,string> handles=new Dictionary<int,string>();static int nextHandle=1;
static string StateKey(long id,string field){return login+"."+server+"."+field;}
static void FolderCreate(string path,int flags){}
static int FileOpen(string path,int flags,int delimiter=0,int cp=0){
 if(!persist||handles.ContainsValue(path)||(otherOwner&&path.EndsWith(".lock")))return -1;
 if((flags&FILE_WRITE)==0&&!files.ContainsKey(path))return -1;
 if((flags&FILE_WRITE)!=0&&!files.ContainsKey(path))files[path]="";
 int h=nextHandle++;handles[h]=path;return h;
}
static void FileClose(int f){handles.Remove(f);}static void FileFlush(int f){}
static int FileWriteString(int f,string value){if(!persist)return 0;files[handles[f]]=value;return value.Length;}
static string FileReadString(int f){return files[handles[f]];}
static bool FileIsExist(string path,int flags){return files.ContainsKey(path);}
static bool FileMove(string src,int flags,string dst,int mode){if(!moveOK)return false;files[dst]=files[src];files.Remove(src);return true;}
static bool FileDelete(string path,int flags){return deleteOK&&files.Remove(path);}
static long AccountInfoInteger(int k){return login;}static string AccountInfoString(int k){return server;}
static long TimeGMT(){return now;}static long TimeCurrent(){return TimeTradeServer();}static long TimeTradeServer(){return now;}$quoteClock static ulong GetMicrosecondCount(){return (ulong)now*1000000;}static long ChartID(){return 42;}
static string IntegerToString(long v){return v.ToString();}static string DoubleToString(double v,int digits){return v.ToString("F"+digits,CultureInfo.InvariantCulture);}
static long StringToInteger(string s){long v;return long.TryParse(s,out v)?v:0;}static double StringToDouble(string s){double v;return double.TryParse(s,NumberStyles.Float,CultureInfo.InvariantCulture,out v)?v:0;}
static int StringSplit(string s,char sep,ref string[] parts){parts=s.Split(sep);return parts.Length;}static int StringFind(string s,string text){return s.IndexOf(text,StringComparison.Ordinal);}
static bool MathIsValidNumber(double v){return !double.IsNaN(v)&&!double.IsInfinity(v);}static double NormalizeDouble(double v,int digits){return Math.Round(v,digits);}
static void ResetLastError(){lastError=0;}static int GetLastError(){return lastError;}
static int OrdersTotal(){return activeOrder>0?1:0;}static ulong OrderGetTicket(int i){return badOrderTicket?0:activeOrder;}static string OrderGetString(int k){if(propertyError)lastError=1;return comment;}
static bool HistorySelect(long a,long b){return history;}static bool HistorySelectByPosition(long pid){return history;}
static int HistoryOrdersTotal(){return historicalOrder>0?1:0;}static ulong HistoryOrderGetTicket(int i){return badOrderTicket?0:historicalOrder;}
static string HistoryOrderGetString(ulong t,int k){if(propertyError)lastError=1;return k==ORDER_COMMENT?comment:historicalSymbol;}
static long HistoryOrderGetInteger(ulong t,int k){if(propertyError)lastError=1;return k==ORDER_STATE?state:k==ORDER_TYPE?ORDER_TYPE_BUY:k==ORDER_TIME_SETUP?1000:77;}
static double HistoryOrderGetDouble(ulong t,int k){if(propertyError)lastError=1;return k==ORDER_VOLUME_INITIAL?1:remainder;}
static int HistoryDealsTotal(){return dealCount;}static ulong HistoryDealGetTicket(int i){selected=i;return badDealTicket?0:(ulong)i+1;}
static long HistoryDealGetInteger(ulong t,int k){if(propertyError)lastError=1;return k==DEAL_TYPE?(t==1?DEAL_TYPE_BUY:DEAL_TYPE_SELL):(t==1?DEAL_ENTRY_IN:DEAL_ENTRY_OUT);}
static double HistoryDealGetDouble(ulong t,int k){if(propertyError)lastError=1;return 1;}
static int PositionsTotal(){return livePositions;}static ulong PositionGetTicket(int i){return badPositionTicket?0u:99u;}static long PositionGetInteger(int k){if(propertyError)lastError=1;return 77;}
static bool CommitStop(ulong ticket,double sl){if(sl!=96)throw new Exception("Original SL changed");return commitOK;}
static void ForceCloseUnprotected(ulong ticket,string reason){closes++;}
$source
static void Check(bool ok,string label){if(!ok)throw new Exception(label);Console.WriteLine("PASS "+label);}
static string reason="";
static void Reset(){files.Clear();handles.Clear();entryFileLock=-1;entryRequestToken="";persist=moveOK=deleteOK=history=commitOK=true;otherOwner=propertyError=badOrderTicket=badDealTicket=badPositionTicket=false;historicalOrder=activeOrder=0;livePositions=0;dealCount=1;state=ORDER_STATE_FILLED;comment="";historicalSymbol="TEST";login=123;server="Broker";now=1000;remainder=0;closes=0;guardChecked=1000;}
static void Begin(){Check(AcquireEntryFileLock(ref reason)&&BeginEntryIntent(96,ref reason),"Durable intent written before submission");comment=entryRequestToken;ReleaseEntryFileLock();}
public static void Run(){
Reset();Check(EntryStateAllowed(ref reason)&&entryFileLock==-1,"Empty state permits entry and releases mutex");
Reset();otherOwner=true;Check(!EntryStateAllowed(ref reason),"Other terminal account mutex blocks entry");
Reset();persist=false;Check(!AcquireEntryFileLock(ref reason),"Storage failure blocks entry");
Reset();AcquireEntryFileLock(ref reason);moveOK=false;Check(!BeginEntryIntent(96,ref reason),"Failed atomic write prevents submission");ReleaseEntryFileLock();
Reset();Begin();now+=121;Check(!EntryStateAllowed(ref reason),"Timeout cannot expire an unresolved request after 120 seconds");
now+=86400;entryRequestToken="";Check(!EntryStateAllowed(ref reason),"Restart and next day cannot forget unresolved request");
historicalOrder=5;livePositions=1;Check(EntryStateAllowed(ref reason)&&guardChecked==0,"Late accepted order resolves by token and persists exact SL");
Check(EntryStateAllowed(ref reason),"Resolved request no longer blocks legitimate next trade");
Reset();Begin();RecordEntryResult(999,5);comment="broker replaced comment";historicalOrder=5;livePositions=1;Check(EntryStateAllowed(ref reason),"Saved broker order ID resolves altered comment");
Reset();Begin();activeOrder=5;Check(!EntryStateAllowed(ref reason),"Active placed order keeps submission blocked");
Reset();Begin();historicalOrder=5;state=ORDER_STATE_PARTIAL;Check(!EntryStateAllowed(ref reason),"Unfinished partial order keeps submission blocked");
state=ORDER_STATE_CANCELED;remainder=.5;Check(!EntryStateAllowed(ref reason),"Canceled partial fill waits for live position synchronization");livePositions=1;Check(EntryStateAllowed(ref reason),"Canceled remainder resolves after filled portion is protected");
Reset();Begin();historicalOrder=5;Check(!EntryStateAllowed(ref reason),"Filled order cannot release before position or closing history arrives");dealCount=2;Check(EntryStateAllowed(ref reason),"Already fully closed lifecycle resolves without a live position");
Reset();Begin();historicalOrder=5;livePositions=1;commitOK=false;Check(!EntryStateAllowed(ref reason)&&closes==1,"Failed exact SL recovery forces closure and retains intent");
Reset();Begin();historicalOrder=5;livePositions=1;deleteOK=false;Check(!EntryStateAllowed(ref reason),"Failed clearing resolved intent remains blocked");deleteOK=true;Check(EntryStateAllowed(ref reason),"Recovered storage clears resolved intent");
Reset();Begin();historicalOrder=5;livePositions=1;history=false;Check(!EntryStateAllowed(ref reason),"Unavailable history retains pending request");history=true;
badOrderTicket=true;Check(!EntryStateAllowed(ref reason),"Unreadable historical order retains request");badOrderTicket=false;
badDealTicket=true;Check(!EntryStateAllowed(ref reason),"Unreadable fill retains request");badDealTicket=false;
badPositionTicket=true;Check(!EntryStateAllowed(ref reason),"Unreadable live position retains request");badPositionTicket=false;
propertyError=true;Check(!EntryStateAllowed(ref reason),"Unreadable properties retain request");propertyError=false;Check(EntryStateAllowed(ref reason),"Broker recovery restores eligibility");
Reset();Begin();historicalOrder=5;historicalSymbol="OTHER";livePositions=1;Check(!EntryStateAllowed(ref reason),"Wrong-symbol order never resolves an intent");
Reset();Begin();files[EntryFile(".pending")]="damaged";Check(!EntryStateAllowed(ref reason),"Corrupt request remains blocked");
Reset();Begin();login=456;Check(EntryStateAllowed(ref reason),"Other account is independent");login=123;Check(!EntryStateAllowed(ref reason),"Switching back recovers unresolved request");
Reset();Begin();RecordEntryResult(TRADE_RETCODE_NO_MONEY,0);Check(EntryStateAllowed(ref reason),"Definitive no-money rejection permits a fresh review");
Reset();Begin();deleteOK=false;RecordEntryResult(TRADE_RETCODE_NO_MONEY,0);Check(!EntryStateAllowed(ref reason),"Failed rejection cleanup remains visible");deleteOK=true;entryRequestToken="";Check(EntryStateAllowed(ref reason),"Saved rejection recovers after restart and transient deletion failure");
Reset();Begin();RecordEntryResult(999,0);Check(!EntryStateAllowed(ref reason),"Unknown result never guesses rejection");
Reset();Begin();RecordEntryResult(TRADE_RETCODE_CANCEL,5);Check(!EntryStateAllowed(ref reason),"Reported order ID still requires reconciliation after cancellation");
Reset();Begin();historicalOrder=5;state=ORDER_STATE_REJECTED;remainder=1;Check(EntryStateAllowed(ref reason),"History-confirmed rejection resolves without a fill");
}
}
"@
[EntrySafetyFixture]::Run()
