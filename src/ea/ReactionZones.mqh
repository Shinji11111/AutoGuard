// SRLP MarketMap 1.11 reaction-zone adaptation. Shared CLOSED rates, newest first.
// No independent CopyRates, ranking cutoff, retrospective pivot drawing or orders.
#define SMC_REACTION 32

void UpdateReactionZones(const MqlRates &rates[],int count)
{
   int depth=InpPivotBars,period=InpATR_Period,reaction=8;
   double atr[]; ArrayResize(atr,count);
   double previous=0,total=0; int seen=0;
   for(int i=count-1;i>=0;i--)
   {
      double tr=rates[i].high-rates[i].low;
      if(i+1<count) tr=MathMax(tr,MathMax(MathAbs(rates[i].high-rates[i+1].close),MathAbs(rates[i].low-rates[i+1].close)));
      if(seen<period) { total+=tr; seen++; previous=total/seen; }
      else previous=((period-1)*previous+tr)/period;
      atr[i]=previous;
   }
   int confirmation=MathMax(depth,reaction);
   for(int i=count-MathMax(period,depth)-2;i>=confirmation;i--)
   {
      if(atr[i]<=0) continue;
      for(int side=0;side<2;side++)
      {
         bool support=side==0,valid=true;
         double price=support ? rates[i].low : rates[i].high;
         for(int j=1;j<=depth;j++)
         {
            if(support ? (price>=rates[i+j].low || price>rates[i-j].low) :
                         (price<=rates[i+j].high || price<rates[i-j].high)) { valid=false; break; }
         }
         if(!valid) continue;
         double move=0;
         for(int j=i-1;j>=i-reaction;j--)
         {
            if(support ? rates[j].low<price : rates[j].high>price) { valid=false; break; }
            move=MathMax(move,support ? rates[j].high-price : price-rates[j].low);
         }
         if(!valid || move<1.25*atr[i]) continue;
         double low,high;
         if(support) { low=price; high=MathMax(MathMin(MathMax(rates[i].open,rates[i].close),price+.9*atr[i]),price+.12*atr[i]); }
         else { high=price; low=MathMin(MathMax(MathMin(rates[i].open,rates[i].close),price-.9*atr[i]),price-.12*atr[i]); }
         int formed=i-confirmation,breaks=0,visits=0; bool touching=false;
         // Include ALL newer closed bars, including confirmation, for retirement.
         for(int j=i-1;j>=0;j--)
         {
            double displacement=support ? low-rates[j].close : rates[j].close-high;
            breaks=displacement>.07*atr[j] ? breaks+1 : 0;
            if(displacement>=.8*atr[j] || breaks>=2) { valid=false; break; }
            if(j<formed)
            {
               bool touch=rates[j].high>=low && rates[j].low<=high;
               if(touch && !touching) visits++;
               touching=touch;
            }
         }
         // AutoGuard unions surviving sources only; retired components never return.
         if(valid && visits<=5)
         {
            // First knowable bar opening, never the pivot or confirmation candle opening.
            datetime known=formed>0 ? rates[formed-1].time : rates[formed].time;
            MergePlanZone(low,high,support,false,SMC_REACTION,known);
         }
      }
   }
}
