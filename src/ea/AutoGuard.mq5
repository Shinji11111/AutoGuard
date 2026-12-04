// Manual chart entries with account-wide entry guard and ATR protection.
#property strict
#property version "4.82"
#include "RuleStamp.mqh"
#include <Trade/Trade.mqh>
#define AUTOGUARD_HISTORY_CANDLES 2000
#resource "AutoGuardPanel.ex5"
input int InpTesterServerUTCOffsetHours=0; // Broker offset for tester UTC discipline and sessions.

input bool InpDemoOnly = true;
input bool InpDockSidebar = true; // Launcher sidebar above Market Watch; false restores chart controls.
input double InpBuyStopLoss = 0; // User price; zero requires sidebar entry.
input double InpSellStopLoss = 0;
input double InpManualRiskPercent = 1.0; // Sidebar adjustable, maximum 1%.
double manualBuySL=0,manualSellSL=0,manualRiskPercent=1.0;
input int InpATR_Period = 14;
input bool InpShowZones = true;
input bool InpShowMajorSR = true; // Auto-attach AutoGuard Major S/R indicator (3,000-bar H1/H4/D1).
input bool InpShowZoneLabels = true; // Small zone annotations; liquidity identity text remains visible.
input bool InpUseHeadShoulders = true; // Closed-pivot pattern overlays and shoulder structure zones.
input bool InpUseRoleReversal = true; // Broken pivot zone + later completed retest/rejection.
input bool InpUseReactionZones = true; // MarketMap confirmed supply/demand, shared chart and stop planner.
input bool InpUseRejectionZones = true; // Drawn-style body-to-wick reversal bands in chart and recommendations.
input bool InpUseSmartMoney = true; // SMC structure zones in the manual planner.
input bool InpSMCOrderBlocks = true;
input bool InpSMCEqualLevels = true;
input bool InpSMCFairValueGaps = true;
input bool InpSMCCloseMitigation = false; // false=wick, true=close for order blocks.
input int InpSMCInternalBars = 5;
input int InpSMCSwingBars = 50;
input double InpSMCEqualATR = 0.1;
input double InpSMCGapATR = 0.1;
input bool InpUseLiquiditySwings = true; // LuxAlgo swing pools in the shared manual planner.
input int InpLiquidityPivotBars = 14;
enum LiquidityArea { LIQUIDITY_WICK_EXTREMITY=0, LIQUIDITY_FULL_RANGE=1 };
input LiquidityArea InpLiquidityArea = LIQUIDITY_WICK_EXTREMITY;
enum LiquidityFilter { LIQUIDITY_COUNT=0, LIQUIDITY_VOLUME=1 };
input LiquidityFilter InpLiquidityFilter = LIQUIDITY_COUNT;
input double InpLiquidityThreshold = 0;
input bool InpLiquidityHighs = true;
input bool InpLiquidityLows = true;
input int InpZoneLookback = AUTOGUARD_HISTORY_CANDLES; // Shared history for every structure algorithm; extra confirmation context below.
input int InpPivotBars = 3;
input double InpZoneWidthATR = 0.25;
input int InpZonesPerSide = 3;
input int InpMaxQuoteAgeSeconds = 30;

input double InpCommissionPerLot = -1; // -1 detects completed-trade costs; >=0 overrides in account currency/lot.
input double InpExecutionAllowancePerLot = 0; // Extra estimated execution loss in account currency/lot; spread is already in price risk.
input double InpMaxSpreadPoints = 50; // Broker points; 0.50 on a two-decimal gold quote.
input double InpMaxSpreadStopPercent = 20;
input string InpSpreadProfiles = ""; // server|symbol|points|stop-percent;...; exact matches, defaults otherwise.
input long InpMagicNumber = 0;
input bool InpCurrentSymbolOnly = false;

CTrade trade;
string issue = "";
string externalEntryNotice="";
int waiting = 0;
int managed = 0;
ulong lastRun = 0;
string panelMessage = "Use AutoGuard Buy/Sell; native MT5 orders bypass the entry guard";
string panelSellReason="",panelBuyReason="";
bool entryBusy = false;
datetime zoneBar = 0;
int zoneHistoryBars = 0;
bool zoneHistorySynced = false;
int zoneScannedBars = 0;
datetime zoneScanStart = 0;
double zoneClose = 0;
int zoneATRHandle = INVALID_HANDLE;
string zoneSymbol = "";
ENUM_TIMEFRAMES zoneTimeframe = PERIOD_CURRENT;
string lockName;
string prefix = "AutoGuard_";
struct PlanZone { double low; double high; bool support; bool shoulder; int smc; datetime formed; int liquidityTouches; double liquidityVolume; };
PlanZone planZones[];
double planZoneWidth=0;
bool zonesReady=false;
bool overlayConfigValid=true;
double previewR=0, previewSpreadPercent=0;
double previewRecommendedSL=0;
string previewRecommendationReason="";
double previewEntry=0,previewQuoteOffset=0;
string previewStopBasis="",previewWarning="";

// Nearest completed structure zone for the chart overlays.
int NearestZone(bool support,double bid,double ask)
{
   int best=-1; double distance=DBL_MAX;
   for(int i=0;i<ArraySize(planZones);i++)
   {
      PlanZone z=planZones[i];
      if(z.support!=support || (support ? z.low>=bid : z.high<=bid)) continue;
      double d=support ? MathMax(0,bid-z.high) : MathMax(0,z.low-bid);
      if(d<distance) { best=i; distance=d; }
   }
   return best;
}

void MergePlanZone(double low,double high,bool support,bool shoulder=false,int smc=0,datetime formed=0,int liquidityTouches=0,double liquidityVolume=0)
{
   // Union surviving overlapping intervals; the recommendation uses the far edge.
   for(int i=ArraySize(planZones)-1;i>=0;i--)
   {
      if(planZones[i].support!=support || planZones[i].low>high || planZones[i].high<low) continue;
      liquidityTouches+=planZones[i].liquidityTouches; liquidityVolume+=planZones[i].liquidityVolume;
      shoulder=shoulder || planZones[i].shoulder; smc=smc | planZones[i].smc;
      if(planZones[i].formed>formed) formed=planZones[i].formed;
      low=MathMin(low,planZones[i].low); high=MathMax(high,planZones[i].high);
      for(int j=i;j<ArraySize(planZones)-1;j++) planZones[j]=planZones[j+1];
      ArrayResize(planZones,ArraySize(planZones)-1);
      i=ArraySize(planZones); // Expanded union may now touch an earlier interval.
   }
   int n=ArraySize(planZones); ArrayResize(planZones,n+1);
   planZones[n].low=low; planZones[n].high=high; planZones[n].support=support; planZones[n].shoulder=shoulder; planZones[n].smc=smc;
   planZones[n].liquidityTouches=liquidityTouches; planZones[n].liquidityVolume=liquidityVolume;
   planZones[n].formed=formed; // Newest confirmed contributing structure, not nearest price.
}

#include "Patterns.mqh"
#include "SmartMoney.mqh"
#include "LiquiditySwings.mqh"
#include "RoleReversal.mqh"
#include "ReactionZones.mqh"
#include "RejectionZones.mqh"

string SMCSource(int source)
{
   return ((source & SMC_OB)!=0 ? "OB " : "")+((source & SMC_EQ)!=0 ? "EQ " : "")+((source & SMC_FVG)!=0 ? "FVG " : "")+((source & SMC_LS)!=0 ? "SWING " : "")+((source & SMC_ROLE)!=0 ? "RETEST " : "")+((source & SMC_REACTION)!=0 ? "REACTION " : "")+((source & SMC_REJECTION)!=0 ? "REJECTION " : "");
}

#include "EntryDiscipline.mqh"

bool EntryAllowed(string &reason)
{
   if(InpDemoOnly && AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO)
   { reason="Entry blocked: demo accounts only"; return false; }
   if(!TerminalInfoInteger(TERMINAL_CONNECTED))
   { reason="Entry blocked: MT5 is disconnected; reconnect to the broker"; return false; }
   if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED))
   { reason="Entry blocked: MT5 Algo Trading is OFF; enable the toolbar button for manually confirmed orders"; return false; }
   if(!MQLInfoInteger(MQL_TRADE_ALLOWED))
   { reason="Entry blocked: Allow Algo Trading is OFF in AutoGuard EA properties"; return false; }
   if(!AccountInfoInteger(ACCOUNT_TRADE_ALLOWED))
   { reason="Entry blocked: broker account trading permission is disabled"; return false; }
   if(!AccountInfoInteger(ACCOUNT_TRADE_EXPERT))
   { reason="Entry blocked: broker account does not allow EA order submission"; return false; }
   if(!EntryStateAllowed(reason) || AccountOccupied(reason) || !DailyEntryAllowed(reason)) return false;
   return true;
}

#include "Commission.mqh"
#include "CostModel.mqh"
#include "SpreadProfile.mqh"

#include "RiskModel.mqh"
#include "QuoteClock.mqh"

