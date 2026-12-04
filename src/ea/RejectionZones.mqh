// User-drawn body-to-wick reversal bands. Shared CLOSED rates, newest first.
// Two-bar pivots, compact base, close departure; all newer closes retire breaks.
#define SMC_REJECTION 64

void UpdateRejectionZones(const MqlRates &rates[],int count)
{
   int period=InpATR_Period;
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
   for(int i=MathMin(InpZoneLookback-1,count-MathMax(period,2)-1);i>=2;i--)
   {
      double a=atr[i]; if(a<=0) continue;
      for(int side=0;side<2;side++)
      {
         bool support=side==0,valid=true;
         double price=support ? rates[i].low : rates[i].high;
         for(int j=1;j<=2;j++)
         {
            if(support ? (price>=rates[i+j].low || price>rates[i-j].low) :
                         (price<=rates[i+j].high || price<rates[i-j].high)) { valid=false; break; }
         }
         if(!valid) continue;
         double inner=support ? MathMin(rates[i].open,rates[i].close) : MathMax(rates[i].open,rates[i].close);
         for(int offset=-1;offset<=1;offset+=2)
         {
            int j=i+offset;
            double extreme=support ? rates[j].low : rates[j].high;
            if(MathAbs(extreme-price)<=.25*a)
            {
               double edge=support ? MathMin(rates[j].open,rates[j].close) : MathMax(rates[j].open,rates[j].close);
               inner=support ? MathMax(inner,edge) : MathMin(inner,edge);
            }
         }
         double low=support ? price : inner,high=support ? inner : price;
         if(high-low<.05*a || high-low>a) continue;
         int formed=-1;
         for(int j=i-1;j>=MathMax(0,i-3);j--)
         {
            double departure=support ? rates[j].close-high : low-rates[j].close;
            if(departure>=.5*a) { formed=MathMin(i-2,j); break; }
         }
         if(formed<0) continue;
         for(int j=i-1;j>=0;j--)
            if(support ? rates[j].close<low : rates[j].close>high) { valid=false; break; }
         if(valid)
         {
            datetime known=formed>0 ? rates[formed-1].time : rates[formed].time;
            MergePlanZone(low,high,support,false,SMC_REJECTION,known);
         }
      }
   }
}
