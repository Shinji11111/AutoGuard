// Nonmodal confirmation keeps OnTimer protection running while the user reviews.
bool confirmPending=false,confirmBuy=false;
bool confirmValid=false;
string confirmPlanReason="";
double confirmLots=0,confirmSL=0,confirmTP=0,confirmRisk=0,confirmRecommendedSL=0;
string confirmRecommendationReason="";
double confirmEntry=0,confirmOppLow=0,confirmOppHigh=0,confirmQuoteOffset=0;
string confirmStopBasis="";
string confirmWarning="",confirmSymbol="";
ENUM_TIMEFRAMES confirmTimeframe=PERIOD_CURRENT;
datetime confirmExpires=0;
string confirmMarketState="";
string blockedEntryReason="";
bool blockedEntryBuy=false;

void ClearBlockedEntry()
{
   blockedEntryReason="";
   ObjectsDeleteAll(0,prefix+"Blocked_");
}
void DrawBlockedEntry()
{
   if(blockedEntryReason=="" || panelExpanded) return;
   int x=360,y=18;
   PanelCard(prefix+"Blocked_Back",x,y,344,90,C'12,21,34',C'207,160,67');
   PanelText(prefix+"Blocked_Title",(blockedEntryBuy ? "BUY" : "SELL")+" blocked - no order sent",x+10,y+8,9,C'229,168,58');
   int cut=StringFind(blockedEntryReason," | ");
   string rest=cut>=0 ? StringSubstr(blockedEntryReason,0,cut) : blockedEntryReason;
   StringReplace(rest,"NO_TRADE / ","");
   for(int line=0;line<3;line++)
   {
      string text=PanelClip(rest,310);
      int consumed=StringLen(text);
      if(StringLen(rest)>consumed) { text=StringSubstr(text,0,consumed-3); consumed-=3; }
      PanelText(prefix+"Blocked_Line"+IntegerToString(line),text,x+10,y+28+line*16,8,clrWhite);
      ObjectSetString(0,prefix+"Blocked_Line"+IntegerToString(line),OBJPROP_TOOLTIP,blockedEntryReason);
      rest=StringSubstr(rest,consumed);
   }
   PanelCard(prefix+"Blocked_Close",x+310,y+5,26,20,C'46,27,37',C'78,42,57',true);
   ObjectSetString(0,prefix+"Blocked_Close",OBJPROP_TEXT,"x");
   ObjectSetString(0,prefix+"Blocked_Close",OBJPROP_TOOLTIP,"Dismiss; click the status row for full checks");
}

void CancelEntryConfirmation(bool keepChart=false)
{
   confirmPending=false; confirmValid=false; sidebarReviewKey=""; sidebarDraftKey=""; confirmMarketState="";
   ObjectsDeleteAll(0,prefix+"Confirm_");
   if(!keepChart) ObjectsDeleteAll(0,prefix+"Review_");
}

void CaptureReviewChart()
{
   // Snapshot the same merged zones used by the reviewed planner, before UpdatePanel
   // calculates the other side. No extra history scan or forming-candle signals.
   confirmEntry=previewEntry; confirmStopBasis=previewStopBasis; confirmQuoteOffset=previewQuoteOffset;
   confirmRecommendedSL=previewRecommendedSL; confirmRecommendationReason=previewRecommendationReason;
   confirmOppLow=0; confirmOppHigh=0;
   double nearest=DBL_MAX;
   for(int i=0;i<ArraySize(planZones);i++)
   {
      PlanZone z=planZones[i];
      if(z.support==confirmBuy) continue;
      bool inside=z.low+confirmQuoteOffset<=confirmEntry && z.high+confirmQuoteOffset>=confirmEntry;
      double distance=inside ? 0 : (confirmBuy ? z.low-confirmEntry : confirmEntry-z.high-confirmQuoteOffset);
      if(distance<0 || distance>=nearest) continue;
      nearest=distance; confirmOppLow=z.low; confirmOppHigh=z.high;
   }
}

