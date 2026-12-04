#property strict
#property indicator_separate_window
#property indicator_height 300
#property indicator_buffers 1
#property indicator_plots 1
#property indicator_type1 DRAW_NONE
#property indicator_minimum 0
#property indicator_maximum 1
double empty[];
int OnInit() { SetIndexBuffer(0,empty,INDICATOR_DATA); IndicatorSetString(INDICATOR_SHORTNAME,"AutoGuard controls"); return INIT_SUCCEEDED; }
int OnCalculate(const int rates_total,const int prev_calculated,const int begin,const double &price[]) { return rates_total; }