bool PlanEntry(bool buy, double &lots, double &sl, double &tp, double &riskPercent, string &reason)
{
   lots=0; sl=buy ? manualBuySL : manualSellSL; tp=0; reason=""; previewWarning=""; previewR=0; previewSpreadPercent=0; previewStopBasis=""; previewEntry=0;
   previewRecommendedSL=0; previewRecommendationReason="Recommendation unavailable: waiting for a fresh quote";
   riskPercent=manualRiskPercent;
   if(!MathIsValidNumber(riskPercent) || riskPercent<=0 || riskPercent>1)
   { reason="NO_TRADE / INVALID_RISK_INPUT"; return false; }
   MqlTick tick;
   if(!SymbolInfoTick(_Symbol,tick) || !MathIsValidNumber(tick.bid) || !MathIsValidNumber(tick.ask) || tick.bid<=0 || tick.ask<tick.bid ||
      tick.time<=0 || tick.time>QuoteClock() || QuoteClock()-tick.time>InpMaxQuoteAgeSeconds)
   { reason="NO_TRADE / INVALID_QUOTE: waiting for a fresh broker quote"; return false; }
   double entry=buy ? tick.ask : tick.bid;
   previewQuoteOffset=buy ? 0 : tick.ask-tick.bid;
   previewEntry=entry;
   double tickSize=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);
   double tickValue=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_VALUE_LOSS);
   double unit=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN);
   double maxVolume=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MAX);
   double volumeStep=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP);
   if(!DailyEntryAllowed(reason)) return false;
   double budget=RiskBudgetForStop(buy,entry,sl,AccountInfoDouble(ACCOUNT_BALANCE)*riskPercent/100);
   double freeMargin=AccountInfoDouble(ACCOUNT_MARGIN_FREE);
   if(!MathIsValidNumber(freeMargin) || freeMargin<0)
   { reason="NO_TRADE / MARGIN_UNAVAILABLE"; return false; }
   double atrValues[];
   if(zonesReady && zoneHistorySynced && zoneATRHandle!=INVALID_HANDLE && CopyBuffer(zoneATRHandle,0,1,1,atrValues)==1)
      RecommendedStop(buy,entry,atrValues[0],tickSize,tick.ask-tick.bid,previewRecommendedSL,previewRecommendationReason);
   else previewRecommendationReason="Recommendation unavailable: loading supporting structure / completed-candle ATR";
   sl=buy ? manualBuySL : manualSellSL;
   if(!MathIsValidNumber(sl) || sl<=0)
   { reason="Open BUY/SELL to plot a draft; choose a valid SL in review before submission"; return false; }
   double signedDistance=(buy ? 1 : -1)*(entry-sl);
   if(signedDistance<=0) { reason="Invalid SL: BUY stop must be below entry; SELL stop above entry"; return false; }
   bool geometryOK=FixedTarget(buy,entry,signedDistance,tickSize,tp,reason);
   previewWarning=(guardWinBudget>0 ? "After qualifying win: aim for 50% of previous trade's net win; minimum lot may exceed half, never the full previous net win or selected/1% balance ceiling. " : "")+"High risk: losses can exceed planned risk. At 25% of TP, SL leaves 25% of the original stop distance; at 50% of TP, SL locks entry plus 5% of TP distance toward profit; fees may exceed this buffer. TP recalculates to 2R at confirmation; lots may decrease. AI/news have no manual authority.";
   double distance=MathAbs(entry-sl);
   if(!MathIsValidNumber(distance) || distance<=0) return false;
   previewR=tp>0 ? (buy ? 1 : -1)*(tp-entry)/distance : 0;
   previewStopBasis="Exact user initial stop; 25% TP reduces original stop distance by 75%; 50% TP triggers +5% TP distance profit lock";
   previewSpreadPercent=(tick.ask-tick.bid)/distance*100;
   string detail=(buy ? "BUY" : "SELL")+" | "+"NORMAL"+
      " | risk cap "+RiskText(riskPercent)+"% budget "+DoubleToString(budget,2)+
      " | entry "+DoubleToString(entry,_Digits)+" | user SL "+DoubleToString(sl,_Digits)+
      " | distance "+DoubleToString(distance,_Digits)+" | default 2R "+DoubleToString(entry+(buy ? 1 : -1)*distance*2,_Digits)+
      " | TP "+DoubleToString(tp,_Digits)+" | R "+DoubleToString(previewR,2);
   if(!geometryOK) { reason+=" | "+detail; return false; }
   // Show the 2R draft target even when an exact SL needs tick-grid correction.
   // Validation still blocks sizing and submission; never change the chosen SL.
   if(!PriceIsOnTick(sl,tickSize))
   { reason="Invalid SL: enter a price on the broker tick grid; AutoGuard will not move it | "+detail; return false; }
   if(!ValidLevels(_Symbol,buy,sl,tp)) { reason="NO_TRADE / INVALID_BROKER_LEVELS | "+detail; return false; }
   string spreadBasis="";
   if(!SpreadAllowed((tick.ask-tick.bid)/_Point,previewSpreadPercent,spreadBasis))
   { reason="NO_TRADE / SPREAD_LIMIT: "+spreadBasis+" | "+detail; return false; }
   detail+=" | "+spreadBasis;
   double loss=0;
   if(!MathIsValidNumber(tickSize) || tickSize<=0 || !MathIsValidNumber(tickValue) || tickValue<=0)
   { reason="NO_TRADE / INVALID_BROKER_DATA | "+detail; return false; }
   if(!BrokerSizedVolume(buy,entry,sl,budget,unit,maxVolume,volumeStep,lots,loss,reason))
   {
      if(StringFind(reason,"POSITION_TOO_SMALL")>=0)
      {
         double minimumProfit=0;
         if(OrderCalcProfit(buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,_Symbol,unit,entry,sl,minimumProfit) && minimumProfit<0)
            reason+=" : minimum "+DoubleToString(unit,8)+" lot risks "+DoubleToString(-minimumProfit,2)+
               " "+AccountInfoString(ACCOUNT_CURRENCY)+"; risk budget "+DoubleToString(budget,2)+". Edit your SL to revise the plan.";
      }
      reason+=" | "+detail; return false;
   }
   reason=(previewWarning!="" ? "REVIEW: "+previewWarning : "READY")+" | "+detail+" | lots "+DoubleToString(lots,8)+" | projected loss "+DoubleToString(loss,2);
   return true;
}

#include "Readiness.mqh"
#include "Journal.mqh"
#include "StopLock.mqh"
#include "EntrySafety.mqh"
#include "Rendering.mqh"
#include "Sessions.mqh"

void ExecuteConfirmedEntry(bool buy,double approvedLots,double approvedSL,double approvedTP,string approvedWarning)
{
   if(entryBusy) return;
   string reason="";
   if(!AcquireEntryFileLock(reason)) { panelMessage=reason; UpdatePanel(); return; }
   double protectionLease=0;
   if(!AcquireProtectionLease(protectionLease))
   { ReleaseEntryFileLock(); panelMessage="Entry waiting: shared stop authority unavailable/busy; finish migration in AutoGuard"; UpdatePanel(); return; }
   ExecuteConfirmedEntryLocked(buy,approvedLots,approvedSL,approvedTP,approvedWarning);
   ReleaseProtectionLease(protectionLease);
   ReleaseEntryFileLock();
}
void ExecuteConfirmedEntryLocked(bool buy,double approvedLots,double approvedSL,double approvedTP,string approvedWarning)
{
   if(entryBusy) return;
   entryBusy=true;
   // Terminal-wide lock serializes AutoGuard chart instances. Keep uncertain sends locked.
   double lease=GlobalVariableGet(lockName);
   if(lease>TimeLocal() || !GlobalVariableSetOnCondition(lockName,(double)TimeLocal()+120,lease))
      panelMessage="Another AutoGuard chart is submitting an entry";
   else
   {
      string reason;
      double lots,sl,tp,riskPercent;
      guardChecked=0; // Re-read broker history under the submission lock.
      if(EntryAllowed(reason))
      {
         // Preserve the acknowledged user SL; fresh quote determines the 2R TP.
         lots=approvedLots; sl=approvedSL; tp=approvedTP;
         riskPercent=manualRiskPercent;
         if(!MathIsValidNumber(riskPercent) || riskPercent<=0 || riskPercent>1)
         { panelMessage="NO_TRADE / INVALID_RISK_INPUT"; GlobalVariableSet(lockName,0); entryBusy=false; UpdatePanel(); return; }
         MqlTick quote;
         double tickSize=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE);
         double tickValue=SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_VALUE_LOSS);
         if(!SymbolInfoTick(_Symbol,quote) || !MathIsValidNumber(quote.bid) || !MathIsValidNumber(quote.ask) ||
            quote.bid<=0 || quote.ask<quote.bid || quote.time<=0 || quote.time>QuoteClock() || QuoteClock()-quote.time>InpMaxQuoteAgeSeconds ||
            !MathIsValidNumber(tickSize) || !MathIsValidNumber(tickValue) || tickSize<=0 || tickValue<=0 ||
            !MathIsValidNumber(approvedLots) || approvedLots<=0 || !MathIsValidNumber(sl) || sl<=0)
         { panelMessage="NO_TRADE / INVALID_BROKER_LEVELS_OR_QUOTE: review the current plan"; GlobalVariableSet(lockName,0); entryBusy=false; UpdatePanel(); return; }
         double entry=buy ? quote.ask : quote.bid;
         double distance=(buy ? 1 : -1)*(entry-sl);
         if(!PriceIsOnTick(sl,tickSize) || !FixedTarget(buy,entry,distance,tickSize,tp,reason) || !ValidLevels(_Symbol,buy,sl,tp))
         { panelMessage="NO_TRADE / INVALID_BROKER_LEVELS_OR_QUOTE: fixed SL or 2R TP is invalid"; GlobalVariableSet(lockName,0); entryBusy=false; UpdatePanel(); return; }
         if(!SpreadAllowed((quote.ask-quote.bid)/_Point,(quote.ask-quote.bid)/distance*100,reason))
         { panelMessage="NO_TRADE / SPREAD_LIMIT: current spread exceeds the limit"; GlobalVariableSet(lockName,0); entryBusy=false; UpdatePanel(); return; }
         // Quote movement may reduce lots to maintain the risk cap; never widen SL,
         // or increase the acknowledged volume. TP follows the acknowledged 2R formula.
         double safeLots=0,loss=0;
         if(!BrokerSizedVolume(buy,entry,sl,RiskBudgetForStop(buy,entry,sl,AccountInfoDouble(ACCOUNT_BALANCE)*riskPercent/100),
            SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN),MathMin(approvedLots,SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MAX)),
            SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP),safeLots,loss,reason))
         { panelMessage=reason; GlobalVariableSet(lockName,0); entryBusy=false; UpdatePanel(); return; }
         lots=safeLots;
         MqlTradeRequest request={}; MqlTradeCheckResult checked={};
         request.action=TRADE_ACTION_DEAL; request.symbol=_Symbol; request.volume=lots;
         request.type=buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL; request.price=buy ? quote.ask : quote.bid;
         request.sl=sl; request.tp=tp; request.magic=(ulong)InpMagicNumber; request.deviation=10;
         long filling=SymbolInfoInteger(_Symbol,SYMBOL_FILLING_MODE);
         if((filling & SYMBOL_FILLING_FOK)!=0) request.type_filling=ORDER_FILLING_FOK;
         else if((filling & SYMBOL_FILLING_IOC)!=0) request.type_filling=ORDER_FILLING_IOC;
         else if(SymbolInfoInteger(_Symbol,SYMBOL_TRADE_EXEMODE)!=SYMBOL_TRADE_EXECUTION_MARKET) request.type_filling=ORDER_FILLING_RETURN;
         else
         { panelMessage="NO_TRADE / UNSUPPORTED_FILLING_MODE"; GlobalVariableSet(lockName,0); entryBusy=false; UpdatePanel(); return; }
         if(!OrderCheck(request,checked) || (checked.retcode!=0 && checked.retcode!=TRADE_RETCODE_DONE))
         { panelMessage="Broker preflight: "+checked.comment; GlobalVariableSet(lockName,0); entryBusy=false; UpdatePanel(); return; }
         guardChecked=0;
         if(!EntryAllowed(reason) || !FinalRiskAllowed(buy,entry,sl,lots,AccountInfoDouble(ACCOUNT_BALANCE)*riskPercent/100,reason) || !BeginEntryIntent(sl,reason))
         { panelMessage=reason; GlobalVariableSet(lockName,0); entryBusy=false; UpdatePanel(); return; }
         // Bind the copy group to this exact broker request before it can leave
         // the terminal. Recovery never guesses from symbol, SL or ticket order.
         if(!CopyBindRequest(entryRequestToken,buy,sl))
         { ClearEntryIntent(); panelMessage="Entry blocked: cannot persist copy request association; no order sent"; GlobalVariableSet(lockName,0); entryBusy=false; UpdatePanel(); return; }
         trade.SetTypeFilling(request.type_filling);
         trade.SetExpertMagicNumber((ulong)InpMagicNumber);
         bool sent=buy ? trade.Buy(lots,_Symbol,quote.ask,sl,tp,entryRequestToken) : trade.Sell(lots,_Symbol,quote.bid,sl,tp,entryRequestToken);
         uint code=trade.ResultRetcode();
         RecordEntryResult(code,trade.ResultOrder());
         CopyRecordRequestResult(entryRequestToken,code,trade.ResultOrder());
         if(sent && (code==TRADE_RETCODE_DONE || code==TRADE_RETCODE_DONE_PARTIAL))
         {
            if(HistoryDealSelect(trade.ResultDeal()))
            {
               long pid=HistoryDealGetInteger(trade.ResultDeal(),DEAL_POSITION_ID);
               for(int p=0;p<PositionsTotal();p++) { ulong ticket=PositionGetTicket(p); if(PositionGetInteger(POSITION_IDENTIFIER)==pid) { if(!CommitStop(ticket,sl)) { ForceCloseUnprotected(ticket,"Cannot persist reviewed SL"); panelMessage=issue; GlobalVariableSet(lockName,0); entryBusy=false; UpdatePanel(); return; } else RecordPlan(ticket,sl,tp,true); } }
            }
         }
         panelMessage=(sent && (code==TRADE_RETCODE_DONE || code==TRADE_RETCODE_DONE_PARTIAL)) ?
            "Opened manual "+(buy ? "BUY" : "SELL")+" | SL "+DoubleToString(sl,_Digits)+" | TP "+DoubleToString(tp,_Digits)+" | lots "+DoubleToString(lots,8) : "Entry result: "+trade.ResultRetcodeDescription();
         string pendingReason="";
         if(!ReconcileEntryIntent(pendingReason)) panelMessage+=" | "+pendingReason;
         // The durable request now owns uncertain results; never rely on lease expiry.
         GlobalVariableSet(lockName,0);
      }
      else { panelMessage=reason; GlobalVariableSet(lockName,0); }
   }
   entryBusy=false;
   UpdatePanel();
}

