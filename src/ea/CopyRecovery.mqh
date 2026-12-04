// Durable account/group/request association. Written under the entry mutex BEFORE
// sending. A claimed command is never resubmitted, even if the broker times out.
bool CopyBindRequest(string token,bool buy,double sl)
{
   if(copySendingGroup=="") return true;
   if(!CopyContractValid(copySendingGroup) || CopyRead(copySendingGroup+".halt")!="" ||
      CopyRead(copySendingGroup+".members")!=CopySelection() || !CopyPreviousFilled(copySendingGroup)) return false;
   if(copyId==copySendingSource && !CopyAllFresh(copySendingGroup,CopySelection())) return false;
   if(copyId!=copySendingSource && !CopyFresh(copySendingGroup,copyId)) return false;
   if(copySendingDeadline<TimeGMT() || copyLogin!=IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) ||
      copyServer!=AccountInfoString(ACCOUNT_SERVER)) return false;
   string name=copyId+"-"+copySendingGroup+".entry";
   if(FileIsExist(CopyPath(name),FILE_COMMON)) return false;
   if(!CopyOutcome(copySendingGroup,"submitted","Durable request intent; broker evidence pending")) return false;
   return CopyWrite(name,"1|"+copyLogin+"|"+copyServer+"|"+token+"|"+_Symbol+"|"+(buy ? "1" : "0")+"|"+
      CopyNumber(sl)+"|"+IntegerToString((long)copySendingDeadline)+"|"+copySendingSource+"|0|0|"+IntegerToString((long)TimeTradeServer()));
}
void CopyRecordRequestResult(string token,uint code,ulong order)
{
   if(copySendingGroup=="") return;
   string name=copyId+"-"+copySendingGroup+".entry",v[];
   if(StringSplit(CopyRead(name),'|',v)!=12 || v[3]!=token) return;
   string value=""; for(int i=0;i<9;i++) value+=v[i]+"|";
   if(!CopyWrite(name,value+IntegerToString((long)order)+"|"+IntegerToString((long)code)+"|"+v[11]))
      copyMessage="Copy result storage unavailable; recovering by durable broker request token. Do not resend.";
   if(EntryDefinitelyRejected(code)) CopyOutcome(copySendingGroup,"rejected","Broker rejected request");
   else if(code!=TRADE_RETCODE_DONE && code!=TRADE_RETCODE_DONE_PARTIAL)
      CopyOutcome(copySendingGroup,"uncertain","Broker result uncertain; no resend; reconcile history");
}
bool CopyStoreRecoveredLink(string group,long pid,double initial,double target)
{
   int index=-1;
   for(int i=0;i<ArraySize(copyLinks);i++) if(copyLinks[i].group==group) index=i;
   if(index>=0)
   {
      // Never reset a link's consumed action or observed volume on retry/restart.
      if(copyLinks[index].pid!=pid || MathAbs(copyLinks[index].initial-initial)>1e-8) return false;
   }
   else
   {
      index=ArraySize(copyLinks); ArrayResize(copyLinks,index+1);
      copyLinks[index].group=group; copyLinks[index].pid=pid; copyLinks[index].initial=initial;
      copyLinks[index].lastVolume=initial; copyLinks[index].lastTP=target; copyLinks[index].seen="";
   }
   CopySaveLink(index);
   CopyLink x=copyLinks[index];
   return CopyRead(copyId+"-"+group+".link")==IntegerToString(x.pid)+","+CopyNumber(x.initial)+","+
      CopyNumber(x.lastVolume)+","+CopyNumber(x.lastTP)+","+x.seen;
}
bool CopyRecoverRequest(string name,string group)
{
   string v[];
   if(StringSplit(CopyRead(name),'|',v)!=12 || v[0]!="1" || v[1]!=copyLogin || v[2]!=copyServer ||
      StringFind(v[3],"AG")!=0 || v[4]=="" || (v[5]!="0" && v[5]!="1") ||
      !MathIsValidNumber(StringToDouble(v[6])) || StringToDouble(v[6])<=0 ||
      StringToInteger(v[7])<=0 || StringToInteger(v[11])<=0 || v[8]!=StringSubstr(group,0,24)) return false;
   ulong known=(ulong)StringToInteger(v[9]);
   if(known==0 && EntryDefinitelyRejected((uint)StringToInteger(v[10]))) return CopyOutcome(group,"rejected","Broker rejection confirmed");
   int active=OrdersTotal();
   for(int i=0;i<active;i++)
   {
      ResetLastError(); ulong order=OrderGetTicket(i); string comment=OrderGetString(ORDER_COMMENT);
      if(order==0 || GetLastError()!=0 || (known>0 && order==known) || comment==v[3]) return false;
   }
   if(active!=OrdersTotal() || !HistorySelect(0,(datetime)(QuoteClock()+86400))) return false;
   ulong resolved=0; int count=HistoryOrdersTotal();
   for(int i=0;i<count;i++)
   {
      ResetLastError(); ulong order=HistoryOrderGetTicket(i); string comment=HistoryOrderGetString(order,ORDER_COMMENT);
      if(order==0 || GetLastError()!=0) return false;
      if(!((known>0 && order==known) || comment==v[3])) continue;
      if((resolved>0 && resolved!=order) || HistoryOrderGetString(order,ORDER_SYMBOL)!=v[4] ||
         HistoryOrderGetInteger(order,ORDER_TYPE)!=(v[5]=="1" ? ORDER_TYPE_BUY : ORDER_TYPE_SELL) ||
         HistoryOrderGetInteger(order,ORDER_TIME_SETUP)<StringToInteger(v[11])-60 || GetLastError()!=0) return false;
      resolved=order;
   }
   if(count!=HistoryOrdersTotal() || resolved==0) return false;
   ResetLastError();
   long state=HistoryOrderGetInteger(resolved,ORDER_STATE),pid=HistoryOrderGetInteger(resolved,ORDER_POSITION_ID);
   double requested=HistoryOrderGetDouble(resolved,ORDER_VOLUME_INITIAL),remaining=HistoryOrderGetDouble(resolved,ORDER_VOLUME_CURRENT);
   double target=HistoryOrderGetDouble(resolved,ORDER_TP);
   if(GetLastError()!=0 || !MathIsValidNumber(requested) || !MathIsValidNumber(remaining) || requested<=0 || remaining<0 || remaining>requested ||
      (state!=ORDER_STATE_FILLED && state!=ORDER_STATE_CANCELED && state!=ORDER_STATE_REJECTED && state!=ORDER_STATE_EXPIRED)) return false;
   if(state!=ORDER_STATE_FILLED && remaining==requested) return CopyOutcome(group,"rejected","Final broker order has no fill");
   if(pid<=0 || !MathIsValidNumber(target) || target<=0 || !HistorySelectByPosition(pid)) return false;
   double initial=0,balance=0; bool exited=false; int deals=HistoryDealsTotal();
   for(int i=0;i<deals;i++)
   {
      ResetLastError(); ulong deal=HistoryDealGetTicket(i);
      long type=HistoryDealGetInteger(deal,DEAL_TYPE),entry=HistoryDealGetInteger(deal,DEAL_ENTRY);
      long order=HistoryDealGetInteger(deal,DEAL_ORDER); double lots=HistoryDealGetDouble(deal,DEAL_VOLUME);
      if(deal==0 || GetLastError()!=0) return false;
      if(type!=DEAL_TYPE_BUY && type!=DEAL_TYPE_SELL) continue;
      if(!MathIsValidNumber(lots) || lots<=0) return false;
      if(entry==DEAL_ENTRY_IN)
      {
         // Netting merges, reversals and unrelated entries cannot be adopted.
         if((ulong)order!=resolved || type!=(v[5]=="1" ? DEAL_TYPE_BUY : DEAL_TYPE_SELL)) return false;
         initial+=lots; balance+=lots;
      }
      else if(entry==DEAL_ENTRY_OUT || entry==DEAL_ENTRY_OUT_BY) { balance-=lots; exited=true; }
      else return false;
   }
   if(deals!=HistoryDealsTotal() || initial<=0 || MathAbs(initial-(requested-remaining))>1e-8 || balance< -1e-8) return false;
   ulong ticket=CopyTicket(pid);
   if(ticket==0) { if(!exited || MathAbs(balance)>1e-8) return false; }
   else
   {
      if(PositionGetString(POSITION_SYMBOL)!=v[4] || PositionGetInteger(POSITION_TYPE)!=(v[5]=="1" ? POSITION_TYPE_BUY : POSITION_TYPE_SELL) ||
         MathAbs(PositionGetDouble(POSITION_VOLUME)-balance)>1e-8) return false;
      if(!CommitStop(ticket,StringToDouble(v[6])))
      {
         if(CopyManagementAllowed() && (!InpCurrentSymbolOnly || v[4]==_Symbol) &&
            (InpMagicNumber==0 || PositionGetInteger(POSITION_MAGIC)==InpMagicNumber))
            ForceCloseUnprotected(ticket,"Cannot recover copied user SL");
         return false;
      }
   }
   if(!CopyStoreRecoveredLink(group,pid,initial,target)) return false;
   if(!CopyOutcome(group,"filled","Broker order and lifecycle verified; protection link saved")) return false;
   if(v[8]!=copyId) { copyMessage="Copied fill recovered and linked; no order resubmitted"; return true; }
   // A delayed source may synchronize its closure, but never authorize fresh
   // follower entries after expiry or after ANY intervening exit.
   datetime deadline=(datetime)StringToInteger(v[7]);
   if(ticket==0 || exited || deadline<TimeGMT() || CopyRead(group+".members")!=CopySelection())
   { copyMessage="Source link recovered; follower entry skipped (expired, reduced, closed or membership changed)"; return true; }
   string commit=CopyRead(group+".commit");
   if(commit!="") return StringToInteger(commit)==(long)deadline;
   if(!CopyAllFresh(group,CopySelection())) { CopyWrite(group+".halt","Fresh group readiness lost after source fill; further entries stopped"); return true; }
   // Current authoritative protection must be confirmed before fan-out.
   if(!CopyManagementAllowed() || !EnforceCommittedStop(ticket) || !PositionSelectByTicket(ticket) ||
      MathAbs(PositionGetDouble(POSITION_VOLUME)-initial)>1e-8) return false;
   if(!CopyWrite(group+".commit",IntegerToString((long)deadline))) return false;
   copyMessage="Source fill recovered; original acknowledgement deadline retained"; return true;
}
void CopyRecoverEntries()
{
   // Account mutex also excludes a request that is still being sent elsewhere.
   string reason="";
   if(!AcquireEntryFileLock(reason)) { copyMessage=reason; return; }
   double lease=0;
   if(!AcquireProtectionLease(lease)) { ReleaseEntryFileLock(); return; }
   CopyLoadLinks();
   string name; long search=FileFindFirst(CopyPath(copyId+"-*.entry"),name,FILE_COMMON);
   if(search!=INVALID_HANDLE)
   {
      do {
         if(FileIsExist(CopyPath(name+".resolved"),FILE_COMMON)) continue;
         string group=StringSubstr(name,25,StringLen(name)-31);
         if(StringLen(group)<25) continue;
         if(CopyRecoverRequest(name,group)) CopyWrite(name+".resolved","RESOLVED");
         else
         {
            string pending[];
            if(StringSplit(CopyRead(name),'|',pending)==12 && StringToInteger(pending[7])<TimeGMT())
               CopyOutcome(group,"uncertain","Request deadline passed without conclusive broker evidence; no resend");
            copyMessage="Copy request reconciliation pending; no order will be resubmitted";
         }
      } while(FileFindNext(search,name)); FileFindClose(search);
   }
   ReleaseEntryFileLock();
   ReleaseProtectionLease(lease);
}
