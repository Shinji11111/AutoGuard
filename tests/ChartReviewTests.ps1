$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content -LiteralPath (Join-Path $root 'src\ea\ManualConfirm.mqh') -Raw
$start=$source.IndexOf('void DrawReviewChart(')
$draw=$source.Substring($start,$source.IndexOf('void DrawEntryConfirmation(',$start)-$start)
$draw=$draw.Replace('void DrawReviewChart(', 'static void DrawReviewChart(').Replace('datetime','long').Replace('color','int')
$draw=$draw.Replace('OverlayInteger(','ObjectSetInteger(').Replace('OverlayString(','ObjectSetString(')
$draw=[regex]::Replace($draw,"C'\d+,\d+,\d+'",'1')
$draw=$draw.Replace('MathAbs(', 'Math.Abs(').Replace('MathMax(', 'Math.Max(').Replace('MathMin(', 'Math.Min(')
$draw=$draw.Replace('int ys[4],order[4];','int ys[4]; int order[4];')
$draw=[regex]::Replace($draw,'(double|int|string) (prices|labels|inks|ys|order)\[4\]','$1[] $2=new $1[4]')
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
public static class ChartReviewFixture {
static string RiskText(double value){return value.ToString();} static bool InpDockSidebar=false;
const int PERIOD_CURRENT=0,CHART_WIDTH_IN_PIXELS=1,CHART_HEIGHT_IN_PIXELS=2,CHART_PRICE_MAX=3,CHART_PRICE_MIN=4;
const int OBJ_TREND=1,OBJ_HLINE=9,OBJPROP_COLOR=2,OBJPROP_WIDTH=3,OBJPROP_STYLE=4,OBJPROP_RAY_RIGHT=5,OBJPROP_SELECTABLE=6,OBJPROP_TOOLTIP=7,STYLE_SOLID=0,STYLE_DASH=1,clrWhite=1,OBJPROP_SELECTED=8,OBJPROP_TYPE=10,OBJPROP_ZORDER=11;
static string prefix="AutoGuard_",confirmStopBasis="Nearest support - 1 ATR";
static bool confirmBuy=true,confirmValid=true;
static double confirmEntry=4132.05,confirmSL=4071.98,confirmTP=4252.19,confirmRisk=1,confirmOppLow=4149.06,confirmOppHigh=4155.43,confirmQuoteOffset=0;
static int _Digits=2; static int panelWindow=1; static int paneHeight=300, paneWidth=1548;
static Dictionary<string,double> lines=new Dictionary<string,double>();
static Dictionary<string,int> types=new Dictionary<string,int>();
static Dictionary<string,bool> selected=new Dictionary<string,bool>();
static Dictionary<string,string> labels=new Dictionary<string,string>();
static Dictionary<string,int> captionRows=new Dictionary<string,int>();
static List<int> rows {get{return new List<int>(captionRows.Values);}}
static HashSet<string> areas=new HashSet<string>();
static void ObjectsDeleteAll(int chart,string name){lines.Clear();labels.Clear();captionRows.Clear();areas.Clear();}
static long iTime(string symbol,int timeframe,int shift){return 100000;}
static string _Symbol="XAUUSD";
static int PeriodSeconds(int period){return 3600;}
static void ReviewArea(string name,long start,long end,double a,double b,int ink){areas.Add("AutoGuard_Review_"+name);}
static void ObjectDelete(int chart,string name){lines.Remove(name);labels.Remove(name);captionRows.Remove(name);areas.Remove(name);}
static int ObjectFind(int chart,string name){return lines.ContainsKey(name)?0:-1;}
static long ObjectGetInteger(int chart,string name,int prop){return types[name];}
static void ObjectCreate(int chart,string name,int type,int window,long start,double a,long end=0,double b=0){if(lines.ContainsKey(name))return;lines[name]=a;types[name]=type;}
static void OverlayObject(int chart,string name,int type,int window,long start,double a,long end=0,double b=0){ObjectCreate(chart,name,type,window,start,a,end,b);ObjectMove(chart,name,0,start,a);}
static void ObjectMove(int chart,string name,int anchor,long time,double price){lines[name]=price;}
static void ObjectSetInteger(int chart,string name,int prop,bool value){if(prop==OBJPROP_SELECTED)selected[name]=value;}
static void ObjectSetInteger(int chart,string name,int prop,int value){}
static void ObjectSetString(params object[] args){}
static long ChartGetInteger(int chart,int prop,int window=0){return prop==CHART_WIDTH_IN_PIXELS?paneWidth:paneHeight;}
static double ChartGetDouble(int chart,int prop,int window){return prop==CHART_PRICE_MAX?4225:4095;}
static string DoubleToString(double value,int digits){return value.ToString("F"+digits,System.Globalization.CultureInfo.InvariantCulture);}
static string IntegerToString(int value){return value.ToString();}
static void PanelCard(params object[] args){}
static void PanelText(string name,string text,int x,int y,int size,int ink){labels[name]=text;captionRows[name]=y;}
static string PanelClip(string text,int width){return text;}
$draw
static void Check(bool value,string name){if(!value)throw new Exception(name);Console.WriteLine("PASS "+name);}
public static void Run(){
DrawReviewChart();
Check(lines["AutoGuard_Review_Level0"]==confirmEntry&&lines["AutoGuard_Review_Level1"]==confirmSL&&lines["AutoGuard_Review_Level2"]==confirmTP,"Chart lines retain exact reviewed entry, stop and target");
Check(types["AutoGuard_Review_Level1"]==OBJ_HLINE&&selected["AutoGuard_Review_Level1"],"Draft stop is a selected single-anchor horizontal line ready to drag");
lines["AutoGuard_Review_Level1"]=4075.13;selected["AutoGuard_Review_Level1"]=false;DrawReviewChart();
Check(lines["AutoGuard_Review_Level1"]==4075.13&&!selected["AutoGuard_Review_Level1"],"Timer refresh preserves an in-progress drag and user selection");
types["AutoGuard_Review_Level1"]=OBJ_TREND;DrawReviewChart();
Check(types["AutoGuard_Review_Level1"]==OBJ_HLINE&&lines["AutoGuard_Review_Level1"]==confirmSL&&selected["AutoGuard_Review_Level1"],"Legacy tilted draft stop replaced by exact horizontal editable line");
Check(areas.Count==3&&labels["AutoGuard_Review_Caption3"].Contains("0.28R to edge"),"Risk, reward and opposing zones show limited reward space");
Check(labels["AutoGuard_Review_Caption1"].Contains("below view")&&labels["AutoGuard_Review_Caption2"].Contains("above view"),"Off-screen stop and target are explicitly identified");
var sorted=rows;sorted.Sort();for(int i=1;i<sorted.Count;i++)Check(sorted[i]-sorted[i-1]>=22,"Adjacent review captions do not overlap");
paneWidth=1000;paneHeight=390;DrawReviewChart();sorted=rows;sorted.Sort();for(int i=1;i<sorted.Count;i++)Check(sorted[i]-sorted[i-1]>=22,"Narrow-pane captions remain separated");Check(sorted[0]>=270&&sorted[sorted.Count-1]<390,"Narrow review captions fit below confirmation");paneWidth=1548;paneHeight=300;
confirmOppLow=4130;confirmOppHigh=4137;DrawReviewChart();
Check(labels["AutoGuard_Review_Caption3"].Contains("ENTRY INSIDE"),"Entry inside opposing zone is visible on chart");
confirmOppLow=0;confirmOppHigh=0;DrawReviewChart();
Check(lines.Count==3&&areas.Count==2&&!labels.ContainsKey("AutoGuard_Review_Caption3"),"Refreshing a plan removes obsolete opposing objects");
InpDockSidebar=true;DrawReviewChart();Check(lines.Count==3&&labels.Count==3&&labels["AutoGuard_Review_Caption1"].Contains("STOP")&&labels["AutoGuard_Review_Caption2"].Contains("TARGET"),"Docked review prints exact stop and target price captions on the chart");
confirmValid=false;confirmTP=0;confirmSL=4071.98123;lines["AutoGuard_Review_Level1"]=confirmSL;DrawReviewChart();
Check(lines.ContainsKey("AutoGuard_Review_Level0")&&lines["AutoGuard_Review_Level1"]==confirmSL&&!lines.ContainsKey("AutoGuard_Review_Level2")&&areas.Contains("AutoGuard_Review_Risk")&&!areas.Contains("AutoGuard_Review_Reward")&&labels["AutoGuard_Review_Caption1"].Contains("INVALID DRAFT"),"Off-tick drag keeps exact editable SL and entry visible; unavailable target removed without wiping chart review");
confirmSL=confirmEntry;lines["AutoGuard_Review_Level1"]=confirmSL;DrawReviewChart();Check(lines.ContainsKey("AutoGuard_Review_Level1"),"Stop at entry remains draggable without dividing by zero");
confirmSL=0;DrawReviewChart();Check(lines.ContainsKey("AutoGuard_Review_Level0")&&!lines.ContainsKey("AutoGuard_Review_Level1"),"Empty SL leaves entry context visible for typed correction");
confirmSL=4072;confirmTP=4252.15;confirmValid=true;DrawReviewChart();Check(lines.Count==3&&areas.Count==2&&labels["AutoGuard_Review_Caption2"].Contains("TARGET"),"Correcting invalid draft restores target and reward overlay");
}
}
"@
[ChartReviewFixture]::Run()


