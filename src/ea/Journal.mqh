input string InpSetupType="Unclassified";
input int InpConfidence=0; // 0 unknown; 1-5 trader supplied.
input bool InpFollowedPlan=true;
string StateKey(long id,string field)
{
   uint hash=2166136261; string server=AccountInfoString(ACCOUNT_SERVER);
   for(int i=0;i<StringLen(server);i++) hash=(hash^(uint)StringGetCharacter(server,i))*16777619;
   return "AG4."+IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))+"."+IntegerToString(hash)+"."+IntegerToString(id)+"."+field;
}
double State(long id,string field) { string key=StateKey(id,field); return GlobalVariableCheck(key) ? GlobalVariableGet(key) : 0; }
void SaveState(long id,string field,double value) { GlobalVariableSet(StateKey(id,field),value); }
string PlanFile(long id) { return StateKey(id,"plan")+".csv"; }

bool LoadPlan(long id)
{
   int f=FileOpen(PlanFile(id),FILE_READ|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,',',CP_UTF8);
   if(f==INVALID_HANDLE) return false;
   // Immutable record, schema is documented and mirrored by journal.py.
   int schema=(int)StringToInteger(FileReadString(f));
   long recordedId=StringToInteger(FileReadString(f));
   string recordedSymbol=FileReadString(f);
   datetime opened=(datetime)StringToInteger(FileReadString(f));
   for(int i=0;i<4;i++) FileReadString(f);
   double entry=StringToDouble(FileReadString(f)), sl=StringToDouble(FileReadString(f));
   FileReadString(f); double risk=StringToDouble(FileReadString(f)), distance=StringToDouble(FileReadString(f));
   double volume=StringToDouble(FileReadString(f)), spread=StringToDouble(FileReadString(f)), commission=StringToDouble(FileReadString(f));
   FileReadString(f); // Historical exit-mode column: journal compatibility only.
   long login=StringToInteger(FileReadString(f));
   string server=FileReadString(f); FileClose(f);
   // Never adopt an unscoped legacy journal as live stop authority. The opening
   // broker order remains the recovery source for positions without this record.
   if(login!=AccountInfoInteger(ACCOUNT_LOGIN) || server!=AccountInfoString(ACCOUNT_SERVER) ||
      PositionGetInteger(POSITION_IDENTIFIER)!=id || recordedSymbol!=PositionGetString(POSITION_SYMBOL) ||
      opened!=(datetime)PositionGetInteger(POSITION_TIME) || entry!=PositionGetDouble(POSITION_PRICE_OPEN)) return false;
   if(schema!=4 || recordedId!=id || recordedSymbol=="" || !MathIsValidNumber(entry) ||
      !MathIsValidNumber(sl) || !MathIsValidNumber(risk) || !MathIsValidNumber(distance) ||
      !MathIsValidNumber(volume) || !MathIsValidNumber(spread) || !MathIsValidNumber(commission) ||
      entry<=0 || sl<=0 || distance<=0 || risk<=0 || volume<=0 || spread<0 || commission< -1) return false;
   SaveState(id,"entry",entry); SaveState(id,"sl",sl); SaveState(id,"risk",risk);
   SaveState(id,"distance",distance); SaveState(id,"volume",volume); SaveState(id,"spread",spread);
   SaveState(id,"commission",commission); GlobalVariablesFlush(); return true;
}

void RecordPlan(ulong ticket,double plannedSL,double plannedTP,bool atEntry)
{
   if(!PositionSelectByTicket(ticket) || !MathIsValidNumber(plannedSL) || plannedSL<=0 ||
      !MathIsValidNumber(plannedTP) || plannedTP<=0) return;
   long id=PositionGetInteger(POSITION_IDENTIFIER);
   if(LoadPlan(id)) return;
   bool buy=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY;
   double entry=PositionGetDouble(POSITION_PRICE_OPEN), volume=PositionGetDouble(POSITION_VOLUME);
   double distance=buy ? entry-plannedSL : plannedSL-entry;
   if(distance<=0) return;
   string symbol=PositionGetString(POSITION_SYMBOL); double loss;
   string commissionBasis; double commission=CommissionPerLot(symbol,commissionBasis);
   if(!OrderCalcProfit(buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,symbol,volume,entry,plannedSL,loss) ||
      !MathIsValidNumber(loss) || loss>=0) return;
   MqlTick tick; if(!SymbolInfoTick(symbol,tick)) return;
   // Unknown costs must not defer immutable fill context until a partial close.
   // Preserve -1 as unknown commission; never imply that it is known to be zero.
   double risk=MathAbs(loss)+(commission>=0 ? volume*commission : 0);
   int f=FileOpen(PlanFile(id),FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,',',CP_UTF8);
   if(f==INVALID_HANDLE) { WaitFor("Cannot persist original plan for the trade journal"); return; }
   FileWrite(f,4,id,symbol,(long)PositionGetInteger(POSITION_TIME),InpSetupType,InpConfidence,
      InpFollowedPlan ? 1 : 0,(atEntry ? "entry fill; rules="+AUTOGUARD_RULES_VERSION : "first observed protection; observed_rules="+AUTOGUARD_RULES_VERSION)+(commission<0 ? "; commission unknown; price risk only" : ""),DoubleToString(entry,16),DoubleToString(plannedSL,16),plannedTP,
      risk,distance,volume,tick.ask-tick.bid,commission,2,AccountInfoInteger(ACCOUNT_LOGIN),AccountInfoString(ACCOUNT_SERVER));
   FileFlush(f); FileClose(f);
   LoadPlan(id);
}

void TrackExcursion(ulong ticket)
{
   if(!PositionSelectByTicket(ticket)) return;
   long id=PositionGetInteger(POSITION_IDENTIFIER); if(!LoadPlan(id)) return;
   bool buy=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY;
   string symbol=PositionGetString(POSITION_SYMBOL); MqlTick tick;
   if(!SymbolInfoTick(symbol,tick)) return;
   double price=buy ? tick.bid : tick.ask, entry=State(id,"entry"), d=(buy ? 1 : -1)*(price-entry);
   SaveState(id,"mae",MathMax(State(id,"mae"),-d)); SaveState(id,"mfe",MathMax(State(id,"mfe"),d));
   double adverse,favourable,volume=State(id,"volume");
   if(!OrderCalcProfit(buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,symbol,volume,entry,entry+(buy ? -1 : 1)*State(id,"mae"),adverse)) return;
   if(!OrderCalcProfit(buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,symbol,volume,entry,entry+(buy ? 1 : -1)*State(id,"mfe"),favourable)) return;
   int f=FileOpen(StateKey(id,"excursion")+".csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_SHARE_READ,',',CP_UTF8);
   if(f==INVALID_HANDLE) return;
   double risk=State(id,"risk");
   FileWrite(f,State(id,"mae"),State(id,"mfe"),MathAbs(adverse),favourable,
      MathAbs(adverse)/risk,favourable/risk,"sampled live ticks; gaps/restarts unobserved",State(id,"partial"));
   FileClose(f);
}