int panelWindow=-1,panelHandle=INVALID_HANDLE,majorSRHandle=INVALID_HANDLE;
bool panelExpanded=false;
int PanelObjectWindow(string name) { return (StringFind(name,prefix+"Zone_")==0 && StringFind(name,"Text")>=0) ? 0 : panelWindow; }
string sidebarSession="",sidebarReviewKey="",sidebarDraftKey="";
#include "ManualConfirm.mqh"
#include "AccountCopy.mqh"
#include "TargetControl.mqh"
bool nativeOneClickWasVisible=false;



void PanelBox(string name,int x,int y,int width,int height,color bg,bool button=false,color border=clrNONE,int zorder=-1)
{
   KeepOverlay(name);
   if(ObjectFind(0,name)<0)
   {
      ObjectCreate(0,name,button ? OBJ_BUTTON : OBJ_RECTANGLE_LABEL,PanelObjectWindow(name),0,0);
      if(button) OverlayString(0,name,OBJPROP_TEXT,"");
   }
   OverlayInteger(0,name,OBJPROP_CORNER,CORNER_LEFT_UPPER);
   OverlayInteger(0,name,OBJPROP_XDISTANCE,x);
   OverlayInteger(0,name,OBJPROP_YDISTANCE,y);
   OverlayInteger(0,name,OBJPROP_XSIZE,width);
   OverlayInteger(0,name,OBJPROP_YSIZE,height);
   OverlayInteger(0,name,OBJPROP_BGCOLOR,bg);
   OverlayInteger(0,name,OBJPROP_COLOR,border==clrNONE ? bg : border);
   OverlayInteger(0,name,OBJPROP_BORDER_COLOR,border==clrNONE ? bg : border);
   OverlayInteger(0,name,OBJPROP_BACK,false);
   OverlayInteger(0,name,OBJPROP_SELECTABLE,false);
   OverlayInteger(0,name,OBJPROP_ZORDER,zorder>=0 ? zorder : (button ? 20 : 10));
}

// Flat card with a separate border color. MT5 has no true rounded corners,
// so this uses restrained borders + layered cards instead of the default chunky button look.
void PanelCard(string name,int x,int y,int width,int height,color bg,color border,bool button=false,int zorder=-1)
{
   PanelBox(name,x,y,width,height,bg,button,border,zorder);
}

void PanelText(string name,string text,int x,int y,int size,color ink,ENUM_ANCHOR_POINT anchor=ANCHOR_LEFT_UPPER,int zorder=21)
{
   KeepOverlay(name);
   // An empty OBJ_LABEL renders the platform's default 'Label' on some builds.
   if(text=="") { ObjectDelete(0,name); return; }
   if(ObjectFind(0,name)<0) ObjectCreate(0,name,OBJ_LABEL,PanelObjectWindow(name),0,0);
   OverlayInteger(0,name,OBJPROP_CORNER,CORNER_LEFT_UPPER);
   OverlayInteger(0,name,OBJPROP_ANCHOR,anchor);
   OverlayInteger(0,name,OBJPROP_XDISTANCE,x);
   OverlayInteger(0,name,OBJPROP_YDISTANCE,y);
   OverlayInteger(0,name,OBJPROP_FONTSIZE,size);
   OverlayInteger(0,name,OBJPROP_COLOR,ink);
   OverlayInteger(0,name,OBJPROP_SELECTABLE,false);
   OverlayInteger(0,name,OBJPROP_BACK,false);
   OverlayInteger(0,name,OBJPROP_ZORDER,zorder);
   OverlayString(0,name,OBJPROP_FONT,"Segoe UI");
   OverlayString(0,name,OBJPROP_TEXT,text);
}

#include "QuoteTypography.mqh"

string PanelClip(string text,int width)
{
   if(QPWidth(text,9,"Segoe UI")<=width) return text;
   while(StringLen(text)>0 && QPWidth(text+"...",9,"Segoe UI")>width)
      text=StringSubstr(text,0,StringLen(text)-1);
   return text+"...";
}
string PanelTimeframe()
{
   string tf=EnumToString((ENUM_TIMEFRAMES)ChartPeriod(0));
   StringReplace(tf,"PERIOD_","");
   return tf;
}

