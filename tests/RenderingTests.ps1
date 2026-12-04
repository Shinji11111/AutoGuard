$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$code=Get-Content -LiteralPath (Join-Path $root 'src/ea/Rendering.mqh') -Raw
$code=$code.Replace('string renderScope="",renderNames[];','static string renderScope=""; static string[] renderNames=new string[0];')
$code=$code.Replace('ArraySize(renderNames)','renderNames.Length').Replace('ArrayResize(renderNames,','Array.Resize(ref renderNames,')
$code=$code.Replace('datetime','long').Replace('ENUM_OBJECT_PROPERTY_INTEGER','int').Replace('ENUM_OBJECT_PROPERTY_STRING','int').Replace('ENUM_OBJECT','int')
$code=[regex]::Replace($code,'(?m)^(void|bool) ','static $1 ')
$ea=Get-Content -LiteralPath (Join-Path $root 'src/ea/AutoGuard.mq5') -Raw
$start=$ea.IndexOf('void PanelBox(')
$panels=$ea.Substring($start,$ea.IndexOf('#include "QuoteTypography.mqh"',$start)-$start)
$panels=$panels.Replace('color ','int ').Replace('ENUM_ANCHOR_POINT','int')
$panels=[regex]::Replace($panels,'(?m)^void ','static void ')
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
public static class RenderingFixture {
const int OBJ_HLINE=1,OBJ_VLINE=2,OBJ_TREND=3,OBJ_RECTANGLE=4,OBJPROP_TIME=5,OBJPROP_PRICE=6;
const int OBJ_LABEL=7,OBJ_BUTTON=8,OBJ_RECTANGLE_LABEL=9,clrNONE=-1,CORNER_LEFT_UPPER=0,ANCHOR_LEFT_UPPER=0,ANCHOR_RIGHT_UPPER=1;
const int OBJPROP_CORNER=30,OBJPROP_XDISTANCE=31,OBJPROP_YDISTANCE=32,OBJPROP_XSIZE=33,OBJPROP_YSIZE=34,OBJPROP_BGCOLOR=35,OBJPROP_COLOR=36,OBJPROP_BORDER_COLOR=37,OBJPROP_BACK=38,OBJPROP_SELECTABLE=39,OBJPROP_ZORDER=40,OBJPROP_TEXT=41,OBJPROP_ANCHOR=42,OBJPROP_FONTSIZE=43,OBJPROP_FONT=44;
static int PanelObjectWindow(string name){return 0;}
static List<string> objects=new List<string>(); static int deletes,creates,moves,writes;
class Shape {public long[] times=new long[2]; public double[] prices=new double[2];public Dictionary<int,long> ints=new Dictionary<int,long>();public Dictionary<int,string> texts=new Dictionary<int,string>();}
static Dictionary<string,Shape> shapes=new Dictionary<string,Shape>();
static int StringFind(string text,string part){return text.IndexOf(part,StringComparison.Ordinal);}
static int ObjectsTotal(int chart){return objects.Count;}
static string ObjectName(int chart,int i){return objects[i];}
static bool ObjectDelete(int chart,string name){deletes++;shapes.Remove(name);return objects.Remove(name);}
static int ObjectFind(long chart,string name){return objects.IndexOf(name);}
static bool ObjectCreate(long chart,string name,int type,int window,long t1,double p1,long t2=0,double p2=0){creates++;if(!objects.Contains(name))objects.Add(name);shapes[name]=new Shape {times=new[]{t1,t2},prices=new[]{p1,p2}};return true;}
static bool ObjectMove(long chart,string name,int point,long time,double price){moves++;shapes[name].times[point]=time;shapes[name].prices[point]=price;return true;}
static long ObjectGetInteger(long chart,string name,int property,int point=0){if(property==OBJPROP_TIME)return shapes[name].times[point];long value;return shapes[name].ints.TryGetValue(property,out value)?value:0;}
static double ObjectGetDouble(long chart,string name,int property,int point){return shapes[name].prices[point];}
static string ObjectGetString(long chart,string name,int property){string value;return shapes[name].texts.TryGetValue(property,out value)?value:"";}
static void ObjectSetInteger(long chart,string name,int property,long value){writes++;shapes[name].ints[property]=value;}
static void ObjectSetString(long chart,string name,int property,string value){writes++;shapes[name].texts[property]=value;}
$code
static void OverlayInteger(long chart,string name,int property,bool value){OverlayInteger(chart,name,property,value?1L:0L);}
$panels
static void Check(bool ok,string name){if(!ok)throw new Exception(name);Console.WriteLine("PASS "+name);}
public static void Run(){
objects.Add("user-line");
BeginOverlay("Zone_");OverlayObject(0,"Zone_old",0,0,1,2);OverlayObject(0,"Zone_live",0,0,1,2);EndOverlay();
for(int i=0;i<100;i++){BeginOverlay("Zone_");OverlayObject(0,"Zone_old",0,0,2+i,3);OverlayObject(0,"Zone_live",0,0,2+i,3);EndOverlay();}
Check(deletes==0 && objects.Count==3,"100 quote refreshes retain existing objects without deletions");
Check(creates==2,"Existing overlay refreshes never enqueue ObjectCreate again");
int oldMoves=moves;
for(int i=0;i<100;i++){BeginOverlay("Zone_");OverlayObject(0,"Zone_old",0,0,101,3);OverlayObject(0,"Zone_live",0,0,101,3);EndOverlay();}
Check(moves==oldMoves,"100 identical snapshots enqueue no coordinate updates");
OverlayInteger(0,"Zone_live",20,7);OverlayString(0,"Zone_live",21,"same label");int oldWrites=writes;
for(int i=0;i<100;i++){OverlayInteger(0,"Zone_live",20,7);OverlayString(0,"Zone_live",21,"same label");}
Check(writes==oldWrites,"100 identical style/text updates enqueue no property writes");
shapes["Zone_live"].ints[20]=3;OverlayInteger(0,"Zone_live",20,7);
Check(writes==oldWrites+1 && shapes["Zone_live"].ints[20]==7,"An external display-property edit is corrected without a stale cache");
BeginOverlay("Zone_");OverlayObject(0,"Zone_live",0,0,3,4);OverlayObject(0,"Zone_new",0,0,3,4);
Check(objects.Contains("Zone_old") && objects.Contains("Zone_new"),"new view exists before obsolete objects retire");EndOverlay();
Check(deletes==1 && !objects.Contains("Zone_old") && objects.Contains("Zone_live"),"retirement removes only obsolete zone");
Check(objects.Contains("user-line"),"user drawing survives overlay cleanup");
BeginOverlay("Session_");OverlayObject(0,"Session_a",0,0,1,2);KeepOverlay("Session_aText");objects.Add("Session_aText");EndOverlay();
BeginOverlay("Session_");OverlayObject(0,"Session_a",0,0,2,3);EndOverlay();
Check(!objects.Contains("Session_aText") && objects.Contains("Session_a"),"caption hidden by narrow viewport retires without removing shading");
BeginOverlay("Zone_");EndOverlay();Check(objects.Contains("Session_a") && !objects.Contains("Zone_live") && !objects.Contains("Zone_new"),"disabling zones preserves other overlays");
int remaining=objects.Count;EndOverlay();Check(objects.Count==remaining,"Unmatched EndOverlay cannot remove user objects");
OverlayObject(0,"two-anchors",OBJ_RECTANGLE,0,10,20,30,40);oldMoves=moves;
OverlayObject(0,"two-anchors",OBJ_RECTANGLE,0,10,20,31,41);
Check(moves==oldMoves+1 && shapes["two-anchors"].prices[1]==41,"Only the changed rectangle anchor moves");
foreach(string scope in new[]{"Pattern_","SMC_"}){
 BeginOverlay(scope);OverlayObject(0,scope+"old",0,0,1,2);OverlayObject(0,scope+"retained",0,0,1,2);EndOverlay();int before=deletes;
 BeginOverlay(scope);OverlayObject(0,scope+"retained",0,0,1,2);OverlayObject(0,scope+"new",0,0,1,2);
 Check(deletes==before && objects.Contains(scope+"old") && objects.Contains(scope+"new"),scope+"replacement exists before obsolete overlay retires");EndOverlay();
 Check(deletes==before+1 && objects.Contains(scope+"retained"),scope+"retirement keeps surviving objects");
}
PanelCard("card",10,20,200,40,7,9,false,30);PanelText("label","Stable label",100,50,9,7,ANCHOR_RIGHT_UPPER,31);
oldWrites=writes;int oldCreates=creates;
for(int i=0;i<100;i++){PanelCard("card",10,20,200,40,7,9,false,30);PanelText("label","Stable label",100,50,9,7,ANCHOR_RIGHT_UPPER,31);}
Check(writes==oldWrites && creates==oldCreates,"100 panel renders do not flip label alignment, borders or stacking order");
PanelCard("button",10,20,200,40,7,9,true);OverlayString(0,"button",OBJPROP_TEXT,"Confirm");oldWrites=writes;
for(int i=0;i<100;i++){PanelCard("button",10,20,200,40,7,9,true);OverlayString(0,"button",OBJPROP_TEXT,"Confirm");}
Check(writes==oldWrites,"Native button captions never clear and reappear on identical refreshes");
}
}
"@
[RenderingFixture]::Run()
$ea=Get-Content -LiteralPath (Join-Path $root 'src/ea/AutoGuard.mq5') -Raw
$scan=$ea.Substring($ea.IndexOf('   zonesReady=false;', $ea.IndexOf('void UpdateZones()')))
$scan=$scan.Substring(0,$scan.IndexOf('void Report('))
if($scan -match 'ObjectsDeleteAll' -or $scan.IndexOf('if(!ready || chartATR[0]<=0') -lt 0 -or
    $scan.IndexOf('BeginOverlay(prefix+"Pattern_")') -lt $scan.IndexOf('if(!ready || chartATR[0]<=0')){throw 'Incomplete history must not erase pattern/SMC overlays'}
Write-Output 'PASS Incomplete history/ATR reads retain pattern and SMC presentation'
