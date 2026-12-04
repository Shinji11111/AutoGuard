// Exact broker-server/symbol overrides; unmatched symbols retain visible defaults.
bool SpreadAllowed(double points,double stopPercent,string &reason)
{
   double maxPoints=InpMaxSpreadPoints,maxPercent=InpMaxSpreadStopPercent;
   string basis="default";
   if(InpSpreadProfiles!="")
   {
      string rows[]; int n=StringSplit(InpSpreadProfiles,';',rows); bool matched=false;
      for(int i=0;i<n;i++)
      {
         string v[];
         if(StringSplit(rows[i],'|',v)!=4) { reason="Invalid spread profile: use server|symbol|points|stop-percent"; return false; }
         if(v[0]!=AccountInfoString(ACCOUNT_SERVER) || v[1]!=_Symbol) continue;
         if(matched) { reason="Duplicate spread profile for current server/symbol"; return false; }
         matched=true; maxPoints=StringToDouble(v[2]); maxPercent=StringToDouble(v[3]); basis="broker/symbol override";
      }
   }
   reason="Spread profile "+basis+": "+DoubleToString(maxPoints,2)+" points / "+DoubleToString(maxPercent,2)+"% of stop";
   if(!MathIsValidNumber(points) || !MathIsValidNumber(stopPercent) || points<0 || stopPercent<0 ||
      !MathIsValidNumber(maxPoints) || !MathIsValidNumber(maxPercent) || maxPoints<=0 || maxPercent<=0)
   { reason="Invalid spread profile or quote"; return false; }
   return points<=maxPoints && stopPercent<=maxPercent;
}
