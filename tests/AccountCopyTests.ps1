$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$quoteClock=(Get-Content (Join-Path $root 'src/ea/QuoteClock.mqh') -Raw).Replace('long QuoteClock(', 'static long QuoteClock(')
$source=Get-Content -LiteralPath (Join-Path $root 'src/ea/AccountCopy.mqh') -Raw
$source+="`n"+(Get-Content -LiteralPath (Join-Path $root 'src/ea/CopyRecovery.mqh') -Raw)
$source+="`n"+(Get-Content -LiteralPath (Join-Path $root 'src/ea/CopyProtocol.mqh') -Raw)
$code=''
foreach($method in @('bool CopyChartFresh','string CopyPeerSession','bool CopyContractValid','bool CopyFresh','bool CopyAllFresh','bool CopyOutcome','bool CopyPreviousFilled')) {
    $start=$source.IndexOf($method+'('); $brace=$source.IndexOf('{',$start); $depth=1; $end=$brace+1
    while($depth -gt 0) {if($source[$end] -eq '{'){$depth++};if($source[$end] -eq '}'){$depth--};$end++}
    $code += $source.Substring($start,$end-$start)+"`n"
}
foreach($method in @('bool CopyBindRequest','void CopyRecordRequestResult','bool CopyStoreRecoveredLink','bool CopyRecoverRequest','void CopyRecoverEntries','bool CopyReduction','bool CopyGroupReduction','bool CopyClaim','bool CopyClosed','void CopyStartReview','string CopyAccountLabel','bool CopyReviewReady','void CopyExecuteConfirmed','void CopyPrepareCommands','void CopyCommitCommands','void CopySynchronizeLocked','void CopySynchronize')) {
    $start=$source.IndexOf($method+'('); $brace=$source.IndexOf('{',$start); $depth=1; $end=$brace+1
    while($depth -gt 0) {if($source[$end] -eq '{'){$depth++};if($source[$end] -eq '}'){$depth--};$end++}
    $code += $source.Substring($start,$end-$start)+"`n"
}
$code=[regex]::Replace($code,'(?m)^(void|bool|string) (Copy\w+\()','static $1 $2')
$code=$code.Replace('string &reason','ref string reason').Replace('CopyReviewReady(reason)','CopyReviewReady(ref reason)')
$code=[regex]::Replace($code,'string (\w+)\[\];','string[] $1=null;')
$code=$code.Replace('string actionFile=x.group+".action",v[];', 'string actionFile=x.group+".action"; string[] v=null;')
foreach($v in @('v','ids','rows','member','h','pending','owner','prepared')) {$code=$code.Replace(','+$v+')',',ref '+$v+')')}
$code=$code.Replace('string name;', 'string name="";').Replace(',name,FILE_COMMON)',',ref name,FILE_COMMON)').Replace('FileFindNext(search,name)','FileFindNext(search,ref name)')
$code=$code.Replace('double lots,sl,tp,risk; string reason;', 'double lots=0,sl=0,tp=0,risk=0; string reason="";').Replace('Readiness(buy,lots,sl,tp,risk,reason)','Readiness(buy,ref lots,ref sl,ref tp,ref risk,ref reason)')
$code=$code.Replace('datetime','long').Replace('ulong','UInt64').Replace('MqlTick tick; MqlTradeRequest request={}; MqlTradeResult result={};','MqlTick tick=new MqlTick(); MqlTradeRequest request=new MqlTradeRequest(); MqlTradeResult result=new MqlTradeResult();')
$code=$code.Replace('SymbolInfoTick(symbol,tick)','SymbolInfoTick(symbol,ref tick)').Replace('OrderSend(request,result)','OrderSend(request,ref result)')
$code=$code.Replace('MathMin(','Math.Min(').Replace('MathMax(','Math.Max(').Replace('MathFloor(','Math.Floor(').Replace('MathAbs(','Math.Abs(')
$code=$code.Replace('ArrayResize(copyLinks,index+1)','Array.Resize(ref copyLinks,index+1)').Replace('AcquireEntryFileLock(reason)','AcquireEntryFileLock(ref reason)')
$code=$code.Replace('string name=copyId+"-"+copySendingGroup+".entry",v[];', 'string name=copyId+"-"+copySendingGroup+".entry"; string[] v=null;')
$code=$code.Replace('ArraySize(copyLinks)','copyLinks.Length')
$code=$code.Replace('AcquireProtectionLease(lease)','AcquireProtectionLease(ref lease)')
$code=$code.Replace('double &fraction','ref double fraction').Replace('CopyReduction(x.group,copyId,previous)','CopyReduction(x.group,copyId,ref previous)').Replace('CopyReduction(group,ids[j],requested)','CopyReduction(group,ids[j],ref requested)').Replace('CopyGroupReduction(x.group,members,reduction)','CopyGroupReduction(x.group,members,ref reduction)').Replace('string selected=CopySelection(),ids[];', 'string selected=CopySelection(); string[] ids=null;')
$fixture=@"
using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
public static class AccountCopyFixture {
const string AUTOGUARD_PROTOCOL_VERSION="2",AUTOGUARD_RULES_VERSION="2026-10-23.1",sidebarSession="fixture-session";
static string CopyAccountSession(){return sidebarSession;}static bool LifecycleAutomationAllowed(long pid){return !mobile;}
static string confirmPlanReason="";
const int FILE_READ=2,FILE_WRITE=4,FILE_TXT=8,FILE_ANSI=16,CP_UTF8=65001;
static string claimFile; static bool claimLocked;
static int FileOpen(string path,int flags,int delimiter,int encoding){if(!persistOK||claimLocked)return -1;claimFile=path;claimLocked=true;return 1;}
static int FileSize(int f){return files.ContainsKey(claimFile)?files[claimFile].Length:0;}
static int FileWriteString(int f,string value){files[claimFile]=value;return value.Length;}
static void FileFlush(int f){} static void FileClose(int f){claimLocked=false;}
const int INVALID_HANDLE=-1,FILE_COMMON=1,POSITION_VOLUME=1,POSITION_TP=2,POSITION_SL=3,POSITION_IDENTIFIER=4,POSITION_SYMBOL=5,POSITION_TYPE=6,POSITION_TYPE_BUY=0,POSITION_MAGIC=7;
const int SYMBOL_VOLUME_STEP=1,SYMBOL_VOLUME_MIN=2,SYMBOL_TRADE_TICK_SIZE=3,SYMBOL_FILLING_MODE=4,SYMBOL_FILLING_FOK=1,SYMBOL_FILLING_IOC=2,SYMBOL_TRADE_EXEMODE=5,SYMBOL_TRADE_EXECUTION_MARKET=2,ORDER_FILLING_FOK=1,ORDER_FILLING_IOC=2,ORDER_FILLING_RETURN=3;
const int TRADE_ACTION_DEAL=1,ORDER_TYPE_SELL=1,ORDER_TYPE_BUY=0,TRADE_RETCODE_DONE=1,TRADE_RETCODE_DONE_PARTIAL=2,TRADE_RETCODE_NO_CHANGES=3;
static string copyId="B",copyGroup="",copyMembers="",copyMessage="",copyReviewBase="",confirmWarning="",_Symbol="EURUSD",panelMessage="";
static string copyLogin="123456",copyServer="Demo",copySendingGroup="",copySendingSource="";
static long copySendingDeadline=0,confirmExpires=160;
const int ACCOUNT_LOGIN=1,ACCOUNT_SERVER=2,ORDER_COMMENT=3,ORDER_SYMBOL=4,ORDER_TYPE=5,ORDER_TIME_SETUP=6,ORDER_STATE=7,ORDER_POSITION_ID=8,ORDER_VOLUME_INITIAL=9,ORDER_VOLUME_CURRENT=10,ORDER_TP=11;
const int POSITION_TYPE_SELL=1,DEAL_ORDER=4,ORDER_STATE_FILLED=1,ORDER_STATE_CANCELED=2,ORDER_STATE_REJECTED=3,ORDER_STATE_EXPIRED=4;
static bool deferFill=false,orderVisible=false,requestHistory=false,accountLock=false,associationOK=true,propertyError=false,commitStopOK=true;
static long orderState=ORDER_STATE_FILLED; static UInt64 knownOrder=7; static string brokerComment="AG-test",brokerSymbol="EURUSD";
static double filledLots=1,exitLots=0,requestLots=1;static long brokerSide=0;static int error=0;
static long AccountInfoInteger(int key){return 123456;} static string AccountInfoString(int key){return copyServer;}
static long TimeLocal(){return now;}
static bool AcquireEntryFileLock(ref string reason){if(accountLock)return false;accountLock=true;return true;}static void ReleaseEntryFileLock(){accountLock=false;}
static bool EntryDefinitelyRejected(uint code){return code==999;}
static int OrdersTotal(){return 0;}static UInt64 OrderGetTicket(int i){return 0;}static string OrderGetString(int k){return "";}
static bool HistorySelect(long a,long b){requestHistory=true;return historyOK;}
static int HistoryOrdersTotal(){return orderVisible?1:0;}static UInt64 HistoryOrderGetTicket(int i){return knownOrder;}
static string HistoryOrderGetString(UInt64 t,int k){if(propertyError)error=1;return k==ORDER_COMMENT?brokerComment:brokerSymbol;}
static long HistoryOrderGetInteger(UInt64 t,int k){if(propertyError)error=1;return k==ORDER_STATE?orderState:k==ORDER_TYPE?brokerSide:k==ORDER_TIME_SETUP?100:41;}
static double HistoryOrderGetDouble(UInt64 t,int k){if(propertyError)error=1;return k==ORDER_TP?120:k==ORDER_VOLUME_INITIAL?requestLots:requestLots-filledLots;}
static void ResetLastError(){error=0;}static int GetLastError(){return error;}
static bool CommitStop(UInt64 t,double stop){linkedTicket=t;return commitStopOK&&stop==90;}
static bool confirmBuy=true,confirmValid=true,InpCurrentSymbolOnly=false,allowed=true,prepareOK=true,brokerOK=true,persistOK=true;
static double confirmSL=90,confirmRisk=.5,manualBuySL=0,manualSellSL=0,manualRiskPercent=1,volume=0,tp=120,sl=90,step=.1,min=.1,plannedLots=1,sentLots=0;
static long InpMagicNumber=0,now=100,InpMaxQuoteAgeSeconds=30;
const int DEAL_TYPE=1,DEAL_ENTRY=2,DEAL_VOLUME=3,DEAL_TYPE_BUY=0,DEAL_TYPE_SELL=1,DEAL_ENTRY_IN=0,DEAL_ENTRY_OUT=1,DEAL_ENTRY_OUT_BY=2;
static bool historyOK=true; static double openedHistory=2,closedHistory=2;
static bool HistorySelectByPosition(long pid){return historyOK;} static int HistoryDealsTotal(){return requestHistory?(exitLots>0?2:1):2;}
static UInt64 HistoryDealGetTicket(int i){return (UInt64)i+1;} static long HistoryDealGetInteger(UInt64 d,int k){if(propertyError)error=1;return k==DEAL_ORDER?(long)knownOrder:k==DEAL_TYPE?(requestHistory?(d==1?brokerSide:1-brokerSide):0):d==1?0:1;}
static double HistoryDealGetDouble(UInt64 d,int k){if(propertyError)error=1;return requestHistory?(d==1?filledLots:exitLots):d==1?openedHistory:closedHistory;}
static UInt64 linkedTicket; static int priorPositions=0; static bool entryOK=true; static int sends=0,changes=0,closes=0,partialSends=0; static bool partialFill=false;
struct CopyLink { public string group; public long pid; public double initial,lastVolume,lastTP; public string seen; }
static CopyLink[] copyLinks=new CopyLink[0]; static Dictionary<string,string> files=new Dictionary<string,string>();
static string selection="A;B",scanPattern=""; static List<string> scan; static int cursor;
static string CopyPath(string x){return x;} static string CopyNumber(double x){return x.ToString("R",System.Globalization.CultureInfo.InvariantCulture);}
static string CopySelection(){return selection;} static string CopyRead(string x){return files.ContainsKey(x)?files[x]:"";}
static bool CopyWrite(string x,string y){if(!persistOK)return false;files[x]=y;return true;}
static bool CopyMember(string x,string id){return (";"+x+";").Contains(";"+id+";");}
static bool FileIsExist(string x,int flags){return files.ContainsKey(x);}
static long FileFindFirst(string p,ref string name,int flags){scan=new List<string>();foreach(var k in files.Keys)if(Regex.IsMatch(k,"^"+Regex.Escape(p).Replace(@"\*",".*")+"$"))scan.Add(k);cursor=0;if(scan.Count==0)return -1;name=scan[0];return 1;}
static bool FileFindNext(long h,ref string name){if(++cursor>=scan.Count)return false;name=scan[cursor];return true;}
static void FileFindClose(long h){} static int StringSplit(string x,char c,ref string[] v){v=x.Split(c);return v.Length;}
static int StringFind(string x,string y){return x.IndexOf(y,StringComparison.Ordinal);} static long StringToInteger(string x){long v;return long.TryParse(x,out v)?v:0;} static double StringToDouble(string x){double v;return double.TryParse(x,System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out v)?v:0;}
static string IntegerToString(long x){return x.ToString();} static int StringLen(string x){return x.Length;} static string StringSubstr(string x,int a,int b){return x.Substring(a,b);}
static long TimeGMT(){return now;} $quoteClock
static long TimeCurrent(){return TimeTradeServer();}
static long TimeTradeServer(){return now;} static long GetMicrosecondCount(){return now*1000;}
static int PositionsTotal(){return (volume>0?1:0)+priorPositions;} static UInt64 PositionGetTicket(int p){return (UInt64)(42+p);} static string PositionGetString(int p){return _Symbol;}
static long PositionGetInteger(int p){return p==POSITION_IDENTIFIER?41:p==POSITION_TYPE?brokerSide:0;} static double PositionGetDouble(int p){return p==POSITION_VOLUME?volume:p==POSITION_TP?tp:sl;}
static double LockedStop(long id){return 90;}
static bool PositionSelectByTicket(UInt64 t){return volume>0;}
static bool EnforceCommittedStop(UInt64 t){return volume>0&&sl==90;}
static bool Modify(UInt64 t,double stop,double target){return trade.PositionModify(t,stop,target);}
static bool RememberAcceptedTarget(UInt64 t,double target){return tp==target;}
 static void UpdatePanel(){} static long guardChecked;
static bool Readiness(bool b,ref double lots,ref double stop,ref double target,ref double risk,ref string reason){lots=plannedLots;stop=b?manualBuySL:manualSellSL;target=120;risk=manualRiskPercent;reason=prepareOK?"ready":"daily loss limit";return prepareOK;}
static void ExecuteConfirmedEntry(bool b,double lots,double stop,double target,string warning){if(!entryOK||PositionsTotal()>=2)return;if(!associationOK||!CopyBindRequest("AG-test",b,stop))return;priorPositions=PositionsTotal();sends++;sentLots=lots;requestLots=filledLots=lots;brokerSide=b?0:1;CopyRecordRequestResult("AG-test",1,deferFill?0:knownOrder);if(deferFill)return;orderVisible=true;volume=lots;sl=stop;tp=120;panelMessage="opened";}
static bool CopyAddLink(string g,UInt64 t){linkedTicket=t;copyLinks=new[]{new CopyLink{group=g,pid=41,initial=volume,lastVolume=volume,lastTP=tp,seen=""}};return persistOK;}
static void CopyLoadLinks(){foreach(var file in files.Keys){if(!file.StartsWith(copyId+"-")||!file.EndsWith(".link"))continue;string group=file.Substring(25,file.Length-30);if(Array.Exists(copyLinks,x=>x.group==group))continue;var v=files[file].Split(',');Array.Resize(ref copyLinks,copyLinks.Length+1);copyLinks[copyLinks.Length-1]=new CopyLink{group=group,pid=StringToInteger(v[0]),initial=StringToDouble(v[1]),lastVolume=StringToDouble(v[2]),lastTP=StringToDouble(v[3]),seen=v[4]};}}
static void CopySaveLink(int i){var x=copyLinks[i];CopyWrite(copyId+"-"+x.group+".link",x.pid+","+CopyNumber(x.initial)+","+CopyNumber(x.lastVolume)+","+CopyNumber(x.lastTP)+","+x.seen);files["saved-link"]=x.seen;}
static bool mobile=false;static bool PositionAutomationAllowed(UInt64 t){return !mobile;}
static UInt64 CopyTicket(long pid){return volume>0?(UInt64)(42+priorPositions):0;} static bool CopyManagementAllowed(){return allowed;}
static bool ForceCloseUnprotected(UInt64 t,string r){volume=0;return true;}
static double SymbolInfoDouble(string s,int k){return k==SYMBOL_VOLUME_STEP?step:k==SYMBOL_VOLUME_MIN?min:.01;}
static long SymbolInfoInteger(string s,int k){return 1;} static bool PriceIsOnTick(double p,double t,int digits=2){return Math.Abs(p/t-Math.Round(p/t))<1e-7;}
static bool AcquireProtectionLease(ref double lease){lease=1;return true;} static void ReleaseProtectionLease(double lease){}
static bool PositionTargetAllowed(UInt64 t,double target){return target>=110&&PriceIsOnTick(target,.01);}
static bool ValidLevels(string s,bool b,double stop,double target){return target>100;}
static bool MathIsValidNumber(double d){return !double.IsNaN(d)&&!double.IsInfinity(d);}
static double NormalizeDouble(double v,int d){return Math.Round(v,d);}
struct MqlTick {public long time;public double bid,ask;} struct MqlTradeRequest {public int action,type,type_filling,deviation;public UInt64 position,magic;public string symbol;public double volume,price;} struct MqlTradeResult {public int retcode;public string comment;}
static bool SymbolInfoTick(string s,ref MqlTick t){t.time=now;t.bid=110;t.ask=110.01;return true;}
static bool OrderSend(MqlTradeRequest r,ref MqlTradeResult result){result.comment="";partialSends++;if(!brokerOK)return false;volume-=partialFill?r.volume/2:r.volume;result.retcode=partialFill?2:1;return true;}
class Trade {public void SetTypeFillingBySymbol(string symbol){} public int ResultRetcode(){return partialFill?2:1;} public string ResultRetcodeDescription(){return "simulated broker";} public bool PositionModify(UInt64 t,double stop,double target){changes++;if(!brokerOK)return false;sl=stop;tp=target;return true;} public bool PositionClose(UInt64 t){closes++;if(!brokerOK)return false;volume=partialFill?volume/2:0;return true;}}
static Trade trade=new Trade();
$code
static void Reset(){deferFill=orderVisible=requestHistory=accountLock=propertyError=false;associationOK=commitStopOK=true;orderState=ORDER_STATE_FILLED;knownOrder=7;brokerComment="AG-test";brokerSymbol="EURUSD";brokerSide=0;filledLots=requestLots=1;exitLots=0;copySendingGroup=copySendingSource="";copySendingDeadline=0;confirmExpires=160;priorPositions=0;entryOK=true;files.Clear();copyLinks=new CopyLink[0];copyId="B";copyGroup="";copyMembers="";selection="A;B";now=100;sends=changes=closes=partialSends=0;volume=0;tp=120;sl=90;allowed=prepareOK=brokerOK=persistOK=historyOK=true;openedHistory=closedHistory=2;partialFill=false;step=min=.1;manualRiskPercent=1;plannedLots=1;Fresh();}
static string Group="AAAAAAAAAAAAAAAAAAAAAAAA-100-100000";
static void Fresh(){files["members.csv"]="A,123456,Demo\nB,123456,Demo";foreach(string id in selection.Split(';')) {files[id+".handshake"]="2|2026-10-23.1|fixture-session|"+now+"|123456|Demo";files[id+"-chart-fixture-session.handshake"]="fixture-session|fixture-session|"+now;files[Group+"-"+id+".preflight"]="READY|fixture-session|fixture-session|"+now;}files[Group+".contract"]="2|2026-10-23.1|fixture-session|fixture-session";}
static void Prepared(){Fresh();files[Group+"-B.review"]="READY,160,1,EURUSD,1,90,0.5";files[Group+".members"]="A;B";files[Group+".commit"]="115";files[Group+"-A.outcome"]="filled|100|Broker verified";}
static void Link(){volume=2;tp=120;CopyAddLink(Group,42);files[Group+".members"]="A;B";}
static void Action(double target,double fraction){files[Group+".action"]="seq,A,"+CopyNumber(target)+","+CopyNumber(fraction)+",100";}
static void Check(bool ok,string message){if(!ok)throw new Exception(message);System.Console.WriteLine("PASS "+message);}
public static void Run(){
 Reset();Link();mobile=true;volume=0;CopySynchronize();Check(!files.ContainsKey(Group+"-B.reduction")&&closes==0,"Closed mobile-linked lifecycle cannot publish a peer-closing reduction");mobile=false;
 Reset();Fresh();files["A-chart-another-chart.handshake"]="fixture-session|another-chart|100";Check(CopyContractValid(Group),"Another chart heartbeat cannot invalidate the source review");

 Reset();Prepared();files[Group+"-B.preflight"]="READY|fixture-session|fixture-session|96";CopyCommitCommands();Check(sends==0&&files.ContainsKey(Group+".halt"),"Stale follower preflight stops group before broker send");
 Reset();Prepared();files["A.handshake"]="1|old|fixture-session|100|123456|Demo";CopyCommitCommands();Check(sends==0,"Incompatible source protocol cannot commit follower");
 Reset();Prepared();files["B.handshake"]="2|2026-10-23.1|new-session|100|123456|Demo";CopyCommitCommands();Check(sends==0,"Follower restart invalidates previous prepared session");
 Reset();Prepared();files.Remove(Group+"-A.outcome");CopyCommitCommands();Check(sends==0,"Follower waits for predecessor broker-confirmed fill");
 Reset();Prepared();entryOK=false;CopyCommitCommands();Check(sends==0&&files[Group+"-B.outcome"].StartsWith("rejected|")&&files.ContainsKey(Group+".halt"),"Local follower rejection halts further submissions");
 Reset();Prepared();deferFill=true;CopyCommitCommands();copySendingGroup=Group;CopyRecordRequestResult("AG-test",998,0);copySendingGroup="";Check(files[Group+"-B.outcome"].StartsWith("uncertain|")&&files.ContainsKey(Group+".halt"),"Timeout persists uncertainty and stops group");
 orderVisible=true;volume=1;CopyRecoverEntries();Check(sends==1&&files[Group+"-B.outcome"].StartsWith("filled|")&&files.ContainsKey(Group+".halt"),"Late verified fill updates outcome without restarting halted group");
 Reset();Prepared();files[Group+"-B.claimed"]="CLAIMED";CopyCommitCommands();Check(sends==0,"Crash after durable claim cannot duplicate delivery");
 Reset();Link();mobile=true;Action(130,0);CopySynchronize();Check(volume==2&&closes==0&&changes==0&&partialSends==0,"Mobile-origin position ignores copied close and TP action");mobile=false;
 Reset();Link();Action(130,0);selection="A";CopySynchronize();Check(volume==2&&closes==0&&changes==0,"Copy OFF cannot flatten an existing position");
 Reset();copyId="A";copyGroup=Group;copyMembers="A;B";Prepared();files.Remove(Group+".commit");confirmExpires=104;deferFill=true;CopyExecuteConfirmed(true,1,90,120,"");
 orderVisible=true;volume=1;now=105;CopyRecoverEntries();Check(copyLinks.Length==1&&!files.ContainsKey(Group+".commit"),"Source recovery cannot extend original review expiry");
 Reset();Prepared();deferFill=true;CopyCommitCommands();orderVisible=true;volume=1;orderState=5;CopyRecoverEntries();Check(copyLinks.Length==0,"Unfinished partial broker order cannot finalize original fill volume");
 orderState=ORDER_STATE_FILLED;CopyRecoverEntries();Check(copyLinks.Length==1&&sends==1,"Final broker order state completes deferred copy reconciliation");
 Reset();Prepared();deferFill=true;CopyCommitCommands();orderVisible=true;volume=1;brokerComment="broker rewrote comment";string entry=copyId+"-"+Group+".entry";files[entry]=files[entry].Replace("|0|1|100","|7|1|100");CopyRecoverEntries();Check(copyLinks.Length==1,"Durable broker order identifier recovers a rewritten comment");
 Reset();Prepared();files[Group+"-B.review"]="READY,160,1,EURUSD,0,90,0.5";deferFill=true;CopyCommitCommands();orderVisible=true;volume=1;CopyRecoverEntries();Check(copyLinks.Length==1&&brokerSide==1,"SELL copy request recovers with exact broker direction");
 Reset();Prepared();deferFill=true;CopyCommitCommands();orderVisible=true;requestLots=filledLots=2;exitLots=1;volume=1;CopyRecoverEntries();
 Check(copyLinks.Length==1&&copyLinks[0].initial==2,"Reduced late follower restores original opening fill volume");
 CopySynchronize();Check(files[Group+"-B.reduction"]==CopyNumber(.5),"Recovered pre-link reduction propagates against original volume");
 Reset();Prepared();deferFill=true;CopyCommitCommands();orderVisible=true;volume=1;commitStopOK=false;allowed=false;CopyRecoverEntries();Check(volume==1&&copyLinks.Length==0,"Recovery cannot force-close when account management permissions are disabled");
 // Defect acceptance checks use production request binding/reconciliation.
 Reset();Prepared();deferFill=true;CopyCommitCommands();
 Check(sends==1&&copyLinks.Length==0&&files.ContainsKey(copyId+"-"+Group+".entry"),"Late follower association persisted before broker visibility");
 copyLinks=new CopyLink[0];copySendingGroup=copySendingSource="";orderVisible=true;volume=1;deferFill=false;CopyCommitCommands();
 Check(sends==1&&copyLinks.Length==1&&copyLinks[0].initial==1,"Late follower fill links after restart without resubmission");
 CopyCommitCommands();Check(sends==1&&copyLinks.Length==1,"Recovered follower reconciliation is idempotent");
 Reset();copyId="A";copyGroup=Group;copyMembers="A;B";Prepared();files.Remove(Group+".commit");deferFill=true;CopyExecuteConfirmed(true,1,90,120,"");
 Check(sends==1&&copyLinks.Length==0&&!files.ContainsKey(Group+".commit"),"Uncertain source cannot prematurely commit followers");
 orderVisible=true;volume=1;now=105;Fresh();CopyRecoverEntries();
 Check(copyLinks.Length==1&&files[Group+".commit"]=="115"&&sends==1,"Late source recovers exact link with original acknowledgement deadline");
 Reset();copyId="A";copyGroup=Group;copyMembers="A;B";Prepared();files.Remove(Group+".commit");deferFill=true;CopyExecuteConfirmed(true,1,90,120,"");
 orderVisible=true;volume=1;now=116;CopyRecoverEntries();
 Check(copyLinks.Length==1&&!files.ContainsKey(Group+".commit"),"Expired source links for management without fresh follower entries");
 Reset();copyId="A";copyGroup=Group;copyMembers="A;B";Prepared();files.Remove(Group+".commit");deferFill=true;CopyExecuteConfirmed(true,1,90,120,"");
 orderVisible=true;exitLots=1;volume=0;CopyRecoverEntries();
 Check(copyLinks.Length==1&&!files.ContainsKey(Group+".commit")&&copyLinks[0].initial==1,"Already closed source recovers lifecycle link without opening followers");
 Reset();copyId="A";copyGroup=Group;copyMembers="A;B";Prepared();files.Remove(Group+".commit");deferFill=true;CopyExecuteConfirmed(true,2,90,120,"");
 orderVisible=true;exitLots=1;volume=1;CopyRecoverEntries();
 Check(copyLinks.Length==1&&copyLinks[0].initial==2&&!files.ContainsKey(Group+".commit"),"Reduced late source retains original fill volume and cannot fan out");
 Reset();Prepared();deferFill=true;CopyCommitCommands();orderVisible=true;requestLots=2;filledLots=1;orderState=ORDER_STATE_CANCELED;volume=1;CopyRecoverEntries();
 Check(copyLinks.Length==1&&copyLinks[0].initial==1,"Final partial fill uses executed volume rather than requested volume");
 Reset();Prepared();deferFill=true;CopyCommitCommands();orderVisible=true;volume=1;brokerComment="unrelated";CopyRecoverEntries();
 Check(copyLinks.Length==0&&sends==1,"Same symbol and SL cannot substitute an unrelated broker request");
 brokerComment="AG-test";brokerSymbol="GBPUSD";CopyRecoverEntries();Check(copyLinks.Length==0,"Recovered broker symbol must match durable request");
 brokerSymbol="EURUSD";propertyError=true;CopyRecoverEntries();Check(copyLinks.Length==0,"Incomplete broker properties keep recovery pending");
 propertyError=false;accountLock=true;CopyRecoverEntries();Check(copyLinks.Length==0,"Recovery cannot race another account submission");accountLock=false;
 CopyRecoverEntries();Check(copyLinks.Length==1&&sends==1,"Broker history recovery resumes after temporary failures");
 Reset();Prepared();associationOK=false;CopyCommitCommands();Check(sends==0,"Missing durable copy association blocks broker send");
 Reset();Prepared();deferFill=true;CopyCommitCommands();orderVisible=true;volume=1;persistOK=false;CopyRecoverEntries();
 Check(!files.ContainsKey(copyId+"-"+Group+".entry.resolved"),"Unsaved recovery link remains retryable");
 persistOK=true;CopyRecoverEntries();Check(files.ContainsKey(copyId+"-"+Group+".link")&&sends==1,"Recovered link storage failure retries without duplicate send");
 Reset();Prepared();deferFill=true;CopyCommitCommands();orderVisible=true;volume=1;commitStopOK=false;CopyRecoverEntries();Check(volume==0&&copyLinks.Length==0,"Unrecoverable exact original SL forces closure before linking");
 Reset();Link();files[Group+"-A.reduction"]=CopyNumber(.5);Action(109.99,1);CopySynchronize();CopySynchronize();
 Check(volume==1&&partialSends==1&&tp==120&&sl==90&&copyLinks[0].seen=="","Rejected sub-1R TP cannot stall or repeat independent durable half-close");
 Action(130,.5);CopySynchronize();Check(volume==1&&tp==130&&copyLinks[0].seen=="seq","Pending TP can finish after independent close without another reduction");
 Reset();Link();files[Group+"-A.reduction"]=CopyNumber(.5);Action(0,1);CopySynchronize();Check(volume==1&&tp==120,"Malformed target cannot block independent partial close");
 Reset();Link();files[Group+"-A.reduction"]=CopyNumber(.5);files[Group+".action"]="seq,A,130,invalid,100";CopySynchronize();Check(volume==1&&tp==120&&copyLinks[0].seen=="","Invalid action fraction cannot block durable reduction or acknowledge target");
 Reset();files["prepare-B-A.csv"]=Group+",160,EURUSD,1,90,0.5,A";files[Group+".members"]="A;B";prepareOK=false;CopyPrepareCommands();prepareOK=true;CopyPrepareCommands();
 Check(files[Group+"-B.review"].StartsWith("READY,160,1"),"Temporary BLOCKED preparation recovers within original draft");
 plannedLots=2;CopyPrepareCommands();Check(files[Group+"-B.review"].StartsWith("READY,160,1"),"READY follower volume cannot silently increase within acknowledgement");
 Reset();files["prepare-B-A.csv"]=Group+",160,EURUSD,1,90,0.5,A";files[Group+".members"]="A;B";prepareOK=false;CopyPrepareCommands();prepareOK=true;files[Group+".commit"]="115";CopyPrepareCommands();
 Check(files[Group+"-B.review"].StartsWith("BLOCKED"),"Committed group cannot gain a previously blocked follower");
 Reset();Check(CopyClaim("atomic.claimed")&&!CopyClaim("atomic.claimed"),"Exclusive durable claim cannot overwrite an existing send claim");claimLocked=true;Check(!CopyClaim("busy.claimed"),"Concurrent terminal claim fails closed while another writer holds the file");claimLocked=false;
 Reset();copyId="A";copyGroup=Group;copyMembers="A;B";string reason="";
 files["members.csv"]=selection.Split(';')[1]+",456789,Broker-Demo";
 Check(!CopyReviewReady(ref reason)&&reason.Contains("456789 @ Broker-Demo")&&reason.Contains("draft retained"),"Missing follower review names the account and retains the source draft");
 CopyExecuteConfirmed(true,1,90,120,"");Check(sends==0&&copyGroup==Group&&!files.ContainsKey(Group+"-"+copyId+".claimed"),"Unavailable follower creates no source order, claim or deferred submission");
 Prepared();Check(CopyReviewReady(ref reason),"All prepared members permit confirmation");selection="B";Check(!CopyReviewReady(ref reason),"Toggle change invalidates group review");
 Reset();copyId="A";copyGroup=Group;copyMembers="A;B";Prepared();files[Group+"-B.review"]="READY,160,0,EURUSD,1,90,0.5";Check(!CopyReviewReady(ref reason),"Zero follower volume cannot authorize a group");
 files[Group+"-B.review"]="READY,160,1,GBPUSD,1,90,0.5";Check(!CopyReviewReady(ref reason),"Wrong follower symbol cannot authorize a group");
 files[Group+"-B.review"]="READY,160,1,EURUSD,1,91,0.5";Check(!CopyReviewReady(ref reason),"Changed follower stop invalidates group acknowledgement");
 files[Group+"-B.review"]="READY,160,1,EURUSD,0,90,0.5";Check(!CopyReviewReady(ref reason),"Opposite follower direction cannot authorize a group");
 files[Group+"-B.review"]="READY,160,1,EURUSD,1,90,1";Check(!CopyReviewReady(ref reason),"Changed follower risk invalidates group acknowledgement");
 Reset();Prepared();files[Group+"-B.review"]="READY,160,1,EURUSD,2,90,0.5";CopyCommitCommands();Check(sends==0,"Malformed direction cannot send follower");
 Reset();Prepared();files[Group+"-B.review"]="READY,160,1,EURUSD,1,90,1.01";CopyCommitCommands();Check(sends==0,"Over-limit follower risk cannot send");
 Reset();Prepared();files[Group+"-B.review"]="READY,160,0,EURUSD,1,90,0.5";CopyCommitCommands();Check(sends==0,"Zero follower volume cannot send");
 Reset();Prepared();CopyCommitCommands();Check(sends==1&&sentLots==1&&manualRiskPercent==1,"Copied entry uses reviewed per-account lots and restores local risk settings");CopyCommitCommands();Check(sends==1,"Durable claim prevents duplicate sends");
 volume=0;CopyCommitCommands();Check(sends==1,"Closed copied trade cannot reopen from stale command");
 Reset();Prepared();now=116;CopyCommitCommands();Check(sends==0,"Expired commitment cannot open follower");
 Reset();Prepared();selection="B";CopyCommitCommands();Check(sends==0,"Changed membership after commit prevents entry");
 Reset();Prepared();volume=1;CopyCommitCommands();Check(sends==1&&copyLinks.Length==1&&linkedTicket==43,"Second follower entry receives its own link");
 Reset();Prepared();volume=1;priorPositions=1;CopyCommitCommands();Check(sends==0&&copyLinks.Length==0,"Full instrument never links an existing position");
 Reset();Prepared();volume=1;entryOK=false;CopyCommitCommands();Check(sends==0&&copyLinks.Length==0,"Rejected second entry cannot link existing same-stop position");
 Reset();copyId="A";copyGroup=Group;copyMembers="A;B";Prepared();files.Remove(Group+".commit");volume=1;CopyExecuteConfirmed(true,1,90,120,"");Check(sends==1&&linkedTicket==43&&files.ContainsKey(Group+".commit"),"Second source entry commits its own linked group");
 Reset();copyId="A";copyGroup=Group;copyMembers="A;B";Prepared();files.Remove(Group+".commit");volume=1;entryOK=false;CopyExecuteConfirmed(true,1,90,120,"");Check(!files.ContainsKey(Group+".commit")&&copyLinks.Length==0,"Rejected source entry cannot commit an existing same-stop position");
 Reset();Prepared();persistOK=false;CopyCommitCommands();Check(sends==0,"Failed durable claim cannot send order");
 Reset();files["prepare-B-A.csv"]=Group+",160,EURUSD,1,90,0.5,A";files[Group+".members"]="A;B";CopyPrepareCommands();Check(files[Group+"-B.review"].StartsWith("READY,160,1")&&sends==0&&manualRiskPercent==1,"Preparation sizes without ordering or changing user parameters");
 Reset();files["prepare-B-A.csv"]=Group+",160,GBPUSD,1,90,0.5,A";files[Group+".members"]="A;B";CopyPrepareCommands();Check(!files.ContainsKey(Group+"-B.review"),"Wrong chart symbol cannot prepare another instrument");
 Reset();files["prepare-B-A.csv"]=Group+",160,EURUSD,1,90,0.5,A";files[Group+".members"]="A;B";prepareOK=false;CopyPrepareCommands();Check(files[Group+"-B.review"].StartsWith("BLOCKED"),"Follower execution guard blocks group readiness");
 Reset();Link();Action(130,.5);CopySynchronize();Check(tp==130&&sl==90&&Math.Abs(volume-1)<1e-8&&copyLinks[0].seen=="seq","Exact TP and proportional partial exit preserve authoritative stop");CopySynchronize();Check(partialSends==1&&changes==1,"Applied adjustment does not echo or repeat");
 Reset();Link();Action(130,1);brokerOK=false;CopySynchronize();Check(tp==120&&copyLinks[0].seen=="","Rejected TP retains protection and pending retry");brokerOK=true;CopySynchronize();Check(tp==130&&copyLinks[0].seen=="seq","Rejected TP retries when broker permits");
 Reset();Link();Action(130.001,1);CopySynchronize();Check(tp==120&&changes==0,"Off-tick TP rejected without rounding");
 Reset();Link();Action(109.99,1);CopySynchronize();Check(tp==120&&changes==0&&sl==90,"Copied target below 1R rejected without changing SL");
 Reset();Link();Action(110,1);CopySynchronize();Check(tp==110&&sl==90,"Copied target at 1R accepted with locked SL");
 Reset();Link();Action(120,0);partialFill=true;CopySynchronize();Check(volume==1&&copyLinks[0].seen=="","Partial full-close result remains pending");partialFill=false;CopySynchronize();Check(volume==0&&copyLinks[0].seen=="seq","Full close retries remaining volume");
 Reset();Link();Action(120,.5);partialFill=true;CopySynchronize();Check(Math.Abs(volume-1.5)<1e-8&&copyLinks[0].seen=="","Partial partial-exit result remains pending");partialFill=false;CopySynchronize();Check(Math.Abs(volume-1)<1e-8&&copyLinks[0].seen=="seq","Proportional partial exit retries remainder without over-closing");
 Reset();Link();Action(130,1);selection="A";CopySynchronize();Check(tp==120&&changes==0,"Disabled follower ignores adjustments");
 Reset();Link();Action(130,1);allowed=false;CopySynchronize();Check(tp==120&&changes==0,"Demo and execution permission guard prevents management");
 Reset();Link();tp=140;CopySynchronize();Check(files[Group+".action"].Contains(",B,140,1,"),"Manual TP edit on follower broadcasts to original group");
 Reset();Link();volume=0;CopySynchronize();Check(files[Group+".action"].Contains(",B,120,0,"),"Closed linked position broadcasts closure without opening orders");
 Reset();Link();volume=0;historyOK=false;CopySynchronize();Check(!files.ContainsKey(Group+".action"),"Missing position plus unavailable broker history cannot flatten other accounts");
 historyOK=true;closedHistory=1;CopySynchronize();Check(!files.ContainsKey(Group+".action"),"Partial broker exit cannot be mistaken for full closure during startup");
 closedHistory=2;CopySynchronize();Check(files.ContainsKey(Group+".action"),"Confirmed lifecycle closure resumes synchronization after history loads");
}
}
"@
$accountA='A'*24; $accountB='B'*24
$fixture=$fixture.Replace('"A;B"','"'+$accountA+';'+$accountB+'"').Replace('"A"','"'+$accountA+'"').Replace('"B"','"'+$accountB+'"')
$fixture=$fixture.Replace('-B.review','-'+$accountB+'.review').Replace('prepare-B-A.csv','prepare-'+$accountB+'-'+$accountA+'.csv').Replace(',A"',','+$accountA+'"').Replace('seq,A,','seq,'+$accountA+',').Replace(',B,',','+$accountB+',')
$fixture=$fixture.Replace('-A.reduction','-'+$accountA+'.reduction').Replace('-B.reduction','-'+$accountB+'.reduction')
$fixture=$fixture.Replace('A,123456,Demo',$accountA+',123456,Demo').Replace('B,123456,Demo',$accountB+',123456,Demo').Replace('-A.outcome','-'+$accountA+'.outcome')
$fixture=$fixture.Replace('-B.outcome','-'+$accountB+'.outcome').Replace('-B.preflight','-'+$accountB+'.preflight').Replace('-B.claimed','-'+$accountB+'.claimed').Replace('A.handshake',$accountA+'.handshake').Replace('B.handshake',$accountB+'.handshake')
Add-Type -IgnoreWarnings -TypeDefinition $fixture
[AccountCopyFixture]::Run()

