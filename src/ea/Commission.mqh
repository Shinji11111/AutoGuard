// Costs are indexed outside review/protection. Broker transactions invalidate
// affected lifecycle records; startup/history correction triggers a deliberate rebuild.
struct CommissionLife { long id; string symbol; double opened,closed,costs; bool reversed,valid; long lastExit; };
CommissionLife commissionLives[];
long commissionQueue[];
int commissionCursor=0,commissionFailCount=0;
ulong commissionNextRetryMs=0;
bool commissionRebuild=true,commissionReady=false;
string commissionIdentity="";
string CommissionIdentity() { return AccountInfoString(ACCOUNT_SERVER)+"\n"+IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)); }
void InvalidateCommission(long id=0)
{
   commissionReady=false;
   if(id<=0) { commissionRebuild=true; return; }
   for(int i=commissionCursor;i<ArraySize(commissionQueue);i++) if(commissionQueue[i]==id) return;
   int n=ArraySize(commissionQueue); ArrayResize(commissionQueue,n+1); commissionQueue[n]=id;
}
bool ReadCommissionLife(long id,CommissionLife &life)
{
   life.id=id;life.symbol="";life.opened=0;life.closed=0;life.costs=0;life.reversed=false;life.lastExit=0;life.valid=false;
   if(!HistorySelectByPosition(id)) return false;
   int count=HistoryDealsTotal();
   for(int i=0;i<count;i++)
   {
      ResetLastError(); ulong deal=HistoryDealGetTicket(i);
      long pid=HistoryDealGetInteger(deal,DEAL_POSITION_ID),type=HistoryDealGetInteger(deal,DEAL_TYPE);
      double commission=HistoryDealGetDouble(deal,DEAL_COMMISSION),fee=HistoryDealGetDouble(deal,DEAL_FEE);
      if(deal==0 || pid!=id || GetLastError()!=0 || !MathIsValidNumber(commission) || !MathIsValidNumber(fee)) return false;
      life.costs+=MathMax(0,-commission)+MathMax(0,-fee);
      if(type!=DEAL_TYPE_BUY && type!=DEAL_TYPE_SELL)
      {
         double money=HistoryDealGetDouble(deal,DEAL_PROFIT);
         if(!MathIsValidNumber(money) || GetLastError()!=0) return false;
         life.costs+=MathMax(0,-money); continue;
      }
      string symbol=HistoryDealGetString(deal,DEAL_SYMBOL);
      if(life.symbol!="" && life.symbol!=symbol) return false;
      life.symbol=symbol;
      long entry=HistoryDealGetInteger(deal,DEAL_ENTRY);
      double volume=HistoryDealGetDouble(deal,DEAL_VOLUME);
      if(entry==DEAL_ENTRY_IN) life.opened+=volume;
      else if(entry==DEAL_ENTRY_INOUT) life.reversed=true;
      else if(entry==DEAL_ENTRY_OUT || entry==DEAL_ENTRY_OUT_BY)
      { life.closed+=volume;life.lastExit=(long)MathMax(life.lastExit,HistoryDealGetInteger(deal,DEAL_TIME)); }
      else return false;
      if(GetLastError()!=0 || !MathIsValidNumber(volume) || volume<=0) return false;
   }
   life.valid=count>0 && count==HistoryDealsTotal(); return life.valid;
}
void RefreshCommissionIndex()
{
   string identity=CommissionIdentity();
   if(identity!=commissionIdentity) { commissionIdentity=identity;commissionRebuild=true;commissionReady=false; }
   // History discovery is optional background work, never an offline UI dependency.
   if(!TerminalInfoInteger(TERMINAL_CONNECTED)) return;
   if(commissionRebuild)
   {
      commissionReady=false;
      if(!HistorySelect(TimeTradeServer()-30*86400,(datetime)(QuoteClock()+86400))) return;
      int count=HistoryDealsTotal();long ids[];ArrayResize(ids,count);int used=0;
      for(int i=0;i<count;i++)
      {
         ResetLastError();ulong deal=HistoryDealGetTicket(i);long id=HistoryDealGetInteger(deal,DEAL_POSITION_ID);
         if(deal==0 || GetLastError()!=0) return;
         if(id>0) ids[used++]=id;
      }
      if(count!=HistoryDealsTotal() || identity!=CommissionIdentity()) return;
      ArrayResize(ids,used);ArraySort(ids);ArrayResize(commissionQueue,0);ArrayResize(commissionLives,0);
      for(int i=0;i<used;i++) if(i==0 || ids[i]!=ids[i-1])
      {int n=ArraySize(commissionQueue);ArrayResize(commissionQueue,n+1);commissionQueue[n]=ids[i];}
      commissionCursor=0;commissionFailCount=0;commissionNextRetryMs=0;commissionRebuild=false;
      return; // One bounded phase per event; protection runs first.
   }
   if(commissionCursor<ArraySize(commissionQueue))
   {
      if(commissionNextRetryMs>0 && GetTickCount64()<commissionNextRetryMs) return;
      CommissionLife life;long id=commissionQueue[commissionCursor];
      bool ok=ReadCommissionLife(id,life);
      if(identity!=CommissionIdentity()) return;
      if(!ok)
      {
         commissionFailCount++;
         if(commissionFailCount<5)
         {
            commissionNextRetryMs=GetTickCount64()+(ulong)(250<<(commissionFailCount-1));
            return;
         }
         life.id=id;life.symbol="";life.opened=0;life.closed=0;life.costs=0;life.reversed=false;life.lastExit=0;life.valid=false;
         Print("COMMISSION: skipping unreadable position #",id," after ",commissionFailCount," attempts");
      }
      commissionFailCount=0;commissionNextRetryMs=0;
      int low=0,high=ArraySize(commissionLives);
      while(low<high) {int middle=low+(high-low)/2;if(commissionLives[middle].id<id)low=middle+1;else high=middle;}
      int found=low;
      if(found==ArraySize(commissionLives) || commissionLives[found].id!=id)
      {
         int count=ArraySize(commissionLives);ArrayResize(commissionLives,count+1,1024);
         for(int i=count;i>found;i--)commissionLives[i]=commissionLives[i-1];
      }
      commissionLives[found]=life;commissionCursor++;
   }
   commissionReady=commissionCursor==ArraySize(commissionQueue);
   if(commissionReady) { ArrayResize(commissionQueue,0);commissionCursor=0;commissionFailCount=0;commissionNextRetryMs=0; }
}
double CommissionPerLot(string symbol,string &basis)
{
   if(!MathIsValidNumber(InpCommissionPerLot) || InpCommissionPerLot< -1) {basis="Invalid manual commission";return -1;}
   if(InpCommissionPerLot>=0) {basis="Manual round-turn commission/fees override";return InpCommissionPerLot;}
   if(!commissionReady || commissionIdentity!=CommissionIdentity())
   {basis="Commission history loading; wait for completed history or set nonnegative InpCommissionPerLot override";return -1;}
   double detected=-1;
   long now=QuoteClock();
   for(int i=0;i<ArraySize(commissionLives);i++)
   {
      CommissionLife life=commissionLives[i];
      if(life.valid && life.symbol==symbol && !life.reversed && life.opened>0 && MathAbs(life.opened-life.closed)<1e-7 &&
         life.lastExit<=now && now-life.lastExit<=30*86400)
         detected=MathMax(detected,life.costs/life.opened);
   }
   if(detected>=0) {basis="Validated recent completed lifecycle fees (30 days), maximum "+DoubleToString(detected,2)+" "+AccountInfoString(ACCOUNT_CURRENCY)+"/lot";return detected;}
   basis="Unknown commission (no completed 30-day symbol history); wait for completed history or set nonnegative InpCommissionPerLot override";return -1;
}
