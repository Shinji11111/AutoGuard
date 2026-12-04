// Opposite roles for classical pivot zones only. Shared closed rates, newest first.
#define SMC_ROLE 16

int RoleReversalBar(const MqlRates &rates[],int count,int pivotBar,int pivot,double low,double high,bool wasSupport)
{
   if(pivot<1 || pivotBar>=count || pivotBar<=pivot) return -1;
   int broken=-1,confirmed=-1;
   // Start after the pivot's right-hand confirmation candles have completed.
   for(int b=pivotBar-pivot-1;b>=0;b--)
   {
      double close=rates[b].close;
      if(broken<0)
      {
         if(wasSupport ? close<low : close>high) broken=b;
         continue; // Break and retest must be different completed candles.
      }
      // Failed candidate or retired confirmed flip: no resurrection from price alone.
      if(wasSupport ? close>high : close<low) return -1;
      if(confirmed<0)
      {
         bool touches=rates[b].low<=high && rates[b].high>=low;
         bool rejects=wasSupport ? (close<low && close<rates[b].open) : (close>high && close>rates[b].open);
         if(touches && rejects) confirmed=b;
      }
   }
   return confirmed;
}
