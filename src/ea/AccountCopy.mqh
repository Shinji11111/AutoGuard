// Explicit manual fan-out only. Each terminal prepares and guards its own plan.
// Shared files contain execution data locally; they are never sent to research/AI.
string copyId="",copyLogin="",copyServer="",copyGroup="",copyMembers="",copyMessage="";
bool copyBusy=false;
string copyReviewBase="";
string copySendingGroup="",copySendingSource="";
datetime copySendingDeadline=0;
struct CopyLink { string group; long pid; double initial,lastVolume,lastTP; string seen; };
CopyLink copyLinks[];
string CopyPath(string name) { return "AutoGuardCopy\\"+name; }
string CopyNumber(double x) { return DoubleToString(x,16); }
bool CopyWrite(string name,string value)
{
   string path=CopyPath(name),temp=path+"."+copyId+"-"+IntegerToString(ChartID())+".tmp";
   int f=FileOpen(temp,FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f==INVALID_HANDLE) return false;
   bool ok=FileWriteString(f,value)>0; FileFlush(f); FileClose(f);
   return ok && FileMove(temp,FILE_COMMON,path,FILE_COMMON|FILE_REWRITE) && CopyRead(name)==value;
}
string CopyRead(string name)
{
   int f=FileOpen(CopyPath(name),FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ|FILE_SHARE_WRITE,0,CP_UTF8);
   if(f==INVALID_HANDLE) return "";
   string value=""; while(!FileIsEnding(f)) { if(value!="") value+="\n"; value+=FileReadString(f); } FileClose(f); return value;
}
bool CopyClaim(string name)
{
   // Exclusive open protects the durable send claim even across terminal processes.
   int f=FileOpen(CopyPath(name),FILE_READ|FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f==INVALID_HANDLE) return false;
   if(FileSize(f)>0) { FileClose(f); return false; }
   bool ok=FileWriteString(f,"CLAIMED")>0; FileFlush(f); FileClose(f);
   return ok && CopyRead(name)=="CLAIMED";
}
bool CopyIdentity()
{
   int f=FileOpen("AutoGuard-copy-id.txt",FILE_READ|FILE_TXT|FILE_ANSI|FILE_SHARE_READ|FILE_SHARE_WRITE,0,CP_UTF8);
   if(f==INVALID_HANDLE) return false;
   string nextId=FileReadString(f),nextLogin=FileReadString(f),nextServer=FileReadString(f); FileClose(f);
   if(nextId!=copyId || nextLogin!=copyLogin || nextServer!=copyServer)
   {
      // Account switching must never reuse another account's reviews or position links.
      ArrayResize(copyLinks,0); copyGroup=""; copyMembers=""; copyReviewBase=""; copyMessage="";
   }
   copyId=nextId; copyLogin=nextLogin; copyServer=nextServer;
   return StringLen(copyId)==24 && copyLogin==IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) && copyServer==AccountInfoString(ACCOUNT_SERVER);
}
string CopySelection()
{
   if(!CopyIdentity()) return "";
   string rows[]; int n=StringSplit(CopyRead("members.csv"),'\n',rows); string result=""; bool own=false;
   for(int i=0;i<n;i++)
   {
      string v[]; if(StringSplit(rows[i],',',v)!=3) continue;
      if(v[0]==copyId && v[1]==copyLogin && v[2]==copyServer) own=true;
      if(result!="") result+=";"; result+=v[0];
   }
   return own ? result : "";
}
bool CopyMember(string members,string id) { return StringFind(";"+members+";",";"+id+";")>=0; }
void CopySaveLink(int i)
{
   CopyLink x=copyLinks[i];
   if(!CopyWrite(copyId+"-"+x.group+".link",IntegerToString(x.pid)+","+CopyNumber(x.initial)+","+CopyNumber(x.lastVolume)+","+CopyNumber(x.lastTP)+","+x.seen))
      WaitFor("Copy link persistence failed; synchronization unavailable");
}
void CopyLoadLinks()
{
   string name; long search=FileFindFirst(CopyPath(copyId+"-*.link"),name,FILE_COMMON);
   if(search==INVALID_HANDLE) return;
   do {
      string group=StringSubstr(name,25,StringLen(name)-30); int existing=-1;
      for(int i=0;i<ArraySize(copyLinks);i++) if(copyLinks[i].group==group) existing=i;
      string v[];
      if(StringSplit(CopyRead(name),',',v)!=5) continue;
      if(StringToInteger(v[0])<=0 || StringToDouble(v[1])<=0 || !MathIsValidNumber(StringToDouble(v[1])) ||
         StringToDouble(v[2])<0 || !MathIsValidNumber(StringToDouble(v[2])) || StringToDouble(v[3])<=0 || !MathIsValidNumber(StringToDouble(v[3])))
      { if(existing>=0) copyLinks[existing].initial=0; copyMessage="Invalid saved copy link; synchronization blocked for "+group; continue; }
      int i=existing; if(i<0) { i=ArraySize(copyLinks); ArrayResize(copyLinks,i+1); } copyLinks[i].group=group;
      copyLinks[i].pid=StringToInteger(v[0]); copyLinks[i].initial=StringToDouble(v[1]); copyLinks[i].lastVolume=StringToDouble(v[2]); copyLinks[i].lastTP=StringToDouble(v[3]); copyLinks[i].seen=v[4];
   } while(FileFindNext(search,name)); FileFindClose(search);
}
ulong CopyTicket(long pid)
{
   for(int i=0;i<PositionsTotal();i++) { ulong t=PositionGetTicket(i); if(t>0 && PositionGetInteger(POSITION_IDENTIFIER)==pid) return t; } return 0;
}
bool CopyClosed(long pid)
{
   if(!LifecycleAutomationAllowed(pid)) return false;
   // Absence during terminal/account synchronization is not proof of a close.
   if(!HistorySelectByPosition(pid) || HistoryDealsTotal()==0) return false;
   double remaining=0; bool exited=false;
   for(int i=0;i<HistoryDealsTotal();i++)
   {
      ulong deal=HistoryDealGetTicket(i); long type=HistoryDealGetInteger(deal,DEAL_TYPE);
      if(type!=DEAL_TYPE_BUY && type!=DEAL_TYPE_SELL) continue;
      long entry=HistoryDealGetInteger(deal,DEAL_ENTRY);
      double lots=HistoryDealGetDouble(deal,DEAL_VOLUME);
      if(!MathIsValidNumber(lots) || lots<=0) return false;
      if(entry==DEAL_ENTRY_IN) remaining+=lots;
      else if(entry==DEAL_ENTRY_OUT || entry==DEAL_ENTRY_OUT_BY) { remaining-=lots; exited=true; }
      else return false; // Native reversal needs separate reconciliation; never guess.
   }
   return exited && MathAbs(remaining)<1e-8;
}
#include "CopyProtocol.mqh"
#include "CopyRecovery.mqh"
void CopyStartReview()
{
   copyGroup=""; copyMembers=CopySelection();
   if(!confirmValid) return;
   string ids[]; int n=StringSplit(copyMembers,';',ids); if(n<2) return;
   copyGroup=copyId+"-"+IntegerToString((long)TimeGMT())+"-"+IntegerToString((long)GetMicrosecondCount());
   CopyWrite(copyGroup+".members",copyMembers);
   if(!CopyWrite(copyGroup+".contract",AUTOGUARD_PROTOCOL_VERSION+"|"+AUTOGUARD_RULES_VERSION+"|"+CopyAccountSession()+"|"+sidebarSession))
   { confirmValid=false; confirmPlanReason="Cannot persist linked review contract"; return; }
   string value=copyGroup+","+IntegerToString((long)TimeGMT()+60)+","+_Symbol+","+(confirmBuy ? "1" : "0")+","+CopyNumber(confirmSL)+","+CopyNumber(confirmRisk)+","+copyId;
   for(int i=0;i<n;i++) if(ids[i]!=copyId) CopyWrite("prepare-"+ids[i]+"-"+copyId+".csv",value);
   confirmWarning+=" | Linked accounts: "+IntegerToString(n)+". One acknowledgement covers this selected group; each sizes its own balance risk, checks limits and uses fresh 2R. TP edits and proportional closes synchronize. Check Accounts for individual results.";
   copyReviewBase=confirmWarning;
}
string CopyAccountLabel(string id)
{
   string rows[]; int count=StringSplit(CopyRead("members.csv"),'\n',rows);
   for(int i=0;i<count;i++)
   {
      string member[];
      if(StringSplit(rows[i],',',member)==3 && member[0]==id) return member[1]+" @ "+member[2];
   }
   return id;
}
void CopyRefreshReview()
{
   if(!confirmPending || copyGroup=="") return;
   string ids[]; int n=StringSplit(copyMembers,';',ids); string summary="";
   for(int i=0;i<n;i++) if(ids[i]!=copyId)
   {
      string label=CopyAccountLabel(ids[i]);
      string v[]; string reply=CopyRead(copyGroup+"-"+ids[i]+".review");
      summary+=" | "+label+": "+(StringSplit(reply,',',v)>=3 ? v[0]+" "+v[2]+" lots" : "preparing");
   }
   string warning=copyReviewBase+summary;
   if(confirmWarning!=warning) { confirmWarning=warning; sidebarReviewKey=""; }
}
bool CopyReviewReady(string &reason)
{
   if(copyGroup=="") return true;
   if(CopySelection()!=copyMembers) { reason="Copy selection changed. Review and acknowledge again."; return false; }
   string ids[]; int n=StringSplit(copyMembers,';',ids);
   for(int i=0;i<n;i++) if(ids[i]!=copyId)
   {
      string reply=CopyRead(copyGroup+"-"+ids[i]+".review");
      string v[]; if(StringSplit(reply,',',v)!=7 || v[0]!="READY" || StringToInteger(v[1])<TimeGMT() ||
         !MathIsValidNumber(StringToDouble(v[2])) || StringToDouble(v[2])<=0 || v[3]!=_Symbol ||
         v[4]!=(confirmBuy ? "1" : "0") || StringToDouble(v[5])!=confirmSL || StringToDouble(v[6])!=confirmRisk)
      {
         string status=CopyRead(ids[i]+".status");
         reason="Linked account "+CopyAccountLabel(ids[i])+": "+
            (reply=="" ? "waiting for its MT5 / AutoGuard review" : "review blocked, expired or changed")+
            ". Reconnect this account in Accounts and check broker login, matching symbol and EA permissions"+
            (reply!="" && StringFind(status,"BLOCKED|")==0 ? ". "+status : "")+
            ". Copy ON requires every selected account ready. No group entry submitted; draft retained.";
         return false;
      }
   }
   if(!CopyAllFresh(copyGroup,copyMembers)) { reason="Linked preflight waiting: every account needs fresh matching rules/session readiness. No group order sent."; return false; }
   return true;
}
void CopyExecuteConfirmed(bool buy,double lots,double sl,double tp,string warning)
{
   string reason="";
   if(!CopyReviewReady(reason)) { panelMessage=reason; UpdatePanel(); return; }
   if(copyGroup!="" && !CopyClaim(copyGroup+"-"+copyId+".claimed"))
   { panelMessage="Copy group already submitted or claim unavailable; do not resend"; UpdatePanel(); return; }
   copySendingGroup=copyGroup; copySendingSource=copyId;
   copySendingDeadline=(datetime)MathMin((long)TimeGMT()+15,(long)TimeGMT()+MathMax(0,(long)confirmExpires-(long)TimeLocal()));
   ExecuteConfirmedEntry(buy,lots,sl,tp,warning);
   if(copyGroup!="" && !FileIsExist(CopyPath(copyId+"-"+copyGroup+".entry"),FILE_COMMON))
      CopyOutcome(copyGroup,"rejected",panelMessage);
   copySendingGroup=""; copySendingSource=""; copySendingDeadline=0;
   CopyRecoverEntries();
   copyGroup="";
}
void CopyPrepareCommands()
{
   string name; long search=FileFindFirst(CopyPath("prepare-"+copyId+"-*.csv"),name,FILE_COMMON);
   if(search==INVALID_HANDLE) return;
   do {
      string v[]; if(StringSplit(CopyRead(name),',',v)!=7 || (v[3]!="0" && v[3]!="1") ||
         !MathIsValidNumber(StringToDouble(v[4])) || StringToDouble(v[4])<=0 ||
         !MathIsValidNumber(StringToDouble(v[5])) || StringToDouble(v[5])<=0 || StringToDouble(v[5])>1) continue;
      string group=v[0],review=group+"-"+copyId+".review";
      datetime expires=(datetime)StringToInteger(v[1]);
      // READY is the reviewed volume cap. Never silently replace it after
      // acknowledgement. BLOCKED can recover until this draft is committed.
      if(expires<TimeGMT() || !CopyContractValid(group) ||
         FileIsExist(CopyPath(group+".commit"),FILE_COMMON) || FileIsExist(CopyPath(group+"-"+copyId+".claimed"),FILE_COMMON)) continue;
      if(!CopyMember(CopySelection(),v[6]) || !CopyMember(CopyRead(group+".members"),copyId) || CopyRead(group+".members")!=CopySelection()) continue;
      // A terminal may have several charts. Only the matching one may prepare/send.
      if(v[2]!=_Symbol) { copyMessage="Open matching chart symbol "+v[2]+" to prepare copy"; continue; }
      string owner[];
      if(StringSplit(CopyRead(group+"-"+copyId+".preflight"),'|',owner)==4 && owner[2]!=sidebarSession && CopyChartFresh(copyId,owner[1],owner[2])) continue;
      double oldBuy=manualBuySL,oldSell=manualSellSL,oldRisk=manualRiskPercent;
      bool buy=v[3]=="1"; double stop=StringToDouble(v[4]); manualRiskPercent=StringToDouble(v[5]);
      if(buy) manualBuySL=stop; else manualSellSL=stop;
      double lots,sl,tp,risk; string reason; guardChecked=0;
      bool ready=Readiness(buy,lots,sl,tp,risk,reason);
      manualBuySL=oldBuy; manualSellSL=oldSell; manualRiskPercent=oldRisk;
      string capName=group+"-"+copyId+".cap";
      double cap=StringToDouble(CopyRead(capName));
      if(cap>0) lots=MathMin(lots,cap);
      if(ready && !CopyWrite(capName,CopyNumber(lots))) ready=false;
      CopyWrite(review,(ready ? "READY" : "BLOCKED")+","+v[1]+","+CopyNumber(lots)+","+v[2]+","+v[3]+","+v[4]+","+v[5]);
      CopyWrite(group+"-"+copyId+".preflight",(ready ? "READY" : "BLOCKED")+"|"+CopyAccountSession()+"|"+sidebarSession+"|"+IntegerToString((long)TimeGMT()));
      CopyOutcome(group,"prepared",ready ? "Fresh local checks; reviewed cap retained" : reason);
      copyMessage=ready ? "Reviewed "+_Symbol+" "+CopyNumber(lots)+" lots; waiting for group acknowledgement" : reason;
   } while(FileFindNext(search,name)); FileFindClose(search);
}
void CopyCommitCommands()
{
   string name; long search=FileFindFirst(CopyPath("*-"+copyId+".review"),name,FILE_COMMON);
   if(search==INVALID_HANDLE) return;
   do {
      string v[]; if(StringSplit(CopyRead(name),',',v)!=7 || v[0]!="READY" || v[3]!=_Symbol ||
         (v[4]!="0" && v[4]!="1") || !MathIsValidNumber(StringToDouble(v[2])) || StringToDouble(v[2])<=0 ||
         !MathIsValidNumber(StringToDouble(v[5])) || StringToDouble(v[5])<=0 ||
         !MathIsValidNumber(StringToDouble(v[6])) || StringToDouble(v[6])<=0 || StringToDouble(v[6])>1) continue;
      string group=StringSubstr(name,0,StringLen(name)-32),claim=group+"-"+copyId+".claimed";
      datetime expires=(datetime)StringToInteger(CopyRead(group+".commit"));
      if(expires==0 || FileIsExist(CopyPath(claim),FILE_COMMON)) continue;
      if(expires<TimeGMT() || StringToInteger(v[1])<TimeGMT() || CopyRead(group+".members")!=CopySelection() || !CopyContractValid(group)) { copyMessage="Group entry expired, session/version or membership changed; skipped"; CopyOutcome(group,"expired",copyMessage); CopyWrite(claim,copyMessage); continue; }
      if(CopyRead(group+".halt")!="") { CopyOutcome(group,"rejected","Group halted; filled positions keep protection"); CopyWrite(claim,"Group halted"); continue; }
      string prepared[];
      if(StringSplit(CopyRead(group+"-"+copyId+".preflight"),'|',prepared)!=4 || prepared[1]!=CopyAccountSession() || prepared[2]!=sidebarSession) continue;
      if(!CopyPreviousFilled(group)) continue;
      // Claim durably before sending: timeout/restart can never duplicate an uncertain order.
      if(!CopyClaim(claim)) continue;
      copySendingGroup=group; copySendingSource=StringSubstr(group,0,24); copySendingDeadline=expires;
      double oldRisk=manualRiskPercent; manualRiskPercent=StringToDouble(v[6]);
      ExecuteConfirmedEntry(v[4]=="1",StringToDouble(v[2]),StringToDouble(v[5]),0,"Shared manual acknowledgement");
      if(!FileIsExist(CopyPath(copyId+"-"+group+".entry"),FILE_COMMON)) CopyOutcome(group,"rejected",panelMessage);
      manualRiskPercent=oldRisk; copyMessage=panelMessage;
      copySendingGroup=""; copySendingSource=""; copySendingDeadline=0;
      CopyWrite(claim,copyMessage);
   } while(FileFindNext(search,name)); FileFindClose(search);
   CopyRecoverEntries();
}
bool CopyManagementAllowed()
{
   return (!InpDemoOnly || AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO) && TerminalInfoInteger(TERMINAL_CONNECTED) && TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) && MQLInfoInteger(MQL_TRADE_ALLOWED) && AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) && AccountInfoInteger(ACCOUNT_TRADE_EXPERT);
}
bool CopyReduction(string group,string member,double &fraction)
{
   string name=group+"-"+member+".reduction";
   fraction=1;
   if(!FileIsExist(CopyPath(name),FILE_COMMON)) return true;
   string text=CopyRead(name);
   double value=StringToDouble(text);
   // Our canonical encoding also rejects an empty/partial/non-numeric record.
   if(!MathIsValidNumber(value) || value<0 || value>1 || text!=CopyNumber(value)) return false;
   fraction=value; return true;
}
bool CopyGroupReduction(string group,string members,double &fraction)
{
   fraction=1;
   string selected=CopySelection(),ids[];
   int n=StringSplit(members,';',ids);
   for(int j=0;j<n;j++)
   {
      if(!CopyMember(selected,ids[j])) continue;
      double requested=1;
      if(!CopyReduction(group,ids[j],requested)) return false;
      fraction=MathMin(fraction,requested);
   }
   return true;
}
void CopySynchronizeLocked()
{
   if(!CopyManagementAllowed()) return;
   CopyLoadLinks();
   for(int i=0;i<ArraySize(copyLinks);i++)
   {
      CopyLink x=copyLinks[i]; if(x.initial<=0 || !MathIsValidNumber(x.initial)) continue;
      string members=CopyRead(x.group+".members");
      if(!CopyMember(CopySelection(),copyId)) continue;
      ulong t=CopyTicket(x.pid);
      if(t==0 && !CopyClosed(x.pid)) { copyMessage="Waiting for broker history to confirm linked position closure"; continue; }
      if(t>0 && !PositionAutomationAllowed(t)) continue;
      double volume=t>0 ? PositionGetDouble(POSITION_VOLUME) : 0,tp=t>0 ? PositionGetDouble(POSITION_TP) : x.lastTP;
      if(t>0 && ((InpCurrentSymbolOnly && PositionGetString(POSITION_SYMBOL)!=_Symbol) || (InpMagicNumber!=0 && PositionGetInteger(POSITION_MAGIC)!=InpMagicNumber))) continue;
      // Persist independently observed local reductions BEFORE consuming a TP
      // message. Each account owns its record; another writer cannot erase a
      // close, and a restart can retry it even after lastVolume has been saved.
      if(volume<x.lastVolume)
      {
         double previous=1;
         if(!CopyReduction(x.group,copyId,previous) ||
            !CopyWrite(x.group+"-"+copyId+".reduction",CopyNumber(MathMin(previous,MathMin(1.0,volume/x.initial)))))
         { copyMessage="Cannot persist local linked close; synchronization retry pending"; continue; }
      }
      double reduction=1;
      if(!CopyGroupReduction(x.group,members,reduction))
      { copyMessage="Invalid linked reduction record; synchronization retry pending"; continue; }
      string actionFile=x.group+".action",v[]; string action=CopyRead(actionFile);
      bool incoming=StringSplit(action,',',v)==5 && v[0]!=x.seen && v[1]!=copyId && CopyMember(CopySelection(),v[1]) && CopyMember(members,v[1]);
      if(incoming || (t>0 && reduction<volume/x.initial-1e-10))
      {
         double newTP=incoming ? StringToDouble(v[2]) : tp;
         double fraction=incoming ? StringToDouble(v[3]) : 1;
         bool actionValid=true;
         if(!MathIsValidNumber(fraction) || fraction<0 || fraction>1 || (incoming && v[3]!=CopyNumber(fraction)))
         {
            actionValid=false; fraction=1; // Durable reductions remain independent.
         }
         fraction=MathMin(fraction,reduction);
         bool targetOK=MathIsValidNumber(newTP) && newTP>0 && actionValid;
         bool ok=true; string errDetail="";
         if(t>0)
         {
            string symbol=PositionGetString(POSITION_SYMBOL); bool buy=PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY;
            trade.SetTypeFillingBySymbol(symbol);
            double stop=LockedStop(x.pid);
            if(fraction==0) ok=trade.PositionClose(t) && (trade.ResultRetcode()==TRADE_RETCODE_DONE || trade.ResultRetcode()==TRADE_RETCODE_DONE_PARTIAL);
            else
            {
               if(targetOK && newTP!=tp)
               {
                  // Recover broker-accepted pending promotions before a target
                  // update can reset intents or send an older authoritative SL.
                  targetOK=EnforceCommittedStop(t) && PositionSelectByTicket(t);
                  if(targetOK)
                  {
                     stop=LockedStop(x.pid);
                     targetOK=stop>0 && PositionTargetAllowed(t,newTP) && ValidLevels(symbol,buy,stop,newTP) &&
                        Modify(t,stop,newTP) && PositionSelectByTicket(t) && PositionGetDouble(POSITION_TP)==newTP &&
                        RememberAcceptedTarget(t,newTP);
                  }
               }
               // Target rejection cannot veto an independently authorized close.
               // Re-read after stop enforcement, which can itself force closure.
               bool live=PositionSelectByTicket(t);
               volume=live ? PositionGetDouble(POSITION_VOLUME) : 0;
               double step=SymbolInfoDouble(symbol,SYMBOL_VOLUME_STEP),minimum=SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN);
               double desired=step>0 ? MathFloor((x.initial*fraction+1e-10)/step)*step : volume;
               double reduce=NormalizeDouble(volume-desired,8);
               if(live && reduce>=minimum-1e-10 && desired>=minimum-1e-10)
               {
                  // Netting and hedging both use a position-bound opposite DEAL.
                  MqlTick tick; MqlTradeRequest request={}; MqlTradeResult result={};
                  if(!SymbolInfoTick(symbol,tick) || tick.time<=0 || tick.time>QuoteClock() || QuoteClock()-tick.time>InpMaxQuoteAgeSeconds) { ok=false; errDetail="stale quote"; }
                  else {
                     request.action=TRADE_ACTION_DEAL; request.position=t; request.symbol=symbol; request.volume=reduce; request.type=buy ? ORDER_TYPE_SELL : ORDER_TYPE_BUY; request.price=buy ? tick.bid : tick.ask; request.deviation=10; request.magic=(ulong)InpMagicNumber;
                     long filling=SymbolInfoInteger(symbol,SYMBOL_FILLING_MODE);
                     if((filling & SYMBOL_FILLING_FOK)!=0) request.type_filling=ORDER_FILLING_FOK;
                     else if((filling & SYMBOL_FILLING_IOC)!=0) request.type_filling=ORDER_FILLING_IOC;
                     else if(SymbolInfoInteger(symbol,SYMBOL_TRADE_EXEMODE)!=SYMBOL_TRADE_EXECUTION_MARKET) request.type_filling=ORDER_FILLING_RETURN;
                     else { ok=false; errDetail="NO_TRADE / UNSUPPORTED_FILLING_MODE"; }
                     if(ok) {
                        ok=OrderSend(request,result) && (result.retcode==TRADE_RETCODE_DONE || result.retcode==TRADE_RETCODE_DONE_PARTIAL);
                        if(!ok) errDetail="retcode "+IntegerToString((long)result.retcode)+(result.comment!="" ? " ("+result.comment+")" : "");
                     }
                  }
               }
               else if(reduce>1e-8 && (desired<minimum || reduce<minimum)) ok=false;
               ok=ok && targetOK;
            }
            t=CopyTicket(x.pid); volume=t>0 ? PositionGetDouble(POSITION_VOLUME) : 0; tp=t>0 ? PositionGetDouble(POSITION_TP) : newTP;
            if(fraction==0 && t>0) ok=false;
            if(fraction>0 && t>0)
            {
               double step=SymbolInfoDouble(PositionGetString(POSITION_SYMBOL),SYMBOL_VOLUME_STEP);
               if(tp!=newTP || step<=0 || volume>MathFloor((x.initial*fraction+1e-10)/step)*step+1e-8) ok=false;
            }
         }
         if(!ok) { copyMessage="Copy adjustment pending: broker/volume limits; retrying. "+(errDetail!="" ? errDetail : trade.ResultRetcodeDescription()); }
         else { if(incoming) copyLinks[i].seen=v[0]; copyMessage="Linked TP / close synchronized"; }
         // Suppress echo even when only a portion was accepted; retain action for retries.
         copyLinks[i].lastVolume=volume; copyLinks[i].lastTP=tp; CopySaveLink(i); continue;
      }
      if(volume!=x.lastVolume || tp!=x.lastTP)
      {
         // Deletion of TP is rejected, never copied. Manual SL stays under its lock.
         if(t>0 && !PositionTargetAllowed(t,tp)) { copyMessage="Linked TP rejected: minimum 1:1 original risk required"; continue; }
         if(tp<=0) continue;
         string sequence=copyId+"-"+IntegerToString((long)TimeGMT())+"-"+IntegerToString((long)GetMicrosecondCount());
         if(CopyWrite(actionFile,sequence+","+copyId+","+CopyNumber(tp)+","+CopyNumber(MathMin(1.0,volume/x.initial))+","+IntegerToString((long)TimeGMT())))
         { copyLinks[i].seen=sequence; copyLinks[i].lastVolume=volume; copyLinks[i].lastTP=tp; CopySaveLink(i); }
      }
   }
}
void CopySynchronize()
{
   double lease=0;
   if(!AcquireProtectionLease(lease)) { copyMessage="Position protection in progress; copy adjustment retry pending"; return; }
   CopySynchronizeLocked();
   ReleaseProtectionLease(lease);
}

