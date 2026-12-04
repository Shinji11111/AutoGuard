// Shared account mutex and durable intent survive chart/terminal restarts.
int entryFileLock=INVALID_HANDLE;
string entryRequestToken="";
string EntryFile(string suffix) { return "AutoGuardEntry\\"+StateKey(0,"request")+suffix; }

bool AcquireEntryFileLock(string &reason)
{
   FolderCreate("AutoGuardEntry",FILE_COMMON);
   entryFileLock=FileOpen(EntryFile(".lock"),FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON);
   if(entryFileLock!=INVALID_HANDLE) return true;
   reason="Entry waiting: another terminal is submitting, or account lock storage is unavailable";
   return false;
}
void ReleaseEntryFileLock()
{
   if(entryFileLock!=INVALID_HANDLE) FileClose(entryFileLock);
   entryFileLock=INVALID_HANDLE;
}
string ReadEntryIntent()
{
   int f=FileOpen(EntryFile(".pending"),FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f==INVALID_HANDLE) return "";
   string value=FileReadString(f); FileClose(f); return value;
}
bool WriteEntryIntent(string value)
{
   string temp=EntryFile(".tmp");
   int f=FileOpen(temp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f==INVALID_HANDLE) return false;
   bool ok=FileWriteString(f,value)>0; FileFlush(f); FileClose(f);
   return ok && FileMove(temp,FILE_COMMON,EntryFile(".pending"),FILE_COMMON|FILE_REWRITE) && ReadEntryIntent()==value;
}
bool ClearEntryIntent()
{
   return FileDelete(EntryFile(".pending"),FILE_COMMON);
}
bool BeginEntryIntent(double sl,string &reason)
{
   if(entryFileLock==INVALID_HANDLE || FileIsExist(EntryFile(".pending"),FILE_COMMON))
   { reason="Entry waiting: previous request has not been reconciled"; return false; }
   entryRequestToken="AG"+IntegerToString((long)TimeGMT())+"-"+IntegerToString((long)(GetMicrosecondCount()%1000000000))+"-"+IntegerToString(ChartID()%1000000);
   string value="1|"+IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))+"|"+AccountInfoString(ACCOUNT_SERVER)+"|"+
      entryRequestToken+"|"+_Symbol+"|"+IntegerToString((long)TimeTradeServer())+"|"+DoubleToString(sl,16)+"|0|0";
   if(WriteEntryIntent(value)) return true;
   reason="Entry blocked: cannot persist order intent; no order sent"; return false;
}
bool EntryDefinitelyRejected(uint code)
{
   // Only explicit pre-execution rejections release an intent without broker history.
   return code==TRADE_RETCODE_REQUOTE || code==TRADE_RETCODE_REJECT || code==TRADE_RETCODE_CANCEL ||
      code==TRADE_RETCODE_INVALID || code==TRADE_RETCODE_INVALID_VOLUME || code==TRADE_RETCODE_INVALID_PRICE ||
      code==TRADE_RETCODE_INVALID_STOPS || code==TRADE_RETCODE_TRADE_DISABLED || code==TRADE_RETCODE_MARKET_CLOSED ||
      code==TRADE_RETCODE_NO_MONEY || code==TRADE_RETCODE_PRICE_CHANGED || code==TRADE_RETCODE_PRICE_OFF ||
      code==TRADE_RETCODE_INVALID_EXPIRATION || code==TRADE_RETCODE_TOO_MANY_REQUESTS ||
      code==TRADE_RETCODE_SERVER_DISABLES_AT || code==TRADE_RETCODE_CLIENT_DISABLES_AT ||
      code==TRADE_RETCODE_INVALID_FILL || code==TRADE_RETCODE_ONLY_REAL || code==TRADE_RETCODE_LIMIT_ORDERS ||
      code==TRADE_RETCODE_LIMIT_VOLUME || code==TRADE_RETCODE_INVALID_ORDER ||
      code==TRADE_RETCODE_LIMIT_POSITIONS || code==TRADE_RETCODE_LONG_ONLY || code==TRADE_RETCODE_SHORT_ONLY ||
      code==TRADE_RETCODE_CLOSE_ONLY || code==TRADE_RETCODE_HEDGE_PROHIBITED;
}
void RecordEntryResult(uint code,ulong order)
{
   string parts[]; string old=ReadEntryIntent();
   if(StringSplit(old,'|',parts)!=9 || parts[3]!=entryRequestToken) return;
   string value="";
   for(int i=0;i<7;i++) value+=parts[i]+"|";
   // Failure retains the original token, which can still resolve through history.
   WriteEntryIntent(value+IntegerToString((long)order)+"|"+IntegerToString((long)code));
   if(order==0 && EntryDefinitelyRejected(code)) ClearEntryIntent();
}
bool ReconcileEntryIntent(string &reason)
{
   if(!FileIsExist(EntryFile(".pending"),FILE_COMMON)) return true;
   reason="Entry waiting: previous order result unresolved; checking broker history. Do not resend.";
   string parts[];
   if(StringSplit(ReadEntryIntent(),'|',parts)!=9 || parts[0]!="1" ||
      parts[1]!=IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) || parts[2]!=AccountInfoString(ACCOUNT_SERVER) ||
      StringFind(parts[3],"AG")!=0 || parts[4]=="" || StringToInteger(parts[5])<=0 ||
      !MathIsValidNumber(StringToDouble(parts[6])) || StringToDouble(parts[6])<=0)
   { reason="Entry blocked: invalid saved order intent; inspect account request record"; return false; }
   ulong known=(ulong)StringToInteger(parts[7]);
   if(known==0 && EntryDefinitelyRejected((uint)StringToInteger(parts[8])))
   {
      if(ClearEntryIntent()) return true;
      reason="Entry waiting: cannot clear rejected order record"; return false;
   }
   int active=OrdersTotal();
   for(int i=0;i<active;i++)
   {
      ResetLastError(); ulong ticket=OrderGetTicket(i);
      string comment=OrderGetString(ORDER_COMMENT);
      if(ticket==0 || GetLastError()!=0) return false;
      if((known>0 && ticket==known) || comment==parts[3]) return false;
   }
   if(active!=OrdersTotal() || !HistorySelect(0,(datetime)(QuoteClock()+86400))) return false;
   ulong resolved=0; long state=-1;
   int count=HistoryOrdersTotal();
   for(int i=0;i<count;i++)
   {
      ResetLastError(); ulong ticket=HistoryOrderGetTicket(i);
      string comment=HistoryOrderGetString(ticket,ORDER_COMMENT);
      if(ticket==0 || GetLastError()!=0) return false;
      if(!((known>0 && ticket==known) || comment==parts[3])) continue;
      string symbol=HistoryOrderGetString(ticket,ORDER_SYMBOL);
      long type=HistoryOrderGetInteger(ticket,ORDER_TYPE);
      long created=HistoryOrderGetInteger(ticket,ORDER_TIME_SETUP);
      state=HistoryOrderGetInteger(ticket,ORDER_STATE);
      if(GetLastError()!=0 || symbol!=parts[4] || (type!=ORDER_TYPE_BUY && type!=ORDER_TYPE_SELL) ||
         created<StringToInteger(parts[5])-60 || (resolved>0 && resolved!=ticket)) return false;
      resolved=ticket;
   }
   if(count!=HistoryOrdersTotal() || resolved==0) return false;
   if(state!=ORDER_STATE_FILLED && state!=ORDER_STATE_CANCELED && state!=ORDER_STATE_REJECTED && state!=ORDER_STATE_EXPIRED) return false;
   // History visibility alone must not allow a second netting send before the
   // corresponding live position (or its completed closure) is synchronized.
   ResetLastError();
   double initial=HistoryOrderGetDouble(resolved,ORDER_VOLUME_INITIAL),remaining=HistoryOrderGetDouble(resolved,ORDER_VOLUME_CURRENT);
   if(GetLastError()!=0 || !MathIsValidNumber(initial) || !MathIsValidNumber(remaining) ||
      initial<=0 || remaining<0 || remaining>initial) return false;
   if(state==ORDER_STATE_FILLED || remaining<initial)
   {
      ResetLastError(); long pid=HistoryOrderGetInteger(resolved,ORDER_POSITION_ID);
      if(pid<=0 || GetLastError()!=0 || !HistorySelectByPosition(pid)) return false;
      double balance=0; bool opened=false;
      int deals=HistoryDealsTotal();
      for(int i=0;i<deals;i++)
      {
         ResetLastError(); ulong ticket=HistoryDealGetTicket(i);
         long type=HistoryDealGetInteger(ticket,DEAL_TYPE),entry=HistoryDealGetInteger(ticket,DEAL_ENTRY);
         double volume=HistoryDealGetDouble(ticket,DEAL_VOLUME);
         if(ticket==0 || GetLastError()!=0 || !MathIsValidNumber(volume)) return false;
         if(type!=DEAL_TYPE_BUY && type!=DEAL_TYPE_SELL) continue;
         if(volume<=0) return false;
         balance+=(type==DEAL_TYPE_BUY ? volume : -volume);
         if(entry==DEAL_ENTRY_IN) opened=true;
      }
      if(!opened || deals!=HistoryDealsTotal()) return false;
      bool found=false; int positions=PositionsTotal();
      for(int i=0;i<positions;i++)
      {
         ResetLastError(); ulong ticket=PositionGetTicket(i);
         long id=PositionGetInteger(POSITION_IDENTIFIER);
         if(ticket==0 || id<=0 || GetLastError()!=0) return false;
         if(id!=pid) continue;
         if(!CommitStop(ticket,StringToDouble(parts[6])))
         { ForceCloseUnprotected(ticket,"Cannot recover submitted user SL"); return false; }
         found=true;
      }
      if(positions!=PositionsTotal() || (!found && NormalizeDouble(balance,8)!=0)) return false;
   }
   if(!ClearEntryIntent()) { reason="Entry waiting: cannot clear resolved order record"; return false; }
   guardChecked=0;
   return true;
}
bool EntryStateAllowed(string &reason)
{
   bool own=entryFileLock==INVALID_HANDLE;
   if(own && !AcquireEntryFileLock(reason)) return false;
   bool ok=ReconcileEntryIntent(reason);
   if(own) ReleaseEntryFileLock();
   return ok;
}
