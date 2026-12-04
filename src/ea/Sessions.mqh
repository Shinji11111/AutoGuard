// Informational FX liquidity windows, local weekdays; not exchange opening hours.
input bool InpShowMarketSessions=true;
input int InpSessionChartUTCOffsetHours=99; // 99=current broker offset; set explicitly for historical charts.
string sessionTimelineKey="";

datetime SessionDate(int year,int month,int day,int hour=0)
{
   MqlDateTime d={}; d.year=year; d.mon=month; d.day=day; d.hour=hour;
   return StructToTime(d);
}

int SessionSunday(int year,int month,bool last,int nth=1)
{
   MqlDateTime d;
   if(last)
   {
      datetime end=(month==12 ? SessionDate(year+1,1,1) : SessionDate(year,month+1,1))-86400;
      TimeToStruct(end,d); return d.day-d.day_of_week;
   }
   TimeToStruct(SessionDate(year,month,1),d);
   return 1+(7-d.day_of_week)%7+(nth-1)*7;
}

int MarketOffset(int market,datetime utc)
{
   if(market==0) return 9; // Tokyo
   MqlDateTime d; TimeToStruct(utc,d);
   if(market==1)
      return utc>=SessionDate(d.year,3,SessionSunday(d.year,3,true),1) &&
             utc<SessionDate(d.year,10,SessionSunday(d.year,10,true),1) ? 1 : 0;
   // US transitions: 02:00 EST=07:00 UTC; 02:00 EDT=06:00 UTC.
   bool summer=utc>=SessionDate(d.year,3,SessionSunday(d.year,3,false,2),7) &&
               utc<SessionDate(d.year,11,SessionSunday(d.year,11,false),6);
   return summer ? -4 : -5;
}

string MarketName(int market) { return market==0 ? "ASIA / TOKYO" : (market==1 ? "LONDON" : "NEW YORK"); }
color MarketInk(int market) { return market==0 ? C'152,171,242' : (market==1 ? C'83,205,182' : C'240,181,102'); }

datetime MarketUTC()
{
   return MQLInfoInteger(MQL_TESTER) ? TimeTradeServer()-InpTesterServerUTCOffsetHours*3600 : TimeGMT();
}

int SessionMask(datetime utc)
{
   int mask=0;
   for(int m=0;m<3;m++)
   {
      MqlDateTime local; TimeToStruct(utc+MarketOffset(m,utc)*3600,local);
      int open=m==0 ? 9 : 8;
      if(local.day_of_week>0 && local.day_of_week<6 && local.hour>=open && local.hour<open+9)
         mask|=1<<m;
   }
   return mask;
}

string SessionMaskName(int mask)
{
   string text="";
   for(int m=0;m<3;m++) if((mask & (1<<m))!=0)
      text+=(text=="" ? "" : " + ")+(m==0 ? "ASIA" : (m==1 ? "LONDON" : "NEW YORK"));
   return text=="" ? "OUTSIDE SESSIONS" : text;
}

