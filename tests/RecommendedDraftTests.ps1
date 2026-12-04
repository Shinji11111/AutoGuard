$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content (Join-Path $root 'src\ea\ManualConfirm.mqh') -Raw
$start=$source.IndexOf('void ReviewEntry(')
$body=$source.Substring($start,$source.IndexOf('bool HandleEntryConfirmation(',$start)-$start)
$body=$body.Replace('void ReviewEntry(', 'static void ReviewEntry(').Replace('ENUM_TIMEFRAMES','int')
$body=$body.Replace('buy,lots,sl,tp,risk,reason','buy,ref lots,ref sl,ref tp,ref risk,ref reason')
Add-Type -TypeDefinition @"
using System;
public static class RecommendedDraftFixture {
public static bool confirmPending,confirmBuy,confirmValid,panelExpanded;
public static double manualBuySL=90,manualSellSL=110,previewRecommendedSL=95,confirmLots,confirmSL,confirmTP,confirmRisk;
public static string confirmPlanReason,confirmWarning,confirmSymbol,previewWarning="Risk",_Symbol="TEST";
public static int confirmTimeframe,confirmExpires,prepared;static bool ready=true;
static int cancellations;static string prefix="AutoGuard_",sidebarReviewKey="",sidebarDraftKey="",confirmMarketState="";
static void CancelEntryConfirmation(bool keep=false){cancellations++;confirmPending=false;confirmValid=false;sidebarDraftKey="";}
static void ObjectMove(int chart,string name,int anchor,int time,double price){}
static void ClearBlockedEntry(){}static void UpdateZones(){}static void CaptureReviewChart(){}static void UpdatePanel(){}
static int ChartPeriod(int x){return 60;}static int TimeLocal(){return 100;}
static void CopyStartReview(){if(confirmValid)prepared++;}
static bool PlanEntry(bool buy,ref double lots,ref double sl,ref double tp,ref double risk,ref string reason){return true;}
static bool Readiness(bool buy,ref double lots,ref double sl,ref double tp,ref double risk,ref string reason){
sl=buy?manualBuySL:manualSellSL;risk=1;tp=sl>0?100+(buy?1:-1)*Math.Abs(100-sl)*2:0;lots=ready?.1:0;reason="POSITION_TOO_SMALL";return ready&&sl>0;}
$body
static void Check(bool value,string message){if(!value)throw new Exception(message);Console.WriteLine("PASS "+message);}
public static void Run(){
ReviewEntry(true,true);Check(confirmPending&&confirmValid&&confirmSL==95&&confirmTP==110&&manualSellSL==110,"BUY click opens recommended editable draft and fixed 2R");
sidebarDraftKey="stable-draft";sidebarReviewKey="old-ack";confirmExpires=140;int cancelled=cancellations;
manualBuySL=97;ReviewEntry(true);Check(confirmSL==97&&confirmTP==106&&cancellations==cancelled&&sidebarDraftKey=="stable-draft"&&sidebarReviewKey==""&&confirmMarketState==""&&confirmExpires==220,"SL edit retains draft identity and chart objects, extends expiry and clears old acknowledgement");
previewRecommendedSL=105;ReviewEntry(false,true);Check(confirmBuy==false&&confirmSL==105&&confirmTP==90,"SELL click seeds its directional recommendation");
ready=false;int before=prepared;ReviewEntry(false);Check(confirmPending&&!confirmValid&&confirmLots==0&&confirmPlanReason=="POSITION_TOO_SMALL"&&prepared==before,"Invalid sizing keeps editor open and cannot prepare linked entry");
previewRecommendedSL=0;ReviewEntry(true,true);Check(confirmPending&&!confirmValid&&confirmSL==0,"Missing recommendation opens empty editable draft without inventing a stop");
manualBuySL=98;ready=true;ReviewEntry(true);Check(confirmValid&&confirmSL==98&&confirmTP==104,"User SL works without recommendation and recovers valid draft");
}}
"@
[RecommendedDraftFixture]::Run()
