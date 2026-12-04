enum PositionOriginState { ORIGIN_ALLOWED, ORIGIN_MOBILE, ORIGIN_UNKNOWN };

// Original risk is retained; authorised 25% risk reduction precedes the 50%/5% profit lock.
PositionOriginState LifecycleOrigin(long id)
{
   if(id<=0 || !HistorySelectByPosition(id)) return ORIGIN_UNKNOWN;
   int count=HistoryDealsTotal(); bool opened=false;
   for(int i=0;i<count;i++)
   {
      ResetLastError(); ulong deal=HistoryDealGetTicket(i);
      long type=HistoryDealGetInteger(deal,DEAL_TYPE);
      long position=HistoryDealGetInteger(deal,DEAL_POSITION_ID);
      long entry=HistoryDealGetInteger(deal,DEAL_ENTRY);
      long reason=HistoryDealGetInteger(deal,DEAL_REASON);
      if(deal==0 || position!=id || GetLastError()!=0) return ORIGIN_UNKNOWN;
      if(type!=DEAL_TYPE_BUY && type!=DEAL_TYPE_SELL) continue;
      if(entry==DEAL_ENTRY_IN || entry==DEAL_ENTRY_INOUT)
      {
         opened=true;
         if(reason==DEAL_REASON_MOBILE) return ORIGIN_MOBILE;
         if(reason!=DEAL_REASON_CLIENT && reason!=DEAL_REASON_WEB && reason!=DEAL_REASON_EXPERT) return ORIGIN_UNKNOWN;
      }
   }
   return (opened && count==HistoryDealsTotal()) ? ORIGIN_ALLOWED : ORIGIN_UNKNOWN;
}

bool LifecycleAutomationAllowed(long id)
{
   return LifecycleOrigin(id)==ORIGIN_ALLOWED;
}

PositionOriginState PositionOrigin(ulong ticket)
{
   if(!PositionSelectByTicket(ticket)) return ORIGIN_UNKNOWN;
   ResetLastError();
   long origin=PositionGetInteger(POSITION_REASON);
   // Use the broker's opening origin, never magic/comment or the device used
   // to edit/close an EA trade. Unknown metadata waits without trading.
   if(GetLastError()!=0) return ORIGIN_UNKNOWN;
   if(origin==POSITION_REASON_MOBILE) return ORIGIN_MOBILE;
   if(origin!=POSITION_REASON_CLIENT && origin!=POSITION_REASON_WEB && origin!=POSITION_REASON_EXPERT) return ORIGIN_UNKNOWN;
   if(AccountInfoInteger(ACCOUNT_MARGIN_MODE)==ACCOUNT_MARGIN_MODE_RETAIL_HEDGING) return ORIGIN_ALLOWED;
   // Netting can merge a phone entry into an EA-origin position. MT5 cannot
   // protect only the EA share; leave the whole mixed position under user control.
   long id=PositionGetInteger(POSITION_IDENTIFIER);
   PositionOriginState state=LifecycleOrigin(id);
   if(state!=ORIGIN_ALLOWED) return state;
   return PositionSelectByTicket(ticket) ? ORIGIN_ALLOWED : ORIGIN_UNKNOWN;
}

bool PositionAutomationAllowed(ulong ticket)
{
   return PositionOrigin(ticket)==ORIGIN_ALLOWED;
}

string StopLockFile(long id) { return StateKey(id,"lockedSL")+".csv"; }

double ReadStopPriceFrom(string fullPath)
{
   int f=FileOpen(fullPath,FILE_READ|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,',');
   if(f==INVALID_HANDLE) return 0;
   double sl=StringToDouble(FileReadString(f));
   string schema=FileReadString(f),fence=FileReadString(f); FileClose(f);
   if(schema!="1" || StringToInteger(fence)<=0) return 0;
   return sl>0 && MathIsValidNumber(sl) ? sl : 0;
}

