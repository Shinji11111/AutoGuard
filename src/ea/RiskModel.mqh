bool PriceIsOnTick(double price,double tickSize,int digits=-1)
{
   if(!MathIsValidNumber(price) || !MathIsValidNumber(tickSize) || price<=0 || tickSize<=0) return false;
   double units=price/tickSize;
   if(!MathIsValidNumber(units) || units>9007199254740991.0) return false;
   // Compare the original price with the canonical decimal tick. Never accept
   // a genuine fractional tick through a fixed tolerance or modify the input.
   return price==NormalizeDouble(MathFloor(units+0.5)*tickSize,digits<0 ? _Digits : digits);
}

string RiskText(double percent)
{
   // Keep every user-entered decimal, including risks below 0.01%.
   string value=DoubleToString(percent,16);
   while(StringLen(value)>0 && StringSubstr(value,StringLen(value)-1)=="0")
      value=StringSubstr(value,0,StringLen(value)-1);
   if(StringLen(value)>0 && StringSubstr(value,StringLen(value)-1)==".")
      value=StringSubstr(value,0,StringLen(value)-1);
   return value;
}

// A deliberate draft chart gesture selects the nearest tradable price.
// Never apply this to typed SL, confirmation, or an open position.
double DraftStopFromChart(double price,double tickSize)
{
   if(!MathIsValidNumber(price) || !MathIsValidNumber(tickSize) || price<=0 || tickSize<=0) return price;
   double units=price/tickSize;
   if(!MathIsValidNumber(units) || units>9007199254740991.0) return price;
   double chosen=NormalizeDouble(MathFloor(units+0.5)*tickSize,_Digits);
   return chosen>0 ? chosen : price;
}

double PriceOnTick(double price,double tickSize,bool up)
{
   if(!MathIsValidNumber(price) || !MathIsValidNumber(tickSize) || price<=0 || tickSize<=0) return 0;
   double units=price/tickSize;
   if(!MathIsValidNumber(units) || units>9007199254740991.0) return 0;
   double nearest=MathFloor(units+0.5);
   // Scale to floating arithmetic precision, not a fixed fraction of a tick.
   if(MathAbs(units-nearest)<=4*2.2204460492503131e-16*MathMax(1,MathAbs(units))) units=nearest;
   return NormalizeDouble((up ? MathCeil(units) : MathFloor(units))*tickSize,_Digits);
}

bool FixedTarget(bool buy,double entry,double distance,double tickSize,double &tp,string &reason)
{
   tp=0; reason="";
   if(!MathIsValidNumber(entry) || !MathIsValidNumber(distance) || !MathIsValidNumber(tickSize) ||
      entry<=0 || distance<=0 || tickSize<=0)
   { reason="NO_TRADE / INVALID_MARKET_DATA"; return false; }
   // Opposing zones are overlays, never a manual-entry veto or TP cap.
   double sign=buy ? 1 : -1;
   double raw=entry+sign*distance*2.0;
   tp=PriceOnTick(raw,tickSize,buy);
   if(!MathIsValidNumber(tp) || tp<=0 || sign*(tp-entry)<=0)
   { reason="NO_TRADE / INVALID_TARGET"; return false; }
   return true;
}

// Price risk for the broker minimum determines the authorised half-win exception.
// All callers (source and copy, review and submission) use this same calculation.
double RiskBudgetForStop(bool buy,double entry,double sl,double chosenBudget)
{
   double minimum=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN),profit=0;
   double ceiling=MathMin(chosenBudget,AccountInfoDouble(ACCOUNT_BALANCE)*.01);
   if(!MathIsValidNumber(ceiling) || ceiling<=0 || !MathIsValidNumber(minimum) || minimum<=0 ||
      !OrderCalcProfit(buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,_Symbol,minimum,entry,sl,profit) ||
      !MathIsValidNumber(profit) || profit>=0) return 0;
   string reason=""; double costs=EntryCostPerLot(reason);
   if(costs<0) return 0;
   return DailyRiskBudget(ceiling,-profit+minimum*costs);
}

