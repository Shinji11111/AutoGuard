// A deliberate horizontal pan pauses native Auto Scroll before the next tick
// can snap the viewport back. The MT5 toolbar remains the way to resume it.
bool browseMouseEventsWereEnabled=false;
bool browseDragArmed=false;
int browseDragX=0;

void InitChartNavigation()
{
   browseMouseEventsWereEnabled=(bool)ChartGetInteger(0,CHART_EVENT_MOUSE_MOVE);
   ChartSetInteger(0,CHART_EVENT_MOUSE_MOVE,true);
}
void StopChartNavigation()
{
   ChartSetInteger(0,CHART_EVENT_MOUSE_MOVE,browseMouseEventsWereEnabled);
}
void HandleChartNavigation(const int id,const long lparam,const double dparam,const string sparam)
{
   if(id!=CHARTEVENT_MOUSE_MOVE) return;
   bool down=(StringToInteger(sparam)&1)!=0;
   if(!down) { browseDragArmed=false; return; }
   if(!browseDragArmed)
   {
      int window=0; datetime time=0; double price=0;
      int width=(int)ChartGetInteger(0,CHART_WIDTH_IN_PIXELS);
      int height=(int)ChartGetInteger(0,CHART_HEIGHT_IN_PIXELS,0);
      if(lparam<0 || lparam>=width-60 || dparam<0 || dparam>=height-20 ||
         !ChartXYToTimePrice(0,(int)lparam,(int)dparam,window,time,price) || window!=0) return;
      // Moving a selected drawing is not a chart pan.
      for(int i=ObjectsTotal(0)-1;i>=0;i--)
         if(ObjectGetInteger(0,ObjectName(0,i),OBJPROP_SELECTED)) return;
      browseDragX=(int)lparam; browseDragArmed=true;
      return;
   }
   if(MathAbs((int)lparam-browseDragX)>=8 && ChartGetInteger(0,CHART_MOUSE_SCROLL) &&
      ChartGetInteger(0,CHART_AUTOSCROLL))
      ChartSetInteger(0,CHART_AUTOSCROLL,false);
}
