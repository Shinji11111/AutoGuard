#property strict
#property version "1.00"
#property description "EURUSD H1 session momentum. Native orders in the MT5 Strategy Tester only."
#include <Trade/Trade.mqh>

const int BenchHour=12;
const int BenchMode=3;
const int BenchAtrBars=16;
const int BenchImpulseBars=4;
const double BenchThreshold=1.5;
const int BenchStopATR=2;
const double BenchReward=1.75;
const int BenchHold=6;
const double BenchRisk=0.0025;

input bool UseExportPartitions=true;
input double RoundTurnCommissionUSD=7.0;
input int SlippageAllowancePoints=2;
const ulong Magic=2611301206;
const datetime First[3]={1700802000,1758016800,1777006800};
const datetime Last[3]={1758013200,1777003200,1796004000};
CTrade trade;
datetime lastBar=0;
int previousSegment=-1;
int barsSeen=0;

int OnInit()
{
   if(!MQLInfoInteger(MQL_TESTER) || _Period!=PERIOD_H1 ||
      SymbolInfoString(_Symbol,SYMBOL_CURRENCY_BASE)!="EUR" ||
      SymbolInfoString(_Symbol,SYMBOL_CURRENCY_PROFIT)!="USD" ||
      AccountInfoString(ACCOUNT_CURRENCY)!="USD" || _Digits!=5 ||
      RoundTurnCommissionUSD<0 || SlippageAllowancePoints<0) return INIT_PARAMETERS_INCORRECT;
   trade.SetExpertMagicNumber(Magic);
   trade.SetDeviationInPoints(SlippageAllowancePoints);
   trade.SetTypeFillingBySymbol(_Symbol);
   return INIT_SUCCEEDED;
}

int Segment(const datetime t)
{
   if(!UseExportPartitions) return 0;
   for(int i=0;i<3;i++)
      if(t>=First[i] && t<=Last[i]) return i;
   return -1;
}

long Points(const double price) { return (long)MathRound(price/_Point); }

bool Signal(const datetime now,int &side,long &distance)
{
   MqlDateTime dt;
   TimeToStruct(now,dt);
   if(dt.hour!=BenchHour || barsSeen<=BenchAtrBars+1) return false;
   MqlRates hist[];
   ArraySetAsSeries(hist,true);
   int needed=MathMax(BenchAtrBars,BenchImpulseBars)+1;
   if(CopyRates(_Symbol,PERIOD_H1,1,needed,hist)!=needed || hist[0].time+3600!=now) return false;
   double total=0;
   for(int j=0;j<BenchAtrBars;j++)
   {
      long high=Points(hist[j].high), low=Points(hist[j].low), prev=Points(hist[j+1].close);
      total+=(double)MathMax(high-low,MathMax(MathAbs(high-prev),MathAbs(low-prev)));
   }
   double atr=total/BenchAtrBars;
   if(atr<=0) return false;
   double impulse=(Points(hist[0].close)-Points(hist[BenchImpulseBars].close))/atr;
   if(MathAbs(impulse)<BenchThreshold) return false;
   side=impulse>0 ? 1 : -1;
   distance=(long)MathCeil(BenchStopATR*atr);
   return true;
}

void Submit(const int side,const long distance)
{
   MqlTick quote;
   if(!SymbolInfoTick(_Symbol,quote) || distance<=Points(quote.ask-quote.bid)+SlippageAllowancePoints) return;
   ENUM_ORDER_TYPE kind=side>0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   double entry=side>0 ? quote.ask : quote.bid;
   double stop=NormalizeDouble(entry-side*distance*_Point,_Digits);
   double target=NormalizeDouble(entry+side*MathCeil(distance*BenchReward)*_Point,_Digits);
   double loss,margin;
   if(!OrderCalcProfit(kind,_Symbol,1.0,entry,stop-side*SlippageAllowancePoints*_Point,loss) ||
      !OrderCalcMargin(kind,_Symbol,1.0,entry,margin)) return;
   double perLot=MathAbs(loss)+RoundTurnCommissionUSD;
   double equity=AccountInfoDouble(ACCOUNT_EQUITY);
   if(perLot<=0 || margin<=0) return;
   double cap=MathMin(equity*BenchRisk/perLot,AccountInfoDouble(ACCOUNT_MARGIN_FREE)/(margin+perLot));
   cap=MathMin(cap,SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MAX));
   double step=SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_STEP);
   double lots=NormalizeDouble(MathFloor(cap/step)*step,8);
   if(lots<SymbolInfoDouble(_Symbol,SYMBOL_VOLUME_MIN)) return;
   bool sent=trade.PositionOpen(_Symbol,kind,lots,entry,stop,target,"SessionBenchmark");
   if(!sent || trade.ResultRetcode()!=TRADE_RETCODE_DONE)
      PrintFormat("PositionOpen %u %s",trade.ResultRetcode(),trade.ResultRetcodeDescription());
}

void OnTick()
{
   datetime t=iTime(_Symbol,PERIOD_H1,0);
   if(t==0) return;
   bool newBar=t!=lastBar;
   lastBar=t;
   int segment=Segment(t);
   if(segment!=previousSegment) { previousSegment=segment; barsSeen=0; }
   if(newBar && segment>=0) barsSeen++;
   bool last=UseExportPartitions && (segment<0 || (segment>=0 && t==Last[segment]));
   if(PositionSelect(_Symbol))
   {
      if(PositionGetInteger(POSITION_MAGIC)==(long)Magic &&
         (last || t>=(datetime)PositionGetInteger(POSITION_TIME)/3600*3600+BenchHold*3600))
      {
         if(!trade.PositionClose(_Symbol) || trade.ResultRetcode()!=TRADE_RETCODE_DONE)
            PrintFormat("PositionClose %u %s",trade.ResultRetcode(),trade.ResultRetcodeDescription());
      }
      return;
   }
   if(!newBar || last || segment<0) return;
   int side;
   long distance;
   if(Signal(t,side,distance)) Submit(side,distance);
}