void PollAccountCopy()
{
   if(copyBusy || !CopyIdentity()) return;
   string leaseKey="AG.Copy."+copyId;
   if(!GlobalVariableCheck(leaseKey)) GlobalVariableTemp(leaseKey);
   double lease=GlobalVariableGet(leaseKey);
   if(lease>TimeLocal() || !GlobalVariableSetOnCondition(leaseKey,(double)TimeLocal()+120,lease)) return;
   copyBusy=true;
   CopyWrite(copyId+"-chart-"+sidebarSession+".handshake",CopyAccountSession()+"|"+sidebarSession+"|"+IntegerToString((long)TimeGMT()));
   CopyWrite(copyId+".handshake",AUTOGUARD_PROTOCOL_VERSION+"|"+AUTOGUARD_RULES_VERSION+"|"+CopyAccountSession()+"|"+IntegerToString((long)TimeGMT())+"|"+copyLogin+"|"+copyServer);
   CopyRecoverEntries(); // Recover associations even when copy membership is OFF.
   if(CopySelection()!="") { CopyPrepareCommands(); CopyCommitCommands(); CopySynchronize(); }
   CopyRefreshReview();
   string state=CopyManagementAllowed() ? "READY" : "BLOCKED";
   CopyWrite(copyId+".status",state+"|"+copyLogin+" @ "+copyServer+" | "+_Symbol+" | "+copyMessage+"|"+AUTOGUARD_PROTOCOL_VERSION+"|"+AUTOGUARD_RULES_VERSION+"|"+sidebarSession+"|"+IntegerToString((long)TimeGMT()));
   copyBusy=false;
   GlobalVariableSet(leaseKey,0);
}
