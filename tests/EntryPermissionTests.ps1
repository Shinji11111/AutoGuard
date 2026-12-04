$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$ea=Get-Content -LiteralPath (Join-Path $root 'src/ea/AutoGuard.mq5') -Raw
$entry=$ea.Substring($ea.IndexOf('bool EntryAllowed('))
$entry=$entry.Substring(0,$entry.IndexOf('#include'))
$entry=$entry.Replace('bool EntryAllowed(', 'static bool EntryAllowed(').Replace('string &reason','ref string reason')
$entry=$entry.Replace('!AccountInfoInteger(', '!AccountFlag(').Replace('AccountOccupied(reason)','AccountOccupied(ref reason)').Replace('DailyEntryAllowed(reason)','DailyEntryAllowed(ref reason)').Replace('EntryStateAllowed(reason)','EntryStateAllowed(ref reason)')
$bridge=Get-Content -LiteralPath (Join-Path $root 'src/ea/Sidebar.mqh') -Raw
$start=$bridge.IndexOf('      if(blockedEntryReason!="" && blockedEntryBuy==')
$refresh=$bridge.Substring($start,$bridge.IndexOf('      string key=', $start)-$start)
Add-Type -TypeDefinition @"
using System;
public static class EntryPermissionFixture {
const int ACCOUNT_TRADE_MODE=0,ACCOUNT_TRADE_MODE_DEMO=1,ACCOUNT_TRADE_ALLOWED=2,ACCOUNT_TRADE_EXPERT=3;
const int TERMINAL_CONNECTED=4,TERMINAL_TRADE_ALLOWED=5,MQL_TRADE_ALLOWED=6;
static bool InpDemoOnly=true,occupied=false,dailyAllowed=true;
static int mode=ACCOUNT_TRADE_MODE_DEMO; static bool[] flags=new bool[7];
static bool TerminalInfoInteger(int key){return flags[key];}
static bool MQLInfoInteger(int key){return flags[key];}
static int AccountInfoInteger(int key){return mode;}
static bool AccountFlag(int key){return flags[key];}
static bool AccountOccupied(ref string reason){if(occupied)reason="occupied";return occupied;}
static bool DailyEntryAllowed(ref string reason){if(!dailyAllowed)reason="daily entries";return dailyAllowed;}
static bool EntryStateAllowed(ref string reason){return true;}
$entry
static string blockedEntryReason="",panelMessage="";static bool blockedEntryBuy=false;
static void ClearBlockedEntry(){blockedEntryReason="";}
static void Refresh(int side,bool ready,string reason){
$refresh
}
static void Check(bool condition,string message){if(!condition)throw new Exception(message);Console.WriteLine("PASS "+message);}
static void Reset(){for(int i=0;i<flags.Length;i++)flags[i]=true;mode=ACCOUNT_TRADE_MODE_DEMO;occupied=false;dailyAllowed=true;}
public static void Run(){
Reset();string reason="";Check(EntryAllowed(ref reason),"Permissions allow manual review when all execution controls pass");
int[] keys={TERMINAL_CONNECTED,TERMINAL_TRADE_ALLOWED,MQL_TRADE_ALLOWED,ACCOUNT_TRADE_ALLOWED,ACCOUNT_TRADE_EXPERT};
string[] messages={"disconnected","toolbar button","EA properties","account trading permission","EA order submission"};
for(int i=0;i<keys.Length;i++){Reset();flags[keys[i]]=false;reason="";Check(!EntryAllowed(ref reason)&&reason.Contains(messages[i]),"Specific permission blocks: "+messages[i]);}
Reset();mode=2;Check(!EntryAllowed(ref reason)&&reason.Contains("demo accounts only"),"Demo-only safeguard preserved");
Reset();occupied=true;Check(!EntryAllowed(ref reason)&&reason=="occupied","Occupancy safeguard preserved");
Reset();dailyAllowed=false;Check(!EntryAllowed(ref reason)&&reason=="daily entries","Daily-loss safeguard preserved");
Reset();flags[TERMINAL_TRADE_ALLOWED]=false;occupied=true;Check(!EntryAllowed(ref reason)&&reason.Contains("toolbar button"),"Permission failure remains first execution blocker");
blockedEntryReason="old permission";panelMessage=blockedEntryReason;blockedEntryBuy=false;
Refresh(1,true,"READY");Check(blockedEntryReason=="old permission","Recovery on other side does not erase the reviewed-side block");
Refresh(0,false,"spread limit");Check(blockedEntryReason=="spread limit"&&panelMessage=="spread limit","Changed blocker refreshes old banner");
Refresh(0,true,"READY");Check(blockedEntryReason==""&&panelMessage.Contains("acknowledgement required"),"Recovered block clears without submitting or confirming");
blockedEntryReason="old block";panelMessage="Trade cancelled";Refresh(0,true,"READY");Check(panelMessage=="Trade cancelled","Recovery preserves a newer action message");
}
}
"@
[EntryPermissionFixture]::Run()
