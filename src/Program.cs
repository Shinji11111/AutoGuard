// AutoGuard Launcher - background watcher (tray) and entry point
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

namespace AutoGuard
{
    class TrayApp : ApplicationContext
    {
        const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
        public Settings Cfg = new Settings();
        public readonly object CfgLock = new object();
        public Settings SnapshotCfg() { lock (CfgLock) return Cfg.Clone(); }
        public volatile List<Acct> Accts = new List<Acct>();
        public string CurrentLogin = "", CurrentServer="";
        public DateTime LastCheck = DateTime.MinValue;
        public bool IsRunning;
        public DateTime? Mt5Start;
        public bool LaunchedByApp { get { return launchedByApp; } }
        public string TrackerState = "Starting";     // short text for the dashboard card
        public bool TrackerOk;
        readonly object trkLock = new object();
        DateTime lastTrkLaunch = DateTime.MinValue;
        readonly List<DateTime> trkRestarts = new List<DateTime>();
        bool trkWarned;
        bool trackerOpenPending;
        int dashboardGeneration;

        readonly NotifyIcon ni = new NotifyIcon();
        readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
        readonly Control sync = new Control();
        ToolStripMenuItem installUpdateItem;
        MainForm form;
        SidebarForm sidebar;
        bool wasRunning, keepWindow, launchedByApp;
        volatile bool quitting;
        public DateTime LastBeat = DateTime.MinValue;   // last time the dashboard page polled the local API
        string lastSig = "";
        int tick;
        DateTime nextUpdateCheck = DateTime.UtcNow.AddSeconds(15);
        string notifiedUpdateVersion = "";
        HashSet<int> observedSessions=new HashSet<int>();
        int sessionRestoreBusy;
        readonly Dictionary<string,string> protectionHealth=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        readonly Dictionary<string,int> protectionWarningStreak=new Dictionary<string,int>(StringComparer.OrdinalIgnoreCase);
        readonly Dictionary<string,string> externalNotices=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        HashSet<string> observedGroupFailures;
        internal sealed class ProtectionNotice
        {
            public string Title,Body;
            public bool IsWarning;
        }
        internal static ProtectionNotice NextProtectionNotice(Dictionary<string,string> notifiedHealth,Dictionary<string,int> warningStreaks,string terminal,bool warning,string message)
        {
            string previous;notifiedHealth.TryGetValue(terminal,out previous);
            if(!warning) {
                warningStreaks[terminal]=0;
                notifiedHealth[terminal]="healthy";
                if(previous!=null && previous!="healthy")
                    return new ProtectionNotice {Title="AutoGuard protection recovered",Body=message,IsWarning=false};
                return null;
            }
            string health=message.Split('|')[0].Trim();
            int streak;warningStreaks.TryGetValue(terminal,out streak);
            streak++;warningStreaks[terminal]=streak;
            // Ignore brief reload/startup transitions (for example symbol/timeframe switches).
            if((previous==null || previous=="healthy") && streak<3) return null;
            if(previous==health) return null;
            notifiedHealth[terminal]=health;
            return new ProtectionNotice {Title="AutoGuard protection needs attention",Body=message,IsWarning=true};
        }
        void WatchProtectionHealth()
        {
            var failures=MultiAccount.GroupFailures();
            if(observedGroupFailures==null) observedGroupFailures=new HashSet<string>(failures.Keys);
            foreach(var failure in failures) if(observedGroupFailures.Add(failure.Key)) {
                string notice="Linked entry halted: "+failure.Value+". Check Group outcomes; filled positions keep protection.";
                Log.Write(notice);
                try {ni.ShowBalloonTip(6000,"AutoGuard linked entry needs attention",notice,ToolTipIcon.Warning);} catch {}
            }
            var sessions=new HashSet<string>(StringComparer.OrdinalIgnoreCase);sessions.Add(Cfg.Mt5Path);
            foreach(var account in MultiAccount.Snapshot()) sessions.Add(account.Terminal);
            foreach(string terminal in sessions) {
                if(string.IsNullOrEmpty(terminal)) continue;
                var processes=Mt5.Find(terminal);DateTime? start=null;
                bool warning;string message;
                try {
                    if(processes.Count>0) {try{start=processes[0].StartTime;}catch{}}
                    var config=new Settings();config.Mt5Path=terminal;
                    message=Protection.Status(config,processes.Count>0,start,out warning);
                } finally { Mt5.DisposeAll(processes); }
                if(!warning) try {
                    string data=Mt5.DataDir(terminal),notice,old;
                    var report=Ini.Read(Path.Combine(data,@"MQL5\Files\AutoGuard-status.ini"));
                    if(report.TryGetValue("ExternalEntry",out notice)) {
                        if(externalNotices.TryGetValue(terminal,out old) && notice!="" && old!=notice) {
                            Log.Write(notice);ni.ShowBalloonTip(5000,"AutoGuard external entry",notice,ToolTipIcon.Info);
                        }
                        externalNotices[terminal]=notice;
                    }
                } catch {}
                var alert=NextProtectionNotice(protectionHealth,protectionWarningStreak,terminal,warning,message);
                if(alert==null) continue;
                Log.Write("Protection health: "+terminal+" | "+alert.Body);
                try {
                    ni.ShowBalloonTip(6000,alert.Title,alert.Body,alert.IsWarning?ToolTipIcon.Warning:ToolTipIcon.Info);
                } catch {}
            }
        }

