$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$ea=Get-Content (Join-Path $root 'src\ea\AutoGuard.mq5') -Raw
$start=$ea.IndexOf('void RefreshLiveReview(')
$body=$ea.Substring($start,$ea.IndexOf('void OnTimer(',$start)-$start)
$body=$body.Replace('void RefreshLiveReview(', 'static void RefreshLiveReview(').Replace('static ulong lastReview=0;', '')
$body=$body.Replace('ENUM_TIMEFRAMES','int')
Add-Type -TypeDefinition @"
using System;
public static class LiveReviewFixture {
static bool confirmPending=true,confirmValid=false;static ulong lastReview=0,now=100;
static int confirmExpires=1000,local=100,confirmTimeframe=60;
static string _Symbol="XAUUSD",confirmSymbol="XAUUSD",confirmMarketState="old",quote="new",confirmPlanReason="";
static double confirmEntry=100,confirmLots=0,confirmTP=108,confirmRisk=1,liveEntry=100;
static int refreshes,published,drawn,cancelled;static bool acknowledged;
static ulong GetTickCount64(){return now;}static int TimeLocal(){return local;}
static int ChartPeriod(int chart){return 60;}
static void RefreshOpenReview(){refreshes++;confirmMarketState=quote;confirmEntry=liveEntry;}
static void CancelEntryConfirmation(){cancelled++;confirmPending=false;}
static void PublishSidebar(){published++;}static void DrawReviewChart(){drawn++;}static void ChartRedraw(){}
$body
static void Check(bool value,string message){if(!value)throw new Exception(message);Console.WriteLine("PASS "+message);}
public static void Run(){
RefreshLiveReview();Check(published==1&&drawn==1&&!confirmValid,"Invalid zero-volume draft still publishes moving entry without protection scan");
now=150;quote="next";RefreshLiveReview();Check(refreshes==1,"Burst ticks coalesce within 100 milliseconds");
now=200;RefreshLiveReview();Check(published==2&&confirmMarketState==quote,"Next live quote publishes within 100 milliseconds");
acknowledged=true;now=300;RefreshLiveReview();Check(acknowledged&&published==2,"Unchanged market retains acknowledgement without redundant publication");
liveEntry=101;now=400;RefreshLiveReview();Check(acknowledged&&published==3&&confirmEntry==101,"Quote-only entry move publishes without clearing acknowledgement");
quote="changed";now=500;RefreshLiveReview();Check(acknowledged&&published==4,"Quote refresh publishes prices without clearing acknowledgement");
local=1001;now=600;RefreshLiveReview();Check(cancelled==1&&published==5&&!confirmPending,"Expiry cancels and immediately publishes closure");
now=700;RefreshLiveReview();Check(refreshes==5&&published==5,"Submitted or cancelled draft cannot refresh");
}}
"@
[LiveReviewFixture]::Run()
if($ea -notmatch 'EventSetMillisecondTimer\(100\)' -or $ea -notmatch 'void OnTick\(\) \{ RunProtection\(\); RefreshLiveReview\(\); \}') {throw 'Live event wiring missing'}
if($ea -notmatch 'RunProtection\(\); PollSidebarCommands\(\); RefreshLiveReview\(\);') {throw 'Protection must run first and commands must precede quote revision updates'}
Write-Output 'PASS timer and tick refresh independently; commands retain fresh-quote confirmation path'
