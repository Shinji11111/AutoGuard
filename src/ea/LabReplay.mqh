// Display-only replay bridge. Receives observed frames, never source datasets.
// No broker order API, position lookup, account setting or live symbol mutation.
long labChart=0;
string labRun="";
long labRevision=0;
string labAckRun="",labAckStatus="";
long labAckRevision=0;
string labPlayback="paused";
int labInterval=500;
string labPendingControl="";
string labClosedRun="";
long labReturnChart=0;
ulong labLeaseSeen=0;
string labLeaseValue="";
long labObservedCharts[];
string labObservedLeases[];
ulong labObservedAt[];
// MT5 persists custom replay tabs in its chart profile. Their in-memory owner
// disappears on restart; inspect all display-only tabs, not just labChart.
bool IsLabDisplay(long chart)
{
   string symbol=ChartSymbol(chart);
   if(StringLen(symbol)!=26 || StringFind(symbol,"AGLAB_")!=0)return false;
   for(int i=6;i<26;i++) {ushort c=StringGetCharacter(symbol,i);if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return false;}
   return (bool)SymbolInfoInteger(symbol,SYMBOL_CUSTOM) && SymbolInfoInteger(symbol,SYMBOL_TRADE_MODE)==SYMBOL_TRADE_MODE_DISABLED;
}
void CleanupLabSymbol(const string symbol,long closedChart=0)
{
   if(StringFind(symbol,"AGLAB_")!=0 || !(bool)SymbolInfoInteger(symbol,SYMBOL_CUSTOM) ||
      SymbolInfoInteger(symbol,SYMBOL_TRADE_MODE)!=SYMBOL_TRADE_MODE_DISABLED)return;
   for(long chart=ChartFirst();chart>=0;chart=ChartNext(chart))
      if(chart!=closedChart && ChartSymbol(chart)==symbol)return;
   SymbolSelect(symbol,false);
   CustomSymbolDelete(symbol);
}
void RecoverOrphanLabCharts()
{
   static ulong last=0;ulong now=GetTickCount64();
   if(last>0 && now-last<500)return;last=now;
   for(long chart=ChartFirst();chart>=0;) {
      long next=ChartNext(chart);
      if(chart!=labChart && IsLabDisplay(chart)) {
         int slot=-1;
         for(int i=0;i<ArraySize(labObservedCharts);i++)if(labObservedCharts[i]==chart){slot=i;break;}
         if(slot<0) {
            slot=ArraySize(labObservedCharts);ArrayResize(labObservedCharts,slot+1);
            ArrayResize(labObservedLeases,slot+1);ArrayResize(labObservedAt,slot+1);
            labObservedCharts[slot]=chart;labObservedLeases[slot]="";labObservedAt[slot]=now;
         }
         string owner[];string value="";
         if(StringSplit(ObjectGetString(chart,"AGReplay_Owner",OBJPROP_TEXT),'\t',owner)==4 &&
            ChartSymbol(chart)=="AGLAB_"+StringSubstr(owner[0],0,20)) {
            string path="AutoGuardLab\\chart-"+owner[1]+".lease";
            int f=FileOpen(path,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
            if(f!=INVALID_HANDLE) {
               value=FileReadString(f);FileClose(f);
               if(StringFind(value,owner[0]+"\t"+owner[2]+"\t")!=0)value="";
            }
         }
         if(value!="" && value!=labObservedLeases[slot]) {
            labObservedLeases[slot]=value;labObservedAt[slot]=now;
         }
         if(now-labObservedAt[slot]>5000) {
            string symbol=ChartSymbol(chart);
            bool selected=(bool)ChartGetInteger(chart,CHART_BRING_TO_TOP);
            long target=ArraySize(owner)==4 ? StringToInteger(owner[3]) : ChartID();
            if(ChartSymbol(target)=="" || IsLabDisplay(target))target=ChartID();
            if(ChartClose(chart)) {
               labObservedCharts[slot]=0;
               if(selected)ChartSetInteger(target,CHART_BRING_TO_TOP,true);
               CleanupLabSymbol(symbol,chart);
            }
         }
      }
      chart=next;
   }
   int keep=0;
   for(int i=0;i<ArraySize(labObservedCharts);i++) {
      long ch=labObservedCharts[i];
      if(ch>0 && ch!=labChart && ChartSymbol(ch)!="" && IsLabDisplay(ch)) {
         if(keep!=i) {
            labObservedCharts[keep]=labObservedCharts[i];
            labObservedLeases[keep]=labObservedLeases[i];
            labObservedAt[keep]=labObservedAt[i];
         }
         keep++;
      }
   }
   if(keep<ArraySize(labObservedCharts)) {
      ArrayResize(labObservedCharts,keep);
      ArrayResize(labObservedLeases,keep);
      ArrayResize(labObservedAt,keep);
   }
}
bool CloseLabReplay()
{
   if(labChart==0)return true;
   string symbol=ChartSymbol(labChart);
   if(symbol=="AGLAB_"+StringSubstr(labRun,0,20) && (bool)SymbolInfoInteger(symbol,SYMBOL_CUSTOM) &&
      SymbolInfoInteger(symbol,SYMBOL_TRADE_MODE)==SYMBOL_TRADE_MODE_DISABLED) {
      bool selected=(bool)ChartGetInteger(labChart,CHART_BRING_TO_TOP);
      if(!ChartClose(labChart))return false;
      // Only replace the replay selection. Never steal a different live tab.
      if(selected && labReturnChart!=0 && ChartSymbol(labReturnChart)!="")
         ChartSetInteger(labReturnChart,CHART_BRING_TO_TOP,true);
      CleanupLabSymbol(symbol,labChart);
   }
   labChart=0;labAckStatus="";return true;
}
void CheckLabLease()
{
   if(labChart==0 || labRun=="")return;
   string path="AutoGuardLab\\chart-"+IntegerToString(ChartID())+".lease";
   int f=FileOpen(path,FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
   if(f!=INVALID_HANDLE) {
      string value=FileReadString(f);FileClose(f);
      if(StringFind(value,labRun+"\t"+sidebarSession+"\t")==0 && value!=labLeaseValue) {
         labLeaseValue=value;labLeaseSeen=GetTickCount64();
      }
   }
   if(GetTickCount64()-labLeaseSeen>3000) {
      labPendingControl=labRun+"\t"+IntegerToString((long)GetMicrosecondCount())+"\tstop\t"+IntegerToString(labInterval)+"\n";
      labClosedRun=labRun;FlushLabControl();if(CloseLabReplay())LabAck(labRun,labRevision,"OK");
   }
}
void FlushLabControl()
{
   if(labPendingControl=="")return;
   string path="AutoGuardLab\\chart-"+IntegerToString(ChartID())+".control";
   int f=FileOpen(path+".tmp",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f==INVALID_HANDLE)return;
   FileWriteString(f,labPendingControl);FileClose(f);
   if(FileMove(path+".tmp",FILE_COMMON,path,FILE_COMMON|FILE_REWRITE))labPendingControl="";
}
void LabControls(string state,int interval,int index,int total,string error)
{
   labPlayback=state;labInterval=interval;
   string labels[]={"Play","Pause","Next","Slower","Faster","Stop"};
   for(int i=0;i<6;i++) {
      string name="AGReplay_"+labels[i];
      if(ObjectFind(labChart,name)<0)ObjectCreate(labChart,name,OBJ_BUTTON,0,0,0);
      ObjectSetInteger(labChart,name,OBJPROP_XDISTANCE,12+i*78);ObjectSetInteger(labChart,name,OBJPROP_YDISTANCE,65);
      ObjectSetInteger(labChart,name,OBJPROP_XSIZE,72);ObjectSetInteger(labChart,name,OBJPROP_YSIZE,25);
      ObjectSetString(labChart,name,OBJPROP_TEXT,labels[i]);ObjectSetInteger(labChart,name,OBJPROP_FONTSIZE,10);
      ObjectSetInteger(labChart,name,OBJPROP_COLOR,clrWhite);ObjectSetInteger(labChart,name,OBJPROP_BGCOLOR,C'35,56,70');
      ObjectSetInteger(labChart,name,OBJPROP_BORDER_COLOR,C'65,90,110');ObjectSetInteger(labChart,name,OBJPROP_SELECTABLE,false);
      ObjectSetInteger(labChart,name,OBJPROP_ZORDER,20);
   }
   string label="AGReplay_State";
   if(ObjectFind(labChart,label)<0)ObjectCreate(labChart,label,OBJ_LABEL,0,0,0);
   ObjectSetInteger(labChart,label,OBJPROP_XDISTANCE,12);ObjectSetInteger(labChart,label,OBJPROP_YDISTANCE,96);
   ObjectSetInteger(labChart,label,OBJPROP_COLOR,state=="playing" ? clrMediumSeaGreen : clrGold);
   ObjectSetInteger(labChart,label,OBJPROP_FONTSIZE,11);
   string text=state+" | Candle "+IntegerToString(index)+" / "+IntegerToString(total)+" | "+DoubleToString(interval/1000.0,2)+"s / phase";
   if(state=="stopped" || state=="complete")text+=" | Start a new test in Indicator Lab";
   if(error!="")text+=" | "+error;
   ObjectSetString(labChart,label,OBJPROP_TEXT,text);
}
void PollLabControls()
{
   FlushLabControl();
   if(labClosedRun==labRun && labRun!="") {CloseLabReplay();return;}
   CheckLabLease();
   if(labChart==0 || labRun=="" || ChartSymbol(labChart)=="")return;
   string labels[]={"Play","Pause","Next","Slower","Faster","Stop"};
   string actions[]={"play","pause","step","speed","speed","stop"};
   for(int i=0;i<6;i++) {
      string name="AGReplay_"+labels[i];
      if(!ObjectGetInteger(labChart,name,OBJPROP_STATE))continue;
      ObjectSetInteger(labChart,name,OBJPROP_STATE,false);
      if(labPlayback=="stopped" || labPlayback=="complete")continue;
      int interval=labInterval;
      if(i==3)interval=(int)MathMin(5000,interval*2);
      if(i==4)interval=(int)MathMax(150,interval/2);
      labPendingControl=labRun+"\t"+IntegerToString((long)GetMicrosecondCount())+"\t"+actions[i]+"\t"+IntegerToString(interval)+"\n";
      if(i==5) {
         // Respond on this timer tick, without waiting for Python or a frame.
         labClosedRun=labRun;FlushLabControl();CloseLabReplay();return;
      }
   }
   FlushLabControl();
}
string LabFramePath() { return "AutoGuardLab\\chart-"+IntegerToString(ChartID())+".frame"; }
void LabAck(string run,long revision,string status)
{
   string path="AutoGuardLab\\chart-"+IntegerToString(ChartID())+".ack";
   if(run==labAckRun && revision==labAckRevision && status==labAckStatus && FileIsExist(path,FILE_COMMON))return;
   int f=FileOpen(path+".tmp",FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,0,CP_UTF8);
   if(f==INVALID_HANDLE) return;
   string evidence="";
   if(status=="OK" && labChart==0)
      evidence="\tCLOSED\t"+IntegerToString(labReturnChart)+"\t"+ChartSymbol(labReturnChart);
   if(status=="OK" && labChart!=0) {
      string symbol=ChartSymbol(labChart);
      evidence="\t"+symbol+"\t"+IntegerToString(iTime(symbol,PERIOD_M1,0))+"\t"+
         DoubleToString(iHigh(symbol,PERIOD_M1,0),8)+"\t"+DoubleToString(iLow(symbol,PERIOD_M1,0),8)+"\t"+
         DoubleToString(iClose(symbol,PERIOD_M1,0),8)+"\t"+IntegerToString(SymbolInfoInteger(symbol,SYMBOL_TRADE_MODE))+"\t"+
         IntegerToString(ObjectsTotal(labChart,0,-1))+"\t"+IntegerToString(ChartGetInteger(labChart,CHART_MODE))+"\t"+
         IntegerToString(ChartGetInteger(labChart,CHART_SHOW_VOLUMES))+"\t"+IntegerToString(ChartGetInteger(labChart,CHART_COLOR_CANDLE_BULL))+"\t"+
         IntegerToString(ChartGetInteger(labChart,CHART_COLOR_CANDLE_BEAR))+"\t"+ObjectGetString(labChart,"AGReplay_State",OBJPROP_TEXT)+"\t"+
         DoubleToString(ChartGetDouble(labChart,CHART_FIXED_MIN),8)+"\t"+DoubleToString(ChartGetDouble(labChart,CHART_FIXED_MAX),8);
   }
   FileWriteString(f,run+"\t"+IntegerToString(revision)+"\t"+status+evidence+"\n");FileClose(f);
   if(FileMove(path+".tmp",FILE_COMMON,path,FILE_COMMON|FILE_REWRITE)) {
      labAckRun=run;labAckRevision=revision;labAckStatus=status;
   }
}
ENUM_TIMEFRAMES LabPeriod(int seconds)
{
   switch(seconds) {
      case 60:return PERIOD_M1; case 300:return PERIOD_M5; case 900:return PERIOD_M15;
      case 1800:return PERIOD_M30; case 3600:return PERIOD_H1; case 14400:return PERIOD_H4;
      case 86400:return PERIOD_D1; case 604800:return PERIOD_W1;
   }
   return PERIOD_CURRENT;
}
void PollLabReplay()
{
   static ulong last=0;ulong now=GetTickCount64();
   if(now-last<100) return;last=now;
   int f=FileOpen(LabFramePath(),FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,0,CP_UTF8);
   if(f==INVALID_HANDLE) return;
   string header[];int count=StringSplit(FileReadString(f),'\t',header);
   if(count!=9) {FileClose(f);return;}
   string run=header[0];long revision=StringToInteger(header[1]);
   int seconds=(int)StringToInteger(header[5]),n=(int)StringToInteger(header[8]);
   ENUM_TIMEFRAMES period=LabPeriod(seconds);
   if(StringLen(run)!=32 || header[2]!=sidebarSession || StringToInteger(header[3])<(long)TimeGMT() ||
      revision<1 || n<1 || n>240 || period==PERIOD_CURRENT) {FileClose(f);return;}
   for(int i=0;i<32;i++) {ushort c=StringGetCharacter(run,i);if(!((c>='0' && c<='9') || (c>='a' && c<='f'))) {FileClose(f);return;}}
   // Terminal states need no candle parsing, custom-rate update or redraw.
   // The tombstone prevents queued frames from reopening a stopped run.
   if(header[4]=="dispose" || header[4]=="stopped" || header[4]=="complete" || run==labClosedRun) {
      FileClose(f);
      if(run==labRun && !CloseLabReplay())return;
      labClosedRun=run;labRun=run;labRevision=revision;LabAck(run,revision,"OK");return;
   }
   if(run==labRun && revision<=labRevision) {
      FileClose(f);
      // Retry the acknowledgement too: Python can briefly hold the previous
      // ack open on Windows. A failed FileMove must not strand the replay.
      if(revision==labRevision)LabAck(run,revision,ChartSymbol(labChart)=="AGLAB_"+StringSubstr(run,0,20) ? "OK" : "Replay chart was closed or changed. Start a new replay.");
      return;
   }
   MqlRates rates[];ArrayResize(rates,n);bool valid=true;
   for(int i=0;i<n;i++) {
      string row[];
      if(StringSplit(FileReadString(f),'\t',row)!=5) {valid=false;break;}
      ZeroMemory(rates[i]);rates[i].time=(datetime)StringToInteger(row[0]);
      rates[i].open=StringToDouble(row[1]);rates[i].high=StringToDouble(row[2]);
      rates[i].low=StringToDouble(row[3]);rates[i].close=StringToDouble(row[4]);rates[i].tick_volume=1;
      if(rates[i].time<=0 || rates[i].time%60!=0 || rates[i].low<=0 ||
         rates[i].high<MathMax(rates[i].open,rates[i].close) || rates[i].low>MathMin(rates[i].open,rates[i].close) ||
         (i>0 && rates[i].time<=rates[i-1].time)) valid=false;
   }
   int segments=valid ? (int)StringToInteger(FileReadString(f)) : -1;
   string lines[];
   if(segments<0 || segments>2000)valid=false;
   else {ArrayResize(lines,segments);for(int i=0;i<segments;i++)lines[i]=FileReadString(f);}
   string title=FileReadString(f),active[],playback[];int activeCount=StringSplit(FileReadString(f),'\t',active);
   int playbackCount=StringSplit(FileReadString(f),'\t',playback);FileClose(f);
   if(!valid) {LabAck(run,revision,"Invalid observed candle frame");return;}
   string symbol="AGLAB_"+StringSubstr(run,0,20);
   if(run!=labRun) {
      labReturnChart=ChartID();
      for(long chart=ChartFirst();chart>=0;chart=ChartNext(chart))
         if(StringFind(ChartSymbol(chart),"AGLAB_")!=0 && ChartGetInteger(chart,CHART_BRING_TO_TOP)) {labReturnChart=chart;break;}
      // Unique read-only symbol: no quotes/history copied from a broker chart.
      if(!CustomSymbolCreate(symbol,"AutoGuard Lab")) {LabAck(run,revision,"Cannot create replay symbol");return;}
      double point=StringToDouble(header[6]),tick=StringToDouble(header[7]);
      int digits=0;double precision=MathMin(point,tick);
      while(digits<8 && MathAbs(precision-NormalizeDouble(precision,digits))>1e-12)digits++;
      if(point<=0 || tick<=0 || !CustomSymbolSetInteger(symbol,SYMBOL_DIGITS,digits) ||
         !CustomSymbolSetDouble(symbol,SYMBOL_POINT,point) || !CustomSymbolSetDouble(symbol,SYMBOL_TRADE_TICK_SIZE,tick) ||
         !CustomSymbolSetInteger(symbol,SYMBOL_TRADE_MODE,SYMBOL_TRADE_MODE_DISABLED) || !SymbolSelect(symbol,true))
      {LabAck(run,revision,"Cannot configure read-only replay symbol");return;}
      if(CustomRatesUpdate(symbol,rates)!=n) {LabAck(run,revision,"Cannot publish observed candles");return;}
      // Replace only AutoGuard's trading-disabled replay tabs. Broker charts
      // and their attached protection EAs are untouched.
      for(long chart=ChartFirst();chart>=0;) {
         long next=ChartNext(chart);string old=ChartSymbol(chart);
         if(StringFind(old,"AGLAB_")==0 && (bool)SymbolInfoInteger(old,SYMBOL_CUSTOM) &&
            SymbolInfoInteger(old,SYMBOL_TRADE_MODE)==SYMBOL_TRADE_MODE_DISABLED && ChartClose(chart) && old!=symbol)
            CleanupLabSymbol(old,chart);
         chart=next;
      }
      labChart=ChartOpen(symbol,period);
      if(labChart==0) {LabAck(run,revision,"Cannot open replay chart");return;}
      labRun=run;labRevision=0;labLeaseSeen=GetTickCount64();labLeaseValue="";
      ObjectCreate(labChart,"AGReplay_Owner",OBJ_LABEL,0,0,0);
      ObjectSetString(labChart,"AGReplay_Owner",OBJPROP_TEXT,run+"\t"+IntegerToString(ChartID())+"\t"+sidebarSession+"\t"+IntegerToString(labReturnChart));
      ObjectSetInteger(labChart,"AGReplay_Owner",OBJPROP_TIMEFRAMES,OBJ_NO_PERIODS);
      ChartSetInteger(labChart,CHART_MODE,CHART_CANDLES);
      ChartSetInteger(labChart,CHART_AUTOSCROLL,true);
      ChartSetInteger(labChart,CHART_SHIFT,true);
      ChartSetInteger(labChart,CHART_SHOW_ONE_CLICK,false);
      ChartSetInteger(labChart,CHART_SHOW_TRADE_LEVELS,false);
      ChartSetInteger(labChart,CHART_SHOW_GRID,false);
      ChartSetInteger(labChart,CHART_SHOW_VOLUMES,CHART_VOLUME_HIDE);
      ChartSetInteger(labChart,CHART_COLOR_BACKGROUND,C'12,20,30');
      ChartSetInteger(labChart,CHART_COLOR_FOREGROUND,C'210,222,234');
      ChartSetInteger(labChart,CHART_COLOR_CANDLE_BULL,clrMediumSeaGreen);
      ChartSetInteger(labChart,CHART_COLOR_CANDLE_BEAR,clrTomato);
      ChartSetInteger(labChart,CHART_COLOR_CHART_UP,clrMediumSeaGreen);
      ChartSetInteger(labChart,CHART_COLOR_CHART_DOWN,clrTomato);
      ChartSetInteger(labChart,CHART_SCALE,3);
   } else {
      if(ChartSymbol(labChart)!=symbol) {LabAck(run,revision,"Replay chart was closed or changed. Start a new replay.");return;}
      if(CustomRatesUpdate(symbol,rates)!=n) {LabAck(run,revision,"Cannot update observed candles");return;}
   }
   ObjectsDeleteAll(labChart,"AGLab_");
   double displayLow=rates[0].low,displayHigh=rates[0].high;
   for(int i=1;i<n;i++){displayLow=MathMin(displayLow,rates[i].low);displayHigh=MathMax(displayHigh,rates[i].high);}
   for(int i=0;i<segments;i++) {
      string row[];if(StringSplit(lines[i],'\t',row)!=4)continue;
      datetime left=(datetime)StringToInteger(row[0]),right=(datetime)StringToInteger(row[1]);
      double price=StringToDouble(row[2]);string label=row[3],name="AGLab_"+IntegerToString(i);
      if(price<=0 || !MathIsValidNumber(price))continue;
      displayLow=MathMin(displayLow,price);displayHigh=MathMax(displayHigh,price);
      color c=label=="SL" ? clrTomato : label=="TP" ? clrMediumSeaGreen : label=="EXIT" ? clrGold : clrDeepSkyBlue;
      if(right<=left)right=left+seconds/2;
      ObjectCreate(labChart,name,OBJ_TREND,0,left,price,right,price);
      ObjectSetInteger(labChart,name,OBJPROP_RAY_RIGHT,false);
      ObjectSetInteger(labChart,name,OBJPROP_COLOR,c);
      ObjectSetInteger(labChart,name,OBJPROP_WIDTH,2);
      ObjectSetInteger(labChart,name,OBJPROP_SELECTABLE,false);
      ObjectSetString(labChart,name,OBJPROP_TOOLTIP,label+" (simulated) "+DoubleToString(price,8));
      ObjectCreate(labChart,name+"label",OBJ_TEXT,0,left,price);
      ObjectSetString(labChart,name+"label",OBJPROP_TEXT,label);
      ObjectSetInteger(labChart,name+"label",OBJPROP_COLOR,c);
      ObjectSetInteger(labChart,name+"label",OBJPROP_SELECTABLE,false);
   }
   if(activeCount==3) for(int i=0;i<3;i++) {
      double price=StringToDouble(active[i]);if(price<=0 || !MathIsValidNumber(price))continue;
      displayLow=MathMin(displayLow,price);displayHigh=MathMax(displayHigh,price);
      string label=i==0 ? "ENTRY" : i==1 ? "SL" : "TP",name="AGLab_Current"+label;
      color c=i==0 ? clrDeepSkyBlue : i==1 ? clrTomato : clrMediumSeaGreen;
      ObjectCreate(labChart,name,OBJ_HLINE,0,0,price);
      ObjectSetInteger(labChart,name,OBJPROP_COLOR,c);ObjectSetInteger(labChart,name,OBJPROP_STYLE,STYLE_DASH);
      ObjectSetInteger(labChart,name,OBJPROP_SELECTABLE,false);
      ObjectSetString(labChart,name,OBJPROP_TEXT,"Current simulated "+label);
      ObjectSetString(labChart,name,OBJPROP_TOOLTIP,"Current simulated "+label+" "+DoubleToString(price,8));
   }
   // MT5 autoscaling ignores graphical trade levels. Include every observed
   // SL/TP segment and allow space above price for the playback controls.
   double padding=MathMax(displayHigh-displayLow,SymbolInfoDouble(symbol,SYMBOL_POINT)*20);
   ChartSetInteger(labChart,CHART_SCALEFIX,true);
   ChartSetDouble(labChart,CHART_FIXED_MIN,displayLow-padding*.06);
   ChartSetDouble(labChart,CHART_FIXED_MAX,displayHigh+padding*.22);
   if(playbackCount>=4)LabControls(playback[0],(int)StringToInteger(playback[1]),(int)StringToInteger(playback[2]),(int)StringToInteger(playback[3]),playbackCount>4 ? playback[4] : "");
   ChartSetString(labChart,CHART_COMMENT,"AutoGuard sequential replay | "+title+"\nOnly reached candles. Open then close; no recorded intrabar ticks. Playback runs independently of the dashboard.");
   ChartRedraw(labChart);labRevision=revision;LabAck(run,revision,"OK");
}