void PanelQuote(string name,double price,int x,int width,bool available,color muted)
{
   QPPrice(name,price,available,x,width,96,clrWhite,muted);
}
void UpdatePanel()
{
   if(InpDockSidebar)
   {
      DrawPlanZones();
      UpdateMarketSessions();
      if(confirmPending && (TimeLocal()>confirmExpires || _Symbol!=confirmSymbol || (ENUM_TIMEFRAMES)ChartPeriod(0)!=confirmTimeframe))
         CancelEntryConfirmation();
      if(confirmPending)
      {
         RefreshOpenReview();
         DrawReviewChart();
      }
      PublishSidebar();
      // Let MT5 present the retained chart objects with its normal repaint.
      return;
   }
   panelWindow=ChartWindowFind(0,"AutoGuard controls");
   if(panelWindow<1) return; // Never fall back to placing controls over candles.
   int wantedHeight=ChartGetInteger(0,CHART_WIDTH_IN_PIXELS)<1080 && confirmPending ? 390 : 300;
   if(ChartGetInteger(0,CHART_HEIGHT_IN_PIXELS,panelWindow)!=wantedHeight) ChartSetInteger(0,CHART_HEIGHT_IN_PIXELS,panelWindow,wantedHeight);
   // Premium compact quote panel. Functionality is unchanged: SELL/BUY remain the only order buttons.
   MqlTick tick; bool quote=SymbolInfoTick(_Symbol,tick);
   

   const int px=8, py=18, pw=344; // SELL 124 : AUTO 80 : BUY 124; 4px gutters.
   const color shell=C'9,18,30';
   const color header=C'14,27,44';
   const color border=C'39,62,88';
   const color muted=C'145,166,194';
   const color sellBg=C'46,27,37';
   const color sellBorder=C'78,42,57';
   const color buyBg=C'19,45,43';
   const color buyBorder=C'33,78,70';
   const color autoBg=C'20,30,44';
   const color gold=C'207,160,67';

   // Outer shell + header strip.
   PanelCard(prefix+"QuoteShell",px,py,pw,98,shell,border,false);
   PanelCard(prefix+"QuoteHeader",px+1,py+1,pw-2,27,header,header,false);
   PanelText(prefix+"QuoteSymbol",_Symbol,px+10,py+5,10,clrWhite);
   PanelText(prefix+"QuoteTF",PanelTimeframe(),px+16+QPWidth(_Symbol,10,"Segoe UI"),py+6,8,muted);
   PanelText(prefix+"QuoteDesc",_Symbol=="XAUUSD" ? "GOLD / USD" : "LIVE MARKET",px+245,py+6,8,muted);

   string checks[20], reasons[2];
   bool passed[20], ready[2];
   double volumes[2],stops[2],targets[2],ratios[2],risks[2];

   for(int side=0;side<2;side++)
   {
      double lots=0,sl=0,tp=0,risk=0; string reason=""; bool buy=side==1;
      ready[side]=Readiness(buy,lots,sl,tp,risk,reason);
      volumes[side]=lots; stops[side]=sl; targets[side]=tp; ratios[side]=previewR; risks[side]=risk; reasons[side]=reason;
      if(buy) panelBuyReason=reason; else panelSellReason=reason;

      string name=prefix+(buy ? "Buy" : "Sell");
      int x=buy ? px+216 : px+4;
      color bg=buy ? buyBg : sellBg;
      color edge=buy ? buyBorder : sellBorder;

      PanelCard(name,x,py+32,124,61,bg,edge,true);
      string hover=(buy ? "BUY" : "SELL")+" if you continue\nSL: "+(sl>0 ? DoubleToString(sl,_Digits) : "unavailable")+"\nTP: "+(tp>0 ? DoubleToString(tp,_Digits) : "unavailable")+"\nLots: "+DoubleToString(lots,8)+" | Risk cap: "+RiskText(risk)+"%\n"+(ready[side] ? (previewWarning!="" ? "WARNING: "+previewWarning : "Click to review and confirm") : reason);
      PanelText(name+"Header",buy ? "BUY" : "SELL",x+10,py+38,9,buy ? C'80,201,164' : C'238,124,143');
      PanelText(name+"State",ready[side] ? (previewWarning!="" ? "REVIEW" : "CONFIRM") : "BLOCKED",x+70,py+39,7,ready[side] ? C'118,209,167' : C'229,168,58');
      PanelQuote(name,buy ? tick.ask : tick.bid,x,124,quote,muted);
      PanelBox(name+"Bar",x,py+90,124,3,ready[side] ? (buy ? C'80,201,164' : C'238,124,143') : C'229,168,58');
      string parts[]={"","Header","State","Bar","Price","Digits","Pipette"};
      for(int part=0;part<ArraySize(parts);part++) OverlayString(0,name+parts[part],OBJPROP_TOOLTIP,hover);

      for(int i=0;i<10;i++)
      {
         checks[side*10+i]=checkText[i];
         passed[side*10+i]=checkOK[i];
      }
   }

   // Center risk-size card. It never submits an order.
   string volume="AUTO";
   if(volumes[0]>0 && volumes[1]>0 && MathAbs(volumes[0]-volumes[1])<1e-8)
   {
      volume=DoubleToString(volumes[0],8);
      int dot=StringFind(volume,".");
      while(dot>=0 && StringLen(volume)-dot>3 && StringSubstr(volume,StringLen(volume)-1)=="0")
         volume=StringSubstr(volume,0,StringLen(volume)-1);
   }

   PanelCard(prefix+"VolumeBox",px+132,py+32,80,61,autoBg,gold,false,30);
   PanelText(prefix+"VolumeTitle","AUTO SIZE",px+143,py+38,7,muted);
   int volumeFont=11;
   while(volumeFont>7 && QPWidth(volume,volumeFont,"Segoe UI")>68) volumeFont--;
   PanelText(prefix+"Volume",volume,px+132+(80-QPWidth(volume,volumeFont,"Segoe UI"))/2,py+55,volumeFont,clrWhite,ANCHOR_LEFT_UPPER,31);
   string riskText=(risks[0]>0 && risks[1]>0 && risks[0]==risks[1]) ? RiskText(risks[0])+"% RISK" : "RISK SIZED";
   PanelText(prefix+"VolumeRisk",riskText,px+141,py+77,7,gold);
   OverlayString(0,prefix+"Volume",OBJPROP_TOOLTIP,"Risk-sized lots: Sell "+DoubleToString(volumes[0],8)+" / Buy "+DoubleToString(volumes[1],8));

   // Collapsible readiness row.
   PanelCard(prefix+"Status",px,py+103,pw,25,C'14,24,38',border,true);
   string status=(panelExpanded ? "- " : "+ ")+"SELL "+(ready[0] ? "CONFIRM" : "BLOCKED")+"   |   BUY "+(ready[1] ? "CONFIRM" : "BLOCKED");
   PanelText(prefix+"StatusText",status,px+10,py+108,8,clrWhite);
   OverlayString(0,prefix+"Status",OBJPROP_TOOLTIP,"Show/hide structure, ATR, risk and entry checks");

   UpdateMarketSessions();
   DrawPlanZones();

   // Compact plan preview under the quote panel.
   PanelCard(prefix+"PlanBox",px,py+132,pw,42,C'12,21,34',border,false);
   for(int side=0;side<2;side++)
   {
      string name=prefix+"Plan"+IntegerToString(side);
      string detail=stops[side]>0 && targets[side]>0 ? "SL "+DoubleToString(stops[side],_Digits)+" | TP "+DoubleToString(targets[side],_Digits) : "Plan unavailable - hover for reason";
      string text=(side==0 ? "SELL  " : "BUY   ")+PanelClip(detail,300);
      PanelText(name,text,px+10,py+138+side*17,8,side==0 ? C'236,135,148' : C'80,201,164');
      OverlayString(0,name,OBJPROP_TOOLTIP,reasons[side]+" | TP "+DoubleToString(targets[side],_Digits)+" | Plan: "+checks[side*10+9]);
   }

   BeginOverlay(prefix+"Detail_");
   if(panelExpanded && !confirmPending)
   {
      int width=(int)MathMin(520,ChartGetInteger(0,CHART_WIDTH_IN_PIXELS)-16);
      int height=(int)ChartGetInteger(0,CHART_HEIGHT_IN_PIXELS,panelWindow);
      int rows=MathMax(1,MathMin(10,(height-78)/19));
      PanelCard(prefix+"Detail_Background",360,18,width,62+rows*19,C'10,18,30',border,false);
      PanelText(prefix+"Detail_Title","AUTOGUARD / USER SL / AUTO LOTS / 2R TP",370,28,9,clrWhite);
      PanelText(prefix+"Detail_Message",PanelClip(panelMessage,width-24),370,48,8,muted);
      int shown=0;
      for(int pass=0;pass<2;pass++) for(int i=0;i<20 && shown<rows;i++)
      {
         if(passed[i]!=(pass==1)) continue;
         bool duplicate=false;
         for(int j=0;j<i;j++) if(checks[j]==checks[i] && passed[j]==passed[i]) duplicate=true;
         if(duplicate) continue;
         string text=(passed[i] ? "OK  " : "BLOCK  ")+checks[i];
         if(checks[i]!=checks[(i+10)%20]) text=(i<10 ? "SELL: " : "BUY: ")+text;
         string name=prefix+"Detail_Row"+IntegerToString(shown);
         PanelText(name,PanelClip(text,width-24),370,73+shown*19,8,passed[i] ? C'118,209,167' : C'236,135,148');
         OverlayString(0,name,OBJPROP_TOOLTIP,text);
         shown++;
      }
   }

   EndOverlay();
   DrawBlockedEntry();
   if(confirmPending && (TimeLocal()>confirmExpires || _Symbol!=confirmSymbol || (ENUM_TIMEFRAMES)ChartPeriod(0)!=confirmTimeframe))
      CancelEntryConfirmation();
   if(confirmPending) RefreshOpenReview();
   DrawEntryConfirmation();
   Comment("");
}

