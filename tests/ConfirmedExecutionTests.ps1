$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$quoteClock=(Get-Content (Join-Path $root 'src/ea/QuoteClock.mqh') -Raw).Replace('long QuoteClock(', 'static long QuoteClock(')
$ea=Get-Content -LiteralPath (Join-Path $root 'src\ea\AutoGuard.mq5') -Raw
$risk=Get-Content -LiteralPath (Join-Path $root 'src\ea\RiskModel.mqh') -Raw
$a=$ea.IndexOf('void ExecuteConfirmedEntry(')
$code=$ea.Substring($a,$ea.IndexOf('int panelWindow=-1',$a)-$a)
$code=$code.Replace('void ExecuteConfirmedEntry(', 'static void ExecuteConfirmedEntry(')
$code=$code.Replace('void ExecuteConfirmedEntryLocked(', 'static void ExecuteConfirmedEntryLocked(')
$code=$code.Replace('AcquireProtectionLease(protectionLease)','AcquireProtectionLease(ref protectionLease)')
$code=$code.Replace('AcquireEntryFileLock(reason)','AcquireEntryFileLock(ref reason)').Replace('BeginEntryIntent(sl,reason)','BeginEntryIntent(sl,ref reason)').Replace('ReconcileEntryIntent(pendingReason)','ReconcileEntryIntent(ref pendingReason)')
$a=$risk.IndexOf('bool RiskVolume(')
$code=$risk.Substring(0,$risk.IndexOf('// Informational baseline only.'))+$risk.Substring($a)+$code
$code=$code.Replace('bool FixedTarget(', 'static bool FixedTarget(').Replace('double RiskBudgetForStop(', 'static double RiskBudgetForStop(').Replace('double DraftStopFromChart(', 'static double DraftStopFromChart(').Replace('tickSize,tp,reason)','tickSize,ref tp,ref reason)')
$code=$code.Replace('string RiskText(', 'static string RiskText(').Replace('ENUM_ORDER_TYPE','int')
$code=$code.Replace('bool BrokerSizedVolume(', 'static bool BrokerSizedVolume(').Replace('lots,entry,margin)','lots,entry,ref margin)').Replace('nextLots,entry,nextMargin)','nextLots,entry,ref nextMargin)').Replace('minimum,marginCap,step,lots,loss,reason)','minimum,marginCap,step,ref lots,ref loss,ref reason)')
$code=$code.Replace('bool RiskVolume(', 'static bool RiskVolume(').Replace('bool BrokerRiskVolume(', 'static bool BrokerRiskVolume(').Replace('double PriceOnTick(', 'static double PriceOnTick(').Replace('bool PriceIsOnTick(', 'static bool PriceIsOnTick(')
$code=[regex]::Replace($code,'(double|string) &(\w+)','ref $1 $2')
$code=$code.Replace('MqlTick quote;','MqlTick quote=new MqlTick();').Replace('MqlTradeRequest request={}; MqlTradeCheckResult checked={};','MqlTradeRequest request=new MqlTradeRequest(); MqlTradeCheckResult checked=new MqlTradeCheckResult();')
$code=$code.Replace('EntryAllowed(reason)','EntryAllowed(ref reason)').Replace('SymbolInfoTick(_Symbol,quote)','SymbolInfoTick(_Symbol,ref quote)').Replace('safeLots,loss,reason)','ref safeLots,ref loss,ref reason)').Replace('OrderCheck(request,checked)','OrderCheck(request,ref checked)')
$code=$code.Replace('string reason;','string reason="";').Replace('double lots,sl,tp,riskPercent;','double lots=0,sl=0,tp=0,riskPercent=0;')
$code=$code.Replace('minimum,maximum,step,lots,loss,reason)','minimum,maximum,step,ref lots,ref loss,ref reason)').Replace('sl,profit)','sl,ref profit)')
$code=$code.Replace('MathAbs(','Math.Abs(').Replace('MathFloor(','Math.Floor(').Replace('MathCeil(','Math.Ceiling(').Replace('MathMin(','Math.Min(').Replace('MathMax(','Math.Max(')
$code=$code.Replace('EntryCostPerLot(reason)','EntryCostPerLot(ref reason)')
$code=$code.Replace('bool FinalRiskAllowed(', 'static bool FinalRiskAllowed(').Replace('riskPercent/100,reason)','riskPercent/100,ref reason)')
$code=$code.Replace('/distance*100,reason)','/distance*100,ref reason)')
$code=$code.Replace('ulong','UInt64').Replace('uint','UInt32')
$code=[regex]::Replace($code,'\bchecked\b','preflight')
$confirm=Get-Content -LiteralPath (Join-Path $root 'src\ea\ManualConfirm.mqh') -Raw
$handler=$confirm.Substring($confirm.IndexOf('bool HandleEntryConfirmation(')).Replace('bool HandleEntryConfirmation(', 'static bool HandleEntryConfirmation(').Replace('CopyExecuteConfirmed(', 'ExecuteConfirmedEntry(')
$handler=$handler.Replace('CopyReviewReady(copyReason)','CopyReviewReady(ref copyReason)')
Add-Type -TypeDefinition @"
using System;
public static class ConfirmedExecutionFixture {
static bool authorityAvailable=true;static bool AcquireProtectionLease(ref double lease){lease=1;return authorityAvailable;}static void ReleaseProtectionLease(double lease){}
static double dailyBudget=double.MaxValue;
static double costReserve=0;
static bool SpreadAllowed(double points,double percent,ref string reason){reason="spread defaults";return points<=InpMaxSpreadPoints&&percent<=InpMaxSpreadStopPercent;}
static double EntryCostPerLot(ref string reason){if(costReserve<0)reason="COST_DATA unavailable";return costReserve;}
static double DailyRiskBudget(double value,double minimumRisk=0){double target=Math.Min(value,dailyBudget);return minimumRisk>target&&minimumRisk<=Math.Min(value,dailyBudget*2)?minimumRisk:target;}
struct MqlTick {public double bid,ask; public long time;}
struct MqlTradeRequest {public int action,type,type_filling,deviation;public string symbol;public double volume,price,sl,tp;public UInt64 magic;}
struct MqlTradeCheckResult {public string comment;public UInt32 retcode;}
const int SYMBOL_TRADE_TICK_SIZE=1,SYMBOL_TRADE_TICK_VALUE_LOSS=2,SYMBOL_VOLUME_MIN=3,SYMBOL_VOLUME_MAX=4,SYMBOL_VOLUME_STEP=5,SYMBOL_FILLING_MODE=6;
const int ACCOUNT_BALANCE=1,REDUCED=0,TRADE_ACTION_DEAL=0,ORDER_TYPE_BUY=0,ORDER_TYPE_SELL=1,SYMBOL_FILLING_FOK=1,ORDER_FILLING_FOK=0,ORDER_FILLING_IOC=1;
const int SYMBOL_FILLING_IOC=2,SYMBOL_TRADE_EXEMODE=7,SYMBOL_TRADE_EXECUTION_MARKET=2,ORDER_FILLING_RETURN=2;
const UInt32 TRADE_RETCODE_DONE=0,TRADE_RETCODE_DONE_PARTIAL=1,TRADE_RETCODE_TIMEOUT=2,TRADE_RETCODE_CONNECTION=3,TRADE_RETCODE_PLACED=4;
const int DEAL_POSITION_ID=1,POSITION_IDENTIFIER=2;
const string _Symbol="TEST",lockName="lock"; const int _Digits=2;const double _Point=.01;
public static int InpRiskRegime=1,InpMaxQuoteAgeSeconds=30,InpMagicNumber=0;
public static double InpRewardRisk=2,InpMaxSpreadPoints=50,InpMaxSpreadStopPercent=20,bid=100,ask=100,balance=10000,lease;
static double manualRiskPercent=1;
static bool entryBusy,allowed=true,brokerOK=true,capacityFull=false,banned=false;static long quoteTime=1000;
static string panelMessage; static long guardChecked;
enum ENUM_TIMEFRAMES { H1 }
static bool confirmPending,confirmBuy=true,confirmValid=true;static string confirmPlanReason="Invalid SL";static double confirmLots=.33,confirmSL=97,confirmTP=107;
static string prefix="AutoGuard_",confirmSymbol=_Symbol,confirmWarning="acknowledged";
static string sidebarReviewKey="ack";static double chartStop=97;
const int OBJPROP_PRICE=0;
static int ObjectFind(int chart,string name){return 0;}
static double ObjectGetDouble(int chart,string name,int prop,int anchor){return chartStop;}
static long confirmExpires=1060;static ENUM_TIMEFRAMES confirmTimeframe=ENUM_TIMEFRAMES.H1;
static int ChartPeriod(int chart){return 0;}static void CancelEntryConfirmation(){confirmPending=false;}
static void ClearBlockedEntry(){}static void UpdateZones(){}
static bool groupReady=true;
static bool CopyReviewReady(ref string reason){reason="Linked demo is offline; draft retained";return groupReady;}
static int sends,openCount;static double sentSL,sentTP,sentLots;
static bool sharedLock=false,intentSaved=false,persistOK=true,sharedAvailable=true;
static string entryRequestToken="AG-request";
static bool AcquireEntryFileLock(ref string reason){sharedLock=sharedAvailable;return sharedLock;}
static void ReleaseEntryFileLock(){sharedLock=false;}
static bool BeginEntryIntent(double sl,ref string reason){if(!sharedLock)throw new Exception("Missing shared mutex");intentSaved=persistOK;return persistOK;}
static void RecordEntryResult(UInt32 code,UInt64 order){}
static bool associationAvailable=true;
static bool CopyBindRequest(string token,bool buy,double sl){if(!sharedLock||!intentSaved)throw new Exception("Association must be durable under account lock");return associationAvailable;}
static void CopyRecordRequestResult(string token,UInt32 code,UInt64 order){}
static bool ClearEntryIntent(){intentSaved=false;return true;}
static bool ReconcileEntryIntent(ref string reason){intentSaved=false;return true;}
class Trade {public void SetTypeFilling(int mode){sentFilling=mode;} public void SetExpertMagicNumber(UInt64 m){}
public bool Buy(double l,string s,double p,double sl,double tp,string c){if(!sharedLock||!intentSaved||c!=entryRequestToken)throw new Exception("Send must own mutex and durable intent");sends++;openCount++;capacityFull=openCount>=1;sentSL=sl;sentTP=tp;sentLots=l;return true;}
public bool Sell(double l,string s,double p,double sl,double tp,string c){return Buy(l,s,p,sl,tp,c);}
public UInt32 ResultRetcode(){return TRADE_RETCODE_DONE;}public UInt64 ResultOrder(){return 1;}public UInt64 ResultDeal(){return 0;}public string ResultRetcodeDescription(){return "done";}}
static Trade trade=new Trade();
static bool MathIsValidNumber(double x){return !double.IsNaN(x)&&!double.IsInfinity(x);}
static double NormalizeDouble(double x,int digits){return Math.Round(x,digits);}
static string DoubleToString(double x,int digits){return x.ToString("F"+digits);}
static int StringLen(string x){return x.Length;}static string StringSubstr(string x,int start){return x.Substring(start);}static string StringSubstr(string x,int start,int length){return x.Substring(start,length);}
static long TimeLocal(){return 1000;}$quoteClock
static long TimeCurrent(){return TimeTradeServer();}
static long TimeTradeServer(){return 1000;}
static double GlobalVariableGet(string name){return lease;}static bool GlobalVariableSetOnCondition(string name,double value,double old){if(lease!=old)return false;lease=value;return true;}static void GlobalVariableSet(string name,double value){lease=value;}
static bool EntryAllowed(ref string reason){if(guardChecked!=0)throw new Exception("History must refresh under submission lock");reason="entry guard blocked";return allowed&&!capacityFull&&!banned;}
static bool SymbolInfoTick(string symbol,ref MqlTick q){q.bid=bid;q.ask=ask;q.time=quoteTime;return true;}
static double SymbolInfoDouble(string symbol,int key){return key==SYMBOL_TRADE_TICK_SIZE?.01:key==SYMBOL_TRADE_TICK_VALUE_LOSS?1:key==SYMBOL_VOLUME_MAX?100:.01;}
static int filling=1,executionMode=2,sentFilling,checkedFilling;static UInt32 checkCode;
static long SymbolInfoInteger(string symbol,int key){return key==SYMBOL_FILLING_MODE?filling:executionMode;}
const int ACCOUNT_MARGIN_FREE=2;
static double AccountInfoDouble(int key){return key==ACCOUNT_MARGIN_FREE?100000:balance;}
static bool OrderCalcMargin(int side,string symbol,double volume,double entry,ref double margin){margin=volume*100;return true;}
static bool ValidLevels(string symbol,bool buy,double sl,double tp){return buy?sl<bid&&tp>bid:sl>ask&&tp<ask;}
static bool OrderCalcProfit(int side,string symbol,double volume,double entry,double stop,ref double profit){profit=(stop-entry)*(side==ORDER_TYPE_BUY?1:-1)*100*volume;return true;}
static bool OrderCheck(MqlTradeRequest request,ref MqlTradeCheckResult result){checkedFilling=request.type_filling;result.retcode=checkCode;result.comment="preflight blocked";return brokerOK;}
static bool HistoryDealSelect(UInt64 ticket){return false;}static long HistoryDealGetInteger(UInt64 ticket,int key){return 0;}
static int PositionsTotal(){return 0;}static UInt64 PositionGetTicket(int p){return 0;}static long PositionGetInteger(int key){return 0;}static string issue=""; static bool CommitStop(UInt64 ticket,double sl){return true;} static bool ForceCloseUnprotected(UInt64 ticket,string why){return false;} static void RecordPlan(UInt64 ticket,double sl,double tp,bool manual){}
static void UpdatePanel(){}
$code
$handler
static void Check(bool ok,string label){if(!ok)throw new Exception(label);Console.WriteLine("PASS "+label);}
static void Reset(){dailyBudget=double.MaxValue;bid=100;ask=100;balance=10000;lease=0;sends=0;allowed=true;brokerOK=true;quoteTime=1000;entryBusy=false;panelMessage="";capacityFull=false;openCount=0;banned=false;guardChecked=999;}
public static void Run(){
Reset();dailyBudget=7.85;balance=5015.70;bid=4114.99;ask=4115.14;
ExecuteConfirmedEntry(false,.03,4127.75,4089.56,"acknowledged");
Check(sends==1&&sentLots==.01&&sentSL==4127.75,"20 October authorised exception: only minimum 0.01 lot risks 12.76 below 15.70 net win");
Reset();dailyBudget=7.85;balance=5015.70;bid=4114.99;ask=4115.14;
ExecuteConfirmedEntry(false,.03,4120.00,4104.97,"acknowledged");
Check(sends==1&&sentLots==.01&&sentSL==4120.00&&sentLots*5.01*100<=7.85,"Smaller user-chosen stop permits only lot volume within 7.85 cap");
Reset();dailyBudget=7.85;balance=5015.70;bid=ask=100;
ExecuteConfirmedEntry(false,.03,116,68,"");Check(sends==0,"Minimum lot above 15.70 full first-win ceiling blocks entry");
Reset();dailyBudget=7.85;balance=1000;bid=ask=100;
ExecuteConfirmedEntry(false,.03,112.76,74.48,"");Check(sends==0,"Minimum lot below full win but above one percent balance blocks entry");
Reset();dailyBudget=7.85;balance=5015.70;manualRiskPercent=.1;bid=ask=100;
ExecuteConfirmedEntry(false,.03,112.76,74.48,"");Check(sends==0,"Minimum-lot exception respects a lower chosen risk percentage");manualRiskPercent=1;
Reset();dailyBudget=7.85;bid=ask=100;
ExecuteConfirmedEntry(false,.10,103,94,"");Check(sends==1&&sentLots==.02,"Minimum fits half-win target: do not increase to full-win budget");
Reset();dailyBudget=50;ExecuteConfirmedEntry(true,.33,97,106,"");Check(sends==1&&sentLots*3/.01<=50&&sentSL==97,"Final submission enforces half-win cash budget without changing stop");
Reset();dailyBudget=1;ExecuteConfirmedEntry(true,.33,97,106,"");Check(sends==0,"Minimum lot above half-win budget blocks submission");

Reset();confirmPending=true;groupReady=false;sidebarReviewKey="ack";
HandleEntryConfirmation(prefix+"Confirm_Yes");
Check(sends==0&&confirmPending&&confirmSL==97&&confirmLots==.33&&confirmExpires==1060&&sidebarReviewKey=="ack"&&panelMessage.Contains("draft retained"),"Unavailable copy follower retains exact draft, volume, acknowledgement scope and original expiry without sending");
groupReady=true;HandleEntryConfirmation(prefix+"Confirm_Yes");
Check(sends==1&&!confirmPending,"Recovered group needs an explicit confirmation and sends only once");
Reset();confirmPending=true;groupReady=false;confirmExpires=999;
HandleEntryConfirmation(prefix+"Confirm_Yes");
Check(sends==0&&!confirmPending&&panelMessage.Contains("expired"),"Offline follower cannot retain a draft beyond its expiry");
confirmExpires=1060;groupReady=true;
Reset();associationAvailable=false;ExecuteConfirmedEntry(true,.33,97,106,"");Check(sends==0&&!sharedLock&&!intentSaved&&lease==0,"Copy association persistence failure blocks send and safely releases unsent intent");associationAvailable=true;
Reset();persistOK=false;ExecuteConfirmedEntry(true,.33,97,106,"");Check(sends==0&&!sharedLock,"Persistence failure prevents send and releases shared lock");persistOK=true;
Reset();sharedAvailable=false;ExecuteConfirmedEntry(true,.33,97,106,"");Check(sends==0,"Another terminal holding account mutex prevents send");sharedAvailable=true;
Reset();confirmPending=true;chartStop=98;sidebarReviewKey="ack";
HandleEntryConfirmation(prefix+"Confirm_Yes");
Check(sends==0&&confirmPending&&sidebarReviewKey=="","Moved chart stop blocks submission of old SL and old lots until drag recalculates and is acknowledged");
chartStop=97;
Reset();checkCode=999;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0,"Preflight return code blocks even when basic check succeeds");checkCode=0;
Reset();filling=2;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==1&&sentFilling==ORDER_FILLING_IOC&&sentFilling==checkedFilling,"IOC policy identical in preflight and submission");
Reset();filling=0;executionMode=0;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==1&&sentFilling==ORDER_FILLING_RETURN&&sentFilling==checkedFilling,"Non-market execution supports RETURN fallback");
Reset();executionMode=2;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0&&lease==0,"Market execution without FOK/IOC fails closed");filling=1;
Reset();ExecuteConfirmedEntry(true,double.NaN,97,107,"");Check(sends==0,"Nonfinite acknowledged volume cannot send");
foreach(long stamp in new[]{0L,1001L}){Reset();quoteTime=stamp;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0&&lease==0,"Zero/future quote cannot send");}
foreach(double invalid in new[]{0.0,1.00000001,double.NaN,double.PositiveInfinity}){Reset();manualRiskPercent=invalid;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0&&lease==0,"Invalid risk cannot send");}manualRiskPercent=1;
Reset();ExecuteConfirmedEntry(true,.33,97,107,"");ExecuteConfirmedEntry(false,.33,103,93,"");ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==1,"Second concurrent entry blocked even with a separate confirmation");
Reset();capacityFull=true;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0,"Capacity filled during review blocks final submission");
Reset();banned=true;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0,"Second daily entry during review blocks final submission");
Reset();bid=100.25;ask=100.25;ExecuteConfirmedEntry(true,.33,97,107,"acknowledged");
Check(sends==1&&sentSL==97&&sentTP==106.75,"Moving quote keeps SL and recalculates BUY TP to 2R");
Check(sentLots<=.33&&sentLots*3.25/.01<=100,"Moving quote reduces lots within balance risk cap");
Check(!entryBusy&&lease==0,"Successful submission releases busy flag and terminal lock");
Reset();bid=99.5;ask=99.5;ExecuteConfirmedEntry(true,.33,97,107,"acknowledged");
Check(sends==1&&sentLots<=.33,"Favourable quote never increases acknowledged lots");
Reset();bid=99.75;ask=99.75;ExecuteConfirmedEntry(false,.33,103,93,"acknowledged");
Check(sends==1&&sentSL==103&&sentTP==93.25&&sentLots*3.25/.01<=100,"SELL fixed SL, fresh 2R TP and balance risk parity");
Reset();ExecuteConfirmedEntry(false,.33,.69795,.69521,"acknowledged");Check(sends==0,"Invalid screenshot levels at unrelated quote never send");
Reset();bid=.69557;ask=.69558;ExecuteConfirmedEntry(false,.33,.69795,.69521,"acknowledged");
Check(sends==0&&lease==0,"Off-tick screenshot stop rejected again at confirmation without moving it");
foreach(bool buy in new[]{true,false}) {
 Reset();ExecuteConfirmedEntry(buy,.33,buy?97.0000000001:103.0000000001,106,"");
 Check(sends==0&&lease==0&&!entryBusy,"Tiny fractional tick SL rejected at confirmation "+buy);
}
Reset();capacityFull=true;ExecuteConfirmedEntry(true,.33,97,106,"");Check(sends==0,"Occupied account blocks entry");
capacityFull=false;openCount=0;ExecuteConfirmedEntry(true,.33,97,106,"");Check(sends==1&&lease==0,"Closed position permits next separately confirmed entry");
Reset();bid=100.01;ask=100.01;ExecuteConfirmedEntry(true,.33,97,106,"acknowledged");
Check(sends==1&&Math.Abs(sentTP-106.03)<1e-8,"Adverse BUY movement recomputes 2R instead of vetoing");
Reset();bid=99.99;ask=99.99;ExecuteConfirmedEntry(false,.33,103,94,"acknowledged");
Check(sends==1&&Math.Abs(sentTP-93.97)<1e-8,"Adverse SELL movement recomputes 2R instead of vetoing");
Reset();InpRewardRisk=3;InpRiskRegime=0;ExecuteConfirmedEntry(true,.33,97,107,"acknowledged");
Check(sends==1&&sentTP==106&&sentLots*3/.01<=100,"Legacy inputs do not change 1 percent and 2R");InpRewardRisk=2;InpRiskRegime=1;
Reset();quoteTime=900;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0&&lease==0,"Stale quote blocks without sending");
Reset();ask=100.51;ExecuteConfirmedEntry(true,.33,97,110,"");Check(sends==0&&panelMessage.Contains("SPREAD_LIMIT"),"Current spread limit remains enforced");
Reset();bid=96;ask=96;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0,"Crossed fixed SL fails broker levels");
Reset();balance=1;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0,"Minimum lot over risk budget blocks");
Reset();brokerOK=false;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0&&panelMessage.Contains("preflight"),"Margin and broker preflight failures block");
Reset();allowed=false;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0,"Disabled trading permissions block");
Reset();lease=1100;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0&&!entryBusy,"Concurrent entry lock blocks");
Reset();confirmPending=true;confirmValid=false;confirmExpires=1060;HandleEntryConfirmation(prefix+"Confirm_Yes");
Check(sends==0&&confirmPending,"Invalid draft cannot submit even through direct EA confirmation");confirmValid=true;
Reset();confirmPending=true;confirmExpires=1060;bid=100.25;ask=100.25;
HandleEntryConfirmation(prefix+"Confirm_Yes");HandleEntryConfirmation(prefix+"Confirm_YesText");
Check(sends==1&&!confirmPending,"One acknowledgement sends once; duplicate clicks cannot resubmit");
Reset();confirmPending=true;confirmExpires=999;HandleEntryConfirmation(prefix+"Confirm_Yes");
Check(sends==0&&!confirmPending&&panelMessage.Contains("expired"),"Expired acknowledgement never sends");
Reset();confirmPending=true;confirmExpires=1060;HandleEntryConfirmation(prefix+"Confirm_Cancel");
Check(sends==0&&!confirmPending,"Cancel never sends");
Reset();confirmPending=true;confirmSymbol="OTHER";HandleEntryConfirmation(prefix+"Confirm_Yes");
Check(sends==0&&!confirmPending,"Symbol change invalidates acknowledgement");
Reset();costReserve=100;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==1&&sentLots==.25&&sentSL==97,"Cost reserves reduce submitted lots without moving SL");
Reset();costReserve=-1;ExecuteConfirmedEntry(true,.33,97,107,"");Check(sends==0&&panelMessage.Contains("COST_DATA"),"Unknown costs block confirmation before send");costReserve=0;
Reset();costReserve=.04;double ulpLots=0,ulpLoss=0;string ulpReason="";
Check(BrokerRiskVolume(true,100,99,1.0004,.01,100,.01,ref ulpLots,ref ulpLoss,ref ulpReason)&&ulpLots==.01&&ulpLoss<=1.0004,"IEEE-754 1-ULP round-trip error does not reject exact minimum-lot budget");
Check(!BrokerRiskVolume(true,100,99,1.00039,.01,100,.01,ref ulpLots,ref ulpLoss,ref ulpReason)&&ulpReason=="NO_TRADE / POSITION_TOO_SMALL","Minimum lot exceeding budget fails immediately with POSITION_TOO_SMALL");
costReserve=0;
}
}
"@
[ConfirmedExecutionFixture]::Run()






