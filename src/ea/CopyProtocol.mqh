// Chart identity scopes reviews; account identity scopes terminal readiness.
string CopyAccountSession()
{
   string key=StateKey(0,"copySessionV3");
   if(!GlobalVariableCheck(key) && !GlobalVariableTemp(key)) return "";
   double value=GlobalVariableGet(key);
   if(value==0)
   {
      double proposed=(double)TimeLocal()*1000000+(double)(GetMicrosecondCount()%1000000);
      GlobalVariableSetOnCondition(key,proposed,0);
      value=GlobalVariableGet(key);
   }
   return DoubleToString(value,0);
}
bool CopyChartFresh(string id,string account,string chart)
{
   string v[];
   return chart!="" && StringSplit(CopyRead(id+"-chart-"+chart+".handshake"),'|',v)==3 &&
      v[0]==account && v[1]==chart && StringToInteger(v[2])<=TimeGMT() && TimeGMT()-StringToInteger(v[2])<=10;
}
// Versioned, session-bound readiness. This never grants management authority.
string CopyPeerSession(string id)
{
   string h[];
   if(StringSplit(CopyRead(id+".handshake"),'|',h)!=6 || h[0]!=AUTOGUARD_PROTOCOL_VERSION ||
      h[1]!=AUTOGUARD_RULES_VERSION || h[2]=="" || StringToInteger(h[3])>TimeGMT() ||
      TimeGMT()-StringToInteger(h[3])>10) return "";
   string rows[]; int count=StringSplit(CopyRead("members.csv"),'\n',rows);
   for(int i=0;i<count;i++)
   {
      string member[];
      if(StringSplit(rows[i],',',member)==3 && member[0]==id && member[1]==h[4] && member[2]==h[5]) return h[2];
   }
   return "";
}
bool CopyContractValid(string group)
{
   string v[]; string source=StringSubstr(group,0,24);
   return StringSplit(CopyRead(group+".contract"),'|',v)==4 && v[0]==AUTOGUARD_PROTOCOL_VERSION &&
      v[1]==AUTOGUARD_RULES_VERSION && v[2]!="" && v[2]==CopyPeerSession(source) && CopyChartFresh(source,v[2],v[3]);
}
bool CopyFresh(string group,string id)
{
   string v[]; string session=CopyPeerSession(id);
   return session!="" && StringSplit(CopyRead(group+"-"+id+".preflight"),'|',v)==4 &&
      v[0]=="READY" && v[1]==session && CopyChartFresh(id,session,v[2]) && StringToInteger(v[3])<=TimeGMT() && TimeGMT()-StringToInteger(v[3])<=3;
}
bool CopyAllFresh(string group,string members)
{
   if(!CopyContractValid(group) || CopyRead(group+".halt")!="" || CopySelection()!=members) return false;
   string ids[]; int n=StringSplit(members,';',ids);
   for(int i=0;i<n;i++) if(ids[i]!=copyId && !CopyFresh(group,ids[i])) return false;
   return n>1;
}
bool CopyOutcome(string group,string state,string detail)
{
   if(group=="") return true;
   if(state=="rejected" || state=="expired" || state=="uncertain")
      if(!CopyWrite(group+".halt",copyId+"|"+state+"|"+detail)) return false;
   return CopyWrite(group+"-"+copyId+".outcome",state+"|"+IntegerToString((long)TimeGMT())+"|"+detail);
}
bool CopyPreviousFilled(string group)
{
   string previous=StringSubstr(group,0,24);
   if(copyId==previous) return true;
   string ids[]; int n=StringSplit(CopyRead(group+".members"),';',ids);
   for(int i=0;i<n;i++)
   {
      if(ids[i]==StringSubstr(group,0,24)) continue;
      if(ids[i]==copyId) return StringFind(CopyRead(group+"-"+previous+".outcome"),"filled|")==0;
      previous=ids[i];
   }
   return false;
}