void DrawPlanZones()
{
   if(!InpShowZones) { BeginOverlay(prefix+"Zone_"); EndOverlay(); return; }
   // Keep the previous complete view during a temporary history/quote reload.
   if(!zonesReady) return;
   MqlTick tick;
   double bid=SymbolInfoTick(_Symbol,tick) && tick.bid>0 ? tick.bid : zoneClose;
   BeginOverlay(prefix+"Zone_");
   // Always expose the shared scan and nearest prices, including off-screen levels.
   int summaryY=200;
   if(!InpDockSidebar) PanelBox(prefix+"Zone_Summary",8,summaryY,344,81,C'12,21,34');
   string scan="STRUCTURE  "+EnumToString(zoneTimeframe)+"  "+IntegerToString(zoneScannedBars)+" / "+IntegerToString(InpZoneLookback)+" closed candles";
   if(!InpDockSidebar) PanelText(prefix+"Zone_Scan",scan,18,summaryY+5,8,clrSilver);
   if(!InpDockSidebar) PanelText(prefix+"Zone_Legend","BRIGHT latest  |  SOLID recent  |  DASHED past",18,summaryY+59,8,clrSilver);
   for(int side=0;side<2;side++)
   {
      int nearest=NearestZone(side==0,bid,bid);
      string detail=side==0 ? "SUPPORT  " : "RESISTANCE  ";
      if(nearest<0) detail+="none in scan";
      else detail+=DoubleToString(planZones[nearest].low,_Digits)+" - "+DoubleToString(planZones[nearest].high,_Digits);
      string label=prefix+"Zone_Nearest"+IntegerToString(side);
      if(!InpDockSidebar)
      {
         PanelText(label,detail,18,summaryY+23+side*17,8,side==0 ? C'80,201,164' : C'238,124,143');
         OverlayString(0,label,OBJPROP_TOOLTIP,detail+" | nearest active zone from the entire scan; may be outside the visible price range");
      }
   }
   datetime bar=zoneBar;
   datetime start=zoneScanStart;
   datetime end=bar+PeriodSeconds(PERIOD_CURRENT)*12;
   int chartWidth=(int)ChartGetInteger(0,CHART_WIDTH_IN_PIXELS);
   int chartHeight=(int)ChartGetInteger(0,CHART_HEIGHT_IN_PIXELS);
   for(int side=0;side<2;side++)
   {
      bool support=side==0; bool used[]; ArrayResize(used,ArraySize(planZones)); ArrayInitialize(used,false);
      datetime newest=0;
      for(int j=0;j<ArraySize(planZones);j++)
      {
         PlanZone candidate=planZones[j];
         if(candidate.support!=support || (support ? candidate.low>=bid : candidate.high<=bid)) continue;
         if(candidate.formed>newest) newest=candidate.formed;
      }
      int labelY=-1000;
      // Draw every eligible active zone; only price badges are limited to reduce clutter.
      for(int shown=0;shown<ArraySize(planZones);shown++)
      {
         int best=-1; double distance=DBL_MAX;
         for(int j=0;j<ArraySize(planZones);j++)
         {
            PlanZone z=planZones[j];
            if(used[j] || z.support!=support || (support ? z.low>=bid : z.high<=bid)) continue;
            double d=support ? MathMax(0,bid-z.high) : MathMax(0,z.low-bid);
            if(d<distance) { best=j; distance=d; }
         }
         if(best<0) break; used[best]=true; PlanZone z=planZones[best];
         string name=prefix+"Zone_"+(support ? "S" : "R")+IntegerToString(shown);
         int age=z.formed>0 ? MathMax(0,iBarShift(_Symbol,PERIOD_CURRENT,z.formed,false)-1) : InpZoneLookback;
         bool latest=z.formed>0 && z.formed==newest;
         bool recent=age<=80;
         string recency=latest ? "LATEST" : (recent ? "RECENT" : "PAST");
         string ageDetail=recency+" | confirmed "+IntegerToString(age)+" closed candles ago; "+TimeToString(z.formed,TIME_DATE|TIME_MINUTES)+" | merged zones use newest contributing confirmation";
         color ink=latest ? (support ? C'43,255,177' : C'255,91,122') :
                   (recent ? (support ? C'73,174,139' : C'192,100,119') : (support ? C'54,91,79' : C'101,65,75'));
         color shade=latest ? (support ? C'14,72,53' : C'82,22,37') :
                     (recent ? (support ? C'17,40,32' : C'44,23,31') : (support ? C'12,22,20' : C'26,17,22'));
         // EQ pools keep their planner interval, but use a distinct liquidity palette.
         bool liquidityPool=(z.smc & (SMC_EQ|SMC_LS))!=0;
         color poolInk=support ? C'255,199,75' : C'180,135,255';
         if(liquidityPool)
         {
            ink=poolInk;
            shade=support ? C'58,43,14' : C'39,25,61';
         }
         OverlayObject(0,name,OBJ_RECTANGLE,0,start,z.low,end,z.high);
         OverlayInteger(0,name,OBJPROP_COLOR,shade);
         OverlayInteger(0,name,OBJPROP_FILL,true); OverlayInteger(0,name,OBJPROP_BACK,true);
         OverlayInteger(0,name,OBJPROP_SELECTABLE,false);
         string edge=name+"Edge";
         OverlayObject(0,edge,OBJ_TREND,0,start,support ? z.low : z.high,end,support ? z.low : z.high);
         OverlayInteger(0,edge,OBJPROP_COLOR,ink); OverlayInteger(0,edge,OBJPROP_WIDTH,latest ? 3 : 1);
         OverlayInteger(0,edge,OBJPROP_STYLE,latest || recent ? STYLE_SOLID : STYLE_DASH);
         OverlayInteger(0,edge,OBJPROP_RAY_RIGHT,false); OverlayInteger(0,edge,OBJPROP_SELECTABLE,false);
         OverlayInteger(0,edge,OBJPROP_BACK,true);
         string zoneDetail=(support ? "Support " : "Resistance ")+DoubleToString(z.low,_Digits)+" - "+DoubleToString(z.high,_Digits)+" | "+SMCSource(z.smc)+(z.shoulder ? "H&S | " : "")+ageDetail;
         OverlayString(0,name,OBJPROP_TOOLTIP,zoneDetail);
         OverlayString(0,edge,OBJPROP_TOOLTIP,zoneDetail);
         if(liquidityPool)
         {
            // Use the identical merged interval that the manual planner sees.
            string pool=(support ? "Sell-side liquidity / " : "Buy-side liquidity / ")+((z.smc & SMC_EQ)!=0 ? (support ? "EQL " : "EQH ") : "")+((z.smc & SMC_LS)!=0 ? "SWING" : "");
            string swingDetail=(z.smc & SMC_LS)!=0 ? " | swing delayed touches (sum): "+IntegerToString(z.liquidityTouches)+" | tick volume (sum): "+DoubleToString(z.liquidityVolume,0) : "";
            string liquidity=name+"Liquidity";
            OverlayObject(0,liquidity,OBJ_TREND,0,start,support ? z.low : z.high,end,support ? z.low : z.high);
            OverlayInteger(0,liquidity,OBJPROP_COLOR,poolInk);
            OverlayInteger(0,liquidity,OBJPROP_STYLE,STYLE_DOT);
            OverlayInteger(0,liquidity,OBJPROP_RAY_RIGHT,false); OverlayInteger(0,liquidity,OBJPROP_SELECTABLE,false);
            OverlayString(0,liquidity,OBJPROP_TOOLTIP,pool+swingDetail+" | inferred from confirmed pivots, not measured resting orders | merged planner zone "+DoubleToString(z.low,_Digits)+" - "+DoubleToString(z.high,_Digits));
            // Keep a readable identity on each pool even when other zone labels are hidden.
            // Anchor at the current bar so the text does not depend on future chart space.
            OverlayObject(0,liquidity+"Text",OBJ_TEXT,0,bar,support ? z.low : z.high);
            OverlayString(0,liquidity+"Text",OBJPROP_TEXT,(support ? "SELL LIQUIDITY " : "BUY LIQUIDITY ")+((z.smc & SMC_EQ)!=0 ? (support ? "EQL " : "EQH ") : "")+((z.smc & SMC_LS)!=0 ? "SWING" : ""));
            OverlayString(0,liquidity+"Text",OBJPROP_FONT,"Arial Bold");
            OverlayString(0,liquidity+"Text",OBJPROP_TOOLTIP,pool+swingDetail+" | "+zoneDetail);
            OverlayInteger(0,liquidity+"Text",OBJPROP_COLOR,C'240,240,240');
            OverlayInteger(0,liquidity+"Text",OBJPROP_FONTSIZE,9); OverlayInteger(0,liquidity+"Text",OBJPROP_SELECTABLE,false);
            OverlayInteger(0,liquidity+"Text",OBJPROP_ANCHOR,support ? ANCHOR_RIGHT_UPPER : ANCHOR_RIGHT_LOWER);
         }
         if(!InpShowZoneLabels) continue; // Keep every active overlay; suppress only floating annotations.
         if(shown>=InpZonesPerSide && !latest) continue; // Always identify the newest visible zone.
         int x,y;
         if(!ChartTimePriceToXY(0,0,bar,(z.low+z.high)/2,x,y) || y<125 || y>chartHeight-85) continue;
         if(labelY!=-1000) y=support ? MathMax(y,labelY+18) : MathMin(y,labelY-18);
         y=MathMax(130,MathMin(chartHeight-88,y)); labelY=y;
         string text=(support ? "S" : "R")+IntegerToString(shown+1)+(shown==0 ? " NEAR " : " ")+recency+" "+(z.shoulder ? "H&S " : "")+SMCSource(z.smc)+DoubleToString(z.low,_Digits)+" - "+DoubleToString(z.high,_Digits);
         // OBJ_LABEL has no background: retain the full wording without covering candles with a card.
         PanelText(name+"Text",text,MathMax(8,chartWidth-68),y,7,ink,ANCHOR_RIGHT_UPPER);
         OverlayString(0,name+"Text",OBJPROP_TOOLTIP,ageDetail+" | "+(support ? "Support" : "Resistance")+" | Informational structure; user chooses SL, TP at 2R from entry. Bid zones. Source: closed chart-timeframe pivots"+(z.shoulder ? " + H&S shoulder" : "")+(z.smc!=0 ? " + "+SMCSource(z.smc)+"SMC confluence" : "")+".");
      }
   }
   EndOverlay();
}

