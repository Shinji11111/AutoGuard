// Non-configurable entry discipline, account-wide across symbols and magic numbers.
struct GuardLife { long id; double net; double correction; double balanceVolume; bool hasEntry; bool priorInOut; datetime closed; ulong lastDeal; bool open; datetime opened; ulong firstDeal; double entryVolume; double entryPrice; double entryTP; long side; double exitPrice; double exitVolume; double exitTP; bool hasNonSLExit; };
datetime guardChecked=0,guardDay=0,guardCooldownUntil=0;
bool guardHistoryOK=false;
int guardTrades=0;
double guardWinBudget=0;

bool AccountOccupied(string &reason)
{
   ResetLastError();
   int positions=PositionsTotal(),orders=OrdersTotal();
   if(positions<0 || orders<0 || GetLastError()!=0)
   { reason="Entry blocked: account snapshot unavailable"; return true; }
   if(positions>0)
   { reason="Entry blocked: only one open position per account; wait for it to close"; return true; }
   if(orders>0)
   { reason="Entry blocked: an existing pending order reserves the account's single position slot"; return true; }
   if(positions!=PositionsTotal() || orders!=OrdersTotal() || GetLastError()!=0)
   { reason="Entry blocked: account changed during occupancy check; review again"; return true; }
   return false;
}

