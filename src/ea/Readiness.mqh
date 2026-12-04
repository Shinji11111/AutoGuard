// Only a manual chart click may submit a validated deterministic plan.

string checkText[10];
bool checkOK[10];

bool Readiness(bool buy,double &lots,double &sl,double &tp,double &risk,string &reason)
{
   for(int i=0;i<10;i++) { checkOK[i]=true; checkText[i]="Manual entry: user stop price / automatic balance-risk sizing"; }
   checkOK[0]=EntryAllowed(checkText[0]);
   checkOK[9]=PlanEntry(buy,lots,sl,tp,risk,checkText[9]);
   checkOK[2]=checkOK[9]; checkText[2]=checkOK[9] ? previewStopBasis : checkText[9];
   checkOK[3]=checkOK[9]; checkText[3]=checkOK[9] ? "Target "+DoubleToString(tp,_Digits)+" | R "+DoubleToString(previewR,2)+" | 2R from entry; opposing zones are informational" : checkText[9];
   checkOK[4]=checkOK[9]; checkText[4]=checkOK[9] ? "Spread "+DoubleToString(previewSpreadPercent,1)+"% of initial stop" : checkText[9];
   bool ok=true;
   for(int i=0;i<10;i++) if(!checkOK[i]) { if(ok) reason=checkText[i]; ok=false; }
   if(ok) reason=checkText[9];
   return ok;
}