bool FinalRiskAllowed(bool buy,double entry,double sl,double lots,double chosenBudget,string &reason)
{
   double costs=EntryCostPerLot(reason),profit=0;
   if(costs<0) return false;
   if(!OrderCalcProfit(buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,_Symbol,lots,entry,sl,profit) ||
      !MathIsValidNumber(profit) || profit>=0 || -profit+lots*costs>RiskBudgetForStop(buy,entry,sl,chosenBudget))
   { reason="NO_TRADE / RISK_CHANGED: fresh total cost risk exceeds the current ceiling; review again"; return false; }
   return true;
}

// Informational baseline only. Never writes the manual stop or broker position.
bool RecommendedStop(bool buy,double entry,double atr,double tickSize,double spread,double &recommended,string &reason)
{
   recommended=0; reason="";
   if(!MathIsValidNumber(entry) || !MathIsValidNumber(atr) || !MathIsValidNumber(tickSize) ||
      !MathIsValidNumber(spread) || spread<0 || entry<=0 || atr<=0 || tickSize<=0)
   { reason="Recommendation unavailable: invalid quote, tick size or completed-candle ATR"; return false; }
   double bid=buy ? entry-spread : entry;
   double stopRef=buy ? bid : entry+spread;
   if(!MathIsValidNumber(bid) || bid<=0 || !MathIsValidNumber(stopRef) || stopRef<=0)
   { reason="Recommendation unavailable: invalid quote, tick size or completed-candle ATR"; return false; }
   double structure=0;
   double offset=buy ? 0 : spread;
   for(int i=0;i<ArraySize(planZones);i++)
   {
      PlanZone z=planZones[i];
      if(z.support!=buy) continue;
      if(!MathIsValidNumber(z.low) || !MathIsValidNumber(z.high) || z.low<=0 || z.low>z.high)
      { reason="Recommendation unavailable: invalid supporting zone"; return false; }
      if(buy ? z.low>=bid : z.high<=bid) continue;
      double edge=(buy ? z.low : z.high)+offset;
      if(structure==0 || (buy ? edge>structure : edge<structure)) structure=edge;
   }
   if(structure==0) { reason=buy ? "Recommendation unavailable: no supporting zone" : "Recommendation unavailable: no resistance zone"; return false; }
   double raw=structure+(buy ? -0.5*atr : 0.5*atr);
   double candidate=PriceOnTick(raw,tickSize,!buy);
   if(!MathIsValidNumber(candidate) || candidate<=0 || (buy ? stopRef-candidate : candidate-stopRef)<=0)
   { reason="Recommendation unavailable: invalid baseline stop"; return false; }
   recommended=candidate;
   reason=buy ? "Optional: nearest support lower edge - 0.5 completed-candle ATR" : "Optional: nearest resistance upper edge + spread + 0.5 completed-candle ATR";
   return true;
}

bool RiskVolume(double distance,double tickSize,double tickValue,double budget,double minimum,double maximum,double step,double &lots,double &loss,string &reason)
{
   lots=0; loss=0;
   if(!MathIsValidNumber(distance) || !MathIsValidNumber(tickSize) || !MathIsValidNumber(tickValue) ||
      !MathIsValidNumber(budget) || !MathIsValidNumber(minimum) || !MathIsValidNumber(maximum) || !MathIsValidNumber(step) ||
      distance<=0 || tickSize<=0 || tickValue<=0 || budget<=0 || minimum<=0 || maximum<minimum || step<=0)
   { reason="NO_TRADE / INVALID_BROKER_DATA"; return false; }
   double unitLoss=distance/tickSize*tickValue;
   if(!MathIsValidNumber(unitLoss) || unitLoss<=0) { reason="NO_TRADE / INVALID_BROKER_DATA"; return false; }
   lots=NormalizeDouble(MathFloor(MathMin(maximum,budget/unitLoss)/step)*step,8);
   double nextLots=NormalizeDouble(lots+step,8);
   if(nextLots<=maximum && nextLots*unitLoss<=budget) lots=nextLots;
   loss=lots*unitLoss;
   if(loss>budget) { lots=NormalizeDouble(MathMax(0,lots-step),8); loss=lots*unitLoss; }
   if(lots<minimum) { lots=0; reason="NO_TRADE / POSITION_TOO_SMALL"; return false; }
   if(loss>budget) { lots=0; reason="NO_TRADE / RISK_EXCEEDED"; return false; }
   return true;
}