void UpdateZones()
{
   ENUM_TIMEFRAMES timeframe=_Period;
   if(!overlayConfigValid || ChartSymbol(0)!=_Symbol || ChartPeriod(0)!=timeframe)
   { zonesReady=false; return; }
   if(zoneSymbol!=_Symbol || zoneTimeframe!=timeframe)
   {
      if(zoneATRHandle!=INVALID_HANDLE) { IndicatorRelease(zoneATRHandle); zoneATRHandle=INVALID_HANDLE; }
      zoneSymbol=_Symbol;
      zoneTimeframe=timeframe;
      zoneBar=0; zoneHistoryBars=0; zoneHistorySynced=false; zoneScannedBars=0;
      zoneScanStart=0; zoneClose=0; zonesReady=false; planZoneWidth=0;
      ArrayResize(planZones,0);
      ObjectsDeleteAll(0,prefix+"Zone_");
      ObjectsDeleteAll(0,prefix+"Pattern_");
      ObjectsDeleteAll(0,prefix+"SMC_");
   }
   // Start preparing ATR for this chart even while its history is synchronizing.
   // The timer retries as the local series and indicator buffer become available.
   if(zoneATRHandle==INVALID_HANDLE) zoneATRHandle=iATR(_Symbol,timeframe,InpATR_Period);
   bool synced=TerminalInfoInteger(TERMINAL_CONNECTED) && SeriesInfoInteger(_Symbol,timeframe,SERIES_SYNCHRONIZED);
   datetime bar=(datetime)SeriesInfoInteger(_Symbol,timeframe,SERIES_LASTBAR_DATE);
   int historyBars=(int)SeriesInfoInteger(_Symbol,timeframe,SERIES_BARS_COUNT);
   if(bar==zoneBar && historyBars==zoneHistoryBars && synced==zoneHistorySynced && zonesReady) return;
   zonesReady=false;
   if(bar==0 || historyBars<=2*InpPivotBars+1 || zoneATRHandle==INVALID_HANDLE ||
      BarsCalculated(zoneATRHandle)<=InpATR_Period) return;
   MqlRates rates[]; ArraySetAsSeries(rates,true);
   int confirmationBars=InpPivotBars;
   // Role reversal reuses these confirmed pivots; no extra older context is needed.
   if(InpUseSmartMoney) confirmationBars=MathMax(confirmationBars,MathMax(InpSMCInternalBars,InpSMCSwingBars));
   if(InpUseLiquiditySwings) confirmationBars=MathMax(confirmationBars,2*InpLiquidityPivotBars);
   if(InpUseReactionZones) confirmationBars=MathMax(confirmationBars,MathMax(8,MathMax(InpATR_Period,InpPivotBars)+2));
   if(InpUseRejectionZones) confirmationBars=MathMax(confirmationBars,MathMax(50,InpATR_Period+2));
   int requested=InpZoneLookback+confirmationBars;
   // During a disconnect or a history reload, ask only for already loaded bars.
   if(!synced) requested=MathMin(requested,historyBars-1);
   int count=CopyRates(_Symbol,timeframe,1,requested,rates);
   if(count<2*InpPivotBars+1) return;
   // Closed chart-timeframe ATR supplies zone width and the optional stop baseline.
   double chartATR[];
   bool ready=CopyBuffer(zoneATRHandle,0,rates[0].time,rates[0].time,chartATR)==1;
   if(!ready || chartATR[0]<=0 || chartATR[0]==EMPTY_VALUE || !MathIsValidNumber(chartATR[0]) ||
      rates[0].time>=bar || bar!=(datetime)SeriesInfoInteger(_Symbol,timeframe,SERIES_LASTBAR_DATE)) return;
   double width=MathMax(chartATR[0]*InpZoneWidthATR,SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE));
   ArrayResize(planZones,0); planZoneWidth=width;
   for(int i=InpPivotBars;i<count-InpPivotBars;i++)
   {
      bool low=true,high=true;
      for(int j=1;j<=InpPivotBars;j++)
      {
         if(rates[i].low>=rates[i-j].low || rates[i].low>=rates[i+j].low) low=false;
         if(rates[i].high<=rates[i-j].high || rates[i].high<=rates[i+j].high) high=false;
      }
      bool supportBroken=false,resistanceBroken=false;
      for(int j=i-1;j>=0;j--)
      {
         if(rates[j].close<rates[i].low-width) supportBroken=true;
         if(rates[j].close>rates[i].high+width) resistanceBroken=true;
      }
      if(low && !supportBroken) { MergePlanZone(rates[i].low-width,rates[i].low+width,true,false,0,rates[i-InpPivotBars].time); }
      if(high && !resistanceBroken) { MergePlanZone(rates[i].high-width,rates[i].high+width,false,false,0,rates[i-InpPivotBars].time); }
      if(InpUseRoleReversal)
      {
         int confirmed=-1;
         if(low && supportBroken)
         {
            confirmed=RoleReversalBar(rates,count,i,InpPivotBars,rates[i].low-width,rates[i].low+width,true);
            if(confirmed>=0) MergePlanZone(rates[i].low-width,rates[i].low+width,false,false,SMC_ROLE,rates[confirmed].time);
         }
         if(high && resistanceBroken)
         {
            confirmed=RoleReversalBar(rates,count,i,InpPivotBars,rates[i].high-width,rates[i].high+width,false);
            if(confirmed>=0) MergePlanZone(rates[i].high-width,rates[i].high+width,true,false,SMC_ROLE,rates[confirmed].time);
         }
      }
   }
   BeginOverlay(prefix+"Pattern_");
   if(InpUseHeadShoulders) UpdateHeadShoulders(rates,count,chartATR[0],width);
   EndOverlay();
   BeginOverlay(prefix+"SMC_");
   if(InpUseSmartMoney) UpdateSmartMoney(rates,count,chartATR[0],width);
   EndOverlay();
   if(InpUseLiquiditySwings) UpdateLiquiditySwings(rates,count);
   if(InpUseReactionZones) UpdateReactionZones(rates,count);
   if(InpUseRejectionZones) UpdateRejectionZones(rates,count);
   zoneScannedBars=MathMin(InpZoneLookback,count);
   zoneScanStart=rates[zoneScannedBars-1].time;
   zoneClose=rates[0].close;
   zoneBar=bar;
   zoneHistoryBars=historyBars;
   zoneHistorySynced=synced;
   zonesReady=true;
}

void Report(string state, string message)
{
   // Per-terminal file; refreshed even when trading is disabled or no ticks arrive.
   string temporary="AutoGuard-status-"+IntegerToString(ChartID())+".tmp";
   int f = FileOpen(temporary, FILE_WRITE|FILE_TXT|FILE_ANSI,0,CP_UTF8);
   if(f == INVALID_HANDLE) return;
   string commissionBasis; double commission=CommissionPerLot(_Symbol,commissionBasis);
   FileWriteString(f, "Version="+AUTOGUARD_BUILD_ID+"\r\nBuildId="+AUTOGUARD_BUILD_ID+
      "\r\nProtocol="+AUTOGUARD_PROTOCOL_VERSION+"\r\nRules="+AUTOGUARD_RULES_VERSION+
      "\r\nSession="+sidebarSession+"\r\nDataPath="+TerminalInfoString(TERMINAL_DATA_PATH)+
      "\r\nConnected="+(TerminalInfoInteger(TERMINAL_CONNECTED) ? "1" : "0")+
      "\r\nPermissions="+(CopyManagementAllowed() ? "1" : "0")+
      "\r\nCoverage="+(InpCurrentSymbolOnly ? _Symbol : "all symbols")+"; magic="+IntegerToString(InpMagicNumber)+"; mobile excluded; unknown origin waits"+
      "\r\nExecutionAllowancePerLot="+DoubleToString(InpExecutionAllowancePerLot,4)+
      "\r\nFirstWinNet="+DoubleToString(guardWinBudget*2,8)+"\r\nRuleDayUTC="+IntegerToString((long)guardDay)+
      "\r\nExternalEntry="+externalEntryNotice+
      "\r\nSpreadProfiles="+InpSpreadProfiles+"\r\nMaxSpreadPoints="+DoubleToString(InpMaxSpreadPoints,4)+"\r\nMaxSpreadStopPercent="+DoubleToString(InpMaxSpreadStopPercent,4)+
      "\r\nState="+state+"\r\nMessage="+message+
      "\r\nLogin="+IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))+
      "\r\nServer="+AccountInfoString(ACCOUNT_SERVER)+
      "\r\nBrokerTime="+IntegerToString((long)TimeTradeServer())+
      "\r\nUTC="+IntegerToString((long)TimeGMT())+
      "\r\nDemoOnly="+(InpDemoOnly ? "1" : "0")+
      "\r\nRewardRisk="+DoubleToString(2.0,2)+
      "\r\nRiskPercent="+RiskText(manualRiskPercent)+
      "\r\nSymbol="+_Symbol+"\r\nCommissionPerLot="+DoubleToString(commission,4)+
      "\r\nCommissionBasis="+commissionBasis+
      "\r\nSellReason="+panelSellReason+"\r\nBuyReason="+panelBuyReason+
      "\r\nEntryPolicy=Manual entries; exact user initial SL; 25% TP reduces original stop distance by 75%; 50% TP triggers entry +5% TP distance profit lock; TP: 2R; balance risk max 1%"+
      "\r\nManaged="+IntegerToString(managed)+"\r\nWaiting="+IntegerToString(waiting)+"\r\n");
   FileClose(f);
   FileMove(temporary,0,"AutoGuard-status.ini",FILE_REWRITE);
}

void WaitFor(string message)
{
   waiting++;
   if(issue == "") issue = message;
}

double RoundPrice(string symbol, double price, int direction)
{
   double step=SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE);
   if(!MathIsValidNumber(step) || !MathIsValidNumber(price) || step<=0 || price<=0) return 0;
   double units=price/step;
   if(!MathIsValidNumber(units) || units>9007199254740991.0) return 0;
   double nearest=MathFloor(units+0.5);
   if(MathAbs(units-nearest)<=4*2.2204460492503131e-16*MathMax(1,MathAbs(units))) units=nearest;
   return NormalizeDouble((direction>0 ? MathCeil(units) : MathFloor(units))*step,
                          (int)SymbolInfoInteger(symbol,SYMBOL_DIGITS));
}

bool ValidLevels(string symbol, bool buy, double sl, double tp)
{
   MqlTick tick;
   if(!MathIsValidNumber(sl) || !MathIsValidNumber(tp) || sl<0 || tp<0 ||
      !SymbolInfoTick(symbol,tick) || !MathIsValidNumber(tick.bid) || !MathIsValidNumber(tick.ask) || tick.bid<=0 || tick.ask<tick.bid ||
      tick.time<=0 || tick.time>QuoteClock() || QuoteClock()-tick.time>InpMaxQuoteAgeSeconds) return false;
   double gap=MathMax(SymbolInfoInteger(symbol,SYMBOL_TRADE_STOPS_LEVEL),
                      SymbolInfoInteger(symbol,SYMBOL_TRADE_FREEZE_LEVEL))*SymbolInfoDouble(symbol,SYMBOL_POINT);
   if(!MathIsValidNumber(gap) || gap<0) return false;
   int digits=(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS);
   double tickSize=SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE);
   if((sl>0 && !PriceIsOnTick(sl,tickSize,digits)) || (tp>0 && !PriceIsOnTick(tp,tickSize,digits))) return false;
   double price=buy ? tick.bid : tick.ask;
   // Compare canonical price boundaries, avoiding cancellation in price-SL.
   // A level at the advertised minimum distance is allowed; zero distance is not.
   if(sl>0 && ((buy ? sl>=price : sl<=price) ||
      (buy ? sl>NormalizeDouble(price-gap,digits) : sl<NormalizeDouble(price+gap,digits)))) return false;
   if(tp>0 && ((buy ? tp<=price : tp>=price) ||
      (buy ? tp<NormalizeDouble(price+gap,digits) : tp>NormalizeDouble(price-gap,digits)))) return false;
   return true;
}

