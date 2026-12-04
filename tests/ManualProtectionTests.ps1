$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$quoteClock=(Get-Content (Join-Path $root 'src/ea/QuoteClock.mqh') -Raw).Replace('long QuoteClock(', 'static long QuoteClock(')
$ea=Get-Content -LiteralPath (Join-Path $root 'src\ea\AutoGuard.mq5') -Raw
$risk=Get-Content -LiteralPath (Join-Path $root 'src\ea\RiskModel.mqh') -Raw
function Body($source,$start,$end) { $a=$source.IndexOf($start); $source.Substring($a,$source.IndexOf($end,$a)-$a) }
$sidebar=Get-Content -LiteralPath (Join-Path $root 'src\ea\Sidebar.mqh') -Raw
$methods=$risk+(Body $ea 'bool PlanEntry(' '#include "Readiness.mqh"')+(Body $ea 'bool ValidLevels(' 'bool Modify(')+(Body $sidebar 'string SidebarActualRisk(' 'void PublishSidebar(')
$confirm=Get-Content -LiteralPath (Join-Path $root 'src\ea\ManualConfirm.mqh') -Raw
$methods+=(Body $confirm 'string ReviewWarningContract(' 'void ReviewEntry(').Replace('void RefreshOpenReview(', 'static void RefreshOpenReview(').Replace('const string warning,const double risk','string warning,double risk').Replace('EntryCostPerLot(costBasis)','EntryCostPerLot(ref costBasis)').Replace('Readiness(confirmBuy,lots,sl,tp,risk,reason)','Readiness(confirmBuy,ref lots,ref sl,ref tp,ref risk,ref reason)')
$methods=[regex]::Replace($methods,'(double|string) &(\w+)','ref $1 $2')
$methods=[regex]::Replace($methods,'(?m)^(bool|double|string) (\w+)\(','static $1 $2(')
$methods=$methods.Replace('MqlTick tick;','MqlTick tick=new MqlTick();').Replace('double atrValues[];','double[] atrValues=new double[0];').Replace('ArraySize(planZones)','planZones.Length')
$methods=$methods.Replace('SymbolInfoTick(_Symbol,tick)','SymbolInfoTick(_Symbol,ref tick)').Replace('SymbolInfoTick(symbol,tick)','SymbolInfoTick(symbol,ref tick)').Replace('CopyBuffer(zoneATRHandle,0,1,1,atrValues)','CopyBuffer(zoneATRHandle,0,1,1,ref atrValues)')
$methods=$methods.Replace('tickSize,tp,reason)','tickSize,ref tp,ref reason)').Replace('tick.ask-tick.bid,previewRecommendedSL,previewRecommendationReason)','tick.ask-tick.bid,ref previewRecommendedSL,ref previewRecommendationReason)').Replace('volumeStep,lots,loss,reason)','volumeStep,ref lots,ref loss,ref reason)').Replace('lots,entry,margin)','lots,entry,ref margin)')
$methods=$methods.Replace('minimum,maximum,step,lots,loss,reason)','minimum,maximum,step,ref lots,ref loss,ref reason)').Replace('volumeStep,lots,loss,reason)','volumeStep,ref lots,ref loss,ref reason)').Replace('sl,profit)','sl,ref profit)').Replace('nextLots,entry,nextMargin)','nextLots,entry,ref nextMargin)')
$methods=$methods.Replace('minimum,marginCap,step,lots,loss,reason)','minimum,marginCap,step,ref lots,ref loss,ref reason)')
$methods=$methods.Replace('sl,minimumProfit)','sl,ref minimumProfit)')
$methods=$methods.Replace('MathMax(','Math.Max(').Replace('MathMin(','Math.Min(').Replace('MathAbs(','Math.Abs(').Replace('MathFloor(','Math.Floor(').Replace('MathCeil(','Math.Ceiling(')
$methods=$methods.Replace('DailyEntryAllowed(reason)','DailyEntryAllowed(ref reason)')
$methods=$methods.Replace('EntryCostPerLot(reason)','EntryCostPerLot(ref reason)')
$methods=$methods.Replace('previewSpreadPercent,spreadBasis)','previewSpreadPercent,ref spreadBasis)')
$code=@"
using System;
public static class RiskFixture {
static double guardWinBudget=0;
static double costReserve=0;
static bool SpreadAllowed(double points,double percent,ref string reason){reason="spread defaults";return points<=InpMaxSpreadPoints&&percent<=InpMaxSpreadStopPercent;}
static double EntryCostPerLot(ref string reason){if(costReserve<0)reason="COST_DATA unavailable";return costReserve;}
static bool DailyEntryAllowed(ref string reason){return true;}
static double DailyRiskBudget(double value,double minimumRisk=0){if(guardWinBudget<=0)return value;double target=Math.Min(value,guardWinBudget);return minimumRisk>target&&minimumRisk<=Math.Min(value,guardWinBudget*2)?minimumRisk:target;}
struct MqlTick { public double bid,ask; public long time; }
struct PlanZone { public double low,high; public bool support; public PlanZone(double l,double h,bool s){low=l;high=h;support=s;} }
enum ENUM_ORDER_TYPE { ORDER_TYPE_BUY,ORDER_TYPE_SELL }
const ENUM_ORDER_TYPE ORDER_TYPE_BUY=ENUM_ORDER_TYPE.ORDER_TYPE_BUY,ORDER_TYPE_SELL=ENUM_ORDER_TYPE.ORDER_TYPE_SELL;
const int SYMBOL_TRADE_TICK_SIZE=1,SYMBOL_TRADE_TICK_VALUE_LOSS=2,SYMBOL_VOLUME_MIN=3,SYMBOL_VOLUME_MAX=4,SYMBOL_VOLUME_STEP=5,SYMBOL_TRADE_STOPS_LEVEL=6,SYMBOL_TRADE_FREEZE_LEVEL=7,SYMBOL_POINT=8,SYMBOL_DIGITS=9;
const int ACCOUNT_BALANCE=1,ACCOUNT_MARGIN_FREE=2,REDUCED=0,NORMAL=1,INVALID_HANDLE=-1;
const int ACCOUNT_CURRENCY=3;
static string AccountInfoString(int key){return "USD";}
static int StringFind(string source,string value){return source.IndexOf(value);}
const string _Symbol="TEST"; static int _Digits=2; const double _Point=.01;
public static int InpRiskRegime=NORMAL,zoneATRHandle=1,InpMaxQuoteAgeSeconds=30;
public static double InpRewardRisk=2,InpMaxSpreadPoints=30,InpMaxSpreadStopPercent=20;
static double manualBuySL=96,manualSellSL=104,manualRiskPercent=1;
static bool zonesReady=true,zoneHistorySynced=true; static double previewR,previewSpreadPercent; static string previewStopBasis,previewWarning; static double previewEntry,previewQuoteOffset;
static double previewRecommendedSL;static string previewRecommendationReason;
static PlanZone[] planZones={new PlanZone(97,98,true),new PlanZone(111.2,112,false)};
static double bid=100,ask=100,atr=1,tickSize=.01,tickValue=1,balance=10000,freeMargin=10000,gap=0;
static long quoteTime=1000; static bool atrMissing=false;
static bool MathIsValidNumber(double x){return !double.IsNaN(x)&&!double.IsInfinity(x);}
static double NormalizeDouble(double x,int d){return Math.Round(x,d);}
static string DoubleToString(double x,int d){return x.ToString("F"+d);}
static int StringLen(string s){return s.Length;}
static string StringSubstr(string s,int start){return s.Substring(start);}
static string StringSubstr(string s,int start,int length){return s.Substring(start,length);}
$quoteClock
static long reportedTime=1000,estimatedTime=1000;
static long TimeCurrent(){return reportedTime;}
static long TimeTradeServer(){return estimatedTime;}
static bool SymbolInfoTick(string s,ref MqlTick t){t.bid=bid;t.ask=ask;t.time=quoteTime;return true;}
static double SymbolInfoDouble(string s,int k){return k==SYMBOL_POINT?_Point:k==SYMBOL_TRADE_TICK_SIZE?tickSize:k==SYMBOL_TRADE_TICK_VALUE_LOSS?tickValue:k==SYMBOL_VOLUME_MAX?100:.01;}
static long SymbolInfoInteger(string s,int k){return k==SYMBOL_DIGITS?_Digits:k==SYMBOL_TRADE_STOPS_LEVEL?(long)gap:0;}
static double AccountInfoDouble(int k){return k==ACCOUNT_BALANCE?balance:freeMargin;}
static int CopyBuffer(int h,int b,int start,int count,ref double[] values){values=new[]{atr};return atrMissing?0:1;}
static double brokerMultiplier=1;static bool profitAvailable=true;
static bool OrderCalcProfit(ENUM_ORDER_TYPE side,string s,double volume,double entry,double stop,ref double profit){profit=(stop-entry)*(side==ORDER_TYPE_BUY?1:-1)/tickSize*tickValue*volume*brokerMultiplier;return profitAvailable;}
static bool OrderCalcMargin(ENUM_ORDER_TYPE side,string s,double lots,double entry,ref double m){m=lots*1000;return true;}
enum ENUM_TIMEFRAMES { H1 }
static ENUM_TIMEFRAMES confirmTimeframe=ENUM_TIMEFRAMES.H1;
static int ChartPeriod(int c){return 0;}static long TimeLocal(){return 1000;}
static bool confirmPending=true,confirmBuy=true,confirmValid,entryAllowed=true;
static long confirmExpires=1060;
static double confirmLots,confirmSL=96,confirmTP,confirmRisk,confirmEntry;
static string confirmMarketState="",confirmWarning="",confirmSymbol=_Symbol,confirmPlanReason="",sidebarReviewKey="old",copyGroup="";
static int copyPrepares;
static bool Readiness(bool b,ref double lots,ref double sl,ref double tp,ref double risk,ref string reason){bool plan=PlanEntry(b,ref lots,ref sl,ref tp,ref risk,ref reason);return plan&&entryAllowed;}
static void CaptureReviewChart(){confirmEntry=previewEntry;}
static void CopyStartReview(){copyPrepares++;copyGroup="group";}
$methods
static int checks=0;
static void Check(bool ok,string label){if(!ok)throw new Exception(label);checks++;Console.WriteLine("PASS "+label);}
public static void Run(){

double lots=0,sl=0,tp=0,pct=0;string reason="";
double cash=0,screenshotLoss=0;
guardWinBudget=7.85;balance=5015.70;bid=4114.99;ask=4115.14;manualSellSL=4127.75;
Check(PlanEntry(false,ref lots,ref sl,ref tp,ref pct,ref reason)&&lots==.01&&sl==4127.75&&previewWarning.Contains("full previous net win"),"Review permits minimum-lot 12.76 risk, preserves chosen stop and explains full-win ceiling");
manualSellSL=4131;
Check(!PlanEntry(false,ref lots,ref sl,ref tp,ref pct,ref reason)&&lots==0,"Review blocks broker minimum above first net win");
guardWinBudget=0;bid=ask=100;manualSellSL=104;
balance=5059.22;
Check(BrokerSizedVolume(true,4168.55,4141.90,balance*.01,.01,100,.01,ref lots,ref screenshotLoss,ref reason)&&lots==.01&&Math.Abs(screenshotLoss-26.65)<1e-8,"Second screenshot trade uses maximum lot step below one percent for the exact chosen SL");
Check(BrokerSizedVolume(true,4168.55,4143.26,balance*.01,.01,100,.01,ref lots,ref screenshotLoss,ref reason)&&lots==.02&&screenshotLoss<=balance*.01,"Moving chosen SL closer crosses lot threshold and doubles size without retaining original volume");
Check(BrokerSizedVolume(true,4168.55,4118.55,balance*.01,.01,100,.01,ref lots,ref screenshotLoss,ref reason)&&lots==.01,"Moving chosen SL farther reduces size again within risk cap");
balance=5097.63;
Check(BrokerSizedVolume(false,4147.65,4166.78,balance*.01,.01,100,.01,ref lots,ref screenshotLoss,ref reason)&&lots==.02&&Math.Abs(screenshotLoss-38.26)<1e-8,"Screenshot gold trade rounds down to 0.02 lots within 50.9763 budget");
Check(19.13*100*.03>balance*.01,"Next gold lot step would exceed the one percent ceiling");
string actual=SidebarActualRisk(false,lots,4147.65,4166.78,true,ref cash);
Check(actual=="0.7505"&&Math.Abs(cash-38.26)<1e-8,"Actual rounded gold risk reports 0.7505 percent and 38.26 cash separately from cap");
Check(SidebarActualRisk(false,lots,4147.65,4166.78,false,ref cash)==""&&cash==0,"Invalid or stale draft never publishes a calculated risk");
profitAvailable=false;
Check(SidebarActualRisk(false,lots,4147.65,4166.78,true,ref cash)=="","Unavailable broker profit never falls back to the selected cap as actual risk");
profitAvailable=true;balance=4984.31;bid=ask=4143.49;manualBuySL=4081.90;confirmSL=4081.90;
RefreshOpenReview();
Check(!confirmValid&&confirmLots==0&&confirmEntry==4143.49&&confirmPlanReason.Contains("minimum 0.01000000 lot risks 61.59"),"Screenshot draft reports minimum-lot cash risk above budget while entry follows quote");
bid=ask=4130;RefreshOpenReview();
Check(confirmValid&&confirmEntry==4130&&confirmSL==4081.90&&confirmLots==.01&&confirmTP==4226.20,"Invalid zero-lot gold draft becomes tradable automatically when live entry crosses sizing threshold");
bid=ask=4144;RefreshOpenReview();
Check(!confirmValid&&confirmEntry==4144&&confirmLots==0&&confirmSL==4081.90,"Invalid gold draft continues following the market after losing affordability");
balance=10000;bid=ask=100;manualBuySL=96;confirmSL=96;confirmWarning="";confirmMarketState="";copyGroup="";copyPrepares=0;
guardWinBudget=50;RefreshOpenReview();
Check(confirmValid&&confirmLots==.12&&confirmSL==96&&confirmTP==108,"Review sizes against half-win budget with exact stop and fixed 2R");
guardWinBudget=0;

RefreshOpenReview();
Check(confirmValid&&confirmLots==.25&&confirmTP==108&&confirmSL==96&&sidebarReviewKey=="","Live draft initializes from actual EA broker sizing and invalidates previous acknowledgement");
sidebarReviewKey="acknowledged";RefreshOpenReview();
Check(sidebarReviewKey=="acknowledged"&&copyPrepares==0,"Unchanged quote retains acknowledgement without restarting copy review");
bid=ask=102;RefreshOpenReview();
Check(confirmEntry==102&&confirmLots==.16&&confirmTP==114&&confirmSL==96&&sidebarReviewKey=="acknowledged","Moving BUY quote increases distance and reduces live draft lots while exact SL and acknowledgement stay fixed");
costReserve=5;RefreshOpenReview();
Check(sidebarReviewKey=="","Cost-contract change invalidates previous acknowledgement");
costReserve=0;RefreshOpenReview();
bid=ask=99;RefreshOpenReview();
Check(confirmEntry==99&&confirmLots==.33&&confirmTP==105&&confirmSL==96,"Moving BUY quote nearer stop increases draft lots instead of retaining an old small volume");
confirmBuy=false;confirmSL=104;bid=ask=101;RefreshOpenReview();
Check(confirmLots==.33&&confirmSL==104&&confirmTP==95,"SELL live draft resizes and recalculates 2R with fixed chosen SL");
bid=ask=98;RefreshOpenReview();
Check(confirmLots==.16&&confirmSL==104&&confirmTP==86,"SELL adverse quote reduces draft volume without moving stop");
quoteTime=900;RefreshOpenReview();
Check(!confirmValid&&confirmLots==0&&confirmSL==104,"Stale feed disables dynamic draft and retains exact stop");
quoteTime=1000;RefreshOpenReview();Check(confirmValid&&confirmLots==.16,"Fresh feed recovers dynamic draft without reseeding SL");
confirmPending=false;bid=ask=103;double savedLots=confirmLots;RefreshOpenReview();
Check(confirmLots==savedLots&&confirmSL==104,"Submitted or cancelled draft cannot be resized by quote refresh");
confirmPending=true;confirmExpires=999;RefreshOpenReview();Check(confirmExpires==999,"Dynamic refresh does not extend expired review");
confirmExpires=1060;confirmBuy=true;bid=ask=100;
reportedTime=1001;quoteTime=1001;
Check(PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&previewRecommendedSL>0&&lots>0&&tp==108,"Incoming broker tick ahead of estimated clock retains recommendation, lots and 2R target");
manualBuySL=previewRecommendedSL;
Check(PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==96.5&&tp==107&&lots>0,"Recommendation-seeded BUY draft calculates lots and 2R TP during clock lag");
estimatedTime=1032;
Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==96.5&&lots==0,"Stopped feed expires even when broker-reported clock freezes; chosen stop remains exact");
reportedTime=1032;estimatedTime=1000;quoteTime=1001;
Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason),"Old symbol quote rejected against newer Market Watch timestamp");
reportedTime=1000;estimatedTime=1000;quoteTime=1000;manualBuySL=96;