bool BrokerRiskVolume(bool buy,double entry,double sl,double budget,double minimum,double maximum,double step,double &lots,double &loss,string &reason)
{
   lots=0; loss=0;
   double costs=EntryCostPerLot(reason);
   if(costs<0) return false;
   double profit=0;
   if(!MathIsValidNumber(minimum) || minimum<=0 ||
      !OrderCalcProfit(buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,_Symbol,minimum,entry,sl,profit) ||
      !MathIsValidNumber(profit) || profit>=0)
   { reason="NO_TRADE / PROFIT_UNAVAILABLE"; return false; }
   double minLoss=-profit+minimum*costs;
   if(!MathIsValidNumber(minLoss) || minLoss<=0)
   { reason="NO_TRADE / PROFIT_UNAVAILABLE"; return false; }
   if(MathIsValidNumber(budget) && budget>0 && minLoss>budget)
   { reason="NO_TRADE / POSITION_TOO_SMALL"; return false; }
   // Broker calculation includes symbol calculation mode and account conversion.
   if(!RiskVolume(1,1,-profit/minimum+costs,budget,minimum,maximum,step,lots,loss,reason))
   {
      if(reason=="NO_TRADE / POSITION_TOO_SMALL" && minLoss<=budget && minimum<=maximum)
      { lots=minimum; reason=""; }
      else
         return false;
   }
   if(!OrderCalcProfit(buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,_Symbol,lots,entry,sl,profit) ||
      !MathIsValidNumber(profit) || profit>=0)
   { lots=0; reason="NO_TRADE / PROFIT_UNAVAILABLE"; return false; }
   loss=-profit+lots*costs;
   if(loss>budget)
   {
      lots=NormalizeDouble(MathMax(0,lots-step),8);
      if(lots<minimum || !OrderCalcProfit(buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,_Symbol,lots,entry,sl,profit) ||
         !MathIsValidNumber(profit) || profit>=0 || -profit+lots*costs>budget)
      { lots=0; reason="NO_TRADE / RISK_EXCEEDED"; return false; }
      loss=-profit+lots*costs;
   }
   return true;
}

bool BrokerSizedVolume(bool buy,double entry,double sl,double budget,double minimum,double maximum,double step,double &lots,double &loss,string &reason)
{
   double freeMargin=AccountInfoDouble(ACCOUNT_MARGIN_FREE),margin=0;
   if(!MathIsValidNumber(freeMargin) || freeMargin<0)
   { lots=0; reason="NO_TRADE / MARGIN_UNAVAILABLE"; return false; }
   if(!BrokerRiskVolume(buy,entry,sl,budget,minimum,maximum,step,lots,loss,reason)) return false;
   ENUM_ORDER_TYPE side=buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   if(!OrderCalcMargin(side,_Symbol,lots,entry,margin) || !MathIsValidNumber(margin) || margin<0)
   { lots=0; reason="NO_TRADE / MARGIN_UNAVAILABLE"; return false; }
   if(margin>freeMargin)
   {
      double reviewedLots=lots;
      lots=NormalizeDouble(MathFloor(lots*freeMargin/margin/step)*step,8);
      double nextLots=NormalizeDouble(lots+step,8),nextMargin=0;
      if(nextLots<=reviewedLots && OrderCalcMargin(side,_Symbol,nextLots,entry,nextMargin) &&
         MathIsValidNumber(nextMargin) && nextMargin>=0 && nextMargin<=freeMargin) lots=nextLots;
      if(lots<minimum)
      { lots=0; reason="NO_TRADE / INSUFFICIENT_MARGIN"; return false; }
      double marginCap=lots;
      if(!BrokerRiskVolume(buy,entry,sl,budget,minimum,marginCap,step,lots,loss,reason)) return false;
      if(!OrderCalcMargin(side,_Symbol,lots,entry,margin) || !MathIsValidNumber(margin) || margin<0 || margin>freeMargin)
      { lots=0; reason="NO_TRADE / INSUFFICIENT_MARGIN"; return false; }
   }
   return true; // OrderCheck still performs the final account-wide broker preflight.
}