bool Modify(ulong ticket, double sl, double tp)
{
   // TP-only helper retains the currently authoritative stop.
   if(!PositionAutomationAllowed(ticket) || sl<=0 || sl!=LockedStop(PositionGetInteger(POSITION_IDENTIFIER)) || sl!=PositionGetDouble(POSITION_SL))
   { WaitFor("Stop-loss change refused: TP helper must retain the locked SL"); return false; }
   bool sent=trade.PositionModify(ticket,sl,tp);
   uint code=trade.ResultRetcode();
   if(!sent || (code!=TRADE_RETCODE_DONE && code!=TRADE_RETCODE_NO_CHANGES))
   {
      string message="#"+IntegerToString((long)ticket)+": "+trade.ResultRetcodeDescription()+" ("+IntegerToString(code)+")";
      WaitFor(message);
      Print(message);
      return false;
   }
   return true;
}

void ManageLocked(ulong ticket, string symbol)
{
   if(!PositionAutomationAllowed(ticket)) return;
   if(!EnforceCommittedStop(ticket) || !PositionSelectByTicket(ticket)) return;
   if(!EnforceTargetMinimum(ticket) || !PositionSelectByTicket(ticket)) return;
   managed++;
   double tp=PositionGetDouble(POSITION_TP);
   RecordPlan(ticket,OriginalLockedStop(PositionGetInteger(POSITION_IDENTIFIER)),tp,false);
   TrackExcursion(ticket);
   if(!ProtectHalfwayProfit(ticket)) return;
   ProtectQuarterRisk(ticket);
}

void Manage(ulong ticket,string symbol)
{
   double lease=0;
   if(!AcquireProtectionLease(lease))
   { WaitFor(symbol+": shared protection authority unavailable/busy; open the updated AutoGuard launcher to migrate legacy locks; retry pending"); return; }
   ManageLocked(ticket,symbol);
   ReleaseProtectionLease(lease);
}

void RunProtection()
{
   // UI safety remains active even with Algo Trading off, demo-only or no quotes.
   if(!LockNativeTradeLines())
   { Print("Cannot lock MT5 trade-line dragging; broker stop enforcement continues"); }
   // Timer handles other symbols even when the home chart has no ticks.
   ulong now=GetTickCount64();
   if(lastRun>0 && now-lastRun<1000) return;
   lastRun=now;
   issue=""; waiting=0; managed=0;
   int excluded=0;
   bool wasZonesReady=zonesReady;
   if(!TerminalInfoInteger(TERMINAL_CONNECTED))
   {
      UpdateZones();
      UpdatePanel();
      if(!wasZonesReady && zonesReady) ChartRedraw(0);
      Report("blocked","MT5 is disconnected");
      return;
   }
   string blockedReason="";
   if(InpDemoOnly && AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO)
      blockedReason="Demo-only protection: this account is not a demo account";
   else if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED))
      blockedReason="Algo Trading is OFF. Enable it in MT5 (account changes can disable it)";
   else if(!MQLInfoInteger(MQL_TRADE_ALLOWED))
      blockedReason="Allow Algo Trading is OFF in the EA properties";
   else if(!AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) || !AccountInfoInteger(ACCOUNT_TRADE_EXPERT))
      blockedReason="This account does not allow EA trading";
   if(blockedReason!="")
   {
      UpdateZones();
      UpdatePanel();
      if(!wasZonesReady && zonesReady) ChartRedraw(0);
      Report("blocked",blockedReason);
      return;
   }
   for(int i=PositionsTotal()-1;i>=0;i--)
   {
      ulong ticket=PositionGetTicket(i);
      if(ticket==0) continue;
      string symbol=PositionGetString(POSITION_SYMBOL);
      if(InpCurrentSymbolOnly && symbol!=_Symbol) continue;
      if(InpMagicNumber!=0 && PositionGetInteger(POSITION_MAGIC)!=InpMagicNumber) continue;
      PositionOriginState origin=PositionOrigin(ticket);
      if(origin==ORIGIN_MOBILE) { excluded++; continue; }
      if(origin==ORIGIN_UNKNOWN) { WaitFor(symbol+": position origin unavailable; waiting"); continue; }
      if(!SymbolSelect(symbol,true)) { WaitFor(symbol+": symbol unavailable"); continue; }
      Manage(ticket,symbol);
   }
   UpdateZones();
   string coverage=InpCurrentSymbolOnly ? "chart symbol only" : "all symbols";
   UpdatePanel();
   DrawPositionTargets();
   if(!wasZonesReady && zonesReady) ChartRedraw(0);
   if(InpMagicNumber!=0) coverage+="; magic "+IntegerToString(InpMagicNumber);
   Report(waiting>0 ? "waiting" : "active", waiting>0 ? issue :
      "EA running: 25% TP -> 25% original stop distance; 50% TP trigger -> entry +5% TP distance profit lock; initial 2R; editable TP >= 1R original risk; "+coverage+
      "; "+IntegerToString(managed)+" positions checked; "+IntegerToString(excluded)+" mobile-origin positions left untouched; stop enforcement applies only to covered positions");
}

void SaveManualRiskPercent(double risk)
{
   if(!MathIsValidNumber(risk) || risk<=0 || risk>1) return;
   GlobalVariableSet(StateKey(0,"manualRisk"),risk);
   GlobalVariableSet(StateKey(0,"inputRisk"),InpManualRiskPercent);
   GlobalVariablesFlush();
}

double LoadManualRiskPercent()
{
   string riskKey=StateKey(0,"manualRisk"),inputKey=StateKey(0,"inputRisk");
   if(GlobalVariableCheck(riskKey) && GlobalVariableCheck(inputKey) &&
      GlobalVariableGet(inputKey)==InpManualRiskPercent)
   {
      double saved=GlobalVariableGet(riskKey);
      if(MathIsValidNumber(saved) && saved>0 && saved<=1) return saved;
   }
   GlobalVariableSet(inputKey,InpManualRiskPercent);
   GlobalVariableSet(riskKey,InpManualRiskPercent);
   return InpManualRiskPercent;
}

#include "Sidebar.mqh"
#include "LabReplay.mqh"
#include "ChartNavigation.mqh"

bool LockNativeTradeLines()
{
   // MT5 broker trade lines are separate from our editable pre-entry review object.
   // Lock every chart in this terminal, including newly opened charts on each pass.
   bool locked=true;
   for(long chart=ChartFirst();chart>=0;chart=ChartNext(chart))
   {
      if(!ChartGetInteger(chart,CHART_DRAG_TRADE_LEVELS)) continue;
      if(!ChartSetInteger(chart,CHART_DRAG_TRADE_LEVELS,false)) { locked=false; continue; }
      ChartRedraw(chart);
      // ChartSetInteger is queued; the synchronous read verifies it was applied.
      if(ChartGetInteger(chart,CHART_DRAG_TRADE_LEVELS)) locked=false;
   }
   return locked;
}

