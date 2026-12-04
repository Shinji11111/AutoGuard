$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content -LiteralPath (Join-Path $root 'src\ea\ManualConfirm.mqh') -Raw
$start=$source.IndexOf('void ReviewEntry(')
$review=$source.Substring($start,$source.IndexOf('bool HandleEntryConfirmation(',$start)-$start)
$review=$review.Replace('void ReviewEntry(', 'static void ReviewEntry(').Replace('Readiness(buy,lots,sl,tp,risk,reason)', 'Readiness(buy,ref lots,ref sl,ref tp,ref risk,ref reason)')
$review=$review.Replace('PlanEntry(buy,lots,sl,tp,risk,reason)','PlanEntry(buy,ref lots,ref sl,ref tp,ref risk,ref reason)')
$start=$source.IndexOf('void CaptureReviewChart(')
$capture=$source.Substring($start,$source.IndexOf('void ReviewArea(',$start)-$start).Replace('void CaptureReviewChart(', 'static void CaptureReviewChart(')
$cp=New-Object CodeDom.Compiler.CompilerParameters
$cp.CompilerOptions='/nowarn:0169,0414,0649'
Add-Type -CompilerParameters $cp -TypeDefinition @"
using System;
public static class EntryFeedbackFixture {
enum ENUM_TIMEFRAMES { H1 }
static bool ready,confirmPending,panelExpanded,blockedEntryBuy,confirmBuy;
static bool confirmValid;
static string confirmPlanReason="",sidebarReviewKey="",confirmMarketState="",prefix="AutoGuard_";
static double manualBuySL,manualSellSL;
static void CopyStartReview(){}
static void ObjectMove(int chart,string name,int anchor,long time,double price){}
static bool PlanEntry(bool buy,ref double lots,ref double sl,ref double tp,ref double risk,ref string reason){return Readiness(buy,ref lots,ref sl,ref tp,ref risk,ref reason);}
static double confirmLots,confirmSL,confirmTP,confirmRisk;
static double confirmRecommendedSL,previewRecommendedSL=4060;
static string confirmRecommendationReason,previewRecommendationReason="support - completed ATR";
static double confirmEntry,confirmOppLow,confirmOppHigh,previewEntry=4132.05,previewQuoteOffset=0,confirmQuoteOffset=0;
static string confirmStopBasis,previewStopBasis="Nearest support - 1 ATR";
const double DBL_MAX=double.MaxValue;
struct PlanZone { public bool support; public double low,high; }
static PlanZone[] planZones=new PlanZone[0];
static int ArraySize(PlanZone[] zones){return zones.Length;}
static string panelMessage,blockedEntryReason="",confirmWarning,confirmSymbol;
static string previewWarning="",_Symbol="XAUUSD";
static ENUM_TIMEFRAMES confirmTimeframe;
static long confirmExpires;
static int updates,zoneUpdates;
static void CancelEntryConfirmation(){confirmPending=false;}
static void ClearBlockedEntry(){blockedEntryReason="";}
static void UpdateZones(){zoneUpdates++;}
static void UpdatePanel(){updates++;}
static long TimeLocal(){return 1000;}
static int ChartPeriod(int chart){return 0;}
static bool Readiness(bool buy,ref double lots,ref double sl,ref double tp,ref double risk,ref string reason){
lots=.25;sl=4071.98;tp=4258.76;risk=1;reason=ready?"READY":"SPREAD_LIMIT: 60 / 50 points";return ready;
}
$review
$capture
static void Check(bool value,string message){if(!value)throw new Exception(message);Console.WriteLine("PASS "+message);}
public static void Run(){
foreach(bool buy in new[]{true,false}){
ready=false;panelExpanded=true;confirmPending=false;
ReviewEntry(buy);
Check(confirmPending&&!confirmValid&&!panelExpanded,"Invalid plan stays editable with submission disabled");
Check(confirmPlanReason.Contains("60 / 50")&&confirmBuy==buy,"Invalid review retains reason and clicked side");
ready=true;previewWarning="Nearby opposing structure";
ReviewEntry(buy);
Check(confirmPending&&!panelExpanded&&blockedEntryReason=="","Ready click clears block and opens confirmation");
Check(confirmBuy==buy&&confirmLots==.25&&confirmSL==4071.98&&confirmTP==4258.76&&confirmRisk==1,"Exact reviewed plan retained");
Check(confirmWarning==previewWarning&&confirmSymbol==_Symbol&&confirmExpires==1120&&confirmTimeframe==ENUM_TIMEFRAMES.H1,"Warning, context and expiry retained");
}
Check(updates==4&&zoneUpdates==4,"Every click refreshes zones and UI");
Check(confirmEntry==previewEntry&&confirmStopBasis==previewStopBasis,"Chart entry and stop basis snapshot matches reviewed plan");
Check(confirmRecommendedSL==previewRecommendedSL&&confirmRecommendationReason==previewRecommendationReason&&confirmSL!=confirmRecommendedSL,"Trade-specific baseline snapshot never replaces reviewed user stop");
planZones=new[]{new PlanZone{support=false,low=4200,high=4210},new PlanZone{support=false,low=4149,high=4155},new PlanZone{support=true,low=4100,high=4137}};
confirmBuy=true;CaptureReviewChart();
Check(confirmOppLow==4149&&confirmOppHigh==4155,"Buy preview selects closest resistance from merged zones");
confirmBuy=false;CaptureReviewChart();
Check(confirmOppLow==4100&&confirmOppHigh==4137,"Sell preview exposes entry inside opposing support");
planZones=new[]{new PlanZone{support=false,low=4149,high=4155},new PlanZone{support=false,low=4130,high=4134}};
confirmBuy=true;CaptureReviewChart();
Check(confirmOppLow==4130&&confirmOppHigh==4134,"Inside opposing zone takes precedence over farther reward obstacle");
confirmBuy=false;previewEntry=100;previewQuoteOffset=.1;
planZones=new[]{new PlanZone{support=true,low=99.85,high=99.95},new PlanZone{support=true,low=90,high=91}};
CaptureReviewChart();
Check(confirmOppLow==99.85&&confirmOppHigh==99.95&&confirmQuoteOffset==.1,"SELL review detects containing Ask-translated support while drawing original Bid zone");
planZones=new PlanZone[0];CaptureReviewChart();
Check(confirmOppLow==0&&confirmOppHigh==0,"Missing opposing structure clears previous chart snapshot");
}
}
"@
[EntryFeedbackFixture]::Run()