double ReadStopPrice(string path)
{
   string primary=ProtectionPath(path);
   if(FileIsExist(primary,FILE_COMMON)) return ReadStopPriceFrom(primary);
   string legacy=LegacyProtectionPath(path);
   if(FileIsExist(legacy,FILE_COMMON)) return ReadStopPriceFrom(legacy);
   return 0;
}

double OriginalLockedStop(long id)
{
   double sl=ReadStopPrice(StopLockFile(id));
   if(sl>0) SaveState(id,"lockedSL",sl);
   return sl;
}

// Newest schema first. Older files remain readable for already-open positions;
// they are never used to choose the target of a new promotion.
string ProfitStopPath(long id,int generation,bool pending)
{
   string suffix=generation==0 ? "5" : (generation==1 ? "25" : "");
   return StateKey(id,(pending ? "profitPending" : "profitSL")+suffix)+".csv";
}

string AcceptedProfitPath(long id)
{
   for(int generation=0;generation<3;generation++)
   {
      string path=ProfitStopPath(id,generation,false);
      if(StopExists(path)) return path;
   }
   return "";
}

double LockedStop(long id)
{
   string profit=AcceptedProfitPath(id);
   if(profit!="") return ReadStopPrice(profit); // Never fall back from a corrupt authoritative lock.
   string reduced=StateKey(id,"quarterSL")+".csv";
   if(StopExists(reduced)) return ReadStopPrice(reduced);
   return OriginalLockedStop(id);
}

