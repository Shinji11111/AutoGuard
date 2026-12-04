// AutoGuard support/resistance adaptation of Smart Money Concepts [LuxAlgo].
// Original Pine script: © LuxAlgo, CC BY-NC-SA 4.0.
// https://creativecommons.org/licenses/by-nc-sa/4.0/
// Changes: symmetric confirmed pivots, closed bars only, bounded replay,
// raw non-volatile order-block candles and full-fill FVG retirement.
#define SMC_OB 1
#define SMC_EQ 2
#define SMC_FVG 4
struct SMCZone { double low; double high; bool support; int source; int formedBar; };
struct SMCBreak { int pivot; int bar; double level; bool bullish; bool change; int tier; };

void SMCAdd(SMCZone &zones[],double low,double high,bool support,int source,int formedBar)
{
   if(low<=0 || high<=low) return;
   int n=ArraySize(zones); ArrayResize(zones,n+1);
   zones[n].low=low; zones[n].high=high; zones[n].support=support; zones[n].source=source;
   zones[n].formedBar=formedBar;
}

// rates[0] is the newest COMPLETED candle. No forming candle is accepted.
void SMCBuild(const MqlRates &rates[],int count,double atr,double width,
              int internalBars,int swingBars,double equalATR,double gapATR,
              bool orderBlocks,bool equalLevels,bool gaps,bool closeMitigation,
              SMCZone &zones[],SMCBreak &breaks[])
{
   ArrayResize(zones,0); ArrayResize(breaks,0);
   if(count<3 || atr<=0 || width<=0) return;
   // Invalidate before adding new candidates. Wicks fully filling FVGs retire them.
   int highPivot[2],lowPivot[2],bias[2]; bool highCrossed[2],lowCrossed[2];
   for(int t=0;t<2;t++) { highPivot[t]=-1; lowPivot[t]=-1; bias[t]=0; highCrossed[t]=false; lowCrossed[t]=false; }
   for(int b=count-1;b>=0;b--)
   {
      for(int z=ArraySize(zones)-1;z>=0;z--)
      {
         double lo=closeMitigation && zones[z].source==SMC_OB ? rates[b].close : rates[b].low;
         double hi=closeMitigation && zones[z].source==SMC_OB ? rates[b].close : rates[b].high;
         bool filled=zones[z].source==SMC_FVG;
         bool broken=zones[z].support ? (filled ? lo<=zones[z].low : lo<zones[z].low) : (filled ? hi>=zones[z].high : hi>zones[z].high);
         if(!broken) continue;
         // Tier 2 is an advisory sweep: a completed wick takes the pool's far
         // edge and the same candle closes back beyond the entire pool.
         if(zones[z].source==SMC_EQ && b+1<count &&
            (zones[z].support ? rates[b].close>=zones[z].high : rates[b].close<=zones[z].low))
         {
            int n=ArraySize(breaks); ArrayResize(breaks,n+1);
            breaks[n].pivot=b+1; breaks[n].bar=b;
            breaks[n].level=zones[z].support ? zones[z].low : zones[z].high;
            breaks[n].bullish=zones[z].support; breaks[n].change=true; breaks[n].tier=2;
         }
         for(int k=z;k<ArraySize(zones)-1;k++) zones[k]=zones[k+1];
         ArrayResize(zones,ArraySize(zones)-1);
      }
      for(int t=0;t<2;t++)
      {
         int length=t==0 ? internalBars : swingBars;
         int p=b+length;
         if(p+length<count)
         {
            bool high=true,low=true;
            for(int j=1;j<=length;j++)
            {
               if(rates[p].high<=rates[p-j].high || rates[p].high<=rates[p+j].high) high=false;
               if(rates[p].low>=rates[p-j].low || rates[p].low>=rates[p+j].low) low=false;
            }
            if(high)
            {
               if(t==0 && equalLevels && highPivot[t]>=0 && MathAbs(rates[p].high-rates[highPivot[t]].high)<=equalATR*atr)
               {
                  double top=MathMax(rates[p].high,rates[highPivot[t]].high)+width;
                  bool intact=true;
                  for(int j=highPivot[t]-1;j>=b;j--) if(rates[j].high>top) intact=false;
                  if(intact) SMCAdd(zones,MathMin(rates[p].high,rates[highPivot[t]].high)-width,top,false,SMC_EQ,b);
               }
               highPivot[t]=p; highCrossed[t]=false;
            }
            if(low)
            {
               if(t==0 && equalLevels && lowPivot[t]>=0 && MathAbs(rates[p].low-rates[lowPivot[t]].low)<=equalATR*atr)
               {
                  double bottom=MathMin(rates[p].low,rates[lowPivot[t]].low)-width;
                  bool intact=true;
                  for(int j=lowPivot[t]-1;j>=b;j--) if(rates[j].low<bottom) intact=false;
                  if(intact) SMCAdd(zones,bottom,MathMax(rates[p].low,rates[lowPivot[t]].low)+width,true,SMC_EQ,b);
               }
               lowPivot[t]=p; lowCrossed[t]=false;
            }
         }
         for(int side=0;side<2;side++)
         {
            bool bull=side==0;
            int pivot=bull ? highPivot[t] : lowPivot[t];
            if(pivot<0 || b+1>=count || (bull ? highCrossed[t] : lowCrossed[t])) continue;
            double level=bull ? rates[pivot].high : rates[pivot].low;
            bool crossed=bull ? rates[b].close>level && rates[b+1].close<=level : rates[b].close<level && rates[b+1].close>=level;
            if(!crossed) continue;
            int n=ArraySize(breaks); ArrayResize(breaks,n+1);
            breaks[n].pivot=pivot; breaks[n].bar=b; breaks[n].level=level;
            breaks[n].bullish=bull; breaks[n].change=bias[t]==(bull ? -1 : 1); breaks[n].tier=t;
            bias[t]=bull ? 1 : -1;
            if(bull) highCrossed[t]=true; else lowCrossed[t]=true;
            if(!orderBlocks) continue;
            int best=-1;
            for(int j=pivot;j>b;j--)
            {
               if(rates[j].high-rates[j].low>=2*atr) continue;
               if(best<0) best=j;
               else if(bull ? rates[j].low<rates[best].low : rates[j].high>rates[best].high) best=j;
            }
            if(best>=0)
            {
               bool intact=true;
               for(int j=best-1;j>=b;j--)
                  if(bull ? (closeMitigation ? rates[j].close : rates[j].low)<rates[best].low : (closeMitigation ? rates[j].close : rates[j].high)>rates[best].high) intact=false;
               if(intact) SMCAdd(zones,rates[best].low,rates[best].high,bull,SMC_OB,b);
            }
         }
      }
      if(gaps && b+2<count)
      {
         if(rates[b].low-rates[b+2].high>gapATR*atr && rates[b+1].close>rates[b+2].high && rates[b+1].close>rates[b+1].open)
            SMCAdd(zones,rates[b+2].high,rates[b].low,true,SMC_FVG,b);
         if(rates[b+2].low-rates[b].high>gapATR*atr && rates[b+1].close<rates[b+2].low && rates[b+1].close<rates[b+1].open)
            SMCAdd(zones,rates[b].high,rates[b+2].low,false,SMC_FVG,b);
      }
   }
}

