$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$quoteClock=(Get-Content (Join-Path $root 'src/ea/QuoteClock.mqh') -Raw).Replace('long QuoteClock(', 'static long QuoteClock(')
$source=Get-Content (Join-Path $root 'src/ea/StopLock.mqh') -Raw
$source=$source.Replace('double &lease','ref double lease').Replace('AcquireProtectionLease(lease)','AcquireProtectionLease(ref lease)')
$source=[regex]::Replace($source,'(?m)^(int protectionHandle|long protectionFence)','$0_PLACEHOLDER')
$source=$source.Replace('int protectionHandle_PLACEHOLDER','static int protectionHandle').Replace('long protectionFence_PLACEHOLDER','static long protectionFence')
$source=[regex]::Replace($source,'(?m)^(string|double|bool|void|PositionOriginState) (\w+)\(','static $1 $2(')
$source=$source.Replace('uint ','uint ').Replace('Print("STOP LOCK: restored committed SL for #",ticket);','Print("restored");')
$source=$source.Replace('MqlTick tick;','MqlTick tick=new MqlTick();').Replace('SymbolInfoTick(symbol,tick)','SymbolInfoTick(symbol,ref tick)')
Add-Type -TypeDefinition @"
using System; using System.Collections.Generic;
public static class StopLockFixture {
const int POSITION_IDENTIFIER=1,POSITION_TYPE=2,POSITION_TYPE_BUY=0,POSITION_SYMBOL=3,POSITION_SL=4,POSITION_TP=5,POSITION_PRICE_OPEN=6;
const int POSITION_REASON=8,POSITION_REASON_CLIENT=0,POSITION_REASON_MOBILE=1,POSITION_REASON_WEB=2,POSITION_REASON_EXPERT=3;
const PositionOriginState ORIGIN_ALLOWED=PositionOriginState.ORIGIN_ALLOWED,ORIGIN_MOBILE=PositionOriginState.ORIGIN_MOBILE,ORIGIN_UNKNOWN=PositionOriginState.ORIGIN_UNKNOWN;
static int origin=POSITION_REASON_EXPERT,metadataError=0;static bool originAvailable=true;
static void ResetLastError(){metadataError=0;}static int GetLastError(){return metadataError;}
const int ACCOUNT_MARGIN_MODE=1,ACCOUNT_MARGIN_MODE_RETAIL_HEDGING=2,DEAL_ENTRY=1,DEAL_REASON=2,DEAL_ENTRY_IN=0,DEAL_ENTRY_INOUT=2,DEAL_REASON_MOBILE=1;
static bool netting=false,mobileAddition=false;
static long AccountInfoInteger(int key){return netting?0:ACCOUNT_MARGIN_MODE_RETAIL_HEDGING;}
static int HistoryDealsTotal(){return mobileAddition?2:1;}static ulong HistoryDealGetTicket(int index){return (ulong)index+1;}
const int DEAL_TYPE=3,DEAL_POSITION_ID=4,DEAL_TIME_MSC=5,DEAL_ORDER=6,DEAL_VOLUME=7,DEAL_TYPE_BUY=0,DEAL_TYPE_SELL=1,DEAL_REASON_CLIENT=0,DEAL_REASON_WEB=2,DEAL_REASON_EXPERT=3;
static long HistoryDealGetInteger(ulong deal,int key){return key==DEAL_TYPE?0:key==DEAL_POSITION_ID?id:key==DEAL_TIME_MSC?100:key==DEAL_ORDER?(opening?1:2):key==DEAL_ENTRY?DEAL_ENTRY_IN:mobileAddition&&deal==2?DEAL_REASON_MOBILE:3;}
static double HistoryDealGetDouble(ulong deal,int key){return 1;}
const int FILE_COMMON=64,FILE_BIN=128,SEEK_SET=0,ACCOUNT_SERVER=2,ACCOUNT_LOGIN=3;
static string AccountInfoString(int key){return "Broker";}
static int StringLen(string value){return value.Length;}static int StringGetCharacter(string value,int i){return value[i];}static string StringFormat(string format,int value){return value.ToString("x4");}static string StringFormat(string format,uint a,uint b){return a.ToString("x8")+b.ToString("x8");}static string StringSubstr(string text,int start){return text.Substring(start);}static int StringFind(string text,string part){return text.IndexOf(part,StringComparison.Ordinal);}
static long StringToInteger(string value){long number;return long.TryParse(value,out number)?number:0;}
static bool FileDelete(string path,int flags){return persist&&files.Remove(Normal(path));}
static bool ownerBlocked=false;static int readColumn=0;static long epoch=0;static Dictionary<int,string> handles=new Dictionary<int,string>();static int handleNext=0;
static string Normal(string p){return p.Substring(p.LastIndexOf('\\')+1);}
static int FileOpen(string path,int mode){return FileOpen(path,mode,',');}
static long FileSize(int handle){return epoch==0?0:8;}static long FileReadLong(int handle){return epoch;}static void FileWriteLong(int handle,long value){epoch=value;}static void FileSeek(int handle,long at,int origin){}

const int FILE_READ=1,FILE_WRITE=2,FILE_CSV=4,FILE_ANSI=8,FILE_SHARE_READ=16,INVALID_HANDLE=-1,FILE_REWRITE=32,FILE_SHARE_WRITE=256;
const int ORDER_POSITION_ID=1,ORDER_STATE=2,ORDER_STATE_FILLED=1,ORDER_STATE_PARTIAL=2,ORDER_SL=3;
const uint TRADE_RETCODE_DONE=1,TRADE_RETCODE_NO_CHANGES=2;
static Dictionary<string,double> globals=new Dictionary<string,double>();static Dictionary<string,string> files=new Dictionary<string,string>();
static bool open=true,limits=true,persist=true,restore=true,close=true,partial=false,history=false,journal=false,opening=true,corruptWrite=false;
static double sl=96,tp=108,original=96,entry=100,bid=100,ask=100.1,step=.01;static int side;static bool quote=true;static long age;const int InpMaxQuoteAgeSeconds=30;static int modifications,closes;static long id=1;static string file,issue="";
static bool PositionSelectByTicket(ulong t){return open;}static long PositionGetInteger(int k){if(k==POSITION_REASON){if(!originAvailable)metadataError=1;return origin;}return k==POSITION_IDENTIFIER?id:side;}
static string PositionGetString(int k){return "TEST";}static double PositionGetDouble(int k){return k==POSITION_SL?sl:k==POSITION_TP?tp:entry;}
static bool MathIsValidNumber(double d){return !double.IsNaN(d)&&!double.IsInfinity(d);}
static string StateKey(long i,string f){return i+f;}static double State(long i,string f){double d;return globals.TryGetValue(StateKey(i,f),out d)?d:0;}
static void SaveState(long i,string f,double d){globals[StateKey(i,f)]=d;}
static long GlobalVariableSet(string k,double d){globals[k]=d;return 1;}static void GlobalVariablesFlush(){}
static long ChartID(){return 1;}static long TimeLocal(){return 100;}
static bool GlobalVariableCheck(string k){return globals.ContainsKey(k);}static double GlobalVariableGet(string k){return globals[k];}
static bool GlobalVariableTemp(string k){globals[k]=0;return true;}
static bool GlobalVariableSetOnCondition(string k,double value,double expected){if(globals[k]!=expected)return false;globals[k]=value;return true;}
static int FileOpen(string p,int mode,char delimiter){p=Normal(p);file=p;readColumn=0;if(p=="owner.bin"&&ownerBlocked)return -1;if(!persist||((mode&FILE_READ)!=0&&(mode&FILE_WRITE)==0&&!files.ContainsKey(p)))return -1;handles[++handleNext]=p;return handleNext;}
static bool FileIsExist(string p,int flags=0){p=Normal(p);return p=="migration.complete"||files.ContainsKey(p);}static bool FileMove(string a,int flags,string b,int rewrite){if(!persist)return false;a=Normal(a);b=Normal(b);files[b]=corruptWrite?"0":files[a];files.Remove(a);return true;}
static bool FileCopy(string src,int sflags,string dst,int dflags){if(!persist)return false;src=Normal(src);dst=Normal(dst);if(!files.ContainsKey(src)&&src!="migration.complete")return false;files[dst]=files.ContainsKey(src)?files[src]:"1";return true;}
static string FileReadString(int f){var columns=files[handles[f]].Split(',');return readColumn<columns.Length?columns[readColumn++]:"";}static uint FileWrite(int f,params string[] values){files[handles[f]]=string.Join(",",values);return 1;}
static void FileFlush(int f){}static void FileClose(int f){}static double StringToDouble(string s){double value;return double.TryParse(s,out value)?value:0;}
static string DoubleToString(double d,int precision){return d.ToString("R");}static string IntegerToString(long d){return d.ToString();}
static bool LoadPlan(long i){if(journal)SaveState(i,"sl",original);return journal;}
static bool HistorySelectByPosition(long i){return history;}static int HistoryOrdersTotal(){return 1;}
static ulong HistoryOrderGetTicket(int i){return opening?1u:2u;}static long orderFinalState=ORDER_STATE_FILLED;static long HistoryOrderGetInteger(ulong o,int k){return k==ORDER_POSITION_ID?(o==(ulong)id?id:0):orderFinalState;}
static double HistoryOrderGetDouble(ulong o,int k){return original;}
struct MqlTick {public double bid,ask;public long time;}static bool SymbolInfoTick(string s,ref MqlTick t){t.bid=bid;t.ask=ask;t.time=100-age;return quote;}$quoteClock
static long TimeCurrent(){return TimeTradeServer();}
static long TimeTradeServer(){return 100;}
static double RoundPrice(string s,double p,int d){return Math.Round((d>0?Math.Ceiling(Math.Round(p/step,10)):Math.Floor(Math.Round(p/step,10)))*step,8);}
static bool ValidLevels(string s,bool buy,double stop,double target){return limits;}
static void WaitFor(string s){issue=s;}static void Print(params object[] s){}
class Trade {
 public void SetTypeFillingBySymbol(string s){}
 public bool PositionModify(ulong t,double stop,double target){modifications++;if(restore){sl=stop;tp=target;}return restore;}
 public bool PositionClose(ulong t){closes++;if(close&&!partial)open=false;return close;}
 public uint ResultRetcode(){return partial?3u:1u;}public string ResultRetcodeDescription(){return "broker result";}
}
static Trade trade=new Trade();
$source
static void Check(bool b,string s){if(!b)throw new Exception(s);Console.WriteLine("PASS "+s);}
static void Reset(){ownerBlocked=false;protectionHandle=INVALID_HANDLE;protectionDepth=0;epoch=0;handles.Clear();netting=mobileAddition=false;origin=POSITION_REASON_EXPERT;originAvailable=true;metadataError=0;globals.Clear();files.Clear();open=limits=persist=restore=close=opening=true;partial=history=journal=corruptWrite=false;sl=original=96;tp=108;entry=100;bid=100;ask=100.1;step=.01;side=0;quote=true;age=0;modifications=closes=0;issue="";id=1;double lease=0;AcquireProtectionLease(ref lease);}
public static void Run(){
Reset();history=true;orderFinalState=99;sl=0;
Check(EnforceCommittedStop(1)&&sl==96&&closes==0,"Verified opening fill recovers SL after cancelled unfilled remainder");
orderFinalState=ORDER_STATE_FILLED;
Reset();CommitStop(1,96);bid=104;ask=104.1;ProtectHalfwayProfit(1);
globals.Clear();sl=96;Check(EnforceCommittedStop(1)&&sl==100.40,"Independent terminal-local mirrors cannot regress shared accepted profit stop");

Reset();netting=history=mobileAddition=true;sl=0;
Check(!EnforceCommittedStop(1)&&open&&closes==0,"Mobile addition to EA netting position leaves entire mixed position untouched");
Reset();netting=true;sl=0;
Check(!EnforceCommittedStop(1)&&open&&closes==0,"Netting origin reconciliation waits for history without closing");
history=true;Check(EnforceCommittedStop(1)&&sl==96,"Confirmed non-mobile netting position retains exact stop recovery");
Reset();origin=POSITION_REASON_MOBILE;sl=tp=0;
Check(!EnforceCommittedStop(1)&&open&&closes==0&&modifications==0&&files.Count==0,"Mobile entry without SL/TP remains open and unmanaged");
Check(!ForceCloseUnprotected(1,"missing stop")&&open&&closes==0,"Direct forced-close path cannot close mobile entry");
Check(!CommitStop(1,96)&&files.Count==0,"Mobile entry cannot acquire an AutoGuard stop lock");
Reset();CommitStop(1,96);files[StateKey(1,"forcedClose")+".csv"]="1";origin=POSITION_REASON_MOBILE;sl=0;globals.Clear();
Check(!EnforceCommittedStop(1)&&open&&closes==0&&sl==0,"Restart ignores old forced-close intent and lock for mobile origin");
Reset();origin=POSITION_REASON_MOBILE;bid=110;ask=110.1;
Check(!ProtectQuarterRisk(1)&&!ProtectHalfwayProfit(1)&&sl==96&&modifications==0,"Mobile entries never receive 25% or 50% stop changes");
Reset();originAvailable=false;sl=0;
Check(!EnforceCommittedStop(1)&&open&&closes==0,"Unavailable origin metadata waits without closing a possible mobile trade");
originAvailable=true;Check(!EnforceCommittedStop(1)&&!open,"Confirmed EA origin resumes required missing-stop protection");
foreach(int reason in new[]{POSITION_REASON_CLIENT,POSITION_REASON_WEB,POSITION_REASON_EXPERT}) {Reset();origin=reason;Check(PositionAutomationAllowed(1),"Non-mobile origin retains existing coverage: "+reason);}
Reset();CommitStop(1,96);bid=101.999;ask=102.1;
Check(ProtectQuarterRisk(1)&&sl==96&&modifications==0,"BUY below 25% uses Bid, not Ask");
bid=102;Check(ProtectQuarterRisk(1)&&sl==99&&tp==108&&modifications==1,"BUY 25% threshold leaves 25% original loss distance");
bid=103;Check(ProtectQuarterRisk(1)&&sl==99&&modifications==1,"Quarter stage never repeats or trails");
globals.Clear();sl=96;Check(EnforceCommittedStop(1)&&sl==99&&OriginalLockedStop(1)==96,"Restart restores reduced stop and retains original risk");
bid=104;ask=104.1;Check(ProtectHalfwayProfit(1)&&sl==100.40&&tp==108,"50% profit transition follows quarter reduction");
sl=0;Check(EnforceCommittedStop(1)&&sl==100.40&&ProtectQuarterRisk(1)&&sl==100.40,"Profit lock supersedes quarter lock and never regresses");
Reset();side=1;sl=original=104;tp=92;CommitStop(1,104);bid=97.9;ask=98.001;
Check(ProtectQuarterRisk(1)&&sl==104&&modifications==0,"SELL below 25% uses Ask, not Bid");
ask=98;Check(ProtectQuarterRisk(1)&&sl==101&&tp==92,"SELL 25% leaves 25% original loss distance");
bid=95.9;ask=96;Check(ProtectHalfwayProfit(1)&&sl==99.60,"SELL retains 50% profit transition");
Reset();CommitStop(1,96);bid=102;ask=102.1;limits=false;
Check(ProtectQuarterRisk(1)&&sl==96&&modifications==0&&issue.Contains("waiting"),"Broker limits retain original protection and disclose retry");
limits=true;restore=false;Check(ProtectQuarterRisk(1)&&sl==96&&closes==0,"Rejected quarter move keeps original SL");
globals.Clear();restore=true;bid=101;ask=101.1;
Check(ProtectQuarterRisk(1)&&sl==99,"Quarter pending intent retries after restart and retracement");
Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,"quarterPending")+".csv",99);sl=99;
Check(EnforceCommittedStop(1)&&LockedStop(1)==99,"Crash after quarter broker acceptance recovers reduced lock");
Reset();CommitStop(1,96);bid=102;ask=102.1;persist=false;
Check(ProtectQuarterRisk(1)&&sl==96&&modifications==0,"Quarter persistence failure cannot send modification");
Reset();CommitStop(1,96);bid=102;ask=102.1;age=31;
Check(ProtectQuarterRisk(1)&&sl==96,"Quarter stale quote cannot trigger");
age=-1;Check(ProtectQuarterRisk(1)&&sl==96,"Quarter future quote cannot trigger");
age=0;quote=false;Check(ProtectQuarterRisk(1)&&sl==96,"Quarter missing quote cannot trigger");
Reset();CommitStop(1,96);bid=102;ask=102.1;tp=0;
Check(ProtectQuarterRisk(1)&&sl==96,"Missing TP cannot trigger quarter reduction");
Reset();sl=original=95.97;CommitStop(1,sl);bid=102;ask=102.1;
Check(ProtectQuarterRisk(1)&&sl==99,"BUY reduced-risk target rounds toward profit");
Reset();side=1;sl=original=104.03;tp=92;CommitStop(1,sl);bid=97.9;ask=98;
Check(ProtectQuarterRisk(1)&&sl==101,"SELL reduced-risk target rounds toward profit");
Reset();CommitStop(1,96);sl=99.5;bid=102;ask=102.1;
Check(ProtectQuarterRisk(1)&&sl==99.5&&modifications==0,"Quarter transition cannot loosen a tighter stop");
Reset();CommitStop(1,96);files[StateKey(1,"quarterSL")+".csv"]="0";
Check(!EnforceCommittedStop(1)&&!open,"Corrupt reduced-risk lock forces closure");
Reset();CommitStop(1,96);bid=104;ask=104.1;
Check(ProtectHalfwayProfit(1)&&ProtectQuarterRisk(1)&&sl==100.40&&modifications==1,"Gap past both triggers goes straight to profit stop");
Reset();history=true;Check(EnforceCommittedStop(1)&&sl==96&&modifications==0,"Opening broker SL locked without movement");
sl=0;Check(EnforceCommittedStop(1)&&sl==96&&tp==108,"Deleted stop restored exactly; TP retained");
foreach(double changed in new[]{90.0,98.0,102.0}){sl=changed;Check(EnforceCommittedStop(1)&&sl==96,"Widening, tightening and breakeven edit reverted: "+changed);}
Check(!CommitStop(1,95)&&LockedStop(1)==96,"Commit cannot overwrite locked stop");
SaveState(1,"lockedSL",90);sl=90;Check(EnforceCommittedStop(1)&&sl==96,"MT5 global-variable editor cannot override durable stop");
globals.Clear();sl=0;Check(EnforceCommittedStop(1)&&sl==96,"Restart and expired globals recover durable stop file");
Reset();journal=true;sl=0;Check(EnforceCommittedStop(1)&&sl==96,"Upgrade recovers original journal stop");
Reset();history=true;sl=0;Check(EnforceCommittedStop(1)&&sl==96,"Missing stop recovered from opening broker order");
Reset();sl=0;Check(!EnforceCommittedStop(1)&&!open&&modifications==0,"Unknown missing stop forced closed; no invented SL");
Reset();Check(!EnforceCommittedStop(1)&&!open,"Observed stop alone cannot become an authoritative original stop");
Reset();history=true;opening=false;Check(!EnforceCommittedStop(1)&&!open,"Closing broker order cannot supply the original stop");
Reset();corruptWrite=true;Check(!CommitStop(1,96),"Original stop commit verifies durable readback");
Reset();CommitStop(1,96);files[StopLockFile(1)]="0";history=true;Check(!EnforceCommittedStop(1)&&!open,"Corrupt original lock cannot revert to history or current stop");
Reset();CommitStop(1,96);sl=0;partial=true;Check(!EnforceCommittedStop(1)&&open&&closes==1,"Partial integrity closure persists its close decision");
globals.Clear();sl=96;partial=false;Check(!EnforceCommittedStop(1)&&!open&&closes==2,"Restart and recovered stop cannot cancel required remainder closure");
Reset();CommitStop(1,96);sl=0;limits=false;Check(!EnforceCommittedStop(1)&&!open,"Broker freeze/price crossing forces close without moving stop");
Reset();CommitStop(1,96);sl=90;restore=false;Check(!EnforceCommittedStop(1)&&!open,"Rejected restoration forces close");
Reset();CommitStop(1,96);sl=0;restore=close=false;Check(!EnforceCommittedStop(1)&&open&&issue.Contains("CRITICAL"),"Close failure visibly reported");
close=true;Check(!EnforceCommittedStop(1)&&!open&&closes==2,"Failed close retries on next pass");
Reset();CommitStop(1,96);sl=0;restore=false;partial=true;Check(!EnforceCommittedStop(1)&&open,"Partial close never reported as fully protected");
Reset();persist=false;Check(!EnforceCommittedStop(1)&&!open,"Persistence failure forces close even with observed SL");
Reset();CommitStop(1,96);id=2;sl=104;CommitStop(2,104);Check(EnforceCommittedStop(2)&&LockedStop(2)==104,"New position gets independent locked stop");
Reset();CommitStop(1,96);bid=103.999;ask=104.1;Check(ProtectHalfwayProfit(1)&&sl==96&&modifications==0,"BUY below 50%: spread cannot trigger early");
bid=104;ask=104.1;Check(ProtectHalfwayProfit(1)&&sl==100.40&&tp==108&&modifications==1,"BUY exact 50% locks entry plus 5% TP distance");
bid=107;Check(ProtectHalfwayProfit(1)&&sl==100.40&&modifications==1,"No trailing or repeat move beyond threshold");
sl=0;Check(EnforceCommittedStop(1)&&sl==100.40&&tp==108,"Deleted promoted stop restored; TP preserved");
globals.Clear();Check(EnforceCommittedStop(1)&&sl==100.40,"Promoted lock survives restart independent of journal");
sl=96;Check(EnforceCommittedStop(1)&&sl==100.40,"Original stop cannot replace promoted lock");
Reset();side=1;sl=original=104;tp=92;CommitStop(1,104);bid=95.9;ask=96.001;
Check(ProtectHalfwayProfit(1)&&sl==104&&modifications==0,"SELL Ask below 50% progress: Bid cannot trigger early");
ask=96;Check(ProtectHalfwayProfit(1)&&sl==99.60&&tp==92,"SELL exact 50% locks entry minus 5% TP distance");
Reset();CommitStop(1,96);bid=104;ask=104.1;limits=false;Check(ProtectHalfwayProfit(1)&&sl==96&&modifications==0,"Broker freeze defers promotion retaining original SL");
limits=true;restore=false;Check(ProtectHalfwayProfit(1)&&sl==96&&closes==0,"Rejected profit move retains original protection");
restore=true;bid=103;ask=103.1;Check(ProtectHalfwayProfit(1)&&sl==100.40,"Rejected move retries after retracement below 50%");
Reset();CommitStop(1,96);bid=104;ask=104.1;age=31;Check(ProtectHalfwayProfit(1)&&sl==96,"Stale quote cannot promote stop");
age=0;quote=false;Check(ProtectHalfwayProfit(1)&&sl==96,"Missing quote cannot promote stop");
Reset();CommitStop(1,96);bid=104;ask=104.1;age=-1;Check(ProtectHalfwayProfit(1)&&sl==96,"Future quote cannot promote stop");
Reset();CommitStop(1,96);bid=104;ask=104.1;persist=false;Check(ProtectHalfwayProfit(1)&&sl==96&&modifications==0,"Intent persistence failure never sends broker modification");
Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,"profitPending5")+".csv",100.40);sl=100.40;
Check(EnforceCommittedStop(1)&&LockedStop(1)==100.40&&sl==100.40,"Crash after broker acceptance recovers pending promotion");
Reset();sl=original=101;CommitStop(1,101);bid=104;ask=104.1;Check(ProtectHalfwayProfit(1)&&sl==101&&modifications==0,"Tighter original stop never loosened");
Reset();CommitStop(1,96);tp=108.1;bid=104.05;ask=104.15;Check(ProtectHalfwayProfit(1)&&sl==100.41,"Profit offset rounded toward profit to broker tick");
Reset();CommitStop(1,96);tp=0;bid=110;Check(ProtectHalfwayProfit(1)&&sl==96,"Missing TP cannot trigger arbitrary stop");
Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,"profitSL5")+".csv",100.40);files[StateKey(1,"profitSL5")+".csv"]="0";
Check(!EnforceCommittedStop(1)&&!open,"Unreadable promoted lock forces closure rather than loosening");
Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,"profitSL")+".csv",100.08);sl=100.08;bid=103;ask=103.1;
Check(EnforceCommittedStop(1)&&sl==100.08,"Upgrade retains previous 1% stop before migration");
restore=false;Check(ProtectHalfwayProfit(1)&&sl==100.08&&closes==0,"Rejected 5% upgrade keeps previous stop");
restore=true;Check(ProtectHalfwayProfit(1)&&sl==100.40&&LockedStop(1)==100.40,"Previously triggered position upgrades to 5% even after retracement");
globals.Clear();sl=100.08;Check(EnforceCommittedStop(1)&&sl==100.40,"Restart cannot regress migrated lock to 1%");
Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,"profitSL")+".csv",100.08);SaveStopPrice(StateKey(1,"profitPending5")+".csv",100.40);sl=100.40;
Check(EnforceCommittedStop(1)&&LockedStop(1)==100.40,"Crash during upgrade recovers new intent over previous 1% lock");
foreach(string legacy in new[]{"profitSL","profitSL25"}){
 Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,legacy)+".csv",100.20);sl=100.20;bid=103;ask=103.1;
 Check(EnforceCommittedStop(1)&&sl==100.20,"Existing accepted lock retained before upgrade: "+legacy);
 restore=false;Check(ProtectHalfwayProfit(1)&&sl==100.20&&closes==0,"Rejected upgrade retains accepted protection: "+legacy);
 restore=true;Check(ProtectHalfwayProfit(1)&&sl==100.40&&LockedStop(1)==100.40,"Accepted legacy lock upgrades after retracement: "+legacy);
 globals.Clear();sl=0;Check(EnforceCommittedStop(1)&&sl==100.40,"Upgraded lock restores after restart: "+legacy);
}
Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,"profitPending25")+".csv",100.20);sl=100.20;
Check(EnforceCommittedStop(1)&&LockedStop(1)==100.20,"Old version broker-accepted pending stop recovered before upgrade");
bid=103;ask=103.1;Check(ProtectHalfwayProfit(1)&&sl==100.40,"Recovered old pending stop upgrades to 5%");
Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,"profitSL25")+".csv",100.60);sl=100.60;bid=103;ask=103.1;
Check(EnforceCommittedStop(1)&&ProtectHalfwayProfit(1)&&sl==100.60&&modifications==0,"Upgrade never loosens a tighter accepted legacy lock");
Reset();side=1;sl=original=104;tp=92;CommitStop(1,104);SaveStopPrice(StateKey(1,"profitSL25")+".csv",99.80);sl=99.80;bid=96.9;ask=97;
Check(EnforceCommittedStop(1)&&ProtectHalfwayProfit(1)&&sl==99.60,"SELL accepted 2.5% lock upgrades to 5% after retracement");
Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,"profitSL25")+".csv",100.20);sl=100.20;origin=POSITION_REASON_MOBILE;bid=104;ask=104.1;
Check(!EnforceCommittedStop(1)&&!ProtectHalfwayProfit(1)&&sl==100.20&&modifications==0&&closes==0,"Migration cannot modify mobile-origin positions");
Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,"profitSL5")+".csv",100.40);files[StateKey(1,"quarterSL")+".csv"]="0";sl=100.40;
Check(EnforceCommittedStop(1)&&sl==100.40&&closes==0,"Superseded quarter file cannot invalidate authoritative profit protection");
}
}
"@
[StopLockFixture]::Run()

