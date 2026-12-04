using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text;
using System.Threading;
using AutoGuard;

class CopyToggleTests
{
    static int checks;
    static void Check(bool ok,string label) {if(!ok)throw new Exception(label);checks++;Console.WriteLine("PASS "+label);}
    static string RawStatus(CopyAccount x){return (string)typeof(MultiAccount).GetMethod("ReadStatus",BindingFlags.Static|BindingFlags.NonPublic).Invoke(null,new object[]{x});}
    [STAThread] static void Main(string[] args)
    {
        if((args.Length==1&&args[0]=="--terminal-fixture") || string.Equals(Path.GetFileName(Assembly.GetExecutingAssembly().Location),"terminal64.exe",StringComparison.OrdinalIgnoreCase)) {Thread.Sleep(30000);return;}
        Paths.Ensure();Directory.CreateDirectory(MultiAccount.Common);
        var now=DateTime.UtcNow;
        Check(Program.RecoverLauncher(true,false,DateTime.MinValue,now),"watcher starts a missing launcher when MT5 is already open");
        Check(Program.RecoverLauncher(true,false,now.AddSeconds(-16),now),"watcher retries a crashed launcher without requiring another MT5 open event");
        Check(!Program.RecoverLauncher(true,false,now.AddSeconds(-5),now),"watcher throttles repeated launcher failures");
        Check(!Program.RecoverLauncher(false,false,DateTime.MinValue,now)&&!Program.RecoverLauncher(true,true,DateTime.MinValue,now),"watcher leaves stopped MT5 and an existing launcher alone");
        Check(!TrayApp.DashboardOpenAllowed(true,1,2)&&TrayApp.DashboardOpenAllowed(true,2,2)&&!TrayApp.DashboardOpenAllowed(false,2,2),"terminal closure invalidates queued dashboard opens while current explicit opens remain allowed");
        string mutexName="AutoGuard-Lifecycle-Test-"+Guid.NewGuid().ToString("N");
        Check(!Program.MutexOwned(mutexName),"missing lifecycle mutex is detected");
        using(var ready=new ManualResetEvent(false)) using(var release=new ManualResetEvent(false)) {
            var owner=new Thread(delegate(){using(var held=new Mutex(true,mutexName)){ready.Set();release.WaitOne();held.ReleaseMutex();}});
            owner.Start();ready.WaitOne();
            Check(Program.MutexOwned(mutexName),"live lifecycle owner is detected across threads");
            release.Set();owner.Join();
            Check(!Program.MutexOwned(mutexName),"exited lifecycle owner allows watcher recovery");
        }
        File.WriteAllText(Path.Combine(Paths.Dir,"copy-accounts.ini"),"");
        File.Delete(Path.Combine(Paths.Dir,"removed-accounts.ini.bak"));
        File.WriteAllText(Path.Combine(Paths.Dir,"removed-accounts.ini"),"");
        string recovered=Path.Combine(Paths.Dir,@"terminals\connect-recovered");
        Directory.CreateDirectory(Path.Combine(recovered,"config"));Directory.CreateDirectory(Path.Combine(recovered,@"MQL5\Files"));
        string recoveredExe=Path.Combine(recovered,"terminal64.exe");File.WriteAllText(recoveredExe,"fixture, never launched");
        File.WriteAllText(Path.Combine(recovered,@"config\common.ini"),"Login=123456\r\nServer=Old-Demo\r\n");
        string beat=Path.Combine(recovered,@"MQL5\Files\AutoGuard-status.ini");
        File.WriteAllText(beat,"Login=113979948\r\nServer=MetaQuotes-Demo\r\n");
        Check(Accounts.CurrentLogin(recovered)=="113979948","fresh EA identity overrides stale saved MT5 login");
        Check(Mt5.DataDir(recoveredExe)==recovered,"managed portable terminal uses its own data folder");
        Check(Mt5.StartupArguments(recoveredExe,"startup.ini").StartsWith("/portable"),"managed restart always uses portable data folder");
        string charts=Path.Combine(recovered,@"MQL5\Profiles\Charts\Default");Directory.CreateDirectory(charts);
        string recoveredChart=Path.Combine(charts,"fixture.chr");File.WriteAllText(recoveredChart,"<chart>saved user inputs</chart>");
        Check(Mt5.StartupArguments(recoveredExe,"unused.ini")=="/portable","saved charts/account restored without replacing EA inputs");
        File.Delete(recoveredChart);
        Check(Mt5.StartupArguments(recoveredExe,"startup.ini")=="/portable /config:\"startup.ini\"","initial setup chart restored when MT5 has not saved a profile");
        Check(Mt5.StartupArguments(Path.Combine(Paths.Dir,"terminal64.exe"),"C:\\Test User\\startup.ini")=="/config:\"C:\\Test User\\startup.ini\"","ordinary terminal keeps its normal data directory and quoted config path");
        MultiAccount.Load();MultiAccount.RegisterPrimary(new Settings {Mt5Path=recoveredExe});
        var imported=MultiAccount.Snapshot().Find(x=>x.Login=="113979948"&&x.Server=="MetaQuotes-Demo");
        Check(imported!=null&&!imported.Enabled&&imported.Terminal==recoveredExe,"existing MT5 demo discovered without pending setup or new terminal");
        MultiAccount.RegisterPrimary(new Settings {Mt5Path=recoveredExe});
        Check(MultiAccount.Snapshot().FindAll(x=>x.Id==imported.Id).Count==1,"repeated discovery does not duplicate the demo");
        MultiAccount.Remove(imported.Id);MultiAccount.RegisterPrimary(new Settings {Mt5Path=recoveredExe});
        Check(!MultiAccount.Snapshot().Exists(x=>x.Id==imported.Id),"automatic discovery respects explicit account removal");
        File.SetLastWriteTimeUtc(beat,DateTime.UtcNow.AddMinutes(-1));
        Check(Accounts.CurrentLogin(recovered)=="123456","expired heartbeat falls back to saved MT5 identity");
        File.WriteAllText(beat,"Login=0\r\nServer=MetaQuotes-Demo\r\n");
        Check(Accounts.CurrentLogin(recovered)=="123456","invalid live identity cannot register an account");
        var account=new CopyAccount {Id="0123456789abcdef01234567",Login="123456",Server="Demo",Terminal=Path.Combine(Paths.Dir,"terminal64.exe")};
        account.Id=(string)typeof(MultiAccount).GetMethod("Identity",BindingFlags.Static|BindingFlags.NonPublic).Invoke(null,new object[]{account.Login,account.Server});
        string config=MultiAccount.CopyStartupConfig(account,"XAUUSD","M1",null);
        Check(!config.Contains("[Experts]")&&!config.Contains("AllowLiveTrading")&&!config.Contains("AllowDllImport"),"session startup preserves saved algorithmic trading and DLL permissions");
        Check(config.Contains("Login=123456")&&config.Contains("Server=Demo")&&config.Contains("Symbol=XAUUSD")&&config.Contains("ExpertParameters=AutoGuard-copy-defaults.set"),"startup binds exact account / symbol and explicit safe defaults");
        Check(MultiAccount.CopyStartupConfig(account,"XAUUSD","M1","Saved").Contains("ProfileLast=Saved")&&!MultiAccount.CopyStartupConfig(account,"XAUUSD","M1","Saved").Contains("[StartUp]"),"existing profile is restored without recreating EA inputs");
        bool rejected=false;try {MultiAccount.CopyStartupConfig(account,"XAUUSD\r\nExpert=Bad","M1",null);}catch(ArgumentException){rejected=true;}
        Check(rejected,"startup rejects configuration injection");
        string data=Path.Combine(Paths.Dir,"profile-test"),dir=Path.Combine(data,@"MQL5\Profiles\Charts\Saved");Directory.CreateDirectory(dir);Directory.CreateDirectory(Path.Combine(data,"config"));
        File.WriteAllText(Path.Combine(data,@"config\common.ini"),"[Charts]\r\nProfileLast=Saved\r\n");
        string chart="<chart>\r\nsymbol=XAUUSD\r\n<expert>\r\nname=AutoGuard\r\nexpertmode=4\r\n<inputs>\r\nInpDemoOnly=false\r\nInpCurrentSymbolOnly=true\r\nInpMagicNumber=123\r\n</inputs>\r\n</expert>\r\n</chart>\r\n";
        string file=Path.Combine(dir,"chart01.chr");File.WriteAllText(file,chart,Encoding.Unicode);
        Check(MultiAccount.EnableSavedExpert(data)=="Saved"&&File.ReadAllText(file)==chart,"existing demo / coverage / magic inputs and permission bits are preserved");
        byte[] first=File.ReadAllBytes(file);MultiAccount.EnableSavedExpert(data);Check(Convert.ToBase64String(first)==Convert.ToBase64String(File.ReadAllBytes(file)),"repeated setup is idempotent");
        File.WriteAllText(Path.Combine(data,@"config\common.ini"),"ProfileLast=Default\r\n");
        rejected=false;try{MultiAccount.EnableSavedExpert(data);}catch(InvalidOperationException){rejected=true;}
        Check(rejected,"inactive existing AutoGuard inputs cannot silently become defaults");
        string fresh=Path.Combine(Paths.Dir,"fresh-profile");
        Check(MultiAccount.EnableSavedExpert(fresh)==null&&File.Exists(Path.Combine(fresh,@"MQL5\Presets\AutoGuard-copy-defaults.set")),"first attachment explicitly selects safe EA defaults");
        var items=(List<CopyAccount>)typeof(MultiAccount).GetField("Items",BindingFlags.Static|BindingFlags.NonPublic).GetValue(null);items.Clear();items.Add(account);
        account.Terminal=recoveredExe;
        File.WriteAllText(Path.Combine(recovered,@"config\common.ini"),"Login=654321\r\nServer=Other-Demo\r\n");
        Check(MultiAccount.Status(account).Contains("separate logged-in terminal"),"accounts sharing a terminal report inactive identity instead of copy readiness");
        account.Terminal=Path.Combine(Paths.Dir,"missing","terminal64.exe");
        account.Enabled=true;account.Pending=true;account.Connecting=true;
        MultiAccount.Toggle(account.Id,false,new Settings());
        Check(!account.Enabled&&!account.Pending&&File.ReadAllText(Path.Combine(MultiAccount.Common,"members.csv"))=="","disable immediately removes membership and cancels a pending enable");
        MultiAccount.Toggle(account.Id,true,new Settings());
        Check(account.Pending&&account.Enabled&&File.ReadAllText(Path.Combine(MultiAccount.Common,"members.csv")).Contains(account.Id),"enable during existing connection saves ON; EA readiness remains independently guarded");
        account.Pending=false;account.Connecting=false;
        string status=Path.Combine(MultiAccount.Common,account.Id+".status");File.WriteAllText(status,"READY|999999 @ Demo | XAUUSD | ");
        Check(RawStatus(account)=="EA account identity not confirmed","wrong account heartbeat is rejected");
        File.WriteAllText(status,"READY|123456 @ Demo | XAUUSD | |"+Protection.Protocol+"|"+Protection.Rules+"|fixture|0");File.SetLastWriteTimeUtc(status,DateTime.UtcNow.AddSeconds(-20));
        Check(RawStatus(account)=="Offline / EA not confirmed","stale READY heartbeat is rejected");
        File.SetLastWriteTimeUtc(status,DateTime.UtcNow.AddSeconds(20));
        Check(RawStatus(account)=="Offline / EA not confirmed","future READY heartbeat is rejected");
        File.SetLastWriteTimeUtc(status,DateTime.UtcNow);
        Check(MultiAccount.Status(account).StartsWith("MT5 CLOSED")&&MultiAccount.CopyState(account,MultiAccount.Status(account))=="OFFLINE","Fresh orphan READY file cannot report an absent terminal as copying ON");
        string readyDir=Path.Combine(Paths.Dir,"ready-terminal-fixture");Directory.CreateDirectory(readyDir);
        string readyExe=Path.Combine(readyDir,"terminal64.exe");File.Copy(Assembly.GetExecutingAssembly().Location,readyExe,true);
        using(var readyTerminal=System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(readyExe,"--terminal-fixture"){UseShellExecute=false,CreateNoWindow=true})) {
        try {
        account.Terminal=readyExe;
        File.SetLastWriteTimeUtc(status,readyTerminal.StartTime.ToUniversalTime().AddSeconds(-1));
        Check(RawStatus(account).Contains("previous MT5 session"),"new process rejects previous-session READY within the freshness window");
        File.WriteAllText(status,"READY|123456 @ Demo | XAUUSD | |"+Protection.Protocol+"|"+Protection.Rules+"|fixture|0");
        MultiAccount.Toggle(account.Id,true,new Settings());
        Check(account.Enabled&&!account.Pending&&File.ReadAllText(Path.Combine(MultiAccount.Common,"members.csv")).Contains(account.Id+",123456,Demo"),"confirmed READY enables copying immediately");
        Check(!account.Connecting,"READY toggle never starts a connection or restarts MT5");
        MultiAccount.Load();Check(MultiAccount.Snapshot().Count==1&&MultiAccount.Snapshot()[0].Enabled&&!MultiAccount.Snapshot()[0].Pending,"launcher restart restores saved ON without requiring another toggle");
        var watched=MultiAccount.RegisteredTerminals("primary-terminal64.exe");
        Check(watched.Count==2&&watched.Contains(account.Terminal),"watcher includes saved copy terminals without publishing or starting them");
        Check(MultiAccount.RegisteredTerminals(account.Terminal).Count==1,"watcher deduplicates primary and copy terminal paths");
        File.Delete(status);MultiAccount.Load();
        Check(MultiAccount.Snapshot()[0].Enabled&&File.ReadAllText(Path.Combine(MultiAccount.Common,"members.csv")).Contains(account.Id),"saved ON survives a computer restart with no live heartbeat");
        MultiAccount.Toggle(account.Id,false,new Settings());MultiAccount.Load();
        Check(!MultiAccount.Snapshot()[0].Enabled&&File.ReadAllText(Path.Combine(MultiAccount.Common,"members.csv"))=="","saved OFF survives restart and removes membership immediately");
        File.WriteAllText(status,"READY|123456 @ Demo | XAUUSD | |"+Protection.Protocol+"|"+Protection.Rules+"|fixture|0");
        MultiAccount.Toggle(account.Id,true,new Settings());MultiAccount.RegisterPrimary(new Settings {Mt5Path=recoveredExe});MultiAccount.Load();
        Check(MultiAccount.Snapshot().Find(x=>x.Id==account.Id).Enabled,"saving another discovered account preserves existing ON selection");
        MultiAccount.Toggle(account.Id,false,new Settings());MultiAccount.Load();MultiAccount.Load();
        Check(!MultiAccount.Snapshot().Find(x=>x.Id==account.Id).Enabled,"repeated restarts preserve latest explicit OFF");
        } finally {if(!readyTerminal.HasExited)readyTerminal.Kill();readyTerminal.WaitForExit();}
        }
        account.Terminal=Path.Combine(Paths.Dir,"missing","terminal64.exe");
        items.Clear();items.Add(account);account.Enabled=false;account.Connecting=false;File.Delete(status);
        MultiAccount.Toggle(account.Id,true,new Settings());
        DateTime until=DateTime.UtcNow.AddSeconds(5);while(account.Connecting&&DateTime.UtcNow<until)Thread.Sleep(20);
        Check(account.Enabled&&!account.Pending&&!account.Connecting&&MultiAccount.Status(account).Contains("Registered MT5 program is missing"),"setup failure retains ON preference with an actionable connection result");
        MultiAccount.Load();
        Check(MultiAccount.Snapshot().Find(x=>x.Id==account.Id).Enabled,"connection failure cannot reset saved ON after restart");
        MultiAccount.Toggle(account.Id,false,new Settings());MultiAccount.Load();
        Check(!MultiAccount.Snapshot().Find(x=>x.Id==account.Id).Enabled,"OFF after failed connection is retained");
        string runningDir=Path.Combine(Paths.Dir,"running-terminal-fixture");Directory.CreateDirectory(runningDir);
        string runningExe=Path.Combine(runningDir,"terminal64.exe");
        File.Copy(Assembly.GetExecutingAssembly().Location,runningExe,true);
        using(var terminal=System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(runningExe,"--terminal-fixture") {UseShellExecute=false,CreateNoWindow=true})) {
            try {
                account.Terminal=runningExe;items.Clear();items.Add(account);
                File.WriteAllText(status,"BLOCKED|123456 @ Demo | XAUUSD | permissions unavailable");
                MultiAccount.Toggle(account.Id,true,new Settings());
                Check(account.Enabled&&!account.Pending&&!account.Connecting&&!terminal.HasExited,"ON with blocked running MT5 changes membership without restart or connection worker");
                Check(MultiAccount.CopyState(account,MultiAccount.Status(account))=="WAITING"&&!MultiAccount.CopyActive(account,MultiAccount.Status(account)),"Requested copy with blocked live terminal displays WAITING, never ON");
                File.WriteAllText(status,"READY|123456 @ Demo | XAUUSD | |"+Protection.Protocol+"|"+Protection.Rules+"|fixture|0");
                Check(MultiAccount.CopyState(account,MultiAccount.Status(account))=="READY"&&MultiAccount.CopyActive(account,MultiAccount.Status(account)),"Requested copy becomes READY only with running identity-matched fresh READY heartbeat");
                MultiAccount.Load();Check(MultiAccount.Snapshot()[0].Enabled,"blocked running session retains ON across restart");
                MultiAccount.Toggle(account.Id,false,new Settings());
                Check(!terminal.HasExited&&File.ReadAllText(Path.Combine(MultiAccount.Common,"members.csv"))=="","OFF removes membership without closing running MT5");
                var offSnapshot=MultiAccount.Snapshot()[0];
                Check(MultiAccount.CopyState(offSnapshot,MultiAccount.Status(offSnapshot))=="OFF"&&!MultiAccount.CopyActive(offSnapshot,MultiAccount.Status(offSnapshot)),"READY alone cannot activate an OFF copy preference");
                MultiAccount.Load();Check(!MultiAccount.Snapshot()[0].Enabled,"running session OFF survives restart");
            } finally {if(!terminal.HasExited)terminal.Kill();terminal.WaitForExit();}
        }
        string shared=Path.Combine(Paths.Dir,@"terminals\shared-fixture");Directory.CreateDirectory(Path.Combine(shared,"config"));
        string sharedExe=Path.Combine(shared,"terminal64.exe");File.WriteAllText(sharedExe,"installation fixture, never launched");
        File.WriteAllText(Path.Combine(shared,@"config\common.ini"),"Login=222222\r\nServer=Other-Demo\r\n");
        File.WriteAllText(Path.Combine(shared,@"config\accounts.dat"),"private fixture: do not clone");
        var peer=new CopyAccount {Login="222222",Server="Other-Demo",Terminal=sharedExe,Enabled=false};
        peer.Id=(string)typeof(MultiAccount).GetMethod("Identity",BindingFlags.Static|BindingFlags.NonPublic).Invoke(null,new object[]{peer.Login,peer.Server});
        account.Terminal=sharedExe;account.Enabled=true;account.Pending=account.Connecting=false;
        items.Clear();items.Add(account);items.Add(peer);
        Check(MultiAccount.Status(account).Contains("Shared MT5 session"),"shared terminal collision exposes an explicit repair action");
        var separate=typeof(MultiAccount).GetMethod("EnsureIndependentSession",BindingFlags.Static|BindingFlags.NonPublic);
        separate.Invoke(null,new object[]{peer});Check(peer.Terminal==sharedExe,"repair preserves the active account session");
        separate.Invoke(null,new object[]{account});
        Check(account.Terminal!=sharedExe&&File.Exists(account.Terminal)&&peer.Terminal==sharedExe,"inactive shared registration gets its own installation without replacing active terminal");
        string separated=Path.GetDirectoryName(account.Terminal);
        Check(!File.Exists(Path.Combine(separated,@"config\accounts.dat"))&&!File.Exists(Path.Combine(separated,@"config\common.ini")),"session repair never clones passwords or account settings");
        Check(File.ReadAllText(Path.Combine(separated,@"MQL5\Files\AutoGuard-copy-id.txt")).StartsWith(account.Id+"\n"+account.Login),"independent session binds exact saved identity");
        Check(account.Enabled&&!peer.Enabled&&!account.Pending&&!account.Connecting,"session repair preserves ON/OFF without starting copy or terminal workers");
        string separatedExe=account.Terminal;separate.Invoke(null,new object[]{account});Check(account.Terminal==separatedExe,"independent session repair is idempotent");
        MultiAccount.Load();Check(MultiAccount.Snapshot().Exists(x=>x.Id==account.Id&&x.Terminal==separatedExe&&x.Enabled),"independent session repair and ON preference survive restart");
        string workspace=Path.Combine(Paths.Dir,@"terminals\workspace-startup");
        var workspaceAccounts=new List<CopyAccount>();
        foreach(bool enabled in new[]{false,true}) {
            string folder=Path.Combine(workspace,enabled?"on":"off");Directory.CreateDirectory(Path.Combine(folder,"config"));
            string exe=Path.Combine(folder,"terminal64.exe");File.Copy(Assembly.GetExecutingAssembly().Location,exe,true);
            var row=new CopyAccount {Login=enabled?"999778":"999777",Server="Demo",Terminal=exe,Enabled=enabled};
            row.Id=(string)typeof(MultiAccount).GetMethod("Identity",BindingFlags.Static|BindingFlags.NonPublic).Invoke(null,new object[]{row.Login,row.Server});
            workspaceAccounts.Add(row);
        }
        items.Clear();items.AddRange(workspaceAccounts);
        string beforeConfig=File.ReadAllText(Path.Combine(Paths.Dir,"copy-accounts.ini"));
        string beforeMembers=File.ReadAllText(Path.Combine(MultiAccount.Common,"members.csv"));
        var workspaceCfg=new Settings {Mt5Path=runningExe,Symbol="XAUUSD",Period="M1"};
        using(var primary=System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(runningExe,"--terminal-fixture") {UseShellExecute=false,CreateNoWindow=true})) {
            try {
                MultiAccount.RestoreAccountSessions(workspaceCfg);
                var ids=new Dictionary<string,int>();
                foreach(var row in workspaceAccounts) {
                    var processes=Mt5.Find(row.Terminal);
                    try {Check(processes.Count==1,"Workspace opens saved "+(row.Enabled?"ON":"OFF")+" account process");ids[row.Id]=processes[0].Id;}
                    finally {foreach(var p in processes)p.Dispose();}
                }
                foreach(var row in workspaceAccounts)foreach(var p in Mt5.Find(row.Terminal)){try {p.Kill();p.WaitForExit();}finally{p.Dispose();}}
                foreach(var row in workspaceAccounts) {
                    string response=MultiAccount.Reconnect(row.Id,workspaceCfg);
                    DateTime reconnectDeadline=DateTime.UtcNow.AddSeconds(5);while(row.Connecting&&DateTime.UtcNow<reconnectDeadline)Thread.Sleep(20);
                    var processes=Mt5.Find(row.Terminal);
                    try {Check(processes.Count==1,"Reconnect opens stopped "+(row.Enabled?"ON":"OFF")+" session without a toggle cycle");ids[row.Id]=processes[0].Id;}
                    finally {foreach(var p in processes)p.Dispose();}
                }
                Check(workspaceCfg.Mt5Path==runningExe&&!workspaceAccounts[0].Enabled&&workspaceAccounts[1].Enabled&&File.ReadAllText(Path.Combine(MultiAccount.Common,"members.csv"))==beforeMembers,"Reconnect preserves selected primary, ON/OFF choices and membership");
                Check(!workspaceAccounts[0].Enabled&&workspaceAccounts[1].Enabled&&workspaceAccounts.TrueForAll(x=>!x.Pending&&!x.Connecting),"Opening sessions never enables OFF or creates copy workers");
                Check(File.ReadAllText(Path.Combine(Paths.Dir,"copy-accounts.ini"))==beforeConfig&&File.ReadAllText(Path.Combine(MultiAccount.Common,"members.csv"))==beforeMembers,"Session startup never writes copy preferences or membership");
                Check(workspaceCfg.Mt5Path==runningExe&&!primary.HasExited,"Workspace retains selected terminal and running primary");
                MultiAccount.RestoreAccountSessions(workspaceCfg);
                foreach(var row in workspaceAccounts) {
                    var processes=Mt5.Find(row.Terminal);
                    try {Check(processes.Count==1&&processes[0].Id==ids[row.Id],"Repeated startup retains same "+(row.Enabled?"ON":"OFF")+" process");}
                    finally {foreach(var p in processes)p.Dispose();}
                }
            } finally {
                foreach(var row in workspaceAccounts)foreach(var p in Mt5.Find(row.Terminal)){try {p.Kill();p.WaitForExit();}finally{p.Dispose();}}
                if(!primary.HasExited)primary.Kill();primary.WaitForExit();
            }
        }
        // #14: Missing terminal validation must happen before mutating cfg.Mt5Path.
        string missingExe=Path.Combine(Paths.Dir,"terminals","missing-open","terminal64.exe");
        string missingId=(string)typeof(MultiAccount).GetMethod("Identity",BindingFlags.Static|BindingFlags.NonPublic).Invoke(null,new object[]{"777888","Broker-Missing"});
        var missingRow=new CopyAccount {Id=missingId,Login="777888",Server="Broker-Missing",Terminal=missingExe,Enabled=false};
        items.Add(missingRow);
        string beforeMissingPath=workspaceCfg.Mt5Path;
        bool missingThrew=false;
        try {MultiAccount.Open(missingId,workspaceCfg);} catch(FileNotFoundException) {missingThrew=true;}
        Check(missingThrew&&workspaceCfg.Mt5Path==beforeMissingPath,"Open validates missing terminal before mutating cfg.Mt5Path");
        items.Remove(missingRow);
        // #54: WriteStartupIni initializes Paths.StartupIni and InstallBundledExperts skips missing optional resources without 0-byte files.
        TrayApp.WriteStartupIni(workspaceCfg);
        Check(File.Exists(Paths.StartupIni)&&File.ReadAllText(Paths.StartupIni).Contains("[Experts]"),"WriteStartupIni initializes Paths.StartupIni for follower-first launch");
        string bundleDir=Path.Combine(Paths.Dir,"bundle-check");
        typeof(MultiAccount).GetMethod("InstallBundledExperts",BindingFlags.Static|BindingFlags.NonPublic).Invoke(null,new object[]{bundleDir});
        Check(new FileInfo(Path.Combine(bundleDir,@"MQL5\Experts\AutoGuard.ex5")).Length>0&&!File.Exists(Path.Combine(bundleDir,@"MQL5\Indicators\AutoGuardMajorSR.ex5")),"Missing optional indicator resource never leaves a 0-byte .ex5 file");
        // #14: Stopped portable Open reuses EnableSavedExpert/CopyStartupConfig (preserving saved profile instead of bare [StartUp] Expert=AutoGuard).
        string savedProfileDir=Path.Combine(Paths.Dir,"terminals","saved-profile-open");
        Directory.CreateDirectory(Path.Combine(savedProfileDir,@"MQL5\Profiles\Charts\Default"));
        Directory.CreateDirectory(Path.Combine(savedProfileDir,@"MQL5\Files"));
        File.WriteAllText(Path.Combine(savedProfileDir,@"MQL5\Profiles\Charts\Default\chart01.chr"),"<chart>\r\n<expert>\r\nname=AutoGuard\r\n</expert>\r\n</chart>\r\n");
        string savedProfileId=(string)typeof(MultiAccount).GetMethod("Identity",BindingFlags.Static|BindingFlags.NonPublic).Invoke(null,new object[]{"888999","Broker-Saved"});
        string savedProfileExe=Path.Combine(savedProfileDir,"terminal64.exe");
        File.Copy(runningExe,savedProfileExe,true);
        var savedProfileRow=new CopyAccount {Id=savedProfileId,Login="888999",Server="Broker-Saved",Terminal=savedProfileExe,Enabled=false};
        items.Add(savedProfileRow);
        try {
            MultiAccount.Open(savedProfileId,workspaceCfg);
            string loginIni=File.ReadAllText(Path.Combine(savedProfileDir,"autoguard-login.ini"));
            Check(loginIni.Contains("ProfileLast=Default")&&!loginIni.Contains("[StartUp]"),"Stopped portable Open preserves saved EA profile via EnableSavedExpert and CopyStartupConfig");
        } finally {
            foreach(var p in Mt5.Find(savedProfileExe)){try {p.Kill();p.WaitForExit();}finally{p.Dispose();}}
            items.Remove(savedProfileRow);
        }
        Console.WriteLine(checks+" copy-toggle checks passed; no broker orders sent.");
    }
}