void UpdateMarketSessions()
{
   if(!InpShowMarketSessions) { ObjectsDeleteAll(0,prefix+"Session_"); sessionTimelineKey=""; return; }
   datetime utc=MarketUTC();
   int chartWidth=(int)ChartGetInteger(0,CHART_WIDTH_IN_PIXELS);
   if(InpDockSidebar) { DrawSessionTimeline(utc); return; }
   if((confirmPending || panelExpanded) && chartWidth<1280)
   { for(int m=0;m<3;m++) ObjectsDeleteAll(0,prefix+"Session_"+IntegerToString(m)); ObjectsDeleteAll(0,prefix+"Session_Current"); DrawSessionTimeline(utc); return; }
   int x=MathMax(720,chartWidth-560);
   if(chartWidth<1280) for(int m=0;m<3;m++) ObjectsDeleteAll(0,prefix+"Session_"+IntegerToString(m));
   for(int m=0;m<3 && chartWidth>=1280;m++)
   {
      MqlDateTime local; TimeToStruct(utc+MarketOffset(m,utc)*3600,local);
      int open=m==0 ? 9 : 8, close=m==0 ? 18 : 17;
      bool active=local.day_of_week>0 && local.day_of_week<6 && local.hour>=open && local.hour<close;
      string name=prefix+"Session_"+IntegerToString(m);
      PanelBox(name,x+m*176,24,168,48,C'24,30,40');
      PanelText(name+"Title",MarketName(m)+(active ? "  OPEN" : "  CLOSED"),x+m*176+9,30,8,active ? MarketInk(m) : clrSilver);
      PanelText(name+"Time",StringFormat("%02d:%02d  |  %02d-%02d local",local.hour,local.min,open,close),x+m*176+9,49,8,clrSilver);
      OverlayString(0,name,OBJPROP_TOOLTIP,"Typical FX liquidity window. Weekdays; holidays and broker trading hours may differ. London/NY DST adjusted.");
   }
   int current=SessionMask(utc);
   string status="NOW: "+SessionMaskName(current)+" | ZONES: "+StringSubstr(EnumToString((ENUM_TIMEFRAMES)ChartPeriod(0)),7);
   int statusX=chartWidth>=1280 ? x : 720;
   PanelBox(prefix+"Session_Current",statusX,77,MathMax(80,MathMin(520,chartWidth-statusX-65)),24,C'24,30,40');
   PanelText(prefix+"Session_CurrentText",status,statusX+8,81,8,current>0 ? clrWhite : clrSilver);
   OverlayString(0,prefix+"Session_CurrentText",OBJPROP_TOOLTIP,status+". Overlapping sessions are shown together; sessions do not restrict chart timeframe.");
   DrawSessionTimeline(utc);
}