void ReviewArea(string suffix,datetime start,datetime end,double a,double b,color ink)
{
   string name=prefix+"Review_"+suffix;
   OverlayObject(0,name,OBJ_RECTANGLE,0,start,a,end,b);

   OverlayInteger(0,name,OBJPROP_COLOR,ink);
   OverlayInteger(0,name,OBJPROP_FILL,true);
   OverlayInteger(0,name,OBJPROP_BACK,true);
   OverlayInteger(0,name,OBJPROP_SELECTABLE,false);
   OverlayString(0,name,OBJPROP_TOOLTIP,"Review only - no order sent");
}

void DrawReviewChart()
{
   // Confirmation owns stable names; cancellation removes them. Update in place.
   datetime bar=iTime(_Symbol,PERIOD_CURRENT,0);
   int seconds=PeriodSeconds(PERIOD_CURRENT);
   datetime start=bar-8*seconds,end=bar+12*seconds;
   if(confirmEntry>0 && confirmSL>0) ReviewArea("Risk",start,end,confirmEntry,confirmSL,C'68,25,37');
   else ObjectDelete(0,prefix+"Review_Risk");
   if(confirmEntry>0 && confirmTP>0) ReviewArea("Reward",start,end,confirmEntry,confirmTP,C'17,58,48');
   else ObjectDelete(0,prefix+"Review_Reward");
   if(confirmOppLow>0) ReviewArea("Opposing",start,end,confirmOppLow,confirmOppHigh,C'83,61,20');
   else { ObjectDelete(0,prefix+"Review_Opposing"); ObjectDelete(0,prefix+"Review_Level3"); }
   for(int i=0;i<4;i++) if(i==3 && confirmOppLow<=0)
   { ObjectDelete(0,prefix+"Review_Caption"+IntegerToString(i)); ObjectDelete(0,prefix+"Review_Caption"+IntegerToString(i)+"Back"); }
   // An invalid/off-tick SL can leave TP unavailable. Keep the editable stop
   // and all available context visible so the user can correct the draft.
   double riskDistance=MathAbs(confirmEntry-confirmSL);
   double rewardR=riskDistance>0 && confirmTP>0 ? MathAbs(confirmTP-confirmEntry)/riskDistance : 0;
   double opposing=confirmBuy ? confirmOppLow : confirmOppHigh;
   bool inside=confirmOppLow+confirmQuoteOffset<=confirmEntry && confirmOppHigh+confirmQuoteOffset>=confirmEntry;
   double available=inside || riskDistance<=0 ? 0 : MathAbs(opposing+confirmQuoteOffset-confirmEntry)/riskDistance;
   double prices[4]; prices[0]=confirmEntry; prices[1]=confirmSL; prices[2]=confirmTP; prices[3]=opposing;
   string labels[4];
   labels[0]=(confirmBuy ? "BUY" : "SELL")+" REVIEW ENTRY "+DoubleToString(confirmEntry,_Digits);
   labels[1]="STOP "+DoubleToString(confirmSL,_Digits)+" | -1R | risk cap "+RiskText(confirmRisk)+"%";
   if(!confirmValid) labels[1]+=" | INVALID DRAFT - see review";
   labels[2]="TARGET "+DoubleToString(confirmTP,_Digits)+" | +"+DoubleToString(rewardR,2)+"R";
   labels[3]="OPPOSING BID ZONE "+DoubleToString(confirmOppLow,_Digits)+" - "+DoubleToString(confirmOppHigh,_Digits)+" | "+(inside ? "ENTRY INSIDE" : DoubleToString(available,2)+"R to edge (before ATR)");
   color inks[4]; inks[0]=clrWhite; inks[1]=C'255,128,149'; inks[2]=C'80,230,170'; inks[3]=C'255,199,72';
   int width=(int)ChartGetInteger(0,CHART_WIDTH_IN_PIXELS);
   int height=(int)ChartGetInteger(0,CHART_HEIGHT_IN_PIXELS,panelWindow);
   double top=ChartGetDouble(0,CHART_PRICE_MAX,0),bottom=ChartGetDouble(0,CHART_PRICE_MIN,0);
   if(top<=bottom || height<90) return;
   int ys[4],order[4]; int count=0;
   for(int i=0;i<4;i++)
   {
      string name=prefix+"Review_Level"+IntegerToString(i);
      if(prices[i]<=0 || (i==3 && confirmOppLow<=0))
      {
         ObjectDelete(0,name);
         ObjectDelete(0,prefix+"Review_Caption"+IntegerToString(i));
         ObjectDelete(0,prefix+"Review_Caption"+IntegerToString(i)+"Back");
         continue;
      }
      if(i==1)
      {
         // Replace older two-anchor stops, which can tilt instead of moving vertically.
         if(ObjectFind(0,name)>=0 && ObjectGetInteger(0,name,OBJPROP_TYPE)!=OBJ_HLINE)
            ObjectDelete(0,name);
         if(ObjectFind(0,name)<0)
         {
            ObjectCreate(0,name,OBJ_HLINE,0,0,prices[i]);
            OverlayInteger(0,name,OBJPROP_SELECTED,true);
         }
      }
      else OverlayObject(0,name,OBJ_TREND,0,start,prices[i],end,prices[i]);
      OverlayInteger(0,name,OBJPROP_COLOR,inks[i]);
      OverlayInteger(0,name,OBJPROP_WIDTH,2);
      OverlayInteger(0,name,OBJPROP_STYLE,i==0 ? STYLE_SOLID : STYLE_DASH);
      OverlayInteger(0,name,OBJPROP_RAY_RIGHT,true);
      // Do not overwrite a user drag while the timer refreshes the review.

      OverlayInteger(0,name,OBJPROP_SELECTABLE,i==1);
      if(i!=1) OverlayInteger(0,name,OBJPROP_SELECTED,false);
      OverlayInteger(0,name,OBJPROP_ZORDER,i==1 ? 110 : 0);
      OverlayString(0,name,OBJPROP_TOOLTIP,labels[i]+(i==1 ? " | Drag selects nearest broker tick; lots and 2R TP recalculate. | "+confirmStopBasis : ""));
      if(prices[i]>top) labels[i]+=" [above view]";
      if(prices[i]<bottom) labels[i]+=" [below view]";
      ys[i]=(int)MathMax(width<1080 ? 274 : 118,MathMin(height-24,(top-prices[i])/(top-bottom)*height));
      order[count++]=i;
   }
   // Keep adjacent/off-screen level captions readable without moving price lines.
   for(int i=0;i<count;i++) for(int j=i+1;j<count;j++)
      if(ys[order[j]]<ys[order[i]]) { int swap=order[i]; order[i]=order[j]; order[j]=swap; }
   for(int i=1;i<count;i++) ys[order[i]]=MathMax(ys[order[i]],ys[order[i-1]]+22);
   for(int i=count-1;i>=0;i--) ys[order[i]]=MathMin(ys[order[i]],height-24-(count-1-i)*22);
   int x=InpDockSidebar ? 12 : (width<1080 ? 360 : 720);
   for(int slot=0;slot<count;slot++)
   {
      int i=order[slot];
      string name=prefix+"Review_Caption"+IntegerToString(i);
      PanelCard(name+"Back",x,ys[i]-2,MathMax(80,MathMin(420,width-x-12)),21,C'9,18,30',inks[i]);
      PanelText(name,PanelClip(labels[i],MathMax(70,MathMin(406,width-x-26))),x+6,ys[i],9,inks[i]);
      OverlayString(0,name,OBJPROP_TOOLTIP,labels[i]+(i==1 ? " | "+confirmStopBasis : ""));
   }
}
void DrawEntryConfirmation()
{
   if(!confirmPending) return;
   if(TimeLocal()>confirmExpires || _Symbol!=confirmSymbol || (ENUM_TIMEFRAMES)ChartPeriod(0)!=confirmTimeframe)
   { CancelEntryConfirmation(); panelMessage="Confirmation expired. Review the current plan again."; return; }
   DrawReviewChart();
   int x=360,y=18;
   PanelCard(prefix+"Confirm_Back",x,y,344,242,C'12,21,34',C'207,160,67');
   PanelText(prefix+"Confirm_Title","Are you sure? "+(confirmBuy ? "BUY " : "SELL ")+_Symbol,x+10,y+10,11,clrWhite);
   PanelText(prefix+"Confirm_Entry","Entry "+DoubleToString(confirmEntry,_Digits)+" | chart preview - no order sent",x+10,y+33,8,clrSilver);
   PanelText(prefix+"Confirm_Levels","SL "+DoubleToString(confirmSL,_Digits)+"   TP "+DoubleToString(confirmTP,_Digits),x+10,y+52,9,clrWhite);
   PanelText(prefix+"Confirm_Size",DoubleToString(confirmLots,8)+" lots | balance risk cap "+RiskText(confirmRisk)+"%",x+10,y+73,9,clrWhite);
   string warning=confirmWarning!="" ? confirmWarning : "High risk. Exact initial SL; 50% TP triggers entry +5% TP distance profit lock; TP recalculated to 2R at confirmation.";
   string rest=warning;
   for(int line=0;line<4;line++)
   {
      string text=PanelClip(rest,310);
      int consumed=StringLen(text);
      if(StringLen(rest)>consumed) { text=StringSubstr(text,0,consumed-3); consumed-=3; }
      PanelText(prefix+"Confirm_Warning"+IntegerToString(line),text,x+10,y+95+line*17,8,C'229,168,58');
      rest=StringSubstr(rest,consumed);
   }
   ObjectSetString(0,prefix+"Confirm_Warning0",OBJPROP_TOOLTIP,warning);
   PanelText(prefix+"Confirm_Acknowledge",confirmWarning!="" ? "Yes = I acknowledge the warning and continue." : "Every trade requires a fresh confirmation.",x+10,y+178,8,clrWhite);
   PanelCard(prefix+"Confirm_Yes",x+10,y+204,178,28,C'19,45,43',C'33,78,70',true);
   PanelText(prefix+"Confirm_YesText","Yes, I understand",x+20,y+210,9,clrWhite);
   PanelCard(prefix+"Confirm_Cancel",x+198,y+204,136,28,C'46,27,37',C'78,42,57',true);
   PanelText(prefix+"Confirm_CancelText","Cancel",x+236,y+210,9,clrWhite);
   // Confirmation overlays must win hit testing over expanded details.
   int total=ObjectsTotal(0);
   for(int i=0;i<total;i++) { string name=ObjectName(0,i); if(StringFind(name,prefix+"Confirm_")==0) ObjectSetInteger(0,name,OBJPROP_ZORDER,100); }
}
string ReviewWarningContract(const string warning,const double risk)
{
   string costBasis="";
   double costReserve=EntryCostPerLot(costBasis);
   return warning+"|"+DoubleToString(costReserve,8)+"|"+costBasis+"|"+DoubleToString(risk,6);
}
void RefreshOpenReview()
{
   if(!confirmPending) return;
   double savedSL=confirmBuy ? manualBuySL : manualSellSL;
   if(confirmBuy) manualBuySL=confirmSL; else manualSellSL=confirmSL;
   previewEntry=0; previewStopBasis=""; previewQuoteOffset=0;
   previewRecommendedSL=0; previewRecommendationReason=""; previewWarning="";
   double lots=0,sl=0,tp=0,risk=0; string reason="";
   bool ready=Readiness(confirmBuy,lots,sl,tp,risk,reason);
   if(confirmBuy) manualBuySL=savedSL; else manualSellSL=savedSL;
   confirmLots=lots;
   confirmTP=tp;
   if(MathIsValidNumber(risk) && risk>0) confirmRisk=risk;
   confirmValid=ready;
   confirmPlanReason=ready ? "" : reason;
   string nextWarning=previewWarning!="" ? previewWarning : confirmWarning;
   string nextContract=ReviewWarningContract(nextWarning,confirmRisk);
   if(confirmMarketState!="" && nextContract!=confirmMarketState)
      sidebarReviewKey="";
   confirmWarning=nextWarning;
   confirmMarketState=nextContract;
   CaptureReviewChart();
}
void ReviewEntry(bool buy,bool recommend=false)
{
   bool editingDraft=confirmPending && !recommend && confirmBuy==buy;
   if(editingDraft)
   {
      // An SL/risk edit is a new revision of this draft, not a new draft.
      // Keep its identity and chart objects; invalidate approval and extend expiry.
      confirmValid=false; sidebarReviewKey=""; confirmMarketState="";
   }
   else CancelEntryConfirmation();
   ClearBlockedEntry();
   double lots=0,sl=0,tp=0,risk=0; string reason="";
   UpdateZones();
   if(recommend)
   {
      // A manual BUY/SELL click explicitly requests an editable recommended draft.
      // Never seed on recalculation, chart drag or confirmation.
      PlanEntry(buy,lots,sl,tp,risk,reason);
      if(buy) manualBuySL=previewRecommendedSL; else manualSellSL=previewRecommendedSL;
   }
   bool ready=Readiness(buy,lots,sl,tp,risk,reason);
   panelExpanded=false;
   confirmPending=true; confirmBuy=buy; confirmLots=lots; confirmSL=sl; confirmTP=tp; confirmRisk=risk;
   confirmValid=ready; confirmPlanReason=ready ? "" : reason;
   // Reposition only on an explicit completed edit, never during timer redraw.
   ObjectMove(0,prefix+"Review_Level1",0,0,confirmSL);
   confirmWarning=previewWarning; confirmSymbol=_Symbol; confirmTimeframe=(ENUM_TIMEFRAMES)ChartPeriod(0);
   confirmExpires=TimeLocal()+120;
   CaptureReviewChart();
   CopyStartReview();
   UpdatePanel();
}
bool HandleEntryConfirmation(string name,double acknowledgedLots=0)
{
   if(name==prefix+"Blocked_Close") { ClearBlockedEntry(); UpdatePanel(); return true; }
   if(name==prefix+"Confirm_Cancel" || name==prefix+"Confirm_CancelText") { CancelEntryConfirmation(); panelMessage="Trade cancelled"; UpdatePanel(); return true; }
   if(name!=prefix+"Confirm_Yes" && name!=prefix+"Confirm_YesText") return false;
   if(!confirmPending) return true;
   // A chart gesture may still be queued behind the sidebar command. Never
   // submit sizing for the previous SL while the visible draft stop has moved.
   if(ObjectFind(0,prefix+"Review_Level1")>=0 &&
      ObjectGetDouble(0,prefix+"Review_Level1",OBJPROP_PRICE,0)!=confirmSL)
   {
      sidebarReviewKey="";
      panelMessage="Finish the SL drag; review the recalculated lots and acknowledge again.";
      UpdatePanel(); return true;
   }
   if(!confirmValid) { panelMessage="Adjust the draft before submitting: "+confirmPlanReason; UpdatePanel(); return true; }
   bool valid=TimeLocal()<=confirmExpires && _Symbol==confirmSymbol && (ENUM_TIMEFRAMES)ChartPeriod(0)==confirmTimeframe;
   if(!valid) { CancelEntryConfirmation(); panelMessage="Confirmation expired. Review the current plan again."; UpdatePanel(); return true; }
   // A recoverable follower failure must not consume the source review or its
   // original expiry. No claim, order or delayed automatic submission here.
   string copyReason="";
   if(!CopyReviewReady(copyReason)) { panelMessage=copyReason; UpdatePanel(); return true; }
   bool buy=confirmBuy; double lots=confirmLots,sl=confirmSL,tp=confirmTP; string warning=confirmWarning;
   if(MathIsValidNumber(acknowledgedLots) && acknowledgedLots>0 && acknowledgedLots<lots) lots=acknowledgedLots;
   CancelEntryConfirmation();
   UpdateZones();
   CopyExecuteConfirmed(buy,lots,sl,tp,warning);
   return true;
}

