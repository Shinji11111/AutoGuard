$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$source=Get-Content -LiteralPath (Join-Path $root 'src/MultiAccount.cs') -Raw
$start=$source.IndexOf('        internal static bool SessionOpened(')
$code=$source.Substring($start,$source.IndexOf('        static bool TerminalRunning(',$start)-$start)
$code=$code.Replace('internal static bool SessionOpened(', 'static bool SessionOpened(').Replace('public static void RestoreAccountSessions(', 'static void RestoreAccountSessions(')
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.IO;
using System.Diagnostics;
public static class CopyReconnectFixture {
class Settings {public string Mt5Path="primary";}
class CopyAccount {public string Id,Login="fixture",Terminal,ConnectionResult;public bool Enabled,Pending;}
static object Gate=new object();static List<CopyAccount> Items=new List<CopyAccount>();
static HashSet<string> running=new HashSet<string>();static List<string> calls=new List<string>();
static string failing="";static bool removeDuringSnapshot;
static List<CopyAccount> Snapshot(){var copy=new List<CopyAccount>(Items);if(removeDuringSnapshot)Items.Clear();return copy;}
static HashSet<int> RunningSessionIds(string path){return running.Count==0?new HashSet<int>():new HashSet<int>{1};}
static bool TerminalRunning(string path){return running.Contains(path);}
static void EnsureIndependentSession(CopyAccount x){}
static bool StartAccountSession(CopyAccount x,Settings cfg){if(TerminalRunning(x.Terminal))return false;calls.Add(x.Id);if(x.Id==failing)throw new Exception("connection unavailable");running.Add(x.Terminal);return true;}
static class Paths {public static string StartupIni="unused";}
static class Mt5 {public static string StartupArguments(string a,string b){throw new Exception("Unexpected primary launch in isolated test");}}
static class Log {public static void Write(string message){}}
$code
static void Check(bool ok,string message){if(!ok)throw new Exception(message);Console.WriteLine("PASS "+message);}
static void Reset(){Items.Clear();calls.Clear();running.Clear();running.Add("primary");failing="";removeDuringSnapshot=false;}
public static void Run(){
var cfg=new Settings();
Reset();Items.Add(new CopyAccount{Id="source",Terminal="primary",Enabled=true});Items.Add(new CopyAccount{Id="off",Terminal="off",Enabled=false});
Items.Add(new CopyAccount{Id="pending",Terminal="pending",Enabled=true,Pending=true});Items.Add(new CopyAccount{Id="follower",Terminal="independent",Enabled=true});RestoreAccountSessions(cfg);
Check(calls.Count==3&&calls.Contains("off")&&calls.Contains("follower"),"Opening MT5 starts ON and OFF saved sessions without restarting the running source");
Check(Items.Find(x=>x.Id=="follower").Enabled&&!Items.Find(x=>x.Id=="off").Enabled,"Session startup preserves saved ON/OFF membership");
RestoreAccountSessions(cfg);Check(calls.Count==3,"Repeated workspace startup cannot duplicate running sessions");
Reset();failing="broken";var broken=new CopyAccount{Id="broken",Terminal="broken",Enabled=false};Items.Add(broken);Items.Add(new CopyAccount{Id="next",Terminal="next",Enabled=true});RestoreAccountSessions(cfg);
Check(calls.Count==2&&!broken.Enabled&&broken.ConnectionResult=="connection unavailable","Failed account startup reports an error, retains OFF and does not block other accounts");
Reset();Items.Add(new CopyAccount{Id="removed",Terminal="gone"});removeDuringSnapshot=true;RestoreAccountSessions(cfg);
Check(calls.Count==0,"Removed account cannot reopen from stale startup snapshot");
Reset();Items.Add(new CopyAccount{Id="off",Terminal="off"});running.Clear();RestoreAccountSessions(cfg);
Check(calls.Count==0,"Queued startup cannot reopen a fully closed workspace");
Check(SessionOpened(new HashSet<int>(),new HashSet<int>{4}),"First MT5 opening triggers workspace startup");
Check(!SessionOpened(new HashSet<int>{4,5},new HashSet<int>{4}),"Closing one account alone never triggers reopening");
Check(SessionOpened(new HashSet<int>{4},new HashSet<int>{4,6}),"Opening another registered terminal triggers workspace startup");
Check(!SessionOpened(new HashSet<int>{4},new HashSet<int>()),"Closing all MT5 sessions never triggers reopening");
}
}
"@
[CopyReconnectFixture]::Run()
$program=Get-Content -LiteralPath (Join-Path $root 'src/Program.cs') -Raw
if($program -notmatch 'ThreadPool.QueueUserWorkItem\(delegate \{\s*try \{MultiAccount.RestoreAccountSessions\(Cfg\);\}' -or $program -notmatch 'void Tick\(\)\s*\{\s*CheckAccountSessions\(\);') {throw 'Account workspace restore is not wired to MT5 detection asynchronously'}
Write-Output 'PASS account workspace restore runs asynchronously on registered MT5 opening'