bool SaveStopPrice(string path,double sl)
{
   if(protectionHandle==INVALID_HANDLE || !MathIsValidNumber(sl) || sl<=0) return false;
   string primary=ProtectionPath(path);
   if(ReadStopPriceFrom(primary)==sl) return true;
   string temporary=primary+"."+IntegerToString(protectionFence)+".tmp";
   int f=FileOpen(temporary,FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
   if(f==INVALID_HANDLE) return false;
   uint written=FileWrite(f,DoubleToString(sl,16),"1",IntegerToString(protectionFence)); FileFlush(f); FileClose(f);
   return written>0 && FileMove(temporary,FILE_COMMON,primary,FILE_COMMON|FILE_REWRITE) && ReadStopPriceFrom(primary)==sl;
}

bool CommitStopOwned(ulong ticket,double sl)
{
   if(!PositionAutomationAllowed(ticket) || !MathIsValidNumber(sl) || sl<=0) return false;
   long id=PositionGetInteger(POSITION_IDENTIFIER);
   double saved=OriginalLockedStop(id); // Initial commitment is separate from a promoted current lock.
   if(saved>0) return saved==sl; // Never adopt a later edit.
   if(!SaveStopPrice(StopLockFile(id),sl)) return false;
   if(GlobalVariableSet(StateKey(id,"lockedSL"),sl)==0)
      Print("STOP LOCK: durable SL saved; optional global-variable mirror unavailable for #",ticket);
   GlobalVariablesFlush(); return true;
}

// OS file ownership is account-wide across all local terminals. No expiring
// lease can admit a second writer while the first is still in a broker call.
int protectionHandle=INVALID_HANDLE,protectionDepth=0;
long protectionFence=0;
string ServerHash16()
{
   ulong hash=0xcbf29ce484222325;
   string server=AccountInfoString(ACCOUNT_SERVER);
   for(int i=0;i<StringLen(server);i++)
      hash=(hash^(ulong)StringGetCharacter(server,i))*0x100000001b3;
   return StringFormat("%08x%08x",(uint)(hash>>32),(uint)(hash&0xFFFFFFFF));
}
string ProtectionFile(string path)
{
   uint hash=2166136261; string server=AccountInfoString(ACCOUNT_SERVER);
   for(int i=0;i<StringLen(server);i++) hash=(hash^(uint)StringGetCharacter(server,i))*16777619;
   string statePrefix="AG4."+IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))+"."+IntegerToString(hash)+".";
   if(StringFind(path,statePrefix)==0) return StringSubstr(path,StringLen(statePrefix));
   return path;
}
string ProtectionPath(string path)
{
   return "AutoGuardProtection\\v2\\"+ServerHash16()+"\\"+IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))+"\\"+ProtectionFile(path);
}
string LegacyProtectionPath(string path)
{
   string server=AccountInfoString(ACCOUNT_SERVER),encoded="";
   for(int i=0;i<StringLen(server);i++) encoded+=StringFormat("%04x",StringGetCharacter(server,i));
   return "AutoGuardProtection\\v1\\"+encoded+"\\"+IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))+"\\"+path;
}
bool StopExists(string path)
{
   return FileIsExist(ProtectionPath(path),FILE_COMMON) || FileIsExist(LegacyProtectionPath(path),FILE_COMMON);
}
bool DeleteStop(string path)
{
   if(protectionHandle==INVALID_HANDLE) return false;
   string primary=ProtectionPath(path),legacy=LegacyProtectionPath(path);
   bool ok=true;
   if(FileIsExist(primary,FILE_COMMON) && !FileDelete(primary,FILE_COMMON)) ok=false;
   if(FileIsExist(legacy,FILE_COMMON) && !FileDelete(legacy,FILE_COMMON)) ok=false;
   return ok;
}
bool AcquireProtectionLease(double &lease)
{
   if(protectionHandle!=INVALID_HANDLE) { protectionDepth++; lease=(double)protectionFence; return true; }
   string marker=ProtectionPath("migration.complete"),legacyMarker=LegacyProtectionPath("migration.complete");
   string owner=ProtectionPath("owner.bin"),legacyOwner=LegacyProtectionPath("owner.bin");
   if(!FileIsExist(marker,FILE_COMMON))
   {
      if(!FileIsExist(legacyMarker,FILE_COMMON)) return false;
      if(!FileIsExist(owner,FILE_COMMON) && FileIsExist(legacyOwner,FILE_COMMON))
      {
         int lf=FileOpen(legacyOwner,FILE_READ|FILE_BIN|FILE_COMMON|FILE_SHARE_READ|FILE_SHARE_WRITE);
         long lfFence=1;
         if(lf!=INVALID_HANDLE)
         {
            if(FileSize(lf)==8) { long v=FileReadLong(lf); if(v>0 && v<9007199254740990) lfFence=v; }
            FileClose(lf);
         }
         int nf=FileOpen(owner,FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
         if(nf==INVALID_HANDLE) return false;
         if(FileSize(nf)==0) { FileWriteLong(nf,lfFence); FileFlush(nf); }
         FileClose(nf);
      }
      if(!FileCopy(legacyMarker,FILE_COMMON,marker,FILE_COMMON)) return false;
   }
   int f=FileOpen(owner,FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(f==INVALID_HANDLE) return false;
   long previous=0;
   if(FileSize(f)>0)
   {
      if(FileSize(f)!=8) { FileClose(f); return false; }
      previous=FileReadLong(f);
      if(previous<0 || previous>=9007199254740990) { FileClose(f); return false; }
   }
   protectionFence=previous+1;
   FileSeek(f,0,SEEK_SET); FileWriteLong(f,protectionFence); FileFlush(f);
   FileSeek(f,0,SEEK_SET);
   if(FileReadLong(f)!=protectionFence) { FileClose(f); return false; }
   protectionHandle=f; protectionDepth=1; lease=(double)protectionFence; return true;
}
void ReleaseProtectionLease(double lease)
{
   if(protectionHandle==INVALID_HANDLE || lease!=(double)protectionFence) return;
   if(--protectionDepth==0) { FileClose(protectionHandle); protectionHandle=INVALID_HANDLE; }
}

bool ForceCloseUnprotectedOwned(ulong ticket,string reason)
{
   if(!PositionAutomationAllowed(ticket)) return false;
   long id=PositionGetInteger(POSITION_IDENTIFIER);
   // Closure is an irreversible safety decision. A partial/failed close must
   // still be retried if the stop later reappears or the terminal restarts.
   if(!SaveStopPrice(StateKey(id,"forcedClose")+".csv",1))
   { SaveState(id,"forcedClose",1); GlobalVariablesFlush(); }
   string symbol=PositionGetString(POSITION_SYMBOL);
   trade.SetTypeFillingBySymbol(symbol);
   bool sent=trade.PositionClose(ticket);
   uint code=trade.ResultRetcode();
   // Partial close is not success: the remainder is retried on the next pass.
   if(sent && code==TRADE_RETCODE_DONE && !PositionSelectByTicket(ticket))
   { WaitFor("STOP LOCK: forced closed #"+IntegerToString((long)ticket)+"; "+reason); Print(issue); return false; }
   WaitFor("CRITICAL: #"+IntegerToString((long)ticket)+" stop protection failed; close retry pending: "+reason+"; "+trade.ResultRetcodeDescription());
   Print(issue); return false;
}

double RecoverCommittedStop(long id)
{
   // Upgrade recovery: original journal first, then the opening broker order.
   if(LoadPlan(id) && State(id,"sl")>0) return State(id,"sl");
   if(!HistorySelectByPosition(id)) return 0;
   int count=HistoryDealsTotal(); ulong openingOrder=0,first=0; long firstTime=0;
   for(int i=0;i<count;i++)
   {
      ResetLastError(); ulong deal=HistoryDealGetTicket(i);
      long pid=HistoryDealGetInteger(deal,DEAL_POSITION_ID),entry=HistoryDealGetInteger(deal,DEAL_ENTRY);
      long type=HistoryDealGetInteger(deal,DEAL_TYPE),stamp=HistoryDealGetInteger(deal,DEAL_TIME_MSC);
      ulong order=(ulong)HistoryDealGetInteger(deal,DEAL_ORDER);
      double volume=HistoryDealGetDouble(deal,DEAL_VOLUME);
      if(deal==0 || GetLastError()!=0 || pid!=id) return 0;
      if(type!=DEAL_TYPE_BUY && type!=DEAL_TYPE_SELL) continue;
      if(entry!=DEAL_ENTRY_IN) continue;
      if(order==0 || stamp<=0 || !MathIsValidNumber(volume) || volume<=0) return 0;
      if(first==0 || stamp<firstTime || (stamp==firstTime && deal<first))
      { first=deal; firstTime=stamp; openingOrder=order; }
   }
   if(first==0 || count!=HistoryDealsTotal()) return 0;
   ResetLastError();
   long orderPosition=HistoryOrderGetInteger(openingOrder,ORDER_POSITION_ID);
   double stop=HistoryOrderGetDouble(openingOrder,ORDER_SL);
   // The verified opening fill establishes authority even if the unfilled remainder was cancelled.
   return GetLastError()==0 && orderPosition==id && MathIsValidNumber(stop) && stop>0 ? stop : 0;
}

bool EnforceCommittedStop(ulong ticket)
{
   if(!PositionAutomationAllowed(ticket)) return false;
   long id=PositionGetInteger(POSITION_IDENTIFIER);
   string symbol=PositionGetString(POSITION_SYMBOL);
   if(StopExists(StateKey(id,"forcedClose")+".csv") || State(id,"forcedClose")>0)
      return ForceCloseUnprotected(ticket,"Retrying committed-stop integrity closure");
   if(StopExists(StopLockFile(id)) && ReadStopPrice(StopLockFile(id))<=0)
      return ForceCloseUnprotected(ticket,"Durable original stop is unreadable");
   // Recover broker-accepted intents in authority order before any integrity repair.
   // One recovery path covers current and older profit locks and the quarter stage.
   for(int stage=0;stage<4;stage++)
   {
      string promoted=stage<3 ? ProfitStopPath(id,stage,false) : StateKey(id,"quarterSL")+".csv";
      string pending=stage<3 ? ProfitStopPath(id,stage,true) : StateKey(id,"quarterPending")+".csv";
      double intended=ReadStopPrice(pending);
      if(!StopExists(promoted) && intended>0 && PositionGetDouble(POSITION_SL)==intended &&
         !SaveStopPrice(promoted,intended))
         return ForceCloseUnprotected(ticket,"Cannot persist accepted stop promotion");
      if(!StopExists(promoted)) continue;
      if(ReadStopPrice(promoted)<=0)
         return ForceCloseUnprotected(ticket,"Durable promoted stop is unreadable");
      break;
   }
   double current=PositionGetDouble(POSITION_SL),saved=LockedStop(id);
   if(saved<=0)
   {
      saved=RecoverCommittedStop(id);
      if(saved<=0 || !CommitStop(ticket,saved))
         return ForceCloseUnprotected(ticket,"No durable committed stop available");
   }
   // History selection may have changed terminal context; reselect before reading.
   if(!PositionSelectByTicket(ticket)) return false;
   current=PositionGetDouble(POSITION_SL);
   if(current==saved) return true;
   bool buy=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY;
   double tp=PositionGetDouble(POSITION_TP);
   if(!ValidLevels(symbol,buy,saved,tp))
      return ForceCloseUnprotected(ticket,"Exact committed stop cannot be restored within broker limits");
   bool sent=trade.PositionModify(ticket,saved,tp); // Always nonzero; preserve TP.
   uint code=trade.ResultRetcode();
   if(sent && (code==TRADE_RETCODE_DONE || code==TRADE_RETCODE_NO_CHANGES) &&
      PositionSelectByTicket(ticket) && PositionGetDouble(POSITION_SL)==saved)
   { Print("STOP LOCK: restored committed SL for #",ticket); return true; }
   return ForceCloseUnprotected(ticket,"Broker did not confirm exact stop restoration");
}

bool ApplyStopPromotion(ulong ticket,string symbol,bool buy,double target,double tp,string promoted,string label)
{
   if(!ValidLevels(symbol,buy,target,tp))
   { WaitFor(symbol+": "+label+" waiting for broker stop/freeze limits"); return true; }
   bool sent=trade.PositionModify(ticket,target,tp);
   uint code=trade.ResultRetcode();
   if(!PositionSelectByTicket(ticket)) return false;
   if(PositionGetDouble(POSITION_SL)==target && sent &&
      (code==TRADE_RETCODE_DONE || code==TRADE_RETCODE_NO_CHANGES))
   {
      if(!SaveStopPrice(promoted,target))
         return ForceCloseUnprotected(ticket,"Cannot persist accepted stop promotion");
      Print("STOP LOCK: ",label," accepted");
      return true;
   }
   WaitFor(symbol+": "+label+" not confirmed; retry pending: "+trade.ResultRetcodeDescription());
   return EnforceCommittedStop(ticket);
}

bool ProtectQuarterRisk(ulong ticket)
{
   if(!PositionAutomationAllowed(ticket)) return false;
   long id=PositionGetInteger(POSITION_IDENTIFIER);
   string promoted=StateKey(id,"quarterSL")+".csv",pending=StateKey(id,"quarterPending")+".csv";
   // A profit lock supersedes this earlier stage, including an existing upgraded trade.
   if(StopExists(promoted) || AcceptedProfitPath(id)!="") return true;
   string symbol=PositionGetString(POSITION_SYMBOL);
   bool buy=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY;
   double sign=buy ? 1 : -1,entry=PositionGetDouble(POSITION_PRICE_OPEN);
   double tp=PositionGetDouble(POSITION_TP),sl=PositionGetDouble(POSITION_SL);
   double distance=sign*(tp-entry),risk=sign*(entry-OriginalLockedStop(id));
   MqlTick tick;
   if(!MathIsValidNumber(distance) || distance<=0 || !MathIsValidNumber(risk) || risk<=0 ||
      !SymbolInfoTick(symbol,tick) || !MathIsValidNumber(tick.bid) || !MathIsValidNumber(tick.ask) ||
      tick.bid<=0 || tick.ask<tick.bid || tick.time<=0 || tick.time>QuoteClock() ||
      QuoteClock()-tick.time>InpMaxQuoteAgeSeconds) return true;
   double target=ReadStopPrice(pending);
   if(target<=0)
   {
      double trigger=RoundPrice(symbol,entry+sign*0.25*distance,buy ? 1 : -1);
      if(trigger<=0 || (buy ? tick.bid<trigger : tick.ask>trigger)) return true;
      // Leave at most 25% of ORIGINAL filled-entry-to-SL distance; tighten to the tick.
      target=RoundPrice(symbol,entry-sign*0.25*risk,buy ? 1 : -1);
      if(target<=0 || sign*(target-sl)<=0) return true;
      if(!SaveStopPrice(pending,target))
      { WaitFor(symbol+": cannot persist 25% risk-reduction intent; current stop retained, retry pending"); return true; }
   }
   if(target<=0 || sign*(target-sl)<=0) return true;
   return ApplyStopPromotion(ticket,symbol,buy,target,tp,promoted,"25% risk reduction");
}

bool ProtectHalfwayProfit(ulong ticket)
{
   if(!PositionAutomationAllowed(ticket)) return false;
   long id=PositionGetInteger(POSITION_IDENTIFIER);
   string promoted=ProfitStopPath(id,0,false);
   if(StopExists(promoted)) return true; // One move only, never trail or loosen.
   string symbol=PositionGetString(POSITION_SYMBOL);
   bool buy=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY;
   double sign=buy ? 1 : -1,entry=PositionGetDouble(POSITION_PRICE_OPEN);
   double tp=PositionGetDouble(POSITION_TP),sl=PositionGetDouble(POSITION_SL);
   double distance=sign*(tp-entry);
   string pending=ProfitStopPath(id,0,true);
   double target=ReadStopPrice(pending);
   MqlTick tick;
   if(!MathIsValidNumber(distance) || distance<=0 || !SymbolInfoTick(symbol,tick) || !MathIsValidNumber(tick.bid) ||
      !MathIsValidNumber(tick.ask) || tick.bid<=0 || tick.ask<tick.bid ||
      tick.time<=0 || tick.time>QuoteClock() || QuoteClock()-tick.time>InpMaxQuoteAgeSeconds) return true;
   if(target<=0)
   {
      // An accepted older profit lock proves this trade already reached halfway.
      double trigger=RoundPrice(symbol,entry+sign*0.5*distance,buy ? 1 : -1);
      if(AcceptedProfitPath(id)=="" &&
         (trigger<=0 || (buy ? tick.bid<trigger : tick.ask>trigger))) return true;
      // Round only this explicitly authorised profit stop, toward profit on broker ticks.
      target=RoundPrice(symbol,entry+sign*0.05*distance,buy ? 1 : -1);
      if(target<=0 || sign*(target-entry)<=0 || sign*(target-sl)<=0) return true;
      if(!SaveStopPrice(pending,target))
      { WaitFor(symbol+": cannot persist profit-stop intent; original stop retained, retry pending"); return true; }
   }
   if(target<=0 || sign*(target-entry)<=0 || sign*(target-sl)<=0) return true;
   return ApplyStopPromotion(ticket,symbol,buy,target,tp,promoted,"50% TP reached; 5% TP distance profit lock");
}

bool CommitStop(ulong ticket,double sl)
{
   double lease=0; if(!AcquireProtectionLease(lease)) return false;
   bool result=CommitStopOwned(ticket,sl);
   ReleaseProtectionLease(lease); return result;
}

bool ForceCloseUnprotected(ulong ticket,string reason)
{
   double lease=0; if(!AcquireProtectionLease(lease)) return false;
   bool result=ForceCloseUnprotectedOwned(ticket,reason);
   ReleaseProtectionLease(lease); return result;
}

