// Local launcher presentation bridge. All planning, confirmation and execution stay in the EA.

string SidebarFile() { return "AutoGuardSidebar\\chart-"+IntegerToString(ChartID())+".ini"; }
void SidebarLine(int file,string key,string value)
{
   StringReplace(value,"\r"," "); StringReplace(value,"\n"," | ");
   FileWriteString(file,key+"="+value+"\r\n");
}
// Report the broker-calculated price loss for the actual rounded volume.
// The selected percentage is a ceiling, not a promise to use the full budget.
string SidebarActualRisk(bool buy,double lots,double entry,double sl,bool valid,double &cash)
{
   cash=0;
   double profit=0,balance=AccountInfoDouble(ACCOUNT_BALANCE);
   if(!valid || !MathIsValidNumber(lots) || lots<=0 || !MathIsValidNumber(balance) || balance<=0 ||
      !OrderCalcProfit(buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,_Symbol,lots,entry,sl,profit) ||
      !MathIsValidNumber(profit) || profit>=0) return "";
   cash=-profit;
   return DoubleToString(cash/balance*100,4);
}
void PublishSidebar()
{
   FolderCreate("AutoGuardSidebar",FILE_COMMON);
   if(!confirmPending) { sidebarReviewKey=""; sidebarDraftKey=""; }
   else
   {
      if(sidebarDraftKey=="") sidebarDraftKey=IntegerToString((long)GetMicrosecondCount());
      if(sidebarReviewKey=="") sidebarReviewKey=sidebarDraftKey+"-"+IntegerToString((long)GetMicrosecondCount());
   }
   string temp=SidebarFile()+".tmp";
   int f=FileOpen(temp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f==INVALID_HANDLE) return;
   SidebarLine(f,"session",sidebarSession);
   SidebarLine(f,"lab_replay","3");
   SidebarLine(f,"terminal_path",TerminalInfoString(TERMINAL_PATH));
   SidebarLine(f,"protocol",AUTOGUARD_PROTOCOL_VERSION);
   SidebarLine(f,"rules",AUTOGUARD_RULES_VERSION);
   SidebarLine(f,"chart",IntegerToString(ChartID()));
   SidebarLine(f,"handle",IntegerToString(ChartGetInteger(0,CHART_WINDOW_HANDLE,0)));
   SidebarLine(f,"snapshot",IntegerToString((long)GetTickCount64()));
   SidebarLine(f,"symbol",_Symbol); SidebarLine(f,"timeframe",PanelTimeframe());
   SidebarLine(f,"account",IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)));
   MqlTick tick; bool quote=SymbolInfoTick(_Symbol,tick);
   bool connected=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
   long quoteAge=quote ? (long)MathMax(0,QuoteClock()-tick.time) : -1;
   bool quoteValid=quote && connected && tick.time>0 && tick.time<=QuoteClock() && MathIsValidNumber(tick.bid) && MathIsValidNumber(tick.ask) && tick.bid>0 && tick.ask>=tick.bid && quoteAge<=InpMaxQuoteAgeSeconds;
   SidebarLine(f,"quote_valid",quoteValid ? "1" : "0");
   SidebarLine(f,"connected",connected ? "1" : "0");
   SidebarLine(f,"quote_time",quote ? IntegerToString(tick.time_msc) : "");
   SidebarLine(f,"quote_age",IntegerToString(quoteAge));
   SidebarLine(f,"spread_points",quote ? DoubleToString((tick.ask-tick.bid)/_Point,1) : "--");
   string dailyReason=""; bool dailyReady=DailyEntryAllowed(dailyReason);
   double riskPercent=manualRiskPercent;
   SidebarLine(f,"daily_rule",dailyReason);
   SidebarLine(f,"risk_percent",RiskText(riskPercent));
   SidebarLine(f,"risk_input",RiskText(riskPercent));
   SidebarLine(f,"risk_regime","MANUAL SL");
   SidebarLine(f,"buy_sl_input",manualBuySL>0 ? (PriceIsOnTick(manualBuySL,SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE)) ? DoubleToString(manualBuySL,_Digits) : RiskText(manualBuySL)) : "");
   SidebarLine(f,"sell_sl_input",manualSellSL>0 ? (PriceIsOnTick(manualSellSL,SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE)) ? DoubleToString(manualSellSL,_Digits) : RiskText(manualSellSL)) : "");
   SidebarLine(f,"tick_size",DoubleToString(SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE),_Digits));
   SidebarLine(f,"currency",AccountInfoString(ACCOUNT_CURRENCY));
   SidebarLine(f,"balance",DoubleToString(AccountInfoDouble(ACCOUNT_BALANCE),2));
   SidebarLine(f,"equity",DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY),2));
   double sidebarBudget=dailyReady ? DailyRiskBudget(AccountInfoDouble(ACCOUNT_BALANCE)*riskPercent/100) : 0;
   if(dailyReady && quoteValid && confirmPending)
      sidebarBudget=RiskBudgetForStop(confirmBuy,confirmBuy ? tick.ask : tick.bid,confirmSL,AccountInfoDouble(ACCOUNT_BALANCE)*riskPercent/100);
   SidebarLine(f,"risk_budget",DoubleToString(sidebarBudget,2));
   SidebarLine(f,"bid",quote ? DoubleToString(tick.bid,_Digits) : "--");
   SidebarLine(f,"ask",quote ? DoubleToString(tick.ask,_Digits) : "--");
   for(int side=0;side<2;side++)
   {
      double lots=0,sl=0,tp=0,risk=0; string reason="";
      bool ready=Readiness(side==1,lots,sl,tp,risk,reason);
      // A dismissed execution blockage must not survive recovery or a new cause.
      // Refresh only the prior blocked review; never create or confirm an order.
      if(blockedEntryReason!="" && blockedEntryBuy==(side==1))
      {
         bool oldMessage=panelMessage==blockedEntryReason;
         if(ready)
         {
            if(oldMessage) panelMessage="Entry checks passed. Select BUY/SELL to review; fresh risk acknowledgement required.";
            ClearBlockedEntry();
         }
         else
         {
            if(oldMessage) panelMessage=reason;
            blockedEntryReason=reason;
         }
      }
      string key=side==0 ? "sell" : "buy";
      SidebarLine(f,key+"_sl_recommendation",previewRecommendedSL>0 ? DoubleToString(previewRecommendedSL,_Digits) : "");
      SidebarLine(f,key+"_sl_recommendation_reason",previewRecommendationReason);
      SidebarLine(f,key+"_ready",ready ? "1" : "0");
      double entry=side==1 ? tick.ask : tick.bid;
      SidebarLine(f,key+"_plan","SL "+(sl>0 ? DoubleToString(sl,_Digits) : "--")+" | TP "+(tp>0 ? DoubleToString(tp,_Digits) : "--"));
      SidebarLine(f,key+"_distance",quote && sl>0 && tp>0 ? "SL "+DoubleToString(MathAbs(entry-sl)/_Point,1)+" pts | TP "+DoubleToString(MathAbs(tp-entry)/_Point,1)+" pts" : "Distances unavailable");
      SidebarLine(f,key+"_reason",reason+(previewWarning!="" ? " | WARNING: "+previewWarning : ""));
      double cash=0;
      string actual=SidebarActualRisk(side==1,lots,entry,sl,quoteValid && lots>0,cash);
      SidebarLine(f,key+"_actual_risk",actual);
      SidebarLine(f,key+"_actual_loss",actual!="" ? DoubleToString(cash,2) : "");
      SidebarLine(f,key+"_size",DoubleToString(lots,8)+" lots | "+(actual!="" ? actual+"% price risk" : "risk unavailable")+" | "+RiskText(risk)+"% cap");
      string checks="";
      for(int i=0;i<10;i++) checks+=(checks!="" ? "\n" : "")+(checkOK[i] ? "OK: " : "BLOCK: ")+checkText[i];
      SidebarLine(f,key+"_checks",checks);
   }
   SidebarLine(f,"zone_count",IntegerToString(ArraySize(planZones)));
   for(int i=0;i<ArraySize(planZones);i++)
      SidebarLine(f,"zone_"+IntegerToString(i),(planZones[i].support ? "Support" : "Resistance")+"  "+DoubleToString(planZones[i].low,_Digits)+" - "+DoubleToString(planZones[i].high,_Digits)+" | "+SMCSource(planZones[i].smc)+(planZones[i].shoulder ? "Shoulder " : "")+" | "+TimeToString(planZones[i].formed,TIME_DATE|TIME_MINUTES));
   SidebarLine(f,"history",IntegerToString(zoneScannedBars)+" / "+IntegerToString(InpZoneLookback)+" closed candles");
   for(int side=0;side<2;side++)
   {
      int nearest=quote ? NearestZone(side==0,tick.bid,tick.ask) : -1;
      SidebarLine(f,side==0 ? "support" : "resistance",nearest<0 ? "none in scan" : DoubleToString(planZones[nearest].low,_Digits)+" - "+DoubleToString(planZones[nearest].high,_Digits));
   }
   SidebarLine(f,"sessions",SessionMaskName(SessionMask(MarketUTC())));
   SidebarLine(f,"message",blockedEntryReason!="" ? blockedEntryReason : panelMessage);
   SidebarLine(f,"confirm",confirmPending ? "1" : "0");
   string copyReason="";
   bool groupReady=!confirmPending || CopyReviewReady(copyReason);
   SidebarLine(f,"confirm_valid",confirmValid && groupReady ? "1" : "0");
   SidebarLine(f,"confirm_reason",confirmPlanReason!="" ? confirmPlanReason : copyReason);
   SidebarLine(f,"review",sidebarReviewKey);
   SidebarLine(f,"draft",sidebarDraftKey);
   SidebarLine(f,"confirm_title",(confirmBuy ? "BUY " : "SELL ")+confirmSymbol+" - review before entry");
   SidebarLine(f,"confirm_sl_recommendation",confirmRecommendedSL>0 ? DoubleToString(confirmRecommendedSL,_Digits) : "");
   SidebarLine(f,"confirm_sl_recommendation_reason",confirmRecommendationReason);
   double confirmCash=0;
   string actualConfirm=SidebarActualRisk(confirmBuy,confirmLots,confirmEntry,confirmSL,confirmPending && confirmValid && quoteValid,confirmCash);
   SidebarLine(f,"confirm_actual_risk",actualConfirm);
   SidebarLine(f,"confirm_actual_loss",actualConfirm!="" ? DoubleToString(confirmCash,2) : "");
   SidebarLine(f,"confirm_costs",confirmPending && confirmValid ? ReviewCosts(confirmLots,confirmCash) : "");
   string costBasis="";double costReserve=EntryCostPerLot(costBasis);
   SidebarLine(f,"confirm_cost_contract",DoubleToString(costReserve,8)+"|"+costBasis);
   SidebarLine(f,"confirm_plan","Entry "+DoubleToString(confirmEntry,_Digits)+" | SL "+(PriceIsOnTick(confirmSL,SymbolInfoDouble(_Symbol,SYMBOL_TRADE_TICK_SIZE)) ? DoubleToString(confirmSL,_Digits) : RiskText(confirmSL))+" | TP "+DoubleToString(confirmTP,_Digits)+" | "+DoubleToString(confirmLots,8)+" lots | "+(actualConfirm!="" ? actualConfirm+"% risk" : "risk unavailable")+" | "+RiskText(confirmRisk)+"% cap");
   SidebarLine(f,"confirm_warning",confirmWarning!="" ? confirmWarning : "High risk. Exact initial SL; at 50% TP, SL locks entry +5% TP distance toward profit. Fees may exceed buffer; TP recalculated to 2R on confirmation.");
   SidebarLine(f,"watch_count",IntegerToString(SymbolsTotal(true)));
   for(int i=0;i<SymbolsTotal(true);i++)
   {
      string symbol=SymbolName(i,true); MqlTick q;
      if(!SymbolInfoTick(symbol,q)) continue;
      int digits=(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS);
      double point=SymbolInfoDouble(symbol,SYMBOL_POINT),close=SymbolInfoDouble(symbol,SYMBOL_SESSION_CLOSE);
      double price=q.last>0 ? q.last : q.bid;
      SidebarLine(f,"watch_"+IntegerToString(i),symbol+"\t"+DoubleToString(q.bid,digits)+"\t"+DoubleToString(q.ask,digits)+"\t"+(point>0 ? DoubleToString((q.ask-q.bid)/point,1) : "--")+"\t"+(close>0 ? DoubleToString((price-close)/close*100,2)+"%" : "--"));
   }
   FileClose(f);
   FileMove(temp,FILE_COMMON,SidebarFile(),FILE_COMMON|FILE_REWRITE);
}
void PollSidebarCommands()
{
   if(!InpDockSidebar) return;
   string found;
   long search=FileFindFirst("AutoGuardSidebar\\cmd-"+IntegerToString(ChartID())+"-*.txt",found,FILE_COMMON);
   if(search==INVALID_HANDLE) return;
   int count=0;
   do
   {
      string path="AutoGuardSidebar\\"+found;
      int f=FileOpen(path,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
      if(f==INVALID_HANDLE) continue;
      string action=FileReadString(f),session=FileReadString(f),review=FileReadString(f);
      long stamp=(long)StringToInteger(FileReadString(f));
      string instrument=FileIsEnding(f) ? "" : FileReadString(f);
      string protocol=FileIsEnding(f) ? "" : FileReadString(f);
      string rules=FileIsEnding(f) ? "" : FileReadString(f);
      FileClose(f);
      // Consume first, then validate. No queued request survives an EA/account/timeframe restart.
      if(!FileDelete(path,FILE_COMMON)) continue;
      long age=(long)GetTickCount64()-stamp;
      if(session!=sidebarSession || age<0 || age>5000) continue;
      if(action=="confirm" && (protocol!=AUTOGUARD_PROTOCOL_VERSION || rules!=AUTOGUARD_RULES_VERSION))
      { panelMessage="Entry blocked: launcher/EA rules or protocol mismatch. Install the matching AutoGuard package. Protection continues."; continue; }
      if(action=="parameters")
      {
         if(confirmPending && (review=="" || (review!=sidebarDraftKey && review!=sidebarReviewKey))) continue;
         string fields[];
         if(StringSplit(instrument,'|',fields)!=3) continue;
         double buySL=StringToDouble(fields[0]),sellSL=StringToDouble(fields[1]),risk=StringToDouble(fields[2]);
         if(!MathIsValidNumber(buySL) || buySL<0 || !MathIsValidNumber(sellSL) || sellSL<0 ||
            !MathIsValidNumber(risk) || risk<=0 || risk>1) continue;
         // Store exact draft text as a price. PlanEntry rejects off-tick/wrong-side
         // stops without moving them; keep the editor open so the user can repair it.
         bool pending=confirmPending,buy=confirmBuy;
         ClearBlockedEntry();
         manualBuySL=buySL; manualSellSL=sellSL; manualRiskPercent=risk;
         SaveManualRiskPercent(risk);
         panelMessage="User stops updated. At 50% TP, SL locks entry +5% TP distance toward profit. Edits restored or forced closed; TP = 2R. Review and acknowledge before submitting.";
         if(pending) ReviewEntry(buy); else UpdatePanel();
      }
      else if(action=="switch_symbol")
      {
         // Only broker Market Watch members may change this chart. Never create an order.
         if(instrument=="" || !SymbolInfoInteger(instrument,SYMBOL_SELECT)) continue;
         CancelEntryConfirmation(); ClearBlockedEntry();
         if(instrument!=_Symbol && !ChartSetSymbolPeriod(0,instrument,_Period))
         { panelMessage="Unable to switch chart to "+instrument; UpdatePanel(); }
         // Symbol changes reinitialize the EA, invalidate review/session tokens and reload
         // the shared closed-candle history on this same chart and timeframe.
         break;
      }
      else if(action=="switch_chart")
      {
         // User-clicked suggestion navigation: switch symbol + timeframe and bring chart to front.
         // Never creates, modifies, or submits any order.
         string fields[];
         if(StringSplit(instrument,'|',fields)!=2) continue;
         string targetSymbol=fields[0],targetTf=fields[1];
         if(targetSymbol=="") continue;
         ENUM_TIMEFRAMES period=_Period;
         if(targetTf=="M1") period=PERIOD_M1;
         else if(targetTf=="M5") period=PERIOD_M5;
         else if(targetTf=="M15") period=PERIOD_M15;
         else if(targetTf=="M30") period=PERIOD_M30;
         else if(targetTf=="H1") period=PERIOD_H1;
         else if(targetTf=="H4") period=PERIOD_H4;
         else if(targetTf=="D1") period=PERIOD_D1;
         else if(targetTf=="W1") period=PERIOD_W1;
         else if(targetTf=="MN1") period=PERIOD_MN1;
         else continue;
         if(!SymbolInfoInteger(targetSymbol,SYMBOL_SELECT)) SymbolSelect(targetSymbol,true);
         if(!SymbolInfoInteger(targetSymbol,SYMBOL_SELECT)) continue;
         CancelEntryConfirmation(); ClearBlockedEntry();
         ChartSetInteger(0,CHART_BRING_TO_TOP,true);
         if((targetSymbol!=_Symbol || period!=_Period) && !ChartSetSymbolPeriod(0,targetSymbol,period))
         { panelMessage="Unable to switch chart to "+targetSymbol+" "+targetTf; UpdatePanel(); }
         break;
      }
      else if(action=="review_buy" || action=="review_sell") ReviewEntry(action=="review_buy");
      else if(action=="draft_buy" || action=="draft_sell") ReviewEntry(action=="draft_buy",true);
      else if(action=="cancel") { CancelEntryConfirmation(); ClearBlockedEntry(); UpdatePanel(); }
      else if(action=="confirm" && confirmPending && review!="" && review==sidebarReviewKey)
      {
         // The user acknowledges a draft risk contract. Quotes keep updating,
         // but a later increase in displayed lots cannot increase accepted size.
         double acknowledgedLots=StringToDouble(instrument);
         if(!MathIsValidNumber(acknowledgedLots) || acknowledgedLots<=0) continue;
         HandleEntryConfirmation(prefix+"Confirm_Yes",acknowledgedLots);
      }
   } while(++count<16 && FileFindNext(search,found));
   FileFindClose(search);
}

