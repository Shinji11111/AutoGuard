$ErrorActionPreference='Stop'
$ea=Get-Content (Join-Path (Split-Path -Parent $PSScriptRoot) 'src/ea/AutoGuard.mq5') -Raw
$a=$ea.IndexOf('bool Modify(');$b=$ea.IndexOf('void RunProtection()',$a)
$methods=$ea.Substring($a,$b-$a).Replace('bool Modify(','static bool Modify(').Replace('void Manage(','static void Manage(').Replace('ulong','UInt64').Replace('uint','UInt32')
$methods=$methods.Replace('void ManageLocked(','static void ManageLocked(').Replace('AcquireProtectionLease(lease)','AcquireProtectionLease(ref lease)')
Add-Type -TypeDefinition @"
using System;
public static class ManualStopManagerFixture {
const int POSITION_SL=1,POSITION_TP=2,POSITION_PRICE_OPEN=3,POSITION_TYPE=4,POSITION_IDENTIFIER=5,POSITION_TYPE_BUY=0;
const UInt32 TRADE_RETCODE_DONE=1,TRADE_RETCODE_NO_CHANGES=2;
static double currentSL=96,currentTP=108,entry=100;static int side,managed,modifications;static string issue;
static bool PositionSelectByTicket(UInt64 t){return true;}
static bool PositionAutomationAllowed(UInt64 t){return true;}
static double PositionGetDouble(int k){return k==POSITION_SL?currentSL:k==POSITION_TP?currentTP:entry;}
static int PositionGetInteger(int k){return side;}
static void WaitFor(string s){issue=s;}static void Print(string s){}static string IntegerToString(long v){return v.ToString();}
static double RoundPrice(string symbol,double p,int direction){return p;}
static bool ValidLevels(string symbol,bool buy,double sl,double tp){return true;}
static double originalOverride,recordedSL;
static double LockedStop(long id){return currentSL;} static double OriginalLockedStop(long id){return originalOverride>0?originalOverride:currentSL;} static int profitChecks; static bool ProtectQuarterRisk(UInt64 t){return true;} static bool ProtectHalfwayProfit(UInt64 t){profitChecks++;return true;} static bool EnforceCommittedStop(UInt64 t){if(currentSL<=0){issue="missing";return false;}return true;}
static void RecordPlan(UInt64 t,double sl,double tp,bool manual){recordedSL=sl;}static void TrackExcursion(UInt64 t){}
class Trade { public bool PositionModify(UInt64 t,double sl,double tp){modifications++;currentSL=sl;currentTP=tp;return true;} public UInt32 ResultRetcode(){return 1;}public string ResultRetcodeDescription(){return "done";} }
static Trade trade=new Trade();
static bool AcquireProtectionLease(ref double lease){lease=1;return true;}static void ReleaseProtectionLease(double lease){}
// TargetControlTests exercise actual target repair; this fixture checks manager delegation.
static bool EnforceTargetMinimum(UInt64 ticket){if(currentTP!=0)return true;return Modify(ticket,currentSL,entry+(side==0?1:-1)*2*Math.Abs(entry-OriginalLockedStop(side)));}
$methods
static void Check(bool b,string s){if(!b)throw new Exception(s);Console.WriteLine("PASS "+s);}
public static void Run(){
Manage(1,"TEST");Check(currentSL==96&&currentTP==108&&modifications==0,"Existing SL/TP never changed by manager");
// The manager delegates the one-time profit transition to StopLock.mqh.
foreach(double progress in new[]{0.0,49.9,50.0,50.1,75.0,99.9}){
 side=0;currentSL=96;currentTP=108;Manage(1,"TEST");
 Check(currentSL==96&&currentTP==108&&modifications==0,"BUY SL/TP unchanged at "+progress+"% target progress");
 side=1;currentSL=104;currentTP=92;Manage(1,"TEST");
 Check(currentSL==104&&currentTP==92&&modifications==0,"SELL SL/TP unchanged at "+progress+"% target progress");
}
side=0;currentSL=96;currentTP=108;
currentTP=0;Manage(1,"TEST");Check(currentSL==96&&currentTP==108&&modifications==1,"Missing BUY TP filled at 2R with identical SL");
side=1;currentSL=104;currentTP=0;Manage(1,"TEST");Check(currentSL==104&&currentTP==92&&modifications==2,"Missing SELL TP filled at 2R with identical SL");
currentSL=0;currentTP=0;Manage(1,"TEST");Check(currentSL==0&&modifications==2&&issue.Contains("missing"),"Missing SL handed to stop-lock enforcement; manager never invents a price");
currentSL=102;currentTP=92;Check(!Modify(1,101,92)&&currentSL==102&&modifications==2,"Modification guard rejects every automatic SL change");
currentSL=0;Check(!Modify(1,0,92)&&modifications==2,"TP helper cannot transmit zero SL");
side=0;currentSL=100.20;originalOverride=96;currentTP=108;Manage(1,"TEST");Check(recordedSL==96,"Delayed journal creation retains initial SL after profit promotion");
}
}
"@
[ManualStopManagerFixture]::Run()
if($ea -match 'BreakEvenStop\(|TrailStop\(|InitialProtection\('){throw 'Automatic stop management is still reachable'}
if($ea -notmatch 'ProtectHalfwayProfit\(ticket\)'){throw 'Profit protection is not called by the live manager'}
Write-Output 'PASS initial SL untouched; live manager invokes one-time profit lock'


