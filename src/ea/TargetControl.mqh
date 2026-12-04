// TP edits never change the authoritative SL. The floor uses ORIGINAL filled risk.
bool TargetMeetsMinimum(bool buy,double entry,double originalSL,double tp)
{
   double sign=buy ? 1 : -1;
   double risk=sign*(entry-originalSL),reward=sign*(tp-entry);
   return MathIsValidNumber(entry) && MathIsValidNumber(originalSL) && MathIsValidNumber(tp) &&
          entry>0 && originalSL>0 && tp>0 && risk>0 &&
          reward+8*2.2204460492503131e-16*MathMax(entry,MathMax(originalSL,tp))>=risk;
}

bool PositionTargetAllowed(ulong ticket,double tp)
{
   if(!PositionAutomationAllowed(ticket)) return false;
   string symbol=PositionGetString(POSITION_SYMBOL);
   long id=PositionGetInteger(POSITION_IDENTIFIER);
   bool buy=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY;
   return TargetMeetsMinimum(buy,PositionGetDouble(POSITION_PRICE_OPEN),OriginalLockedStop(id),tp) &&
          PriceIsOnTick(tp,SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE),(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS));
}

bool RememberAcceptedTarget(ulong ticket,double tp)
{
   if(!PositionSelectByTicket(ticket) || !PositionTargetAllowed(ticket,tp)) return false;
   long id=PositionGetInteger(POSITION_IDENTIFIER);
   string path=StateKey(id,"acceptedTP")+".csv";
   if(ReadStopPrice(path)==tp) return true;
   // EnforceCommittedStop recovers any already accepted pending SL before this call.
   // Cancel unaccepted intents: the next pass evaluates the new current TP distance.
   for(int stage=0;stage<4;stage++)
   {
      string pending=stage<3 ? ProfitStopPath(id,stage,true) : StateKey(id,"quarterPending")+".csv";
      if(StopExists(pending) && !DeleteStop(pending))
      { WaitFor("TP edit waiting: cannot reset unaccepted protection intents"); return false; }
   }
   return SaveStopPrice(path,tp);
}

bool EnforceTargetMinimum(ulong ticket)
{
   if(!PositionAutomationAllowed(ticket)) return false;
   long id=PositionGetInteger(POSITION_IDENTIFIER);
   double tp=PositionGetDouble(POSITION_TP);
   if(PositionTargetAllowed(ticket,tp) && RememberAcceptedTarget(ticket,tp)) return true;
   if(!PositionSelectByTicket(ticket)) return false;
   string symbol=PositionGetString(POSITION_SYMBOL);
   bool buy=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY;
   double saved=ReadStopPrice(StateKey(id,"acceptedTP")+".csv");
   if(!PositionTargetAllowed(ticket,saved))
   {
      double entry=PositionGetDouble(POSITION_PRICE_OPEN);
      double risk=(buy ? 1 : -1)*(entry-OriginalLockedStop(id));
      saved=RoundPrice(symbol,entry+(buy ? 1 : -1)*2* risk,buy ? 1 : -1);
   }
   double sl=LockedStop(id);
   if(!PositionTargetAllowed(ticket,saved) || sl<=0 || !ValidLevels(symbol,buy,sl,saved))
   { WaitFor(symbol+": invalid/deleted TP; minimum 1:1 restoration pending, locked SL retained"); return false; }
   if(!Modify(ticket,sl,saved) || !PositionSelectByTicket(ticket) || PositionGetDouble(POSITION_TP)!=saved)
   { WaitFor(symbol+": TP restoration not confirmed; retry pending, locked SL retained"); return false; }
   if(!RememberAcceptedTarget(ticket,saved))
   { WaitFor(symbol+": cannot persist restored TP; retry pending"); return false; }
   panelMessage="TP below 1:1 or deleted: previous valid target restored; SL remains locked";
   return true;
}