bool DailyEntryAllowed(string &reason)
{
   // Both presentation and execution call this. Never fetch broker history
   // while offline, or let a cached daily allowance authorize an offline entry.
   if(!TerminalInfoInteger(TERMINAL_CONNECTED))
   { reason="Entry blocked: MT5 is disconnected; reconnect to the broker"; return false; }
   datetime server=TimeTradeServer();
   datetime utc=MQLInfoInteger(MQL_TESTER) ? server-InpTesterServerUTCOffsetHours*3600 : TimeGMT();
   datetime day=utc-utc%86400; // UTC midnight is 08:00 Asia/Manila.
   if(guardDay!=day) { guardChecked=0; guardDay=day; }
   if(server!=guardChecked)
   {
      guardChecked=server; guardHistoryOK=false; guardTrades=0; guardWinBudget=0; guardCooldownUntil=0;
      if(server<=0 || utc<=0 || !HistorySelect(0,(datetime)(QuoteClock()+86400)))
      { reason="Entry blocked: account history unavailable"; return false; }
      datetime boundary=server-(utc-day);
      GuardLife lives[];
      // Collect positions with any fill today; count each opening lifecycle once, including open trades.
      ResetLastError();
      int deals=HistoryDealsTotal();
      if(deals<0 || GetLastError()!=0) { reason="Entry blocked: broker history count unavailable"; return false; }
      for(int i=0;i<deals;i++)
      {
         ResetLastError();
         ulong ticket=HistoryDealGetTicket(i);
         long type=HistoryDealGetInteger(ticket,DEAL_TYPE),entry=HistoryDealGetInteger(ticket,DEAL_ENTRY);
         long stamp=HistoryDealGetInteger(ticket,DEAL_TIME),pid=HistoryDealGetInteger(ticket,DEAL_POSITION_ID);
         if(ticket==0 || stamp<=0 || GetLastError()!=0)
         { reason="Entry blocked: unreadable broker deal history"; return false; }
         if((type!=DEAL_TYPE_BUY && type!=DEAL_TYPE_SELL) ||
            stamp<boundary) continue;
         if(pid<=0) { reason="Entry blocked: invalid position identity in history"; return false; }
         int found=-1;
         for(int j=0;j<ArraySize(lives);j++) if(lives[j].id==pid) { found=j; break; }
         if(found<0) { found=ArraySize(lives); ArrayResize(lives,found+1); lives[found].id=pid; lives[found].net=0; lives[found].correction=0; lives[found].balanceVolume=0; lives[found].hasEntry=false; lives[found].priorInOut=false; lives[found].closed=0; lives[found].lastDeal=0; lives[found].open=false; lives[found].opened=0; lives[found].firstDeal=0; lives[found].entryVolume=0; lives[found].entryPrice=0; lives[found].entryTP=0; lives[found].side=0; lives[found].exitPrice=0; lives[found].exitVolume=0; lives[found].exitTP=0; lives[found].hasNonSLExit=false; }
         datetime closed=(datetime)stamp;
         if(entry!=DEAL_ENTRY_IN)
         {
            double dealPrice=HistoryDealGetDouble(ticket,DEAL_PRICE);
            double dealVolume=HistoryDealGetDouble(ticket,DEAL_VOLUME);
            double dealTP=HistoryDealGetDouble(ticket,DEAL_TP);
            long dealReason=HistoryDealGetInteger(ticket,DEAL_REASON);
            if(GetLastError()!=0 || !MathIsValidNumber(dealPrice) || !MathIsValidNumber(dealVolume) || dealVolume<=0 || !MathIsValidNumber(dealTP))
            { reason="Entry blocked: unreadable exit metadata"; return false; }
            lives[found].exitPrice=(lives[found].exitPrice*lives[found].exitVolume+dealPrice*dealVolume)/(lives[found].exitVolume+dealVolume);
            lives[found].exitVolume+=dealVolume;
            if(dealReason!=DEAL_REASON_SL) lives[found].hasNonSLExit=true;
            if(closed>lives[found].closed || (closed==lives[found].closed && ticket>lives[found].lastDeal))
            { lives[found].closed=closed; lives[found].lastDeal=ticket; lives[found].exitTP=dealTP; }
         }
      }
      // Include earlier opening commission, all partial exits, swap and fees in lifecycle net.
      for(int i=0;i<deals;i++)
      {
         ResetLastError();
         ulong ticket=HistoryDealGetTicket(i); long pid=HistoryDealGetInteger(ticket,DEAL_POSITION_ID);
         if(ticket==0 || GetLastError()!=0)
         { reason="Entry blocked: unreadable lifecycle history"; return false; }
         for(int j=0;j<ArraySize(lives);j++) if(lives[j].id==pid)
         {
            double money[4];
            money[0]=HistoryDealGetDouble(ticket,DEAL_PROFIT); money[1]=HistoryDealGetDouble(ticket,DEAL_COMMISSION);
            money[2]=HistoryDealGetDouble(ticket,DEAL_SWAP); money[3]=HistoryDealGetDouble(ticket,DEAL_FEE);
            for(int k=0;k<4;k++)
            {
               if(!MathIsValidNumber(money[k])) { reason="Entry blocked: invalid lifecycle costs in broker history"; return false; }
               double adjusted=money[k]-lives[j].correction,next=lives[j].net+adjusted;
               lives[j].correction=(next-lives[j].net)-adjusted; lives[j].net=next;
            }
            long type=HistoryDealGetInteger(ticket,DEAL_TYPE);
            if(type==DEAL_TYPE_BUY || type==DEAL_TYPE_SELL)
            {
               double volume=HistoryDealGetDouble(ticket,DEAL_VOLUME);
               if(!MathIsValidNumber(volume) || volume<=0) { reason="Entry blocked: invalid lifecycle volume in broker history"; return false; }
               lives[j].balanceVolume+=(type==DEAL_TYPE_BUY ? volume : -volume);
               long entry=HistoryDealGetInteger(ticket,DEAL_ENTRY);
               datetime stamp=(datetime)HistoryDealGetInteger(ticket,DEAL_TIME);
               if(stamp<=0) { reason="Entry blocked: unreadable lifecycle properties"; return false; }
               if(entry==DEAL_ENTRY_INOUT && stamp>=boundary)
               { reason="Entry blocked: netting reversal today requires a fresh daily session"; return false; }
               if(entry==DEAL_ENTRY_INOUT && stamp<boundary)
               {
                  double price=HistoryDealGetDouble(ticket,DEAL_PRICE);
                  if(!MathIsValidNumber(price) || price<=0) { reason="Entry blocked: invalid opening price"; return false; }
                  lives[j].priorInOut=true;
                  lives[j].hasEntry=true;
                  if(lives[j].opened==0 || stamp<lives[j].opened || (stamp==lives[j].opened && ticket<lives[j].firstDeal))
                  {
                     lives[j].opened=stamp; lives[j].firstDeal=ticket;
                     lives[j].entryPrice=price;
                     lives[j].side=type==DEAL_TYPE_BUY ? 1 : -1;
                  }
               }
               if(entry==DEAL_ENTRY_IN)
               {
                  double price=HistoryDealGetDouble(ticket,DEAL_PRICE);
                  if(!MathIsValidNumber(price) || price<=0) { reason="Entry blocked: invalid opening price"; return false; }
                  lives[j].entryPrice=(lives[j].entryPrice*lives[j].entryVolume+price*volume)/(lives[j].entryVolume+volume);
                  lives[j].entryVolume+=volume;
                  lives[j].hasEntry=true;
                  if(lives[j].opened==0 || stamp<lives[j].opened || (stamp==lives[j].opened && ticket<lives[j].firstDeal))
                  {
                     lives[j].opened=stamp; lives[j].firstDeal=ticket;
                     lives[j].entryTP=HistoryDealGetDouble(ticket,DEAL_TP);
                     // Some broker histories omit TP on deals while preserving it
                     // on the exact opening order. Do not infer it from price/2R.
                     if(lives[j].entryTP==0)
                     {
                        ulong order=(ulong)HistoryDealGetInteger(ticket,DEAL_ORDER);
                        if(order>0)
                        {
                           long orderPosition=HistoryOrderGetInteger(order,ORDER_POSITION_ID);
                           long orderType=HistoryOrderGetInteger(order,ORDER_TYPE);
                           double orderTP=HistoryOrderGetDouble(order,ORDER_TP);
                           bool buyOrder=orderType==ORDER_TYPE_BUY || orderType==ORDER_TYPE_BUY_LIMIT || orderType==ORDER_TYPE_BUY_STOP || orderType==ORDER_TYPE_BUY_STOP_LIMIT;
                           bool sellOrder=orderType==ORDER_TYPE_SELL || orderType==ORDER_TYPE_SELL_LIMIT || orderType==ORDER_TYPE_SELL_STOP || orderType==ORDER_TYPE_SELL_STOP_LIMIT;
                           if(GetLastError()!=0 || orderPosition!=pid || !(type==DEAL_TYPE_BUY ? buyOrder : sellOrder) ||
                              !MathIsValidNumber(orderTP) || orderTP<0)
                           { reason="Entry blocked: cannot verify opening-order target evidence"; return false; }
                           lives[j].entryTP=orderTP;
                        }
                     }
                     lives[j].side=type==DEAL_TYPE_BUY ? 1 : -1;
                  }
               }
            }
            if(GetLastError()!=0) { reason="Entry blocked: unreadable lifecycle properties"; return false; }
            break;
         }
      }
      ResetLastError();
      int positions=PositionsTotal();
      if(positions<0 || GetLastError()!=0) { reason="Entry blocked: live position count unavailable"; return false; }
      for(int i=0;i<positions;i++)
      {
         ResetLastError();
         ulong ticket=PositionGetTicket(i); long pid=PositionGetInteger(POSITION_IDENTIFIER);
         if(ticket==0 || pid<=0 || GetLastError()!=0)
         { reason="Entry blocked: cannot verify completed positions"; return false; }
         for(int j=0;j<ArraySize(lives);j++) if(lives[j].id==pid) lives[j].open=true;
      }
      if(deals!=HistoryDealsTotal() || positions!=PositionsTotal() || GetLastError()!=0)
      { reason="Entry blocked: broker snapshot changed during daily entry check"; return false; }
      for(int i=0;i<ArraySize(lives);i++) for(int j=i+1;j<ArraySize(lives);j++)
         if(lives[j].opened<lives[i].opened || (lives[j].opened==lives[i].opened && lives[j].firstDeal<lives[i].firstDeal))
         { GuardLife swap=lives[i]; lives[i]=lives[j]; lives[j]=swap; }
      for(int i=0;i<ArraySize(lives);i++)
      {
         if(!lives[i].hasEntry) { reason="Entry blocked: opening history unavailable"; return false; }
         bool today=lives[i].opened>=boundary;
         if(today) guardTrades++;
         if(lives[i].open) { if(today) guardWinBudget=0; continue; }
         if(!MathIsValidNumber(lives[i].net) || !MathIsValidNumber(lives[i].balanceVolume) ||
            !lives[i].hasEntry || (!lives[i].priorInOut && NormalizeDouble(lives[i].balanceVolume,8)!=0))
         { reason="Entry blocked: incomplete completed-position history"; return false; }
         // Completed lifecycle net includes opening and exit commissions, swap and fees.
         ResetLastError();
         int cashDigits=(int)AccountInfoInteger(ACCOUNT_CURRENCY_DIGITS);
         if(GetLastError()!=0 || cashDigits<0 || cashDigits>8)
         { reason="Entry blocked: account currency precision unavailable"; return false; }
         // Classify at the broker's account-currency precision, not floating residue.
         double net=NormalizeDouble(lives[i].net,MathMin(8,MathMax(0,cashDigits)));
         // First daily net loss: wait one hour from the FINAL exit, including
         // all fills/costs. Rebuilt from broker history on restart, all origins.
         if(today && guardTrades==1 && net<0)
            guardCooldownUntil=lives[i].closed+3600;
         // Any qualifying completed win today sets the next trade's target at 50% of its net win.
         // Losses, break-even, or positive SL / <=5% TP exits reset back to normal risk.
         double target=lives[i].exitTP>0 ? lives[i].exitTP : lives[i].entryTP;
         double distance=lives[i].side*(target-lives[i].entryPrice);
         double progress=lives[i].side*(lives[i].exitPrice-lives[i].entryPrice);
         bool protectedExit=lives[i].exitVolume>0 && !lives[i].hasNonSLExit;
         // Zero/missing TP is not target evidence, including on SELL where
         // subtracting zero from entry would otherwise look like reward space.
         bool targetKnown=MathIsValidNumber(target) && target>0;
         if(today)
         {
            if(net>0 && targetKnown && distance>0 && progress>distance*.05+distance*1e-8 && !protectedExit)
               guardWinBudget=lives[i].net*.5;
            else
               guardWinBudget=0;
         }
      }
      guardHistoryOK=true;
   }
   if(!guardHistoryOK) { reason="Entry blocked: account history unavailable"; return false; }
   if(server<guardCooldownUntil)
   {
      reason="Entry blocked: 1-hour cooldown after first trade's net loss; "+
         IntegerToString((int)((guardCooldownUntil-server+59)/60))+" min remaining; reset 08:00 PH";
      return false;
   }
   reason="Daily trades today: "+IntegerToString(guardTrades)+" (no daily cap); reset 08:00 PH";
   if(guardWinBudget>0) reason+="; next trade aims for 50% of previous trade's net win; minimum lot may exceed half, never full previous net win or selected/1% balance ceiling";
   return true;
}
// Caller refreshes the daily state before planning/submission. Never raise chosen risk.
double DailyRiskBudget(double chosenBudget,double minimumRisk=0)
{
   if(!guardHistoryOK || TimeTradeServer()<guardCooldownUntil) return 0;
   if(guardWinBudget<=0) return chosenBudget;
   double target=MathMin(chosenBudget,guardWinBudget);
   double ceiling=MathMin(chosenBudget,guardWinBudget*2);
   // Only the broker minimum gets this exception, never an arbitrary larger lot.
   if(MathIsValidNumber(minimumRisk) && minimumRisk>target && minimumRisk<=ceiling)
      return minimumRisk;
   return target;
}