Check(DraftStopFromChart(4171.1670914542728497,.01)==4171.17,"Screenshot chart drag selects nearest tradable SL");
Check(DraftStopFromChart(96.126,.05)==96.15&&DraftStopFromChart(104.124,.25)==104,"Draft gesture respects broker tick sizes beyond decimal digits");
Check(DraftStopFromChart(96.123,0)==96.123,"Missing tick data never invents a chart stop");
manualBuySL=DraftStopFromChart(96.126,.01);
Check(PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==96.13&&tp==107.74&&lots>0,"Chart-selected BUY SL produces valid lots and outward 2R TP");
manualSellSL=DraftStopFromChart(104.126,.01);
Check(PlanEntry(false,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==104.13&&tp==91.74&&lots>0,"Chart-selected SELL SL produces valid lots and outward 2R TP");
bid=ask=4195.64;manualBuySL=DraftStopFromChart(4171.1670914542728497,.01);
Check(PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==4171.17&&tp>=4244.58&&tp<=4244.59&&lots>0,"Reported XAUUSD drag retains a valid 2R target and nonzero size");
bid=ask=100;
manualBuySL=96;manualSellSL=104;
Check(PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==96&&tp==108&&lots==.25&&previewStopBasis.Contains("user")&&previewWarning.Contains("50% of TP")&&previewR==2,"BUY uses exact user SL, automatic lots and 2R TP; profit rule disclosed");
Check(previewRecommendedSL==96.5&&previewRecommendationReason.Contains("0.5 completed-candle ATR"),"Optional BUY recommendation uses half ATR; user SL remains 96");
planZones=new[]{new PlanZone(97,98,true),new PlanZone(102,103,false)};ask=100.2;
Check(PlanEntry(false,ref lots,ref sl,ref tp,ref pct,ref reason)&&previewRecommendedSL==103.7&&sl==104,"SELL recommendation includes spread and half ATR without changing chosen SL");ask=100;
manualBuySL=98;
Check(PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==98&&tp==104&&lots==.5,"Closer user BUY SL recalculates lots and TP");
manualSellSL=105;
Check(PlanEntry(false,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==105&&tp==90&&lots==.2,"SELL uses exact user SL and 2R TP");
manualSellSL=102;
Check(PlanEntry(false,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==102&&tp==96&&lots==.5,"Closer user SELL SL recalculates lots and TP");
manualRiskPercent=.5;
Check(PlanEntry(false,ref lots,ref sl,ref tp,ref pct,ref reason)&&lots==.25&&pct==.5,"Sidebar risk reduction changes automatic volume");manualRiskPercent=1;
manualBuySL=96;manualSellSL=104;
zonesReady=false;atrMissing=true;planZones=new PlanZone[0];
Check(!zonesReady&&atrMissing&&PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&previewRecommendedSL==0&&previewRecommendationReason.Contains("unavailable"),"Optional structure/ATR cannot veto user-provided stop");zonesReady=true;atrMissing=false;
planZones=new[]{new PlanZone(90,91,true)};
Check(PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&previewRecommendedSL==89.5&&sl==96,"Intact older active support supplies baseline without truncating shared zones");
planZones=new PlanZone[0];
Check(PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&previewRecommendedSL==0&&sl==96,"Retired support disappears from recommendation without moving user SL");
manualBuySL=0;
Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason),"Missing user stop blocks entry");
manualBuySL=101;
Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==101,"Wrong-side BUY stop rejected without moving SL");
manualSellSL=99;
Check(!PlanEntry(false,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==99,"Wrong-side SELL stop rejected without moving SL");manualSellSL=104;
manualBuySL=96.005;
Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==96.005&&tp==107.99&&lots==0,"Off-tick user SL rejected unchanged while 2R target remains visible and size stays blocked");manualBuySL=96;
foreach(double t in new[]{.01,.05,.25,1.0}) {
 tickSize=t;
 foreach(bool buy in new[]{true,false}) {
  double stop=buy?96:104;
  if(buy)manualBuySL=stop;else manualSellSL=stop;
  Check(PlanEntry(buy,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==stop,"Valid decimal tick unchanged "+buy+" "+t);
  if(buy)manualBuySL=stop+1e-10;else manualSellSL=stop+1e-10;
  Check(!PlanEntry(buy,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==stop+1e-10,"Tiny fractional tick rejected "+buy+" "+t);
 }
}
tickSize=.01;manualBuySL=96;manualSellSL=104;
foreach(decimal t in new[]{.00001m,.001m,.01m,.05m,.25m,1m}) {
 _Digits=5;
 for(int n=1;n<=200;n++) foreach(bool buy in new[]{true,false}) {
  decimal e=2000m+n*t,stop=e+(buy?-1:1)*(n+3)*t;
  double original=(double)stop;
  if(!PriceIsOnTick(original,(double)t))throw new Exception("Valid decimal stop rejected "+stop);
  decimal raw=3*e-2*stop;
  decimal expected=(buy?Decimal.Ceiling(raw/t):Decimal.Floor(raw/t))*t;
  if(!FixedTarget(buy,(double)e,Math.Abs((double)e-original),(double)t,ref tp,ref reason)||tp!=(double)expected)
   throw new Exception("Decimal 2R oracle mismatch "+buy+" "+t+" "+n+" "+tp+" "+expected);
 }
 Check(true,"400 BUY/SELL cases match independent decimal 2R oracle on tick "+t);
}
_Digits=2;
foreach(bool buy in new[]{true,false}){
 for(int n=331;n<=340;n++){
  double distance=n*.01;double sign=buy?1:-1;
  Check(FixedTarget(buy,2000,distance,.01,ref tp,ref reason)&&sign*(tp-2000)/distance+1e-10>=2&&sign*(tp-2000)-distance*2<.01+1e-8,"2R target tick rounding "+buy+" "+n);
 }
}
gap=500;
Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&sl==96,"Broker gap rejects without moving structure SL");gap=0;
foreach(double invalid in new[]{0.0,double.NaN,double.PositiveInfinity}){
 tickSize=invalid;Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason),"Invalid tick size rejected");tickSize=.01;
 tickValue=invalid;Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason),"Invalid tick value rejected");tickValue=1;
}
planZones=new[]{new PlanZone(97,98,true)};balance=1;
Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&reason.Contains("POSITION_TOO_SMALL"),"Minimum broker lot exceeds balance risk");balance=10000;
freeMargin=1;Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason)&&reason.Contains("INSUFFICIENT_MARGIN"),"Free margin rejection");freeMargin=10000;
quoteTime=900;Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason),"Stale quote rejected");quoteTime=1000;
foreach(long stamp in new[]{0L,1001L}){quoteTime=stamp;Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason),"Zero/future quote rejected");}quoteTime=1000;
foreach(double invalid in new[]{0.0,1.00000001,double.NaN,double.PositiveInfinity}){manualRiskPercent=invalid;Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason),"Invalid risk rejected at planning");}manualRiskPercent=1;
freeMargin=double.NaN;Check(!PlanEntry(true,ref lots,ref sl,ref tp,ref pct,ref reason),"Nonfinite free margin fails closed");freeMargin=10000;
double loss=0;
Check(RiskVolume(4,.01,1,99,.01,100,.01,ref lots,ref loss,ref reason)&&lots==.24&&loss<=99,"Lots round down and projected loss stays within risk");
foreach(double budget in new[]{4.0,4.001,7.99,80.0,99.0,100.0,101.0,1000.0})
 Check(RiskVolume(4,.01,1,budget,.01,100,.01,ref lots,ref loss,ref reason)&&loss<=budget,"Risk cap after rounding "+budget);