int OnInit()
{
   // A user's default chart template must never activate live protection on a
   // display-only Lab symbol. Native replay charts contain simulated prices.
   if(StringFind(_Symbol,"AGLAB_")==0) return INIT_FAILED;
   if(!LockNativeTradeLines())
   { Print("Cannot lock MT5 trade-line dragging; broker stop enforcement continues"); }
   if(!MathIsValidNumber(InpManualRiskPercent) || InpManualRiskPercent<=0 || InpManualRiskPercent>1 ||
      !MathIsValidNumber(InpBuyStopLoss) || InpBuyStopLoss<0 || !MathIsValidNumber(InpSellStopLoss) || InpSellStopLoss<0 ||
      !MathIsValidNumber(InpCommissionPerLot) || InpCommissionPerLot< -1 ||
      !MathIsValidNumber(InpExecutionAllowancePerLot) || InpExecutionAllowancePerLot<0 ||
      !MathIsValidNumber(InpMaxSpreadPoints) || InpMaxSpreadPoints<=0 ||
      !MathIsValidNumber(InpMaxSpreadStopPercent) || InpMaxSpreadStopPercent<=0 ||
      InpMaxQuoteAgeSeconds<1 || InpMagicNumber<0 || InpConfidence<0 || InpConfidence>5 ||
      StringLen(InpSetupType)<1 || StringLen(InpSetupType)>80 || StringFind(InpSetupType,",")>=0 ||
      StringFind(InpSetupType,"\n")>=0 || StringFind(InpSetupType,"\r")>=0)
   { Report("blocked","Invalid manual stop/risk/spread or journal inputs"); return INIT_PARAMETERS_INCORRECT; }
   manualBuySL=InpBuyStopLoss; manualSellSL=InpSellStopLoss; manualRiskPercent=LoadManualRiskPercent();
   overlayConfigValid=MathIsValidNumber(InpSMCEqualATR) && MathIsValidNumber(InpSMCGapATR) &&
      MathIsValidNumber(InpZoneWidthATR) && InpATR_Period>=1 && InpSMCInternalBars>=1 && InpSMCInternalBars<=100 &&
      InpSMCSwingBars>=1 && InpSMCSwingBars<=500 && InpSMCEqualATR>=0 && InpSMCEqualATR<=0.5 &&
      InpSMCGapATR>=0 && InpSMCGapATR<=2 && InpZoneLookback>=20 && InpPivotBars>=1 &&
      InpZoneLookback>=2*InpPivotBars+1 && InpZoneLookback<=2000 && InpZoneWidthATR>0 &&
      InpZonesPerSide>=1 && InpZonesPerSide<=10 && InpLiquidityPivotBars>=1 && InpLiquidityPivotBars<=500 &&
      MathIsValidNumber(InpLiquidityThreshold) && InpLiquidityThreshold>=0;
   string loginText=IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN));
   lockName="AutoGuard.Entry."+AccountInfoString(ACCOUNT_SERVER)+"."+loginText;
   if(StringLen(lockName)>51) lockName=StringSubstr(lockName,0,MathMax(0,50-StringLen(loginText)))+"."+loginText;
   if(!GlobalVariableCheck(lockName) && !GlobalVariableTemp(lockName))
   { Print("AutoGuard lock initialization failed: ",GetLastError()); return INIT_FAILED; }
   if(InpTesterServerUTCOffsetHours< -12 || InpTesterServerUTCOffsetHours>14 ||
      (InpSessionChartUTCOffsetHours!=99 && (InpSessionChartUTCOffsetHours< -12 || InpSessionChartUTCOffsetHours>14))) return INIT_PARAMETERS_INCORRECT;
   if(zoneATRHandle!=INVALID_HANDLE) { IndicatorRelease(zoneATRHandle); zoneATRHandle=INVALID_HANDLE; }
   if(panelHandle!=INVALID_HANDLE) { IndicatorRelease(panelHandle); panelHandle=INVALID_HANDLE; }
   if(majorSRHandle!=INVALID_HANDLE) { IndicatorRelease(majorSRHandle); majorSRHandle=INVALID_HANDLE; }
   zoneSymbol=""; zoneTimeframe=PERIOD_CURRENT;
   zoneBar=0; zoneHistoryBars=0; zoneHistorySynced=false; zoneScannedBars=0;
   zoneScanStart=0; zoneClose=0; zonesReady=false; planZoneWidth=0;
   ArrayResize(planZones,0);
   lastRun=0; sessionTimelineKey="";
   // UpdateZones creates the optional ATR only after chart history is ready.
   // Initializing presentation must also complete on a disconnected/empty chart.
   sidebarSession=IntegerToString(ChartID())+"-"+IntegerToString((long)GetMicrosecondCount());
   if(InpDockSidebar)
   {
      int oldWindow=ChartWindowFind(0,"AutoGuard controls");
      if(oldWindow>0) ChartIndicatorDelete(0,oldWindow,"AutoGuard controls");
      ObjectsDeleteAll(0,prefix);
      panelWindow=0;
   }
   else
   {
   panelHandle=iCustom(_Symbol,PERIOD_CURRENT,"::AutoGuardPanel.ex5");
   panelWindow=ChartWindowFind(0,"AutoGuard controls");
   int newWindow=(int)ChartGetInteger(0,CHART_WINDOWS_TOTAL);
   if(panelHandle==INVALID_HANDLE || (panelWindow<1 && !ChartIndicatorAdd(0,newWindow,panelHandle))) { Report("blocked","Cannot create AutoGuard control pane"); return INIT_FAILED; }
   }
   nativeOneClickWasVisible=(bool)ChartGetInteger(0,CHART_SHOW_ONE_CLICK);
   ChartSetInteger(0,CHART_SHOW_ONE_CLICK,false);
   InitChartNavigation();
   if(InpShowMajorSR && !MQLInfoInteger(MQL_TESTER))
   {
      bool hasMajorSR=false;
      int indTotal=ChartIndicatorsTotal(0,0);
      for(int idx=0;idx<indTotal;idx++)
         if(ChartIndicatorName(0,0,idx)=="AutoGuard Major S/R") { hasMajorSR=true; break; }
      if(!hasMajorSR)
      {
         majorSRHandle=iCustom(_Symbol,_Period,"AutoGuardMajorSR");
         if(majorSRHandle!=INVALID_HANDLE) ChartIndicatorAdd(0,0,majorSRHandle);
      }
   }
   trade.SetAsyncMode(false);
   trade.SetDeviationInPoints(10);
   UpdatePanel();
   if(!EventSetMillisecondTimer(100)) return INIT_FAILED;
   Report("waiting","AutoGuard loaded; checking trading permissions");
   Print("AutoGuard ",AUTOGUARD_BUILD_ID," loaded; mobile-origin positions left untouched; durable order reconciliation; unlimited daily entries; 1-hour cooldown after first net loss; next trade after qualifying win aims for half previous net win; minimum lot exception capped at full net win; native trade-line drag locked; 25% TP reduces original stop distance by 75%; 50% TP trigger, entry +5% TP distance profit lock; automatic lots; fixed target R=",2.0," DemoOnly=",InpDemoOnly);
   return INIT_SUCCEEDED;
}
void OnChartEvent(const int id,const long &lparam,const double &dparam,const string &sparam)
{
   HandleChartNavigation(id,lparam,dparam,sparam);
   if(id==CHARTEVENT_CHART_CHANGE) { LockNativeTradeLines(); bool wasZonesReady=zonesReady; UpdateZones(); UpdatePanel(); if(!wasZonesReady && zonesReady) ChartRedraw(0); return; }
   if(id==CHARTEVENT_OBJECT_DRAG && StringFind(sparam,prefix+"LiveTP_")==0)
   {
      ulong ticket=(ulong)StringToInteger(StringSubstr(sparam,StringLen(prefix+"LiveTP_")));
      double chosen=ObjectGetDouble(0,sparam,OBJPROP_PRICE,0);
      EditPositionTarget(ticket,chosen);
      ObjectSetInteger(0,sparam,OBJPROP_SELECTED,false);
      DrawPositionTargets(); UpdatePanel(); return;
   }
   if(id==CHARTEVENT_OBJECT_DRAG && sparam==prefix+"Review_Level1" && confirmPending)
   {
      double chosen=DraftStopFromChart(ObjectGetDouble(0,sparam,OBJPROP_PRICE,0),SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE));
      // Keep invalid draft prices editable; validation disables submission.
      if(confirmBuy) manualBuySL=chosen; else manualSellSL=chosen;
      ReviewEntry(confirmBuy); return;
   }
   if(id!=CHARTEVENT_OBJECT_CLICK) return;
   if(sparam==prefix+"Status" || sparam==prefix+"StatusText")
   {
      CancelEntryConfirmation();
      ClearBlockedEntry();
      panelExpanded=!panelExpanded;
      ObjectSetInteger(0,prefix+"Status",OBJPROP_STATE,false);
      UpdatePanel(); return;
   }
   if(HandleEntryConfirmation(sparam)) return;
   bool buy=sparam==prefix+"Buy" || sparam==prefix+"BuyHeader" || sparam==prefix+"BuyState" || sparam==prefix+"BuyBar" || sparam==prefix+"BuyPrice" || sparam==prefix+"BuyDigits" || sparam==prefix+"BuyPipette";
   bool sell=sparam==prefix+"Sell" || sparam==prefix+"SellHeader" || sparam==prefix+"SellState" || sparam==prefix+"SellBar" || sparam==prefix+"SellPrice" || sparam==prefix+"SellDigits" || sparam==prefix+"SellPipette";
   if(buy || sell)
   {
      ObjectSetInteger(0,prefix+(buy ? "Buy" : "Sell"),OBJPROP_STATE,false);
      ReviewEntry(buy,true);
   }
}
void RefreshLiveReview()
{
   if(!confirmPending) return;
   static ulong lastReview=0;
   ulong now=GetTickCount64();
   if(lastReview>0 && now-lastReview<100) return;
   lastReview=now;
   if(TimeLocal()>confirmExpires || _Symbol!=confirmSymbol || (ENUM_TIMEFRAMES)ChartPeriod(0)!=confirmTimeframe)
   {
      CancelEntryConfirmation();
      PublishSidebar();
      ChartRedraw();
      return;
   }
   bool wasValid=confirmValid;
   double wasEntry=confirmEntry,wasLots=confirmLots,wasTP=confirmTP,wasRisk=confirmRisk;
   string wasReason=confirmPlanReason,wasMarket=confirmMarketState;
   RefreshOpenReview();
   bool changed=wasValid!=confirmValid || wasEntry!=confirmEntry || wasLots!=confirmLots ||
      wasTP!=confirmTP || wasRisk!=confirmRisk || wasReason!=confirmPlanReason || wasMarket!=confirmMarketState;
   if(!changed) return;
   DrawReviewChart();
   PublishSidebar();
   ChartRedraw();
}
void OnTimer()
{
   RecoverOrphanLabCharts();
   PollLabControls();
   RunProtection(); PollSidebarCommands(); RefreshLiveReview();
   RefreshCommissionIndex();
   if(!zonesReady)
   {
      UpdateZones();
      if(zonesReady) { UpdatePanel(); ChartRedraw(0); }
   }
   static ulong lastCopy=0;
   ulong now=GetTickCount64();
   if(lastCopy==0 || now-lastCopy>=1000) { lastCopy=now; PollAccountCopy(); RunProtection(); }
   PollLabReplay();
}
void OnTick() { RunProtection(); RefreshLiveReview(); }
void OnDeinit(const int reason)
{
   EventKillTimer();
   CloseLabReplay();
   StopChartNavigation();
   FileDelete(SidebarFile(),FILE_COMMON);
   if(zoneATRHandle!=INVALID_HANDLE) { IndicatorRelease(zoneATRHandle); zoneATRHandle=INVALID_HANDLE; }
   ObjectsDeleteAll(0,prefix);
   int controlWindow=ChartWindowFind(0,"AutoGuard controls");
   if(controlWindow>0) ChartIndicatorDelete(0,controlWindow,"AutoGuard controls");
   if(panelHandle!=INVALID_HANDLE) { IndicatorRelease(panelHandle); panelHandle=INVALID_HANDLE; }
   if(majorSRHandle!=INVALID_HANDLE) { IndicatorRelease(majorSRHandle); majorSRHandle=INVALID_HANDLE; }
   zoneSymbol=""; zoneTimeframe=PERIOD_CURRENT;
   zoneBar=0; zoneHistoryBars=0; zoneHistorySynced=false; zoneScannedBars=0;
   zoneScanStart=0; zoneClose=0; zonesReady=false; planZoneWidth=0;
   ArrayResize(planZones,0);
   lastRun=0; sessionTimelineKey="";
   ChartSetInteger(0,CHART_SHOW_ONE_CLICK,nativeOneClickWasVisible);
   Comment("");
   if(reason!=REASON_CHARTCHANGE && reason!=REASON_PARAMETERS && reason!=REASON_ACCOUNT)
      Report("stopped","AutoGuard EA unloaded");
}









