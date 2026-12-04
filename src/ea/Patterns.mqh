// Five alternating, confirmed swings. Candidates are descriptive, never entry signals.
struct PatternSwing { int bar; double price; bool high; };

bool HeadShouldersShape(double left,double neck1,double head,double neck2,double right,
                       int leftSpan,int rightSpan,double atr)
{
   if(atr<=0 || leftSpan<1 || rightSpan<1) return false;
   if(head-MathMax(left,right)<0.5*atr || MathAbs(left-right)>0.75*atr) return false;
   if(MathMin(left,right)-MathMax(neck1,neck2)<0.5*atr) return false;
   if(MathAbs(neck1-neck2)>atr) return false;
   return MathMax(leftSpan,rightSpan)<=3*MathMin(leftSpan,rightSpan);
}

double PatternNeckline(int bar,int first,double p1,int second,double p2)
{
   return p1+(p2-p1)*(double)(bar-first)/(second-first);
}

void PatternLine(string name,datetime t1,double p1,datetime t2,double p2,color ink,bool dotted=false)
{
   OverlayObject(0,name,OBJ_TREND,0,t1,p1,t2,p2);
   OverlayInteger(0,name,OBJPROP_COLOR,ink);
   OverlayInteger(0,name,OBJPROP_STYLE,dotted ? STYLE_DOT : STYLE_SOLID);
   OverlayInteger(0,name,OBJPROP_WIDTH,1);
   OverlayInteger(0,name,OBJPROP_RAY_RIGHT,false);
   OverlayInteger(0,name,OBJPROP_SELECTABLE,false);
}

void UpdateHeadShoulders(MqlRates &rates[],int count,double atr,double width)
{
   PatternSwing swings[];
   // Series index decreases as time advances; both neighbours must be closed candles.
   for(int i=count-InpPivotBars-1;i>=InpPivotBars;i--)
   {
      bool high=true,low=true;
      for(int j=1;j<=InpPivotBars;j++)
      {
         if(rates[i].high<=rates[i-j].high || rates[i].high<=rates[i+j].high) high=false;
         if(rates[i].low>=rates[i-j].low || rates[i].low>=rates[i+j].low) low=false;
      }
      if(high==low) continue; // Outside bars have ambiguous intrabar swing ordering.
      int n=ArraySize(swings);
      double price=high ? rates[i].high : rates[i].low;
      if(n>0 && swings[n-1].high==high)
      {
         if(high ? price<=swings[n-1].price : price>=swings[n-1].price) continue;
         n--;
      }
      else ArrayResize(swings,n+1);
      swings[n].bar=i; swings[n].price=price; swings[n].high=high;
   }
   bool drawn[2]={false,false};
   for(int s=ArraySize(swings)-5;s>=0;s--)
   {
      bool inverse=!swings[s].high;
      int side=inverse ? 1 : 0;
      PatternSwing ls=swings[s], n1=swings[s+1], head=swings[s+2], n2=swings[s+3], rs=swings[s+4];
      // Use the shared history, including intact patterns older than 80 candles.
      double sign=inverse ? -1.0 : 1.0;
      if(!HeadShouldersShape(sign*ls.price,sign*n1.price,sign*head.price,sign*n2.price,sign*rs.price,
                            ls.bar-head.bar,head.bar-rs.bar,atr)) continue;
      // Require an approach into the left shoulder, rather than a random sideways triple.
      int approach=MathMin(count-1,ls.bar+MathMax(InpPivotBars*2,ls.bar-head.bar));
      if(sign*(ls.price-rates[approach].close)<atr) continue;
      bool invalid=false,confirmed=false;
      for(int j=rs.bar-1;j>=0;j--)
      {
         if(sign*(rates[j].close-head.price)>width) { invalid=true; break; }
         double neckline=PatternNeckline(j,n1.bar,n1.price,n2.bar,n2.price);
         if(sign*(rates[j].close-neckline)<-width) confirmed=true;
      }
      if(invalid) continue;
      // A historical head passing through the left shoulder must not erase this
      // newly established level. Check breaks only after the right shoulder forms.
      for(int shoulder=0;shoulder<2;shoulder++)
      {
         double level=shoulder==0 ? ls.price : rs.price;
         bool broken=false;
         for(int j=rs.bar-1;j>=0;j--)
            if(sign*(rates[j].close-level)>width) { broken=true; break; }
         if(!broken) MergePlanZone(level-width,level+width,inverse,true,0,rates[rs.bar-InpPivotBars].time);
      }
      if(!InpShowZones) continue;
      // Drawing limits never discard older intact supporting structure.
      if(drawn[side]) continue;
      drawn[side]=true;
      string name=prefix+"Pattern_"+(inverse ? "Inverse_" : "Top_");
      color ink=inverse ? C'80,201,164' : C'238,124,143';
      for(int k=0;k<4;k++)
         PatternLine(name+"Leg"+IntegerToString(k),rates[swings[s+k].bar].time,swings[s+k].price,
                     rates[swings[s+k+1].bar].time,swings[s+k+1].price,ink);
      PatternLine(name+"Neckline",rates[n1.bar].time,n1.price,rates[0].time,
                  PatternNeckline(0,n1.bar,n1.price,n2.bar,n2.price),ink,true);
      for(int k=0;k<3;k++)
      {
         PatternSwing point=swings[s+k*2];
         string label=name+"Label"+IntegerToString(k);
         OverlayObject(0,label,OBJ_TEXT,0,rates[point.bar].time,point.price+sign*atr*0.18);
         OverlayString(0,label,OBJPROP_TEXT,k==0 ? "LS" : (k==1 ? (inverse ? "Inverse H&S" : "H&S")+(confirmed ? " neckline broken" : " potential") : "RS"));
         OverlayInteger(0,label,OBJPROP_COLOR,ink);
         OverlayInteger(0,label,OBJPROP_FONTSIZE,8);
         OverlayInteger(0,label,OBJPROP_ANCHOR,inverse ? ANCHOR_UPPER : ANCHOR_LOWER);
         OverlayInteger(0,label,OBJPROP_SELECTABLE,false);
         OverlayString(0,label,OBJPROP_TOOLTIP,"Closed chart-timeframe swings; LS/RS = shoulders. "+
                         (confirmed ? "A later closed candle crossed the neckline." : "Potential pattern: no neckline break yet.")+" Manual entries only.");
      }
   }
}