        public TrayApp(bool autostart, EventWaitHandle showEvt, bool detected)
        {
            Paths.Ensure();
            Log.Trim();
            sync.CreateControl();
            IntPtr h = sync.Handle;
            Log.Sink = delegate (string line)
            {
                Post(delegate { if (form != null && !form.IsDisposed) form.AppendLog(line); });
            };

            Cfg.Load();
            Mirror.Load();
            MultiAccount.Load();
            if (string.IsNullOrEmpty(Cfg.Mt5Path) || !File.Exists(Cfg.Mt5Path))
            {
                string d = Mt5.Detect();
                if (d != null) { Cfg.Mt5Path = d; Log.Write("MetaTrader 5 found: " + d); }
                else Log.Write("MetaTrader 5 not found - set the path in Settings.");
            }
            if (string.IsNullOrEmpty(Cfg.TrackingSince)) Cfg.TrackingSince = DateTime.Now.Ticks.ToString();
            Cfg.Save();
            WriteStartupIni();
            string eaInstall = Protection.Install(Cfg);
            if (eaInstall != null) Log.Write(eaInstall);
            Uptime.Load(Cfg.TrackingSince);
            ApplyAutostart();

            Icon ic = SystemIcons.Shield;
            try { ic = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
            ni.Icon = ic;
            ni.Text = "AutoGuard";
            var menu = new ContextMenuStrip();
            menu.Items.Add("Open trade tracker", null, delegate { ShowWindow(); });
            menu.Items.Add("Classic window", null, delegate { ShowClassic(); });
            menu.Items.Add("Show MT5 control sidebar", null, delegate { if(sidebar!=null) sidebar.Reveal(); });
            menu.Items.Add("Restart tracker", null, delegate { RestartTracker(); });
            menu.Items.Add("Start MetaTrader 5", null, delegate { StartMt5(); });
            menu.Items.Add("Stop MetaTrader 5", null, delegate { StopMt5(false, null); });
            menu.Items.Add(new ToolStripSeparator());
            installUpdateItem = new ToolStripMenuItem("Install update & restart");
            installUpdateItem.Visible = false;
            try { installUpdateItem.Font = new Font(menu.Font, FontStyle.Bold); } catch { }
            installUpdateItem.Click += delegate { string err; if (!InstallUpdate(out err)) MessageBox.Show(err, "AutoGuard Update", MessageBoxButtons.OK, MessageBoxIcon.Warning); };
            menu.Items.Add(installUpdateItem);
            menu.Items.Add("Check for updates", null, delegate { CheckForUpdates(true); });
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("Quit completely", null, delegate { QuitAll(); });
            ni.ContextMenuStrip = menu;
            ni.DoubleClick += delegate { ShowWindow(); };
            ni.MouseClick += delegate(object sender, MouseEventArgs e) { if (e.Button == MouseButtons.Left) ShowWindow(); };
            ni.Visible = true;

            var t = new Thread(delegate ()
            {
                while (true)
                {
                    showEvt.WaitOne();
                    Post(delegate
                    {
                        ShowWindow();
                        if (Cfg.OpenMt5OnLaunch && !IsRunning) StartMt5();
                    });
                }
            });
            t.IsBackground = true;
            t.Start();

            Log.Write("AutoGuard started.");
            Log.Write("Auto Algo ON recovery enabled for configured MT5, including account changes. Terminal-wide EA execution permission; manual entry checks remain active.");
            CheckAccounts(true);               // catches accounts deleted while the app was not running
            if (Cfg.AttachProfile)
            {
                var profileProcs = Mt5.Find(Cfg.Mt5Path);
                bool profileRunning;
                try { profileRunning = profileProcs.Count > 0; }
                finally { Mt5.DisposeAll(profileProcs); }
                if (!profileRunning) Log.Write(Mt5.AttachExpert(Mt5.DataDir(Cfg.Mt5Path), Cfg.Expert));
            }

            bool running;
            var initProcs = Mt5.Find(Cfg.Mt5Path);
            try { running = initProcs.Count > 0; }
            finally { Mt5.DisposeAll(initProcs); }
            if (autostart)
            {
                if (!detected && Cfg.LaunchAtSignIn && !running) StartMt5();
            }
            else
            {
                if (Cfg.OpenMt5OnLaunch && !running) StartMt5();
            }
            // Tracker: no matter which came first (this app or MT5), it is started now and again whenever MT5 appears.
            string unpack = Tracker.ExtractEmbedded();
            if (unpack != null) Log.Write(unpack);
            PrepareAndStartTracker(!autostart);
            Api.Start(this);
            timer.Interval = 1500;
            timer.Tick += delegate { Tick(); };
            timer.Start();
            sidebar = new SidebarForm(this);
            CheckAccountSessions();
        }

        public void Post(Action a)
        {
            try { if (sync.IsHandleCreated) sync.BeginInvoke(a); } catch { }
        }

        // ------------------------------------------------------------ watcher
        void Tick()
        {
            CheckAccountSessions();
            List<Process> procs = Mt5.Find(Cfg.Mt5Path);
            bool running = false;
            Mt5Start = null;
            try
            {
                running = procs.Count > 0;
                IsRunning = running;
                if (running) { try { Mt5Start = procs[0].StartTime; } catch { } }
            }
            finally { Mt5.DisposeAll(procs); }
            Uptime.Update(running, Mt5Start);
            if(running) AutoAlgo.Maintain(Cfg.Mt5Path);

            if (running && !wasRunning)
            {
                Interlocked.Increment(ref dashboardGeneration);
                Log.Write("MetaTrader 5 detected.");
                string eaInstall = Protection.Install(Cfg);
                if (eaInstall != null) Log.Write(eaInstall);
                if (Cfg.OpenWindowWithMt5) ShowWindow();
                if (Cfg.StartTracker) StartTracker(false);
            }
            else if (!running && wasRunning)
            {
                Log.Write("MetaTrader 5 closed.");
                launchedByApp = false;
                int generation = Interlocked.Increment(ref dashboardGeneration);
                // The tracker window follows the terminal even during a restart.
                // Keep the tray/API alive so an explicit open still works while MT5 is closed.
                if (Cfg.CloseWithMt5) ThreadPool.QueueUserWorkItem(delegate
                {
                    // Serialize against an in-flight open. A late startup request must
                    // finish before the close, and an old close must not close a reopen.
                    lock (trkLock)
                    {
                        if (generation == dashboardGeneration) { Tracker.CloseDashboard(true); Log.Write("Dashboard close requested after MT5 closed; tracker backend retained."); }
                    }
                });
                if (keepWindow) keepWindow = false;
                else if (Cfg.CloseWithMt5) { if (form != null) form.CloseSilently(); }
                if (Cfg.AttachProfile)
                {
                    ThreadPool.QueueUserWorkItem(delegate
                    {
                        Thread.Sleep(4000);
                        List<Process> afterProcs = Mt5.Find(Cfg.Mt5Path);
                        bool stillStopped;
                        try { stillStopped = afterProcs.Count == 0; }
                        finally { Mt5.DisposeAll(afterProcs); }
                        if (stillStopped) Log.Write(Mt5.AttachExpert(Mt5.DataDir(Cfg.Mt5Path), Cfg.Expert));
                    });
                }
            }
            wasRunning = running;
            ni.Text = running ? "AutoGuard - MT5 running" : "AutoGuard - MT5 not running";
            ++tick;
            CheckAccounts(false);
            if (tick % 8 == 0) { WatchTracker(running); if(Cfg.StartWithWindows) Program.StartWatcher(); }
            if (Cfg.AutoCheckUpdates && DateTime.UtcNow >= nextUpdateCheck)
            {
                nextUpdateCheck = DateTime.UtcNow.AddHours(4);
                CheckForUpdates(false);
            }
            if (form != null && !form.IsDisposed) form.RefreshStatus();
            WatchProtectionHealth();
        }

        void CheckAccountSessions()
        {
            var current=MultiAccount.RunningSessionIds(Cfg.Mt5Path);
            bool opened=MultiAccount.SessionOpened(observedSessions,current);
            observedSessions=current;
            if(!opened || Interlocked.CompareExchange(ref sessionRestoreBusy,1,0)!=0) return;
            try {WriteStartupIni(SnapshotCfg());} catch(Exception ex) {Log.Write("Startup ini refresh: "+ex.Message);}
            ThreadPool.QueueUserWorkItem(delegate {
                try {MultiAccount.RestoreAccountSessions(Cfg);}
                catch(Exception ex) {Log.Write("Account workspace startup: "+ex.Message);}
                finally {Interlocked.Exchange(ref sessionRestoreBusy,0);}
            });
        }

        public void CheckAccounts(bool force)
        {
            MultiAccount.RefreshNativeMembership(Cfg);
            try { MultiAccount.RegisterPrimary(Cfg); } catch(Exception ex) { if(force) Log.Write("Copy account binding: "+ex.Message); }
            string dd = Mt5.DataDir(Cfg.Mt5Path);
            if (dd == null) { if (force) Log.Write("MT5 data folder not found yet - account sync waiting."); return; }
            string sig = Accounts.Signature(dd);
            string tdir = Tracker.FindDir(Cfg);
            string extra = "";
            try
            {
                string ci = Path.Combine(dd, Path.Combine("config", "common.ini"));
                if (File.Exists(ci)) extra = File.GetLastWriteTimeUtc(ci).Ticks.ToString();
                var identity=Accounts.CurrentIdentity(dd);string liveLogin,liveServer;
                if(identity.TryGetValue("Login",out liveLogin))extra += ":"+liveLogin;
                if(identity.TryGetValue("Server",out liveServer))extra += ":"+liveServer;
                if (tdir != null && Directory.Exists(Path.Combine(tdir, "data")))
                    extra += ":" + Directory.GetFiles(Path.Combine(tdir, "data"), "account_*.json").Length;
            }
            catch { }
            sig += "|" + extra + "|" + MultiAccount.MembershipSignature()+"|"+Mt5AccountInventory.Revision;
            if (sig == "|") return;
            if (!force && sig == lastSig) return;
            lastSig = sig;

            string note; List<string> toks;
            List<Acct> list = Mt5AccountInventory.Current(Cfg.Mt5Path);
            bool native=list!=null;
            if(native) {note="";toks=new List<string>();}
            else list = Accounts.Read(dd, out note, out toks);
            if (list == null) { Log.Write("Account check skipped: " + note); lastSig = ""; return; }
            var connectedIdentity=Accounts.CurrentIdentity(dd);
            connectedIdentity.TryGetValue("Login",out CurrentLogin);connectedIdentity.TryGetValue("Server",out CurrentServer);
            List<string> removed = new List<string>();
            List<Acct> next;
            if (native || list.Count > 0)
            {
                removed = Mirror.Reconcile(list);
                next = list;
                if (force) Log.Write("Accounts read from MT5: " + list.Count + ".");
            }
            else
            {
                next = Accounts.Fallback(dd, tdir);
                if(note.Length>0) Log.Write("Accounts: "+note+" - showing current identity and registered sessions only; archived history retained.");
            }
            if(!native)foreach(var account in Accounts.Fallback(dd,tdir))
                if(!next.Exists(a=>a.Login==account.Login&&a.Server==account.Server))next.Add(account);
            foreach(var account in MultiAccount.Snapshot())
                if(!next.Exists(a=>a.Login==account.Login&&a.Server==account.Server))next.Add(new Acct {Login=account.Login,Server=account.Server});
            next.RemoveAll(a=>MultiAccount.IsRemoved(a.Login,a.Server));
            Accts = next;
            LastCheck = DateTime.Now;
            foreach (string r in removed)
            {
                Log.Write("Account " + r + " was deleted in MetaTrader 5 -> removed from AutoGuard.");
                try { ni.ShowBalloonTip(4000, "AutoGuard", "Account " + r + " removed (deleted in MetaTrader 5).", ToolTipIcon.Info); } catch { }
            }
            if (form != null && !form.IsDisposed) form.RefreshAccounts();
        }

        // ---------------------------------------------------------- tracker
        void SetTracker(string state, bool ok) { TrackerState = state; TrackerOk = ok; }

        // Once per app start: make sure Python + the MetaTrader5 package are there, then start the tracker.
        void PrepareAndStartTracker(bool open)
        {
            if (!Cfg.StartTracker) { SetTracker("Off", false); return; }
            int generation = dashboardGeneration;
            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    if (Tracker.FindDir(Cfg) == null)
                    {
                        SetTracker("No folder", false);
                        Log.Write("Tracker not found: put a 'tracker' folder (with tracker.py) next to AutoGuard.exe, or pick it in Settings.");
                        return;
                    }
                    string py = Tracker.PythonVersion();
                    if (py == null)
                    {
                        SetTracker("No Python", false);
                        Log.Write("Python not found. Install 64-bit Python 3.10-3.13 from python.org and tick 'Add python.exe to PATH'.");
                        Post(delegate { try { ni.ShowBalloonTip(5000, "AutoGuard", "Python not found - the trade tracker needs it.", ToolTipIcon.Warning); } catch { } });
                        return;
                    }
                    if (!Tracker.PackageOk())
                    {
                        Log.Write("Installing the MetaTrader5 Python package...");
                        if (Tracker.InstallPackage()) Log.Write("MetaTrader5 package installed.");
                        else Log.Write("Could not install the MetaTrader5 package (internet? 64-bit Python 3.10-3.13?). Try Settings > Install / repair Python package.");
                    }
                    DoStartTracker(open, generation);
                }
                catch (Exception ex) { Log.Write("Tracker start failed: " + ex.Message); }
            });
        }

        public void StartTracker(bool open)
        {
            int generation = dashboardGeneration;
            ThreadPool.QueueUserWorkItem(delegate
            {
                try { DoStartTracker(open, generation); }
                catch (Exception ex) { Log.Write("Tracker start failed: " + ex.Message); }
            });
        }

        void DoStartTracker(bool open) { DoStartTracker(open, dashboardGeneration); }
        void DoStartTracker(bool open, int requestedGeneration)
        {
            lock (trkLock)
            {
                // Startup, terminal detection and dashboard opening can all arrive
                // before Python has bound its port. Coalesce that startup burst.
                if (quitting) return;
                open = DashboardOpenAllowed(open, requestedGeneration, dashboardGeneration);
                double launchAge = (DateTime.Now-lastTrkLaunch).TotalSeconds;
                if (launchAge < 5)
                {
                    // Coalesce launches, but retain an explicit tray/startup open request.
                    if (open && !trackerOpenPending)
                    {
                        trackerOpenPending = true;
                        int generation = dashboardGeneration;
                        int delay = (int)Math.Ceiling((5-launchAge)*1000);
                        ThreadPool.QueueUserWorkItem(delegate
                        {
                            Thread.Sleep(delay);
                            lock (trkLock)
                            {
                                trackerOpenPending = false;
                                if (!quitting && generation == dashboardGeneration) DoStartTracker(true);
                            }
                        });
                    }
                    return;
                }
                string dir = Tracker.FindDir(Cfg);
                if (dir == null)
                {
                    SetTracker("No folder", false);
                    if (open) Post(delegate { ShowClassic(); });
                    if (!trkWarned) { trkWarned = true; Log.Write("Tracker not found: put a 'tracker' folder (with tracker.py) next to AutoGuard.exe, or pick it in Settings."); }
                    return;
                }
                // Launch also rebinds an already-running backend to the configured MT5.
                string err = Tracker.Launch(dir, open, Cfg.Mt5Path);
                if (err != null)
                {
                    SetTracker("No Python", false);
                    if (open) Post(delegate { ShowClassic(); });
                    Log.Write("Tracker not started: " + err);
                    return;
                }
                lastTrkLaunch = DateTime.Now;
                SetTracker("Running", true);
                Log.Write("Tracker ready" + (open ? " (opening the trade dashboard)" : "") + ": " + dir);
            }
        }

        internal static bool DashboardOpenAllowed(bool requested, int generation, int current)
        { return requested && generation == current; }

        public void RestartTracker()
        {
            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    lock (trkLock)
                    {
                        int n = Tracker.StopAll();
                        Log.Write("Tracker stopped (" + n + " process" + (n == 1 ? "" : "es") + ").");
                        Thread.Sleep(1500);
                        lastTrkLaunch=DateTime.MinValue;
                        DoStartTracker(true);
                        }
                }
                catch (Exception ex) { Log.Write("Tracker restart failed: " + ex.Message); }
            });
        }

        // Every ~12 s: refresh the status and restart the tracker if it died while MT5 is running (max 5 times / 10 min).
        void WatchTracker(bool mt5Running)
        {
            if (!Cfg.StartTracker) { SetTracker("Off", false); return; }
            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    lock (trkLock)
                    {
                        if (Tracker.FindDir(Cfg) == null) { SetTracker("No folder", false); return; }
                        if (TrackerState == "No Python") return;
                        List<int> run = Tracker.Running();
                        if (run == null) return;                        // cannot tell: leave it alone
                        if (run.Count > 0) { SetTracker("Running", true); return; }
                        SetTracker("Stopped", false);
                        if (!mt5Running || (DateTime.Now - lastTrkLaunch).TotalSeconds < 30) return;
                        trkRestarts.RemoveAll(delegate (DateTime t) { return (DateTime.Now - t).TotalMinutes > 10; });
                        if (trkRestarts.Count >= 5) return;
                        trkRestarts.Add(DateTime.Now);
                        Log.Write("Tracker was not running - starting it again.");
                        DoStartTracker(false);
                        }
                }
                catch { }
            });
        }

        // ------------------------------------------------------- MT5 control
        void WriteStartupIni()
        {
            WriteStartupIni(SnapshotCfg());
        }

        internal static void WriteStartupIni(Settings c)
        {
            var sb = new StringBuilder();
            sb.AppendLine("; Generated by AutoGuard - change values on the Settings page.");
            sb.AppendLine("[Experts]");
            sb.AppendLine("Enabled=1");
            sb.AppendLine("AllowLiveTrading=1");
            sb.AppendLine("AllowDllImport=0");
            if (!c.AttachProfile)
            {
                sb.AppendLine("[StartUp]");
                sb.AppendLine("Expert=" + Ini.CleanValue(c.Expert));
                sb.AppendLine("Symbol=" + Ini.CleanValue(c.Symbol));
                sb.AppendLine("Period=" + Ini.CleanValue(c.Period));
                sb.AppendLine("ShutdownTerminal=0");
            }
            Directory.CreateDirectory(Path.GetDirectoryName(Paths.StartupIni));
            File.WriteAllText(Paths.StartupIni, sb.ToString(), new UTF8Encoding(false));
        }

        public bool StartMt5()
        {
            if (string.IsNullOrEmpty(Cfg.Mt5Path) || !File.Exists(Cfg.Mt5Path))
            {
                Log.Write("Cannot start: MetaTrader 5 program not found. Set it in Settings.");
                try { ni.ShowBalloonTip(4000, "AutoGuard", "MetaTrader 5 not found. Set the path in Settings.", ToolTipIcon.Warning); } catch { }
                return false;
            }
            List<Process> existing = Mt5.Find(Cfg.Mt5Path);
            bool alreadyRunning;
            try { alreadyRunning = existing.Count > 0; }
            finally { Mt5.DisposeAll(existing); }
            if (alreadyRunning) { Log.Write("MetaTrader 5 is already running."); return true; }
            try
            {
                string eaInstall = Protection.Install(Cfg);
                if (eaInstall != null) Log.Write(eaInstall);
                if (Cfg.AttachProfile) Log.Write(Mt5.AttachExpert(Mt5.DataDir(Cfg.Mt5Path), Cfg.Expert));
                WriteStartupIni();
                var psi = new ProcessStartInfo(Cfg.Mt5Path, Mt5.StartupArguments(Cfg.Mt5Path,Paths.StartupIni));
                psi.WorkingDirectory = Path.GetDirectoryName(Cfg.Mt5Path);
                psi.UseShellExecute = false;
                using (Process.Start(psi)) { }
                launchedByApp = true;
                Log.Write("Starting MetaTrader 5 with AutoGuard config.");
                return true;
            }
            catch (Exception ex) { Log.Write("Could not start MT5: " + ex.Message); return false; }
        }

        // Closes MT5 on a worker thread so the UI never freezes.
        public void StopMt5(bool keepWin, Action done)
        {
            keepWindow = keepWin;
            var t = new Thread(delegate ()
            {
                Log.Write("Closing MetaTrader 5...");
                bool ok = Mt5.CloseAll(Cfg.Mt5Path, Cfg.ForceKill, 20000);
                if (ok) Log.Write("MetaTrader 5 closed by AutoGuard.");
                else { Log.Write("MetaTrader 5 did not close. Close it manually or enable force-close in Settings."); keepWindow = false; }
                if (done != null) Post(delegate { done(); });
            });
            t.IsBackground = true;
            t.Start();
        }

        public void RestartMt5()
        {
            StopMt5(true, delegate
            {
                var t = new System.Windows.Forms.Timer();
                t.Interval = 1500;
                t.Tick += delegate { t.Stop(); t.Dispose(); StartMt5(); };
                t.Start();
            });
        }

        void QuitAll()
        {
            if (quitting) return;
            if (Cfg.CloseMt5WithApp && IsRunning)
            {
                if (Cfg.ConfirmClose)
                {
                    DialogResult r = MessageBox.Show("Quitting AutoGuard will also close MetaTrader 5.\r\nOrders are not protected while MT5 is closed.\r\n\r\nQuit both?",
                        "AutoGuard", MessageBoxButtons.YesNo, MessageBoxIcon.Warning);
                    if (r != DialogResult.Yes) return;
                }
                quitting = true;
                StopMt5(false, ExitNow);
            }
            else { quitting = true; ExitNow(); }
        }

        public void CheckForUpdates(bool manual)
        {
            Updater.CheckAsync(Updater.DefaultRepo, manual, delegate (UpdateSnapshot snap)
            {
                Post(delegate { OnUpdateChanged(snap, manual); });
            });
        }

        void OnUpdateChanged(UpdateSnapshot snap, bool manual)
        {
            if (installUpdateItem != null)
            {
                installUpdateItem.Visible = snap.Ready;
                if (snap.Ready) installUpdateItem.Text = "Install update (" + snap.AvailableVersion + ") & restart";
            }
            if (form != null && !form.IsDisposed) form.RefreshStatus();
            if (snap.Ready && !string.Equals(notifiedUpdateVersion, snap.AvailableVersion, StringComparison.OrdinalIgnoreCase))
            {
                notifiedUpdateVersion = snap.AvailableVersion;
                try
                {
                    ni.ShowBalloonTip(7000, "AutoGuard v" + snap.AvailableVersion + " ready",
                        "Verified update downloaded. Open AutoGuard or right-click the tray icon to Install & restart (MT5 stays open).",
                        ToolTipIcon.Info);
                }
                catch { }
            }
            else if (manual && (snap.State == "current" || snap.State == "error"))
            {
                try
                {
                    ni.ShowBalloonTip(4000, "AutoGuard Updates", snap.Message,
                        snap.State == "error" ? ToolTipIcon.Warning : ToolTipIcon.Info);
                }
                catch { }
            }
        }

        public bool InstallUpdate(out string error)
        {
            return InstallUpdate(out error, false);
        }

        public bool InstallUpdate(out string error, bool deferExit)
        {
            error = "";
            if (quitting) { error = "AutoGuard is already closing."; return false; }
            if (!Updater.StartInstall(Application.ExecutablePath, out error)) return false;
            quitting = true;
            Log.Write("Applying verified update and restarting AutoGuard (MT5 remains open)...");
            if (deferExit)
            {
                // Allow the HTTP 200 response to flush before Api.Stop() closes active sockets.
                ThreadPool.QueueUserWorkItem(delegate
                {
                    Thread.Sleep(250);
                    Post(delegate { ExitNow(); });
                });
            }
            else
            {
                ExitNow();
            }
            return true;
        }

        void ExitNow()
        {
            timer.Stop();
            Api.Stop();
            try { Tracker.CloseDashboard(true); } catch { }
            try { Tracker.StopAll(); } catch { }
            Uptime.Save();
            ni.Visible = false;
            ni.Dispose();
            if (form != null && !form.IsDisposed) form.CloseSilently();
            if (sidebar != null && !sidebar.IsDisposed) { sidebar.Close(); sidebar.Dispose(); }
            ExitThread();
        }

        public void SaveSettings()
        {
            lock (CfgLock) Cfg.Save();
            ApplyAutostart();
            Log.Write("Settings saved.");
            lastSig = "";
            CheckAccounts(true);
            if (form != null && !form.IsDisposed) form.RefreshStatus();
        }

        void ApplyAutostart()
        {
            try
            {
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RunKey, true))
                {
                    if (k != null)
                    {
                        if (Cfg.StartWithWindows) k.SetValue("AutoGuard", "\"" + Application.ExecutablePath + "\" --watch-mt5 --autostart");
                        else k.DeleteValue("AutoGuard", false);
                    }
                }
                string lnk = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup), "AutoGuard MT5.lnk");
                if (Cfg.StartWithWindows && File.Exists(lnk)) { File.Delete(lnk); Log.Write("Old startup shortcut from the batch kit removed."); }
                if (Cfg.StartWithWindows) Program.StartWatcher();
            }
            catch (Exception ex) { Log.Write("Autostart setting failed: " + ex.Message); }
        }

        // ------------------------------------------------------------- window
        // The window people see is the trade dashboard (browser app window served by the tracker).
        public void ShowWindow()
        {
            if (quitting) return;
            if (!Cfg.StartTracker || Tracker.FindDir(Cfg) == null) { ShowClassic(); return; }
            StartTracker(true);
        }

        public bool FocusChart(string symbol, string timeframe, out string message)
        {
            message = "";
            if (quitting || sidebar == null || sidebar.IsDisposed || !sync.IsHandleCreated)
            {
                message = "AutoGuard sidebar is not ready yet.";
                return false;
            }
            bool ok = false;
            string err = "";
            try
            {
                sync.Invoke((Action)delegate { ok = sidebar.FocusChart(symbol, timeframe, out err); });
            }
            catch (Exception ex)
            {
                message = "Could not switch MT5 chart: " + ex.Message;
                return false;
            }
            message = ok ? ("Directed MT5 to " + symbol + " " + timeframe + " with AutoGuard sidebar.") : err;
            return ok;
        }

        // The page reports that its window was closed. Reload = page polls again within seconds; otherwise apply the rule.
        public void DashboardClosed()
        {
            DateTime t = DateTime.Now;
            int generation = dashboardGeneration;
            ThreadPool.QueueUserWorkItem(delegate
            {
                Thread.Sleep(8000);
                if (quitting || generation != dashboardGeneration || LastBeat > t) return;
                Post(delegate
                {
                    if (quitting || generation != dashboardGeneration || !Cfg.CloseMt5WithApp || !IsRunning) return;
                    if (Cfg.ConfirmClose)
                    {
                        DialogResult r = MessageBox.Show("Closing AutoGuard will also close MetaTrader 5.\r\nOrders are not protected while MT5 is closed.\r\n\r\nClose both?",
                            "AutoGuard", MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2);
                        if (r != DialogResult.Yes) { StartTracker(true); return; }
                    }
                    StopMt5(false, null);
                });
            });
        }

        public void ShowClassic()
        {
            if (quitting) return;
            if (form == null || form.IsDisposed)
            {
                form = new MainForm(this);
                form.FormClosed += delegate { form = null; };
                form.Show();
            }
            else
            {
                if (form.WindowState == FormWindowState.Minimized) form.WindowState = FormWindowState.Normal;
                form.Show();
            }
            form.TopMost = true; form.TopMost = false;
            form.Activate();
        }

        // ---------------------------------------------------------- self-test
        public void SelfTest(IWin32Window owner)
        {
            MessageBox.Show(owner, SelfTestReport(), "AutoGuard self-test", MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        public string SelfTestReport()
        {
            var sb = new StringBuilder();
            string dd = Mt5.DataDir(Cfg.Mt5Path);
            bool exe = File.Exists(Cfg.Mt5Path ?? "");
            sb.AppendLine((exe ? "OK    " : "FAIL  ") + "MT5 program: " + Cfg.Mt5Path);
            sb.AppendLine((dd != null ? "OK    " : "FAIL  ") + "MT5 data folder: " + (dd ?? "not found (start MT5 once)"));
            if (dd != null)
            {
                bool ea = File.Exists(Path.Combine(dd, Path.Combine("MQL5", Path.Combine("Experts", Cfg.Expert + ".ex5"))));
                sb.AppendLine((ea ? "OK    " : "FAIL  ") + "Compiled EA: MQL5\\Experts\\" + Cfg.Expert + ".ex5");
                bool ad = File.Exists(Accounts.FilePath(dd));
                sb.AppendLine((ad ? "OK    " : "FAIL  ") + "accounts.dat present");
                string note; List<string> toks;
                List<Acct> l = Accounts.Read(dd, out note, out toks);
                sb.AppendLine((l != null && l.Count > 0 ? "OK    " : "WARN  ") + "Accounts recognised: " + (l == null ? "read error" : l.Count.ToString()) + (note.Length > 0 ? "  (" + note + ")" : ""));
            }
            try { WriteStartupIni(); sb.AppendLine("OK    Launch config written: " + Paths.StartupIni); }
            catch (Exception ex) { sb.AppendLine("FAIL  Launch config: " + ex.Message); }
            bool reg = false;
            try { using (RegistryKey k = Registry.CurrentUser.OpenSubKey(RunKey)) reg = k != null && k.GetValue("AutoGuard") != null; } catch { }
            sb.AppendLine((reg == Cfg.StartWithWindows ? "OK    " : "WARN  ") + "Start with Windows: " + (reg ? "registered" : "not registered"));
            sb.AppendLine((IsRunning ? "OK    " : "INFO  ") + "MT5 running: " + IsRunning);
            bool protectionWarning;
            string protectionStatus = Protection.Status(Cfg, IsRunning, Mt5Start, out protectionWarning);
            sb.AppendLine((protectionWarning ? "WARN  " : "OK    ") + protectionStatus);
            string tdir = Tracker.FindDir(Cfg);
            sb.AppendLine((tdir != null ? "OK    " : "FAIL  ") + "Tracker folder: " + (tdir ?? "not found (tracker\\tracker.py next to AutoGuard.exe)"));
            string pyv = Tracker.PythonVersion();
            sb.AppendLine((pyv != null ? "OK    " : "FAIL  ") + "Python: " + (pyv ?? "not found (64-bit 3.10-3.13, tick Add python.exe to PATH)"));
            if (pyv != null) sb.AppendLine((Tracker.PackageOk() ? "OK    " : "FAIL  ") + "MetaTrader5 Python package");
            List<int> trun = Tracker.Running();
            sb.AppendLine((trun != null && trun.Count > 0 ? "OK    " : "INFO  ") + "Tracker running: " + (trun == null ? "unknown" : (trun.Count > 0).ToString()));
            Log.Write("Self-test run.");
            return sb.ToString();
        }
    }

    static class Program
    {
        [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

        internal static void StartWatcher()
        {
            try
            {
                if (MutexOwned("AutoGuard_MT5Watcher")) return;
                Process.Start(new ProcessStartInfo(Application.ExecutablePath, "--watch-mt5") { UseShellExecute = false, CreateNoWindow = true });
            }
            catch (Exception ex) { Log.Write("MT5 watcher recovery failed: " + ex.Message); }
        }

        internal static bool MutexOwned(string name)
        {
            try
            {
                using (var existing = Mutex.OpenExisting(name))
                {
                    bool acquired;
                    try { acquired = existing.WaitOne(0); }
                    catch (AbandonedMutexException) { acquired = true; }
                    if (!acquired) return true;
                    existing.ReleaseMutex();
                }
            }
            catch (WaitHandleCannotBeOpenedException) { }
            return false;
        }

        internal static bool RecoverLauncher(bool running, bool launcher, DateTime attempted, DateTime now)
        { return running && !launcher && (now-attempted).TotalSeconds >= 15; }

        static void WatchMt5(bool signIn)
        {
            bool first;
            using (var watcher = new Mutex(true, "AutoGuard_MT5Watcher", out first))
            {
                if (!first) return;
                if (signIn)
                {
                    var startup = new Settings(); startup.Load();
                    if (startup.StartWithWindows && startup.LaunchAtSignIn)
                        Process.Start(new ProcessStartInfo(Application.ExecutablePath, "--autostart") { UseShellExecute = false, CreateNoWindow = true });
                }
                DateTime attempted = DateTime.MinValue;
                bool previous = false;
                while (true)
                {
                    try
                    {
                        var cfg = new Settings(); cfg.Load();
                        if (!cfg.StartWithWindows) return;
                        bool running = false;
                        foreach (string path in MultiAccount.RegisteredTerminals(cfg.Mt5Path))
                        {
                            var processes = Mt5.Find(path);
                            try { running |= processes.Count > 0; }
                            finally { Mt5.DisposeAll(processes); }
                        }
                        if (RecoverLauncher(running, MutexOwned("AutoGuardLauncher_SingleInstance"), attempted, DateTime.UtcNow))
                        {
                            // Independent watcher survives quitting the tray app. No MT5 restart or account change.
                            attempted = DateTime.UtcNow;
                            Process.Start(new ProcessStartInfo(Application.ExecutablePath, "--mt5-detected") { UseShellExecute = false, CreateNoWindow = true });
                        }
                        // If the tray failed immediately before MT5 closed, still apply
                        // the saved window rule; never stop the tracker backend.
                        if(previous && !running && cfg.CloseWithMt5 && !MutexOwned("AutoGuardLauncher_SingleInstance"))
                            Tracker.CloseDashboard(true);
                        previous = running;
                    }
                    catch { }
                    Thread.Sleep(1500);
                }
            }
        }

        [STAThread]
        static void Main(string[] args)
        {
            if (Array.IndexOf(args, "--watch-mt5") >= 0) { WatchMt5(Array.IndexOf(args, "--autostart") >= 0); return; }
            if (Array.IndexOf(args, "--install-link") >= 0)
            {
                var cfg = new Settings(); cfg.Load(); cfg.StartWithWindows = true; cfg.Save();
                using (RegistryKey k = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run"))
                    k.SetValue("AutoGuard", "\"" + Application.ExecutablePath + "\" --watch-mt5 --autostart");
                StartWatcher(); return;
            }
            try { SetProcessDPIAware(); } catch { }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool first;
            var mutex = new Mutex(true, "AutoGuardLauncher_SingleInstance", out first);
            var showEvt = new EventWaitHandle(false, EventResetMode.AutoReset, "AutoGuardLauncher_Show");
            bool detected = Array.IndexOf(args, "--mt5-detected") >= 0;
            if (!first) { if(!detected) showEvt.Set(); return; }

            bool auto = Array.IndexOf(args, "--autostart") >= 0 || Array.IndexOf(args, "--mt5-detected") >= 0;
            try { Application.Run(new TrayApp(auto, showEvt, detected)); }
            catch (Exception ex)
            {
                try { File.AppendAllText(Paths.LogFile, "FATAL " + ex + "\r\n"); } catch { }
                MessageBox.Show("AutoGuard hit an error:\r\n" + ex.Message, "AutoGuard");
            }
            GC.KeepAlive(mutex);
        }
    }
}
