$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$code=Get-Content -LiteralPath (Join-Path $root 'src/ea/ChartNavigation.mqh') -Raw
$code=$code.Replace('bool browse','static bool browse').Replace('int browse','static int browse')
$code=[regex]::Replace($code,'(?m)^void ','static void ')
$code=$code.Replace('datetime','long').Replace('MathAbs(','Math.Abs(')
$code=$code.Replace('const ','').Replace('(bool)ChartGetInteger(0,CHART_EVENT_MOUSE_MOVE)','ChartGetInteger(0,CHART_EVENT_MOUSE_MOVE)!=0')
$code=$code.Replace('window,time,price)','ref window,ref time,ref price)')
$code=$code.Replace('&& ChartGetInteger(0,CHART_MOUSE_SCROLL)','&& ChartGetInteger(0,CHART_MOUSE_SCROLL)!=0').Replace('ChartGetInteger(0,CHART_AUTOSCROLL))','ChartGetInteger(0,CHART_AUTOSCROLL)!=0)')
$code=$code.Replace('if(ObjectGetInteger(0,ObjectName(0,i),OBJPROP_SELECTED))','if(ObjectGetInteger(0,ObjectName(0,i),OBJPROP_SELECTED)!=0)')
Add-Type -TypeDefinition @"
using System;
public static class ChartNavigationFixture {
const int CHARTEVENT_MOUSE_MOVE=1,CHART_EVENT_MOUSE_MOVE=2,CHART_WIDTH_IN_PIXELS=3,CHART_HEIGHT_IN_PIXELS=4,CHART_MOUSE_SCROLL=5,CHART_AUTOSCROLL=6,OBJPROP_SELECTED=7;
static bool events=false,autoscroll=true,scroll=true,selected=false;
static int subwindow=0,pauses=0;
static long ChartGetInteger(int chart,int prop,int window=0){switch(prop){case 2:return events?1:0;case 3:return 1000;case 4:return 700;case 5:return scroll?1:0;case 6:return autoscroll?1:0;}return 0;}
static void ChartSetInteger(int chart,int prop,bool value){if(prop==2)events=value;if(prop==6){autoscroll=value;if(!value)pauses++;}}
static bool ChartXYToTimePrice(int chart,int x,int y,ref int window,ref long time,ref double price){window=subwindow;return true;}
static long StringToInteger(string value){return Int64.Parse(value);}
static int ObjectsTotal(int chart){return selected?1:0;}
static string ObjectName(int chart,int index){return "drawing";}
static long ObjectGetInteger(int chart,string name,int prop){return selected?1:0;}
$code
static void Check(bool ok,string message){if(!ok)throw new Exception(message);Console.WriteLine("PASS "+message);}
static void Mouse(int x,int y,bool down){HandleChartNavigation(1,x,y,down?"1":"0");}
static void Reset(){Mouse(0,0,false);autoscroll=true;scroll=true;selected=false;subwindow=0;pauses=0;}
public static void Run(){
InitChartNavigation();Check(events && autoscroll,"Loading preserves Auto Scroll and enables mouse notifications");StopChartNavigation();Check(!events,"Unloading restores previously disabled mouse notifications");
events=true;InitChartNavigation();StopChartNavigation();Check(events,"Existing mouse notification setting is preserved");
Reset();Mouse(200,200,false);Mouse(200,200,true);Mouse(205,200,true);Mouse(205,200,false);Check(autoscroll,"Hover, click and small pointer jitter do not pause Auto Scroll");
Reset();Mouse(200,200,true);Mouse(200,250,true);Check(autoscroll,"Vertical movement does not pause Auto Scroll");
Reset();Mouse(200,200,true);Mouse(208,200,true);Mouse(240,200,true);Check(!autoscroll && pauses==1,"Horizontal drag pauses once before the next tick can snap back");Mouse(240,200,false);autoscroll=true;Mouse(300,200,false);Check(autoscroll,"User can resume Auto Scroll from native toolbar after release");
Reset();Mouse(200,200,true);Mouse(180,200,true);Check(!autoscroll,"Pan in the opposite direction also stays put");
Reset();selected=true;Mouse(200,200,true);Mouse(250,200,true);Check(autoscroll,"Dragging selected drawing does not pause Auto Scroll");
Reset();scroll=false;Mouse(200,200,true);Mouse(250,200,true);Check(autoscroll,"Disabled native mouse scrolling remains respected");
Reset();Mouse(960,200,true);Mouse(980,200,true);Check(autoscroll,"Price-axis drag is excluded");
Reset();Mouse(200,690,true);Mouse(250,690,true);Check(autoscroll,"Time-axis drag is excluded");
Reset();subwindow=1;Mouse(200,200,true);Mouse(250,200,true);Check(autoscroll,"Indicator and non-docked control panes are excluded");
Reset();HandleChartNavigation(99,200,200,"1");Check(!browseDragArmed && autoscroll,"Other chart events cannot change scrolling");
}
}
"@
[ChartNavigationFixture]::Run()