void UpdateSmartMoney(const MqlRates &rates[],int count,double atr,double width)
{
   SMCZone zones[]; SMCBreak breaks[];
   SMCBuild(rates,count,atr,width,InpSMCInternalBars,InpSMCSwingBars,InpSMCEqualATR,InpSMCGapATR,
            InpSMCOrderBlocks,InpSMCEqualLevels,InpSMCFairValueGaps,InpSMCCloseMitigation,zones,breaks);
   for(int i=0;i<ArraySize(zones);i++) MergePlanZone(zones[i].low,zones[i].high,zones[i].support,false,zones[i].source,rates[zones[i].formedBar].time);
   if(!InpShowZones) return;
   // Event-label limits do not restrict detection or active price overlays.
   for(int side=0;side<2;side++) for(int i=ArraySize(breaks)-1;i>=0;i--)
   {
      SMCBreak event=breaks[i];
      if(event.tier!=2 || event.bullish!=(side==0) || event.bar>80) continue;
      string name=prefix+"SMC_Sweep_"+IntegerToString(side);
      color ink=event.bullish ? C'80,201,164' : C'238,124,143';
      OverlayObject(0,name,OBJ_ARROW,0,rates[event.bar].time,event.bullish ? rates[event.bar].low : rates[event.bar].high);
      OverlayInteger(0,name,OBJPROP_ARROWCODE,event.bullish ? 233 : 234);
      OverlayInteger(0,name,OBJPROP_COLOR,ink); OverlayInteger(0,name,OBJPROP_SELECTABLE,false);
      string tag=(event.bullish ? "Sell-side" : "Buy-side")+" sweep + reclaim";
      OverlayString(0,name,OBJPROP_TOOLTIP,tag+" | closed wick crossed "+DoubleToString(event.level,_Digits)+"; close reclaimed the whole EQ pool. Advisory only; no entry trigger.");
      OverlayObject(0,name+"Text",OBJ_TEXT,0,rates[event.bar].time,event.level);
      OverlayString(0,name+"Text",OBJPROP_TEXT,tag); OverlayInteger(0,name+"Text",OBJPROP_COLOR,ink);
      OverlayInteger(0,name+"Text",OBJPROP_FONTSIZE,8); OverlayInteger(0,name+"Text",OBJPROP_SELECTABLE,false);
      break;
   }
   // Latest break per scale, avoiding an unreadable full-history overlay.
   for(int tier=0;tier<2;tier++) for(int i=ArraySize(breaks)-1;i>=0;i--)
   {
      SMCBreak event=breaks[i]; if(event.tier!=tier || event.bar>80) continue;
      string name=prefix+"SMC_"+IntegerToString(tier);
      color ink=event.bullish ? C'80,201,164' : C'238,124,143';
      OverlayObject(0,name,OBJ_TREND,0,rates[event.pivot].time,event.level,rates[event.bar].time,event.level);
      OverlayInteger(0,name,OBJPROP_RAY_RIGHT,false); OverlayInteger(0,name,OBJPROP_COLOR,ink);
      OverlayInteger(0,name,OBJPROP_STYLE,tier==0 ? STYLE_DASH : STYLE_SOLID);
      OverlayInteger(0,name,OBJPROP_SELECTABLE,false); OverlayInteger(0,name,OBJPROP_BACK,true);
      string tag=(tier==0 ? "Internal " : "Swing ")+(event.change ? "CHoCH" : "BOS");
      OverlayString(0,name,OBJPROP_TOOLTIP,tag+" | confirmed closed-candle structure break");
      OverlayObject(0,name+"Text",OBJ_TEXT,0,rates[event.bar].time,event.level);
      OverlayString(0,name+"Text",OBJPROP_TEXT,tag); OverlayInteger(0,name+"Text",OBJPROP_COLOR,ink);
      OverlayInteger(0,name+"Text",OBJPROP_FONTSIZE,8); OverlayInteger(0,name+"Text",OBJPROP_SELECTABLE,false);
      break;
   }
}