bool EditPositionTarget(ulong ticket,double chosen)
{
   if(!CopyManagementAllowed() || !PositionAutomationAllowed(ticket))
   { panelMessage="TP edit rejected: account/trading permissions unavailable"; return false; }
   string symbol=PositionGetString(POSITION_SYMBOL);
   if(symbol!=_Symbol || (InpMagicNumber!=0 && PositionGetInteger(POSITION_MAGIC)!=InpMagicNumber)) return false;
   double lease=0;
   if(!AcquireProtectionLease(lease)) { panelMessage="TP edit waiting: position protection busy; drag again"; return false; }
   bool ok=false;
   if(EnforceCommittedStop(ticket) && EnforceTargetMinimum(ticket) && PositionSelectByTicket(ticket))
   {
      bool buy=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY;
      double sl=LockedStop(PositionGetInteger(POSITION_IDENTIFIER));
      // Chart gestures select a broker tick; typed/external prices remain exact and validated.
      chosen=RoundPrice(symbol,chosen,buy ? 1 : -1);
      if(!PositionTargetAllowed(ticket,chosen)) panelMessage="TP edit rejected: broker tick price and minimum 1:1 of original risk required";
      else if(!ValidLevels(symbol,buy,sl,chosen)) panelMessage="TP edit rejected: fresh quote or broker stop/freeze limits";
      else if(Modify(ticket,sl,chosen) && PositionSelectByTicket(ticket) && PositionGetDouble(POSITION_TP)==chosen)
      {
         ok=RememberAcceptedTarget(ticket,chosen);
         panelMessage=ok ? "TP updated; SL locked; minimum 1:1 of original risk" : "TP accepted; persistence retry pending";
      }
      else panelMessage="TP edit not confirmed; previous protection retained: "+trade.ResultRetcodeDescription();
   }
   ReleaseProtectionLease(lease);
   return ok;
}

void DrawPositionTargets()
{
   string stem=prefix+"LiveTP_";
   for(int i=ObjectsTotal(0)-1;i>=0;i--)
   {
      string name=ObjectName(0,i);
      if(StringFind(name,stem)!=0) continue;
      ulong ticket=(ulong)StringToInteger(StringSubstr(name,StringLen(stem)));
      if(!PositionAutomationAllowed(ticket) || PositionGetString(POSITION_SYMBOL)!=_Symbol ||
         (InpMagicNumber!=0 && PositionGetInteger(POSITION_MAGIC)!=InpMagicNumber)) ObjectDelete(0,name);
   }
   for(int i=0;i<PositionsTotal();i++)
   {
      ulong ticket=PositionGetTicket(i);
      if(ticket==0 || !PositionAutomationAllowed(ticket) || PositionGetString(POSITION_SYMBOL)!=_Symbol ||
         (InpMagicNumber!=0 && PositionGetInteger(POSITION_MAGIC)!=InpMagicNumber)) continue;
      double tp=PositionGetDouble(POSITION_TP);
      if(tp<=0) continue;
      string name=stem+IntegerToString((long)ticket);
      if(ObjectFind(0,name)<0) ObjectCreate(0,name,OBJ_HLINE,0,0,tp);
      if(!ObjectGetInteger(0,name,OBJPROP_SELECTED)) ObjectSetDouble(0,name,OBJPROP_PRICE,tp);
      ObjectSetInteger(0,name,OBJPROP_COLOR,C'80,230,170');
      ObjectSetInteger(0,name,OBJPROP_WIDTH,2);
      ObjectSetInteger(0,name,OBJPROP_SELECTABLE,true);
      ObjectSetInteger(0,name,OBJPROP_ZORDER,20);
      string label="TP #"+IntegerToString((long)ticket)+" | drag TP only | minimum 1:1 original risk | SL LOCKED";
      ObjectSetString(0,name,OBJPROP_TEXT,label);
      ObjectSetString(0,name,OBJPROP_TOOLTIP,label);
   }
}