void OnTradeTransaction(const MqlTradeTransaction &trans,const MqlTradeRequest &request,const MqlTradeResult &result)
{
   if(trans.deal>0 && HistoryDealSelect(trans.deal))
   {
      long entry=HistoryDealGetInteger(trans.deal,DEAL_ENTRY),origin=HistoryDealGetInteger(trans.deal,DEAL_REASON);
      string comment=HistoryDealGetString(trans.deal,DEAL_COMMENT);
      if((entry==DEAL_ENTRY_IN || entry==DEAL_ENTRY_INOUT) &&
         (origin!=DEAL_REASON_EXPERT || StringFind(comment,"AG")!=0))
         externalEntryNotice="External entry #"+IntegerToString((long)trans.deal)+" counted in occupancy and daily accounting; "+
            (origin==DEAL_REASON_MOBILE ? "mobile position remains unmanaged" : "existing protection authority unchanged");
   }
   if(trans.type==TRADE_TRANSACTION_DEAL_ADD || trans.type==TRADE_TRANSACTION_DEAL_UPDATE)
   {
      if(trans.deal>0 && HistoryDealSelect(trans.deal)) InvalidateCommission(HistoryDealGetInteger(trans.deal,DEAL_POSITION_ID));
      else InvalidateCommission();
   }
   else if(trans.type==TRADE_TRANSACTION_DEAL_DELETE) InvalidateCommission();
   guardChecked=0; lastRun=0; RunProtection();
}