Check(RiskVolume(1,1,100,30,.1,1,.1,ref lots,ref loss,ref reason)&&lots==.3&&loss==30,"Exact decimal lot boundary recovers extra step lost by division");
Check(RiskVolume(1,1,100,29.999999999,.1,1,.1,ref lots,ref loss,ref reason)&&lots==.2,"True below-budget boundary never rounds volume up");
brokerMultiplier=2;
Check(BrokerRiskVolume(true,100,96,100,.01,100,.01,ref lots,ref loss,ref reason)&&lots==.12&&loss==96,"Broker account-currency valuation overrides tick approximation");
profitAvailable=false;
Check(!BrokerRiskVolume(true,100,96,100,.01,100,.01,ref lots,ref loss,ref reason)&&lots==0&&reason.Contains("PROFIT_UNAVAILABLE"),"Missing broker valuation cannot invent a lot size");
profitAvailable=true;brokerMultiplier=1;
Console.WriteLine(checks+" live EA risk checks passed");
}
}
"@
Add-Type -IgnoreWarnings -TypeDefinition $code
$oldOut=[Console]::Out
$capture=New-Object IO.StringWriter
try { [Console]::SetOut($capture); [RiskFixture]::Run() }
finally { [Console]::SetOut($oldOut) }
Write-Output $capture.ToString()
$tick=Body $ea 'void OnTimer(' 'void OnDeinit('
if($tick -match 'OpenEntry|OrderSend|trade.Buy|trade.Sell') { throw 'Automatic entry in OnTick' }
Write-Output 'PASS no automatic entry in OnTick or OnTimer'
$entry=Body $ea 'void ExecuteConfirmedEntry(' 'int panelWindow=-1'
if ($entry -notmatch 'BrokerSizedVolume\(buy,entry,sl' -or $entry -match 'Readiness\(') { throw 'Fixed levels/final quote risk recheck missing' }
Write-Output 'PASS final submission quote risk recheck'
$panel=Body $ea 'void UpdatePanel(' 'void DrawPlanZones('
if($panel -notmatch 'TimeLocal\(\)>confirmExpires[\s\S]*?CancelEntryConfirmation\(\);[\s\S]*?RefreshOpenReview\(\)') { throw 'UpdatePanel must cancel expired review before refreshing open review' }
Write-Output 'PASS UpdatePanel cancels expired review before RefreshOpenReview'





