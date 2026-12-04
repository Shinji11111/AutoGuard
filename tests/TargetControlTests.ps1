$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
# Reuse the broker/file simulation used to exercise the actual stop manager.
$script=Get-Content (Join-Path $PSScriptRoot 'StopLockTests.ps1') -Raw
$script=$script.Replace("`r`n","`n")
$script=$script.Replace('Add-Type -TypeDefinition','Add-Type -IgnoreWarnings -TypeDefinition')
$script=$script.Replace('$root=Split-Path -Parent $PSScriptRoot','$root='''+$root.Replace("'","''")+'''')
$target=Get-Content (Join-Path $root 'src/ea/TargetControl.mqh') -Raw
$target=$target.Substring(0,$target.IndexOf('void DrawPositionTargets(')).Replace('MathMax(','Math.Max(').Replace('AcquireProtectionLease(lease)','AcquireProtectionLease(ref lease)')
$target=[regex]::Replace($target,'(?m)^bool (\w+)\(','static bool $1(')
$script=$script.Replace('$source'+"`n"+'static void Check', '$source'+"`n"+$target+"`n"+'static void Check')
$script=$script.Replace('static void WaitFor', @'
const int SYMBOL_TRADE_TICK_SIZE=1,SYMBOL_DIGITS=2;
const int POSITION_MAGIC=7;const long InpMagicNumber=0;const string _Symbol="TEST";
static bool allowed=true;static bool CopyManagementAllowed(){return allowed;}
static string panelMessage="";
static bool FileDelete(string path){return persist&&files.Remove(path);}
static double SymbolInfoDouble(string s,int key){return step;}static long SymbolInfoInteger(string s,int key){return 2;}
static bool PriceIsOnTick(double price,double tick,int digits){return price==Math.Round(Math.Round(price/tick)*tick,digits);}
static bool Modify(ulong t,double stop,double target){if(stop!=LockedStop(id)||stop!=sl)return false;return trade.PositionModify(t,stop,target);}
static void WaitFor
'@)
$start=$script.IndexOf('public static void Run(){')
$end=$script.IndexOf("`n}`n}`n"+'"@',$start)
$cases=@'
public static void Run(){
Reset();origin=POSITION_REASON_MOBILE;sl=tp=0;
Check(!EnforceTargetMinimum(1)&&!EditPositionTarget(1,110)&&sl==0&&tp==0&&modifications==0&&closes==0,"Mobile entry has no target restoration or AutoGuard target edit");
Reset();CommitStop(1,96);
Check(TargetMeetsMinimum(true,100,96,104),"BUY exact 1R accepted");
Check(!TargetMeetsMinimum(true,100,96,103.99),"BUY one tick below 1R rejected");
Check(TargetMeetsMinimum(false,100,104,96),"SELL exact 1R accepted");
Check(!TargetMeetsMinimum(false,100,104,96.01),"SELL one tick below 1R rejected");
Check(!TargetMeetsMinimum(true,100,96,0)&&!TargetMeetsMinimum(true,100,96,double.NaN),"Missing/nonfinite target rejected");
Check(TargetMeetsMinimum(true,100.1,96.05,104.15),"Decimal boundary tolerates arithmetic residue");
Check(EnforceTargetMinimum(1)&&ReadStopPrice(StateKey(1,"acceptedTP")+".csv")==108,"Initial valid 2R durably recorded");
tp=103.99;Check(EnforceTargetMinimum(1)&&tp==108&&sl==96,"Invalid external TP restored without moving SL");
tp=104;Check(EnforceTargetMinimum(1)&&tp==104&&sl==96,"Manual 1R target accepted");
globals.Clear();tp=0;Check(EnforceTargetMinimum(1)&&tp==104&&sl==96,"Restart/deleted TP restores accepted target");
SaveStopPrice(StateKey(1,"quarterSL")+".csv",99);sl=99;tp=101;
Check(EnforceTargetMinimum(1)&&tp==104&&sl==99,"Quarter reduction cannot shrink original 1R floor");
SaveStopPrice(StateKey(1,"profitSL5")+".csv",100.40);sl=100.40;tp=101;
Check(EnforceTargetMinimum(1)&&tp==104&&sl==100.40,"Profit lock cannot shrink floor or regress SL");
SaveStopPrice(StateKey(1,"quarterPending")+".csv",99);SaveStopPrice(StateKey(1,"profitPending5")+".csv",100.40);tp=110;
Check(EnforceTargetMinimum(1)&&!FileIsExist(StateKey(1,"quarterPending")+".csv")&&!FileIsExist(StateKey(1,"profitPending5")+".csv")&&sl==100.40,"New TP clears unaccepted intents and preserves accepted profit lock");
Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,"profitPending5")+".csv",100.40);sl=100.40;
Check(EnforceCommittedStop(1)&&EnforceTargetMinimum(1)&&LockedStop(1)==100.40,"Crash-accepted stop recovered before target intent reset");
Reset();CommitStop(1,96);SaveStopPrice(StateKey(1,"profitPending25")+".csv",100.20);SaveStopPrice(StateKey(1,"profitPending5")+".csv",100.40);sl=100.20;
Check(EnforceCommittedStop(1)&&LockedStop(1)==100.20,"Legacy accepted pending stop recovered before TP edit");
tp=110;Check(EnforceTargetMinimum(1)&&sl==100.20&&!FileIsExist(StateKey(1,"profitPending25")+".csv")&&!FileIsExist(StateKey(1,"profitPending5")+".csv"),"TP edit clears all unaccepted generations without regressing accepted stop");
Reset();CommitStop(1,96);tp=0;Check(EnforceTargetMinimum(1)&&tp==108&&sl==96,"Unknown/deleted target recovers 2R from original filled risk");
tp=103;restore=false;Check(!EnforceTargetMinimum(1)&&sl==96,"Broker rejection keeps locked stop and retry pending");
restore=true;Check(EnforceTargetMinimum(1)&&tp==108,"Rejected restoration retries successfully");
tp=103;limits=false;Check(!EnforceTargetMinimum(1)&&sl==96,"Broker freeze defers TP repair without SL movement");
Reset();side=1;sl=original=104;tp=92;CommitStop(1,104);EnforceTargetMinimum(1);tp=96.01;
Check(EnforceTargetMinimum(1)&&tp==92&&sl==104,"SELL invalid external target restored with SL unchanged");
Reset();CommitStop(1,96);Check(EditPositionTarget(1,104)&&tp==104&&sl==96,"Chart TP edit accepts 1R without SL movement");
Check(!EditPositionTarget(1,103.99)&&tp==104&&sl==96,"Chart TP below 1R rejected before broker send");
Check(EditPositionTarget(1,108.001)&&tp==108.01&&sl==96,"Chart gesture selects outward tick for TP only");
allowed=false;int before=modifications;Check(!EditPositionTarget(1,110)&&modifications==before,"Account permission gate blocks chart target send");allowed=true;
ReleaseProtectionLease(protectionFence);ownerBlocked=true;Check(!EditPositionTarget(1,110)&&modifications==before,"Account-wide owner blocks concurrent TP edit");ownerBlocked=false;double lease=0;AcquireProtectionLease(ref lease);
restore=false;Check(!EditPositionTarget(1,110)&&tp==108.01&&sl==96,"Rejected chart TP preserves current stop and target");
Reset();side=1;sl=original=104;tp=92;CommitStop(1,104);Check(EditPositionTarget(1,95.999)&&tp==95.99&&sl==104,"SELL gesture selects outward tick and preserves locked SL");
'@
$script=$script.Substring(0,$start)+$cases+$script.Substring($end)
Invoke-Expression $script
