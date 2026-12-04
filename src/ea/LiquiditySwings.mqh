// AutoGuard adaptation of the user-supplied Liquidity Swings [LuxAlgo].
// Closed chart candles; retain every older intact pool for the shared planner.
#define SMC_LS 8
struct LiquiditySwing { double low; double high; bool support; int formedBar; int touches; double volume; };

void LiquidityBuild(const MqlRates &rates[],int count,int length,bool fullRange,
                    bool volumeFilter,double threshold,bool showHigh,bool showLow,
                    LiquiditySwing &zones[])
{
   ArrayResize(zones,0);
   if(length<1 || count<2*length+1) return;
   for(int b=count-1;b>=0;b--)
   {
      for(int z=ArraySize(zones)-1;z>=0;z--)
      {
         // LuxAlgo uses a CLOSE through the extremity, not a wick sweep.
         bool broken=zones[z].support ? rates[b].close<zones[z].low : rates[b].close>zones[z].high;
         if(broken)
         {
            for(int k=z;k<ArraySize(zones)-1;k++) zones[k]=zones[k+1];
            ArrayResize(zones,ArraySize(zones)-1); continue;
         }
         // Delayed touch/volume accumulation matches low[length]/high[length].
         int sample=b+length;
         if(sample<count && rates[sample].low<zones[z].high && rates[sample].high>zones[z].low)
         { zones[z].touches++; zones[z].volume+=(double)rates[sample].tick_volume; }
      }
      int p=b+length;
      if(p+length>=count) continue;
      bool high=showHigh,low=showLow;
      for(int j=1;j<=length;j++)
      {
         // Equal older highs/lows are allowed; the most recent tied pivot wins.
         if(rates[p].high<=rates[p-j].high || rates[p].high<rates[p+j].high) high=false;
         if(rates[p].low>=rates[p-j].low || rates[p].low>rates[p+j].low) low=false;
      }
      for(int side=0;side<2;side++)
      {
         bool support=side==1;
         if(support ? !low : !high) continue;
         double lo=support ? rates[p].low : (fullRange ? rates[p].low : MathMax(rates[p].open,rates[p].close));
         double hi=support ? (fullRange ? rates[p].high : MathMin(rates[p].open,rates[p].close)) : rates[p].high;
         if(lo<=0 || hi<=lo) continue;
         int n=ArraySize(zones); ArrayResize(zones,n+1);
         zones[n].low=lo; zones[n].high=hi; zones[n].support=support;
         zones[n].formedBar=b; zones[n].touches=0; zones[n].volume=0;
      }
   }
   for(int z=ArraySize(zones)-1;z>=0;z--)
   {
      double target=volumeFilter ? zones[z].volume : (double)zones[z].touches;
      if(target>threshold) continue;
      for(int k=z;k<ArraySize(zones)-1;k++) zones[k]=zones[k+1];
      ArrayResize(zones,ArraySize(zones)-1);
   }
}

void UpdateLiquiditySwings(const MqlRates &rates[],int count)
{
   LiquiditySwing zones[];
   LiquidityBuild(rates,count,InpLiquidityPivotBars,InpLiquidityArea==LIQUIDITY_FULL_RANGE,
      InpLiquidityFilter==LIQUIDITY_VOLUME,InpLiquidityThreshold,InpLiquidityHighs,InpLiquidityLows,zones);
   for(int i=0;i<ArraySize(zones);i++)
      MergePlanZone(zones[i].low,zones[i].high,zones[i].support,false,SMC_LS,
         rates[zones[i].formedBar].time,zones[i].touches,zones[i].volume);
}
