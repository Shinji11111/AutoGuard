// Account-currency reserve per lot. Entry already uses Ask/ Bid; do not add spread.
double EntryCostPerLot(string &reason)
{
   string basis="";
   double fees=CommissionPerLot(_Symbol,basis);
   if(!MathIsValidNumber(fees) || fees<0 || !MathIsValidNumber(InpExecutionAllowancePerLot) || InpExecutionAllowancePerLot<0)
   { reason="NO_TRADE / COST_DATA: "+basis; return -1; }
   reason=basis;
   return fees+InpExecutionAllowancePerLot;
}
string ReviewCosts(double lots,double priceRisk)
{
   string quality=""; double unit=EntryCostPerLot(quality);
   if(unit<0) return quality;
   return "Price risk "+DoubleToString(priceRisk,2)+" + estimated costs "+DoubleToString(lots*unit,2)+
      " = total "+DoubleToString(priceRisk+lots*unit,2)+" "+AccountInfoString(ACCOUNT_CURRENCY)+
      " | "+quality+" | execution allowance "+DoubleToString(InpExecutionAllowancePerLot,2)+"/lot";
}