void DrawSessionTimeline(datetime utc)
{
   // iTime can wait for absent history. Session decoration must never stall
   // publication of the sidebar or the protection timer on an empty chart.
   if(!TerminalInfoInteger(TERMINAL_CONNECTED) || !SeriesInfoInteger(_Symbol,PERIOD_CURRENT,SERIES_SYNCHRONIZED)) return;
   // Broker-time anchored price-area divisions; overlaps are separate, explicitly named intervals.
   long brokerOffset=InpSessionChartUTCOffsetHours==99 ?
      (MQLInfoInteger(MQL_TESTER) ? InpTesterServerUTCOffsetHours*3600 : (long)MathRound((double)(TimeTradeServer()-utc)/3600)*3600) :
      InpSessionChartUTCOffsetHours*3600;
   int chartWidth=(int)ChartGetInteger(0,CHART_WIDTH_IN_PIXELS);
   double floor=ChartGetDouble(0,CHART_PRICE_MIN);
   double ceiling=ChartGetDouble(0,CHART_PRICE_MAX);
   long first=ChartGetInteger(0,CHART_FIRST_VISIBLE_BAR);
   datetime left=iTime(_Symbol,PERIOD_CURRENT,(int)first);
   int window=0; datetime right=0; double price=0;
   if(left==0 || !ChartXYToTimePrice(0,chartWidth-65,110,window,right,price) || right<=left) return;
   string key=IntegerToString((int)ChartPeriod(0))+"|"+IntegerToString((long)left)+"|"+IntegerToString((long)right)+"|"+
      DoubleToString(floor,_Digits)+"|"+DoubleToString(ceiling,_Digits)+"|"+IntegerToString(chartWidth)+"|"+IntegerToString(brokerOffset);
   if(key==sessionTimelineKey) return;
   sessionTimelineKey=key;
   BeginOverlay(prefix+"Session_Timeline");
   datetime day=(datetime)((long)(left-brokerOffset)/86400*86400);
   // Intraday session divisions are only legible on intraday charts. Current status remains on all charts.
   if(PeriodSeconds(PERIOD_CURRENT)>=86400) { EndOverlay(); return; }
   int days=(int)MathMin(370,(right-brokerOffset-day)/86400+2);
   for(int n=0;n<days;n++)
   {
      datetime base=day+n*86400;
      datetime cuts[8]; cuts[0]=base; cuts[7]=base+86400;
      for(int m=0;m<3;m++)
      {
         int offset=MarketOffset(m,base+12*3600), open=m==0 ? 9 : 8;
         cuts[1+m*2]=base+(open-offset)*3600;
         cuts[2+m*2]=cuts[1+m*2]+9*3600;
      }
      ArraySort(cuts);
      for(int k=0;k<7;k++)
      {
         datetime start=cuts[k], end=cuts[k+1];
         if(end<=start || end+brokerOffset<left || start+brokerOffset>right) continue;
         int mask=SessionMask(start+(end-start)/2);
         string title=SessionMaskName(mask);
         color shade=mask==1 ? C'12,16,29' : (mask==2 ? C'10,24,21' : (mask==4 ? C'27,20,12' : (mask>0 ? C'23,18,30' : C'9,9,12')));
         string name=prefix+"Session_Timeline"+IntegerToString(n)+"_"+IntegerToString(k);
         OverlayObject(0,name,OBJ_RECTANGLE,0,start+brokerOffset,floor,end+brokerOffset,ceiling);
         OverlayInteger(0,name,OBJPROP_COLOR,shade);
         OverlayInteger(0,name,OBJPROP_FILL,true); OverlayInteger(0,name,OBJPROP_BACK,true);
         OverlayInteger(0,name,OBJPROP_SELECTABLE,false);
         string tooltip=title+" | "+TimeToString(start+brokerOffset,TIME_DATE|TIME_MINUTES)+" - "+TimeToString(end+brokerOffset,TIME_MINUTES)+" broker chart time";
         OverlayString(0,name,OBJPROP_TOOLTIP,tooltip);
         OverlayObject(0,name+"Boundary",OBJ_VLINE,0,start+brokerOffset,0);
         OverlayInteger(0,name+"Boundary",OBJPROP_COLOR,C'54,59,68');
         OverlayInteger(0,name+"Boundary",OBJPROP_STYLE,STYLE_DOT);
         OverlayInteger(0,name+"Boundary",OBJPROP_BACK,true);
         OverlayInteger(0,name+"Boundary",OBJPROP_SELECTABLE,false);
         OverlayString(0,name+"Boundary",OBJPROP_TOOLTIP,tooltip);
         int x1,y1,x2,y2;
         if(!ChartTimePriceToXY(0,0,start+brokerOffset,floor,x1,y1) || !ChartTimePriceToXY(0,0,end+brokerOffset,floor,x2,y2)) continue;
         x1=MathMax(8,x1); x2=MathMin(chartWidth-65,x2);
         string caption=title;
         int textWidth=StringLen(caption)*6+12;
         if(x2-x1<textWidth)
         {
            caption=mask==0 ? "OFF" : "";
            for(int m=0;m<3;m++) if((mask & (1<<m))!=0)
               caption+=(caption=="" ? "" : "+")+(m==0 ? "A" : (m==1 ? "L" : "NY"));
            textWidth=StringLen(caption)*6+8;
         }
         if(x2-x1<textWidth) continue; // Tiny intervals still expose the full name on hover.
         int labelX=x1+(x2-x1-textWidth)/2;
         if(!InpDockSidebar && labelX<244) continue; // Keep fallback chart controls clear.
         color ink=mask==1 ? MarketInk(0) : (mask==2 ? MarketInk(1) : (mask==4 ? MarketInk(2) : clrSilver));
         PanelText(name+"Text",caption,labelX,InpDockSidebar ? (int)ChartGetInteger(0,CHART_HEIGHT_IN_PIXELS,0)-24 : 110,8,ink);
         OverlayString(0,name+"Text",OBJPROP_TOOLTIP,tooltip);
      }
   }
   EndOverlay();
}
