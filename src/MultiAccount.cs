// Independent portable MT5 sessions. Passwords stay in MT5, never in AutoGuard.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using System.Drawing;
using System.Drawing.Drawing2D;

namespace AutoGuard
{
    class AccountSurface : Panel
    {
        public Color Accent=Color.FromArgb(100,231,194);
        public AccountSurface() { DoubleBuffered=true; ResizeRedraw=true; }
        protected override void OnControlAdded(ControlEventArgs e) {base.OnControlAdded(e);if(e.Control is Label)e.Control.BackColor=Color.Transparent;}
        protected override void OnPaintBackground(PaintEventArgs e) {
            if(Width<2||Height<2)return;
            using(var b=new LinearGradientBrush(ClientRectangle,BackColor,Color.FromArgb(16,24,37),35f))e.Graphics.FillRectangle(b,ClientRectangle);
            using(var p=new Pen(Color.FromArgb(42,Accent)))e.Graphics.DrawRectangle(p,0,0,Width-1,Height-1);
            using(var p=new Pen(Accent,2))e.Graphics.DrawLine(p,1,1,Math.Min(64,Width-2),1);
        }
    }
    // Native controls retain keyboard/UI Automation behavior; painting supplies the visual system.
    class AccountButton : Button
    {
        public bool Primary;
        public Color Accent=Color.FromArgb(122,190,255);
        bool hovered,pressed;
        public AccountButton() { FlatStyle=FlatStyle.Flat; FlatAppearance.BorderSize=0; Height=44; Cursor=Cursors.Hand; DoubleBuffered=true; ResizeRedraw=true; }
        protected override void OnKeyDown(KeyEventArgs e) {if(e.KeyCode==Keys.Space){pressed=true;Invalidate();}base.OnKeyDown(e);}
        protected override void OnKeyUp(KeyEventArgs e) {pressed=false;Invalidate();base.OnKeyUp(e);}
        protected override void OnLostFocus(EventArgs e) {pressed=false;Invalidate();base.OnLostFocus(e);}
        protected override void OnEnabledChanged(EventArgs e) {pressed=false;hovered=false;Invalidate();base.OnEnabledChanged(e);}
        protected override void OnMouseEnter(EventArgs e) {hovered=true;Invalidate();base.OnMouseEnter(e);}
        protected override void OnMouseLeave(EventArgs e) {hovered=false;pressed=false;Invalidate();base.OnMouseLeave(e);}
        protected override void OnMouseDown(MouseEventArgs e) {pressed=true;Invalidate();base.OnMouseDown(e);}
        protected override void OnMouseUp(MouseEventArgs e) {pressed=false;Invalidate();base.OnMouseUp(e);}
        protected override void OnPaint(PaintEventArgs e) {
            var g=e.Graphics;g.SmoothingMode=SmoothingMode.AntiAlias;
            Color fill=!Enabled?Color.FromArgb(28,37,48):Primary?Color.FromArgb(100,231,194):Color.FromArgb(34,47,61);
            if(Enabled&&hovered)fill=Primary?Color.FromArgb(130,244,214):Color.FromArgb(42,65,86);
            if(Enabled&&pressed)fill=Primary?Color.FromArgb(113,191,255):Accent;
            using(var b=new SolidBrush(Parent==null?BackColor:Parent.BackColor))g.FillRectangle(b,ClientRectangle);
            var rect=new Rectangle(1,1,Width-3,Height-3);
            using(var path=new GraphicsPath()) {
                const int r=12;path.AddArc(rect.Left,rect.Top,r,r,180,90);path.AddArc(rect.Right-r,rect.Top,r,r,270,90);path.AddArc(rect.Right-r,rect.Bottom-r,r,r,0,90);path.AddArc(rect.Left,rect.Bottom-r,r,r,90,90);path.CloseFigure();
                using(var b=new LinearGradientBrush(rect,fill,ControlPaint.Dark(fill,.12f),90f))g.FillPath(b,path);
                using(var p=new Pen(!Enabled?Color.FromArgb(47,61,77):Focused||hovered?Accent:Primary?Color.FromArgb(144,255,222):Color.FromArgb(63,84,105),Focused?2:1))g.DrawPath(p,path);
            }
            var textRect=ClientRectangle;if(pressed)textRect.Offset(0,1);
            TextRenderer.DrawText(g,Text,Font,textRect,!Enabled?Color.FromArgb(137,151,167):Primary||pressed?Color.FromArgb(10,30,28):ForeColor,TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter);
            if(Focused)ControlPaint.DrawFocusRectangle(g,new Rectangle(6,6,Width-12,Height-12));
        }
    }
    class CopyAccount
    {
        public string Id, Login, Server, Terminal;
        public bool Enabled, Pending, Connecting;
        public string ConnectionResult;
    }

    static class MultiAccount
    {
        static readonly object Gate = new object();
        static readonly List<CopyAccount> Items = new List<CopyAccount>();
        static Form manager;
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
        [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr window,int command);
        [DllImport("user32.dll")] static extern IntPtr GetMenu(IntPtr window);
        [DllImport("user32.dll")] static extern IntPtr GetSubMenu(IntPtr menu,int index);
        [DllImport("user32.dll")] static extern int GetMenuItemCount(IntPtr menu);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetMenuString(IntPtr menu,uint item,StringBuilder text,int size,uint flags);
        [DllImport("user32.dll")] static extern uint GetMenuItemID(IntPtr menu,int index);
        [DllImport("user32.dll")] static extern bool PostMessage(IntPtr window,uint message,IntPtr w,IntPtr l);
        static string Config { get { return Path.Combine(Paths.Dir, "copy-accounts.ini"); } }
        static string RemovedConfig { get { return Path.Combine(Paths.Dir, "removed-accounts.ini"); } }
        public static string Common { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), @"MetaQuotes\Terminal\Common\Files\AutoGuardCopy"); } }
        public static void Load()
        {
            lock (Gate)
            {
                var removed=RemovalStore.Read(RemovedConfig);
                Items.Clear();
                foreach (var kv in Ini.Read(Config))
                {
                    if(removed.ContainsKey(kv.Key)) continue;
                    string[] v = kv.Value.Split('|');
                    if (v.Length != 4 || !Regex.IsMatch(kv.Key, "^[a-f0-9]{24}$") ||
                        !Regex.IsMatch(v[0],"^[0-9]{4,12}$") || !Regex.IsMatch(v[1],@"^[\p{L}\p{N} ._()\-]{1,100}$") ||
                        Identity(v[0],v[1])!=kv.Key || !Path.IsPathRooted(v[2]) ||
                        !string.Equals(Path.GetFileName(v[2]),"terminal64.exe",StringComparison.OrdinalIgnoreCase)) continue;
                    Items.Add(new CopyAccount { Id=kv.Key, Login=v[0], Server=v[1], Terminal=v[2], Enabled=v[3]=="1" });
                }
                // Membership follows the saved user choice; readiness remains an independent EA guard.
                Publish();
            }
        }
        public static List<CopyAccount> Snapshot() { lock(Gate) { return Items.ConvertAll(x => new CopyAccount {Id=x.Id,Login=x.Login,Server=x.Server,Terminal=x.Terminal,Enabled=x.Enabled,Pending=x.Pending,Connecting=x.Connecting,ConnectionResult=x.ConnectionResult}); } }
        // The watcher reads registrations without publishing membership or changing preferences.
        internal static List<string> RegisteredTerminals(string primary)
        {
            var paths = new List<string>();
            var removed=RemovalStore.Read(RemovedConfig);
            if(!string.IsNullOrEmpty(primary)) paths.Add(primary);
            foreach(var row in Ini.Read(Config))
            {
                if(removed.ContainsKey(row.Key)) continue;
                string[] v=row.Value.Split('|');
                if(v.Length!=4 || !Regex.IsMatch(v[0],"^[0-9]{4,12}$") || Identity(v[0],v[1])!=row.Key ||
                   !Path.IsPathRooted(v[2]) || !string.Equals(Path.GetFileName(v[2]),"terminal64.exe",StringComparison.OrdinalIgnoreCase)) continue;
                if(!paths.Exists(p=>string.Equals(p,v[2],StringComparison.OrdinalIgnoreCase))) paths.Add(v[2]);
            }
            return paths;
        }
        public static void RegisterPrimary(Settings cfg)
        {
            string dd=Mt5.DataDir(cfg.Mt5Path);
            if(dd!=null) RegisterTerminal(cfg.Mt5Path,dd);
            string root=Path.Combine(Paths.Dir,"terminals");
            if(Directory.Exists(root)) foreach(string dir in Directory.GetDirectories(root)) {
                string exe=Path.Combine(dir,"terminal64.exe");
                if(File.Exists(exe)) RegisterTerminal(exe,dir);
            }
        }
        static void RegisterTerminal(string terminal,string dd)
        {
            var d=Accounts.CurrentIdentity(dd); string login,server;
            if(!d.TryGetValue("Login",out login) || !d.TryGetValue("Server",out server) || !Regex.IsMatch(login,"^[0-9]{4,12}$") || string.IsNullOrEmpty(server) || server.IndexOfAny(new[]{',','|','\r','\n'})>=0) return;
            var inventory=Mt5AccountInventory.Current(terminal);
            if(inventory!=null&&!inventory.Exists(a=>a.Login==login&&a.Server==server))return;
            string id=Identity(login,server);
            PrepareStopAuthority(login,server,dd);
            lock(Gate)
            {
                if(RemovalStore.Read(RemovedConfig).ContainsKey(id)) return;
                var existing=Items.Find(x=>x.Id==id);
                if(existing!=null&&!string.Equals(existing.Terminal,terminal,StringComparison.OrdinalIgnoreCase)) {
                    // A single account identity owns one execution session. Its protection remains local.
                    string duplicate=Path.Combine(dd,@"MQL5\Files\AutoGuard-copy-id.txt");
                    const string message="Duplicate session: use registered account terminal";
                    if(File.Exists(duplicate)&&File.ReadAllText(duplicate)!=message) {File.WriteAllText(duplicate,message,new UTF8Encoding(false));Log.Write(message+" for "+login+" @ "+server);}
                    return;
                }
                if(!Items.Exists(x=>x.Id==id)) { Items.Add(new CopyAccount {Id=id,Login=login,Server=server,Terminal=terminal,Enabled=false}); Save(); }
                Directory.CreateDirectory(Path.Combine(dd,@"MQL5\Files"));
                string binding=Path.Combine(dd,@"MQL5\Files\AutoGuard-copy-id.txt"),content=id+"\n"+login+"\n"+server;
                if(!File.Exists(binding) || File.ReadAllText(binding)!=content) File.WriteAllText(binding,content,new UTF8Encoding(false));
            }
        }
        internal static void PrepareStopAuthority(string login,string server,string data) {
            string marker=Path.Combine(StopAuthorityMigration.AccountDirectory(login,server),"migration.complete");
            if(File.Exists(marker)&&File.ReadAllText(marker)=="1\n"+server+"\n"+login+"\n")return;
            var directories=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            if(!string.IsNullOrEmpty(data))directories.Add(Path.Combine(data,@"MQL5\Files"));
            string standard=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),@"MetaQuotes\Terminal");
            if(Directory.Exists(standard))foreach(string folder in Directory.GetDirectories(standard))directories.Add(Path.Combine(folder,@"MQL5\Files"));
            string managed=Path.Combine(Paths.Dir,"terminals");
            if(Directory.Exists(managed))foreach(string folder in Directory.GetDirectories(managed))directories.Add(Path.Combine(folder,@"MQL5\Files"));
            foreach(var account in Snapshot()) {string folder=Mt5.DataDir(account.Terminal);if(folder!=null)directories.Add(Path.Combine(folder,@"MQL5\Files"));}
            var processes=Process.GetProcessesByName("terminal64");
            try {
                foreach(var process in processes) {
                    string exe=null;
                    try {exe=process.MainModule.FileName;}
                    catch (System.ComponentModel.Win32Exception) {continue;}
                    catch (InvalidOperationException) {continue;}
                    if(string.IsNullOrEmpty(exe))continue;
                    string folder=Mt5.DataDir(exe);if(folder==null||!directories.Contains(Path.Combine(folder,@"MQL5\Files")))continue;
                    var status=Ini.Read(Path.Combine(folder,@"MQL5\Files\AutoGuard-status.ini"));string liveLogin,liveServer,build;
                    if(status.TryGetValue("Login",out liveLogin)&&status.TryGetValue("Server",out liveServer)&&liveLogin==login&&liveServer==server&&
                       (!status.TryGetValue("BuildId",out build)||build!=Protection.BuildId))
                        throw new IOException("Close the old AutoGuard MT5 session before migrating shared stop authority");
                }
            } finally {
                foreach(var process in processes) process.Dispose();
            }
            StopAuthorityMigration.Prepare(login,server,directories);
        }
        static void Save()
        {
            var d = new Dictionary<string,string>();
            foreach(var x in Items) d[x.Id]=x.Login+"|"+x.Server+"|"+x.Terminal+"|"+(x.Enabled?"1":"0");
            string temp=Config+".tmp";
            Ini.Write(temp,d);
            if(File.Exists(Config)) File.Replace(temp,Config,null); else File.Move(temp,Config);
            Publish();
        }
        static int inventoryBusy;
        internal static void RefreshNativeMembership(Settings cfg)
        {
            if(System.Threading.Interlocked.CompareExchange(ref inventoryBusy,1,0)!=0)return;
            string primary=cfg.Mt5Path;
            System.Threading.ThreadPool.QueueUserWorkItem(delegate {
                try {
                    foreach(string terminal in RegisteredTerminals(primary)) {
                        var rows=Mt5AccountInventory.Read(terminal);
                        if(!Mt5AccountInventory.Observe(terminal,rows,DateTime.UtcNow))continue;
                        ReconcileTerminal(terminal,rows);
                    }
                } catch(Exception ex) {Log.Write("MT5 account inventory: "+ex.Message);}
                finally {System.Threading.Interlocked.Exchange(ref inventoryBusy,0);}
            });
        }
        internal static void ReconcileTerminal(string terminal,List<Acct> rows)
        {
            if(rows==null||string.IsNullOrEmpty(terminal))return;
            lock(Gate) {
                string evidencePath=Path.Combine(Paths.Dir,"verified-native-membership.ini");
                var verified=Ini.Read(evidencePath);
                var removed=RemovalStore.Read(RemovedConfig);
                var observedIds=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                foreach(var row in rows) {
                    if(row==null||string.IsNullOrEmpty(row.Login)||string.IsNullOrEmpty(row.Server))continue;
                    string id=Identity(row.Login,row.Server);
                    var registered=Items.Find(x=>x.Id==id);
                    if(registered!=null&&!string.Equals(registered.Terminal,terminal,StringComparison.OrdinalIgnoreCase))continue;
                    if(registered==null&&removed.ContainsKey(id))continue;
                    observedIds.Add(id);
                    verified[id]=terminal;
                }
                var missingIds=new List<string>();
                foreach(var entry in verified) {
                    if(string.Equals(entry.Value,terminal,StringComparison.OrdinalIgnoreCase)&&!observedIds.Contains(entry.Key))
                        missingIds.Add(entry.Key);
                }
                foreach(string id in missingIds) {
                    var account=Items.Find(x=>x.Id==id);
                    if(account!=null) {
                        if(!string.Equals(account.Terminal,terminal,StringComparison.OrdinalIgnoreCase))continue;
                        // Removal changes membership, never existing broker positions or protection.
                        Remove(account.Id);
                        verified.Remove(account.Id);
                        Log.Write("MT5 Navigator removed "+account.Login+" @ "+account.Server+"; dashboard and copy registration removed; trade history retained.");
                    } else {
                        RemovalStore.Set(RemovedConfig,id,true);
                        verified.Remove(id);
                        Log.Write("MT5 Navigator removed account "+id+" from "+terminal+"; dashboard membership tombstoned; trade history retained.");
                    }
                }
                string temp=evidencePath+".tmp";Ini.Write(temp,verified);
                if(File.Exists(evidencePath))File.Replace(temp,evidencePath,null);else File.Move(temp,evidencePath);
                Mt5AccountInventory.Remember(terminal,rows);
            }
        }
        static void Publish()
        {
            Directory.CreateDirectory(Common);
            string temp=Path.Combine(Common,"members.tmp"), dest=Path.Combine(Common,"members.csv");
            var sb=new StringBuilder();
            foreach(var x in Items) if(x.Enabled) sb.AppendLine(x.Id+","+x.Login+","+x.Server);
            File.WriteAllText(temp,sb.ToString(),new UTF8Encoding(false));
            if(File.Exists(dest)) File.Replace(temp,dest,null); else File.Move(temp,dest);
        }
        internal static bool IsRemoved(string login,string server)
        {
            try {return RemovalStore.Read(RemovedConfig).ContainsKey(Identity(login,server));}
            catch(IOException) {return true;}
            catch(UnauthorizedAccessException) {return true;}
        }
        internal static string MembershipSignature()
        {
            return File.GetLastWriteTimeUtc(Config).Ticks+":"+File.GetLastWriteTimeUtc(RemovedConfig).Ticks;
        }
        static string Identity(string login,string server)
        {
            return Mirror.AccountKey(login,server);
        }
        public static string Status(CopyAccount x)
        {
            string status=ReadStatus(x);
            string result=string.IsNullOrEmpty(x.ConnectionResult) ? "" : " | Last result: "+x.ConnectionResult;
            if(string.IsNullOrEmpty(x.Terminal) || !TerminalRunning(x.Terminal))
                return "MT5 CLOSED | Copy inactive; open/reconnect this account's separate terminal"+result+" | "+status;
            if(x.Pending || x.Connecting) return "CONNECTING | Copy inactive until EA readiness is confirmed | "+status+result;
            if(status.StartsWith("READY|",StringComparison.Ordinal)) return status;
            return "NOT READY | Copy inactive; check broker login and EA permissions | "+status+result;
        }
        internal static bool CopyActive(CopyAccount x,string status)
        {
            return x.Enabled && !x.Pending && !x.Connecting && status.StartsWith("READY|",StringComparison.Ordinal);
        }
        internal static string GroupOutcomes()
        {
            try {
                var accounts=Snapshot();var groups=new List<FileInfo>();
                if(!Directory.Exists(Common))return "No linked execution groups recorded.";
                foreach(string path in Directory.GetFiles(Common,"*.members")) groups.Add(new FileInfo(path));
                groups.Sort((a,b)=>b.LastWriteTimeUtc.CompareTo(a.LastWriteTimeUtc));
                var text=new StringBuilder();int shown=0;
                foreach(var file in groups) {
                    string group=Path.GetFileNameWithoutExtension(file.Name);
                    if(!Regex.IsMatch(group,@"^[a-fA-F0-9]{24}-[0-9]+-[0-9]+$"))continue;
                    var ids=new HashSet<string>(File.ReadAllText(file.FullName).Trim().Split(';'));
                    if(!accounts.Exists(x=>ids.Contains(x.Id)))continue;
                    text.AppendLine("Group "+group+" (source first)");
                    foreach(var account in accounts) if(ids.Contains(account.Id)) {
                        string path=Path.Combine(Common,group+"-"+account.Id+".outcome");
                        string outcome=File.Exists(path)?File.ReadAllText(path):"unavailable | no outcome evidence";
                        text.AppendLine(account.Login+" @ "+account.Server+": "+outcome);
                    }
                    string halt=Path.Combine(Common,group+".halt");
                    if(File.Exists(halt))text.AppendLine("Further submissions stopped: "+File.ReadAllText(halt));
                    text.AppendLine();if(++shown>=3)break;
                }
                return text.Length>0?text.ToString():"No linked execution groups recorded.";
            } catch {return "Linked outcome records unavailable; do not infer success or resend.";}
        }
        internal static string CopyState(CopyAccount x,string status)
        {
            if(!x.Enabled) return "OFF";
            if(CopyActive(x,status)) return "READY";
            if(status.StartsWith("MT5 CLOSED|",StringComparison.Ordinal) || status.StartsWith("MT5 CLOSED |",StringComparison.Ordinal)) return "OFFLINE";
            return "WAITING";
        }
        internal static Dictionary<string,string> GroupFailures()
        {
            var notices=new Dictionary<string,string>();
            try {
                if(!Directory.Exists(Common)) return notices;
                foreach(string file in Directory.GetFiles(Common,"*.halt")) {
                    string group=Path.GetFileNameWithoutExtension(file);
                    if(!Regex.IsMatch(group,@"^[a-f0-9]{24}-[0-9]+-[0-9]+$") || File.GetLastWriteTimeUtc(file)<DateTime.UtcNow.AddDays(-1)) continue;
                    notices[group]=File.ReadAllText(file);
                }
            } catch {}
            return notices;
        }
        static string ReadStatus(CopyAccount x)
        {
            try
            {
                string data=Mt5.DataDir(x.Terminal);
                if(data!=null)
                {
                    var current=Accounts.CurrentIdentity(data); string login,server;
                    if(current.TryGetValue("Login",out login) && current.TryGetValue("Server",out server) &&
                       Regex.IsMatch(login,"^[0-9]{4,12}$") && !string.IsNullOrEmpty(server) && (login!=x.Login || server!=x.Server))
                        return SharedTerminal(x)
                            ? "Shared MT5 session: select Login selected in MT5 to create a separate logged-in terminal; sign in there to finish"
                            : "Account not active in registered MT5; simultaneous copying requires a separate logged-in terminal";
                }
                string f=Path.Combine(Common,x.Id+".status");
                if(!File.Exists(f)) return "Offline / EA not confirmed";
                double age=(DateTime.UtcNow-File.GetLastWriteTimeUtc(f)).TotalSeconds;
                if(age < -2 || age>=10) return "Offline / EA not confirmed";
                var processes=Mt5.Find(x.Terminal);
                try {
                    foreach(var process in processes) {
                        try {if(File.GetLastWriteTimeUtc(f)<process.StartTime.ToUniversalTime()) return "Offline / heartbeat from previous MT5 session";}
                        catch {return "Offline / current MT5 session not confirmed";}
                    }
                } finally {Mt5.DisposeAll(processes);}
                string status=File.ReadAllText(f).Trim();
                string[] fields=status.Split('|');
                if(fields.Length<3 || fields[1].Trim()!=x.Login+" @ "+x.Server) return "EA account identity not confirmed";
                if(fields.Length<8 || fields[fields.Length-4]!=Protection.Protocol || fields[fields.Length-3]!=Protection.Rules || string.IsNullOrEmpty(fields[fields.Length-2])) return "EA version mismatch; install matching AutoGuard package";
                return status;
            }
            catch { return "Status unavailable"; }
        }
        static bool SharedTerminal(CopyAccount account)
        {
            lock(Gate) return Items.Exists(x=>x.Id!=account.Id &&
                string.Equals(Path.GetFullPath(x.Terminal),Path.GetFullPath(account.Terminal),StringComparison.OrdinalIgnoreCase));
        }
        static void EnsureIndependentSession(CopyAccount account)
        {
            if(!SharedTerminal(account)) return;
            string data=Mt5.DataDir(account.Terminal),login,server;
            var current=data==null?new Dictionary<string,string>():Accounts.CurrentIdentity(data);
            if(!current.TryGetValue("Login",out login)||!current.TryGetValue("Server",out server))
                throw new InvalidOperationException("Open the shared MT5 and confirm its current account first, then select the inactive account to separate.");
            if(login==account.Login && server==account.Server) return; // Keep the active session and its protection.
            string dir=Path.Combine(Paths.Dir,"terminals",account.Id),exe=Path.Combine(dir,"terminal64.exe");
            if(TerminalRunning(exe)) throw new InvalidOperationException("The separate MT5 session is already running. Close it before repairing this registration.");
            PrepareTerminal(account.Terminal,dir);
            File.WriteAllText(Path.Combine(dir,@"MQL5\Files\AutoGuard-copy-id.txt"),account.Id+"\n"+account.Login+"\n"+account.Server,new UTF8Encoding(false));
            string previous=account.Terminal;
            account.Terminal=exe;
            try {Save();} catch {account.Terminal=previous;throw;}
            account.ConnectionResult="Separate MT5 prepared: sign in inside MT5, review this session's EA settings, then confirm READY";
            Log.Write("Prepared independent MT5 for "+account.Login+" @ "+account.Server+"; ON/OFF preference retained. Password and EA permission choices remain in MT5.");
        }
        public static string Toggle(string id,bool on,Settings cfg)
        {
            lock(Gate)
            {
                CopyAccount x=Items.Find(a=>a.Id==id);
                if(x==null) throw new ArgumentException("Unknown account");
                if(!on) {x.Pending=false;x.Enabled=false;x.ConnectionResult=null;Save();return "Copy disabled for "+x.Login;}
                if(x.Connecting) {x.Enabled=true;x.Pending=true;Save();return "Connecting "+x.Login;}
                if(TerminalRunning(x.Terminal) && ReadStatus(x).StartsWith("READY|",StringComparison.Ordinal)) {x.Enabled=true;x.Pending=false;x.ConnectionResult=null;Save();return "Copy enabled for "+x.Login;}
                // ON is a durable preference, even while disconnected or permissions are blocked.
                // A running terminal must never be restarted merely to change membership.
                x.Enabled=true;x.ConnectionResult=null;Save();
                if(TerminalRunning(x.Terminal)) return "Copy ON saved for "+x.Login+"; waiting for EA readiness (no restart required)";
                x.Pending=true;x.Connecting=true;x.ConnectionResult="Starting selected MT5 session";
                // Preparation runs outside the UI and account lock. OFF remains immediately available.
                System.Threading.ThreadPool.QueueUserWorkItem(delegate { ConnectForCopy(x,cfg); });
                return "Copy ON saved for "+x.Login+"; connecting MT5 and waiting for EA readiness";
            }
        }
        internal static HashSet<int> RunningSessionIds(string primary)
        {
            var ids=new HashSet<int>();
            foreach(string path in RegisteredTerminals(primary)) {
                var processes=Mt5.Find(path);
                try {
                    foreach(var process in processes) ids.Add(process.Id);
                } finally {Mt5.DisposeAll(processes);}
            }
            return ids;
        }
        internal static bool SessionOpened(HashSet<int> previous,HashSet<int> current)
        {
            foreach(int id in current) if(!previous.Contains(id)) return true;
            return false;
        }
        public static void RestoreAccountSessions(Settings cfg)
        {
            // Opening ANY registered MT5 opens the saved account workspace.
            // Session lifetime and readiness never change copy membership.
            foreach(var saved in Snapshot()) {
                lock(Gate) {
                    var current=Items.Find(a=>a.Id==saved.Id);
                    if(current==null) continue;
                    // A delayed worker must not reopen a workspace the user closed.
                    if(RunningSessionIds(cfg.Mt5Path).Count==0) return;
                    try {
                        EnsureIndependentSession(current);
                        StartAccountSession(current,cfg);
                    }
                    catch(Exception ex) {current.ConnectionResult=ex.Message;Log.Write("Account startup "+current.Login+": "+ex.Message);}
                }
            }
            // A registered follower can be opened before the selected terminal.
            string selectedTerminal=null;
            lock(Gate) {
                if(!string.IsNullOrEmpty(cfg.Mt5Path) && RunningSessionIds(cfg.Mt5Path).Count>0 && !TerminalRunning(cfg.Mt5Path))
                    selectedTerminal=cfg.Mt5Path;
            }
            if(selectedTerminal!=null) {
                try {
                    if(!File.Exists(selectedTerminal)) throw new FileNotFoundException("Selected MT5 program is missing");
                    string args=File.Exists(Paths.StartupIni)?Mt5.StartupArguments(selectedTerminal,Paths.StartupIni):"";
                    Process.Start(new ProcessStartInfo(selectedTerminal,args) {WorkingDirectory=Path.GetDirectoryName(selectedTerminal),UseShellExecute=false});
                } catch(Exception ex) {Log.Write("Selected MT5 startup: "+ex.Message);}
            }
        }
        static bool TerminalRunning(string terminal)
        {
            if(string.IsNullOrEmpty(terminal)) return false;
            var processes=Mt5.Find(terminal);
            try {return processes.Count>0;}
            finally {Mt5.DisposeAll(processes);}
        }
        public static string Reconnect(string id,Settings cfg)
        {
            lock(Gate) {
                var x=Items.Find(a=>a.Id==id);
                if(x==null) throw new ArgumentException("Unknown account");
                if(x.Connecting) return "Session connection already in progress";
                if(TerminalRunning(x.Terminal)) return "MT5 is already open; complete broker login / EA setup in that separate session";
                x.Connecting=true;x.ConnectionResult="Opening this account's independent MT5 session";
                System.Threading.ThreadPool.QueueUserWorkItem(delegate {
                    try {lock(Gate) {if(Items.Contains(x)) {EnsureIndependentSession(x);StartAccountSession(x,cfg);}}}
                    catch(Exception ex) {lock(Gate) {if(Items.Contains(x)) x.ConnectionResult=ex.Message;}Log.Write("Account reconnect: "+ex.Message);}
                    finally {lock(Gate) {
                        x.Connecting=false;
                        if(Items.Contains(x)&&x.Pending&&x.Enabled) {x.Connecting=true;System.Threading.ThreadPool.QueueUserWorkItem(delegate {ConnectForCopy(x,cfg);});}
                    }}
                });
                return "Opening separate MT5; copy preference retained; login / EA readiness still required";
            }
        }
        static bool StartAccountSession(CopyAccount x,Settings cfg)
        {
            // Serialize stopped-session preparation against enable-copy and other
            // startup workers. Never rewrite a live EA or switch a live account.
            lock(Gate) {
                if(!Items.Contains(x) || TerminalRunning(x.Terminal)) return false;
                string previous=ReadStatus(x),symbol=cfg.Symbol;
                string[] fields=previous.Split('|');
                if(fields.Length>=3 && Regex.IsMatch(fields[2].Trim(),@"^[\p{L}\p{N}._#\-]{1,64}$")) symbol=fields[2].Trim();
                if(!File.Exists(x.Terminal))throw new FileNotFoundException("Registered MT5 program is missing");
                string data=Mt5.DataDir(x.Terminal);
                if(data==null)throw new InvalidOperationException("MT5 data folder could not be located");
                string ini=Path.Combine(data,"autoguard-copy-start.ini");
                string profile=EnableSavedExpert(data);
                InstallBundledExperts(data);
                Directory.CreateDirectory(Path.Combine(data,@"MQL5\Files"));
                File.WriteAllText(Path.Combine(data,@"MQL5\Files\AutoGuard-copy-id.txt"),x.Id+"\n"+x.Login+"\n"+x.Server,new UTF8Encoding(false));
                File.WriteAllText(ini,CopyStartupConfig(x,symbol,cfg.Period,profile),new UTF8Encoding(false));
                string statusFile=Path.Combine(Common,x.Id+".status");
                if(File.Exists(statusFile))File.Delete(statusFile); // Never accept a previous-session READY heartbeat.
                string root=Path.GetFullPath(Path.Combine(Paths.Dir,"terminals"))+Path.DirectorySeparatorChar;
                bool portable=Path.GetFullPath(x.Terminal).StartsWith(root,StringComparison.OrdinalIgnoreCase);
                Process.Start(new ProcessStartInfo(x.Terminal,(portable?"/portable ":"")+"/config:\""+ini+"\"") {WorkingDirectory=Path.GetDirectoryName(x.Terminal),UseShellExecute=false});
                x.ConnectionResult="MT5 opened; waiting for broker login / EA readiness";
                Log.Write("Account startup: opened "+x.Login+" @ "+x.Server+"; copy remains "+(x.Enabled?"ON":"OFF")+"; existing EA inputs retained.");
                return true;
            }
        }
        static void ConnectForCopy(CopyAccount x,Settings cfg)
        {
            try {
                lock(Gate) {if(!Items.Contains(x)||!x.Pending)return;StartAccountSession(x,cfg);}
                DateTime deadline=DateTime.UtcNow.AddSeconds(60);
                while(DateTime.UtcNow<deadline) {
                    lock(Gate) {
                        if(!Items.Contains(x)||!x.Pending)return;
                        if(!TerminalRunning(x.Terminal)) throw new InvalidOperationException("MT5 closed before broker login / EA readiness was confirmed; copying inactive");
                        if(ReadStatus(x).StartsWith("READY|",StringComparison.Ordinal)) {x.Pending=false;x.ConnectionResult=null;return;}
                        x.ConnectionResult="Waiting for broker login / EA permission confirmation";
                    }
                    System.Threading.Thread.Sleep(500);
                }
                throw new InvalidOperationException("Login / EA readiness not confirmed; copying inactive. Check this separate MT5 session");
            } catch(Exception ex) {
                lock(Gate) {if(Items.Contains(x)&&x.Pending) {x.Pending=false;x.ConnectionResult=ex.Message;Save();}}
                Log.Write("One-click copy: "+ex.Message);
            } finally {
                lock(Gate) {
                    x.Connecting=false;
                    // A new ON click can arrive between cancellation and worker completion.
                    if(Items.Contains(x)&&x.Pending&&x.Enabled) {x.Connecting=true;System.Threading.ThreadPool.QueueUserWorkItem(delegate {ConnectForCopy(x,cfg);});}
                }
            }
        }
        internal static string CopyStartupConfig(CopyAccount x,string symbol,string period,string profile)
        {
            if(!Regex.IsMatch(symbol,@"^[\p{L}\p{N}._#\-]{1,64}$") || !Regex.IsMatch(period,@"^(M[1-9][0-9]*|H[1-9][0-9]*|D1|W1|MN1)$"))throw new ArgumentException("Invalid chart symbol / timeframe");
            // Opening a session is not permission to enable algorithmic trading.
            // Omitted permission keys retain MT5's saved choices/defaults.
            string common="[Common]\r\nLogin="+x.Login+"\r\nServer="+x.Server+"\r\nKeepPrivate=1\r\n";
            if(profile!=null)return common+"[Charts]\r\nProfileLast="+profile+"\r\n";
            // Explicit empty preset prevents a stale Tester preset from changing coverage/demo defaults.
            return common+"[StartUp]\r\nExpert=AutoGuard\r\nExpertParameters=AutoGuard-copy-defaults.set\r\nSymbol="+symbol+"\r\nPeriod="+period+"\r\nShutdownTerminal=0\r\n";
        }
        internal static string EnableSavedExpert(string data)
        {
            string root=Path.Combine(data,@"MQL5\Profiles\Charts");
            string active;Ini.Read(Path.Combine(data,@"config\common.ini")).TryGetValue("ProfileLast",out active);
            if(string.IsNullOrEmpty(active))active="Default";
            if(active.IndexOfAny(new[]{'\\','/','\r','\n'})>=0)throw new InvalidOperationException("Invalid saved MT5 profile");
            string dir=Path.Combine(root,active);bool found=false;
            if(Directory.Exists(dir))foreach(string file in Directory.GetFiles(dir,"*.chr")) {
                string text;
                using(var reader=new StreamReader(file,true))text=reader.ReadToEnd();
                // Discovery is read-only: retain every input and permission bit as saved.
                foreach(Match block in Regex.Matches(text,@"<expert>[\s\S]*?</expert>"))
                    if(Regex.IsMatch(block.Value,@"(?im)^name=AutoGuard\s*$")) {found=true;break;}
            }
            if(found)return active;
            // An inactive profile may still own non-default coverage/demo inputs. Never replace those
            // with defaults merely because profile discovery or the selected profile differs.
            if(Directory.Exists(root))foreach(string file in Directory.GetFiles(root,"*.chr",SearchOption.AllDirectories)) {
                using(var reader=new StreamReader(file,true))if(Regex.IsMatch(reader.ReadToEnd(),@"<expert>[\s\S]*?\bname=AutoGuard\s*[\s\S]*?</expert>"))
                    throw new InvalidOperationException("Copy OFF: existing AutoGuard settings are in another chart profile. Open that profile in MT5, then retry Enable copy");
            }
            Directory.CreateDirectory(Path.Combine(data,@"MQL5\Presets"));
            File.WriteAllText(Path.Combine(data,@"MQL5\Presets\AutoGuard-copy-defaults.set"),"; AutoGuard safe input defaults; demo-only and coverage remain at EA defaults\r\n",Encoding.Unicode);
            return null;
        }
        public static void ManageDialog(TrayApp app)
        {
            if(manager!=null&&!manager.IsDisposed) {manager.Show();manager.Activate();return;}
            var f=new Form {Text="AutoGuard — Accounts / Login",Width=1040,Height=780,MinimumSize=new Size(760,740),StartPosition=FormStartPosition.CenterScreen,BackColor=Color.FromArgb(12,18,26),ForeColor=Color.FromArgb(235,241,247),Font=AccountRegular,AutoScaleMode=AutoScaleMode.Dpi};
            manager=f;
            Color muted=Color.FromArgb(151,168,186),mint=Color.FromArgb(100,231,194),surface=Color.FromArgb(19,28,39);
            var hero=new AccountSurface {Dock=DockStyle.Top,Height=144,Padding=new Padding(32,24,32,16),BackColor=Color.FromArgb(21,34,48),Accent=Color.FromArgb(122,190,255)};
            hero.Controls.Add(new Label {Text="A U T O G U A R D   /   C O N N E C T I O N S",AutoSize=true,Location=new Point(32,24),ForeColor=mint,Font=AccountHeader});
            hero.Controls.Add(new Label {Text="Your trading accounts",AutoSize=true,Location=new Point(28,48),Font=AccountHeroTitle,ForeColor=Color.FromArgb(204,226,255)});
            hero.Controls.Add(new Label {Text="One workspace. Independent MT5 sessions. You stay in control.",AutoSize=true,Location=new Point(32,106),ForeColor=muted});
            var stats=new TableLayoutPanel {Dock=DockStyle.Top,Height=112,Padding=new Padding(32,8,32,8),ColumnCount=3};
            for(int i=0;i<3;i++)stats.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,33.333f));
            Label[] values=new Label[3];
            string[] captions={"SAVED ACCOUNTS","EA READY","COPY READY"};
            string[] details={"Your independent MT5 sessions","Live session confirmed","Requested and EA-ready"};
            Color[] accents={Color.FromArgb(122,190,255),Color.FromArgb(188,165,255),mint};
            for(int i=0;i<3;i++) {
                var card=new AccountSurface {Dock=DockStyle.Fill,BackColor=surface,Accent=accents[i],Margin=new Padding(i==0?0:8,0,i==2?0:8,0)};
                card.Controls.Add(new Label {Text=captions[i],AutoSize=true,Location=new Point(16,12),ForeColor=accents[i],Font=AccountHeader});
                values[i]=new Label {Text="00",AutoSize=true,Location=new Point(14,29),Font=AccountStatValue,ForeColor=accents[i]};card.Controls.Add(values[i]);
                card.Controls.Add(new Label {Text=details[i],AutoSize=true,Location=new Point(16,72),ForeColor=muted,Font=AccountSmall});stats.Controls.Add(card,i,0);
            }
            var body=new Panel {Dock=DockStyle.Fill,Padding=new Padding(32,0,32,0)};
            var heading=new Label {Text="A C C O U N T   D I R E C T O R Y",Dock=DockStyle.Top,Height=36,ForeColor=Color.FromArgb(188,165,255),Font=AccountHeader,Padding=new Padding(0,8,0,0)};
            var list=new StableListView {Dock=DockStyle.Fill,View=View.Details,FullRowSelect=true,HideSelection=false,MultiSelect=false,BackColor=surface,ForeColor=f.ForeColor,BorderStyle=BorderStyle.None,OwnerDraw=true,AccessibleName="Trading account directory"};
            foreach(string title in new[]{"COPY STATE","ACCOUNT","BROKER SERVER","CONNECTION / LAST RESULT"})list.Columns.Add(title,100);
            var rows=new ImageList {ImageSize=new Size(1,64)};list.SmallImageList=rows;
            list.DrawColumnHeader+=delegate(object sender,DrawListViewColumnHeaderEventArgs e) {
                using(var b=new SolidBrush(Color.FromArgb(26,37,50)))e.Graphics.FillRectangle(b,e.Bounds);
                TextRenderer.DrawText(e.Graphics,e.Header.Text,AccountHeader,new Rectangle(e.Bounds.X+16,e.Bounds.Y,e.Bounds.Width-16,e.Bounds.Height),muted,TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis);
            };
            list.DrawSubItem+=delegate(object sender,DrawListViewSubItemEventArgs e) {
                bool selected=e.Item.Selected;using(var b=new SolidBrush(selected?Color.FromArgb(34,58,67):surface))e.Graphics.FillRectangle(b,e.Bounds);
                using(var p=new Pen(Color.FromArgb(35,47,61)))e.Graphics.DrawLine(p,e.Bounds.Left,e.Bounds.Bottom-1,e.Bounds.Right,e.Bounds.Bottom-1);
                Color ink=e.ColumnIndex==0?(e.SubItem.Text=="READY"?mint:muted):e.ColumnIndex==3?(e.SubItem.Text.StartsWith("READY|")?mint:muted):f.ForeColor;
                TextRenderer.DrawText(e.Graphics,e.SubItem.Text,FontForAccount(e.ColumnIndex),new Rectangle(e.Bounds.X+16,e.Bounds.Y,e.Bounds.Width-24,e.Bounds.Height),ink,TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis|TextFormatFlags.SingleLine);
            };
            var empty=new AccountSurface {Dock=DockStyle.Fill,BackColor=surface,Accent=Color.FromArgb(188,165,255),AccessibleName="No accounts connected"};
            empty.Paint+=delegate(object sender,PaintEventArgs e) {
                var g=e.Graphics;g.SmoothingMode=SmoothingMode.AntiAlias;int cx=empty.Width/2,cy=Math.Max(42,empty.Height/2-80);
                using(var b=new SolidBrush(Color.FromArgb(29,56,59)))g.FillEllipse(b,cx-30,cy-30,60,60);
                using(var p=new Pen(Color.FromArgb(80,122,190,255)))g.DrawEllipse(p,cx-40,cy-40,80,80);
                using(var p=new Pen(Color.FromArgb(188,165,255),2))g.DrawArc(p,cx-40,cy-40,80,80,220,65);
                using(var b=new SolidBrush(mint))g.FillEllipse(b,cx+35,cy-5,8,8);
                using(var p=new Pen(mint,2)) {g.DrawRectangle(p,cx-12,cy-10,24,19);g.DrawLine(p,cx-7,cy-16,cx+7,cy-16);g.DrawLine(p,cx,cy-5,cx,cy+4);g.DrawLine(p,cx-5,cy,cx+5,cy);}
                TextRenderer.DrawText(g,"Build your trading workspace",AccountEmpty,new Rectangle(16,cy+44,empty.Width-32,42),f.ForeColor,TextFormatFlags.HorizontalCenter);
                TextRenderer.DrawText(g,"Add your first MT5 account below.\r\nYour password is entered securely inside MT5.",f.Font,new Rectangle(16,cy+86,empty.Width-32,48),muted,TextFormatFlags.HorizontalCenter|TextFormatFlags.WordBreak);
                if(empty.Height>=260)TextRenderer.DrawText(g,"01  ADD ACCOUNT     /     02  CONNECT EA     /     03  CHOOSE COPY",AccountHeader,new Rectangle(16,empty.Height-42,empty.Width-32,26),Color.FromArgb(122,190,255),TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter);
            };
            body.Controls.Add(list);body.Controls.Add(empty);body.Controls.Add(heading);
            var actions=new FlowLayoutPanel {Dock=DockStyle.Bottom,Height=72,Padding=new Padding(28,12,20,8),AutoScroll=true};
            var add=new AccountButton {Text="Add account / Login",Width=180,Primary=true};
            var open=new AccountButton {Text="Login selected in MT5",Width=184};
            var reconnect=new AccountButton {Text="Reconnect session",Width=160};
            var outcomes=new AccountButton {Text="Group outcomes",Width=150};
            outcomes.Click+=delegate {MessageBox.Show(f,GroupOutcomes(),"Linked execution outcomes",MessageBoxButtons.OK,MessageBoxIcon.Information);};
            actions.Controls.Add(outcomes);
            var toggle=new AccountButton {Text="Enable / Disable copy",Width=184,Accent=Color.FromArgb(188,165,255)};
            var remove=new AccountButton {Text="Remove account",Width=146,AccessibleName="Remove selected account from AutoGuard",ForeColor=Color.FromArgb(255,175,184),Accent=Color.FromArgb(255,175,184)};
            foreach(var button in new[]{add,open,reconnect,toggle,remove}) {button.Margin=new Padding(4,0,8,0);button.Font=AccountButtonFont;}
            var notice=new Panel {Dock=DockStyle.Bottom,Height=112,Padding=new Padding(32,12,32,12),ForeColor=Color.FromArgb(179,194,210),BackColor=Color.FromArgb(15,23,32)};
            var noticeBodyFont=new Font("Segoe UI",9.5f,FontStyle.Regular);
            var noticeTitleFont=new Font("Segoe UI",10,FontStyle.Bold);
            string[] noticeLines={"READY means requested and EA-ready. WAITING / OFFLINE means copying is inactive; your request is retained.","Reconnect session opens a stopped MT5 without switching your primary account or changing copy preferences.","Copy OFF never closes trades. Mobile-origin trades stay under your control; AutoGuard entries keep protection."};
            for(int i=noticeLines.Length-1;i>=0;i--)notice.Controls.Add(new Label {Dock=DockStyle.Top,Height=20,Font=noticeBodyFont,Text=noticeLines[i],UseCompatibleTextRendering=false});
            notice.Controls.Add(new Label {Dock=DockStyle.Top,Height=24,Font=noticeTitleFont,ForeColor=Color.FromArgb(224,233,242),Text="You control every connection",UseCompatibleTextRendering=false});
            Action selection=delegate {bool has=list.SelectedItems.Count>0;open.Enabled=reconnect.Enabled=toggle.Enabled=remove.Enabled=has;var selected=has?Snapshot().Find(a=>a.Id==(string)list.SelectedItems[0].Tag):null;toggle.Text=selected!=null&&(selected.Enabled||selected.Pending)?"Cancel copy request":"Request copy";};
            string lastDirectory=null;
            Action refresh=delegate {
                string selected=list.SelectedItems.Count>0?(string)list.SelectedItems[0].Tag:null;
                if(app!=null) RegisterPrimary(app.Cfg);
                var accounts=Snapshot();int ready=0,enabled=0;
                var statuses=new List<string>();var directory=new StringBuilder();
                foreach(var x in accounts) {string status=Status(x);statuses.Add(status);directory.Append(x.Id).Append('|').Append(x.Enabled).Append('|').Append(x.Pending).Append('|').Append(status).Append('\n');}
                if(lastDirectory==directory.ToString())return;lastDirectory=directory.ToString();int index=0;
                var updatedRows=new List<ListViewItem>();
                foreach(var x in accounts) {string status=statuses[index++];if(status.StartsWith("READY|"))ready++;if(CopyActive(x,status))enabled++;updatedRows.Add(new ListViewItem(new[]{CopyState(x,status),x.Login,x.Server,status}) {Tag=x.Id,ToolTipText=status});}
                ListRefresh.Apply(list,updatedRows);values[0].Text=accounts.Count.ToString("00");values[1].Text=ready.ToString("00");values[2].Text=enabled.ToString("00");empty.Visible=accounts.Count==0;list.Visible=accounts.Count>0;selection();
            };
            Action<Action> run=delegate(Action action) {try {action();refresh();}catch(Exception ex){MessageBox.Show(f,ex.Message,"Accounts / Login");}};
            add.Click+=delegate {run(delegate {AddDialog(app);});};
            open.Click+=delegate {if(list.SelectedItems.Count>0)run(delegate {string message=Open((string)list.SelectedItems[0].Tag,app.Cfg,true);if(!string.IsNullOrEmpty(message))notice.Text=message;});};
            reconnect.Click+=delegate {if(list.SelectedItems.Count>0)run(delegate {Reconnect((string)list.SelectedItems[0].Tag,app.Cfg);});};
            toggle.Click+=delegate {if(list.SelectedItems.Count>0)run(delegate {string id=(string)list.SelectedItems[0].Tag;var x=Snapshot().Find(a=>a.Id==id);if(x!=null)Toggle(id,!(x.Enabled||x.Pending),app.Cfg);});};
            remove.Click+=delegate {
                if(list.SelectedItems.Count==0)return;
                string id=(string)list.SelectedItems[0].Tag;var x=Snapshot().Find(a=>a.Id==id);if(x==null)return;
                if(MessageBox.Show(f,"Remove "+x.Login+" @ "+x.Server+" from AutoGuard?\r\n\r\nThis disables new copying and removes the saved connection. MT5, saved logins, trade history and existing position protection are preserved. Already confirmed orders may still finish. You can add this account again.","Remove account",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes)
                    run(delegate {Remove(id);});
            };
            list.SelectedIndexChanged+=delegate {selection();};
            list.DoubleClick+=delegate {open.PerformClick();};
            actions.Controls.AddRange(new Control[]{add,open,reconnect,toggle,remove});f.Controls.Add(body);f.Controls.Add(stats);f.Controls.Add(hero);f.Controls.Add(actions);f.Controls.Add(notice);
            list.ShowItemToolTips=true;
            Action columns=delegate {int w=Math.Max(600,list.ClientSize.Width);list.Columns[0].Width=104;list.Columns[1].Width=120;list.Columns[2].Width=(w-224)*33/100;list.Columns[3].Width=w-224-list.Columns[2].Width;};
            list.Resize+=delegate {columns();};list.VisibleChanged+=delegate {if(list.Visible)columns();};
            f.Resize+=delegate {actions.Height=f.ClientSize.Width<850?116:72;};
            var timer=new Timer {Interval=2000};timer.Tick+=delegate {refresh();};
            f.FormClosed+=delegate {timer.Dispose();rows.Dispose();noticeBodyFont.Dispose();noticeTitleFont.Dispose();manager=null;};refresh();f.Show();columns();timer.Start();
        }
        static readonly Font AccountRegular=AppTypography.Create(10);
        static readonly Font AccountBold=AppTypography.Create(10,true);
        static readonly Font AccountHeader=AppTypography.Create(8,true);
        static readonly Font AccountEmpty=AppTypography.Create(19,true);
        static readonly Font AccountHeroTitle=AppTypography.Create(27,true);
        static readonly Font AccountStatValue=AppTypography.Create(23,true);
        static readonly Font AccountSmall=AppTypography.Create(8);
        static readonly Font AccountButtonFont=AppTypography.Create(9,true);
        static readonly Font AccountInputFont=AppTypography.Create(12);
        static Font FontForAccount(int column) {return column==1?AccountBold:AccountRegular;}
        public static void Remove(string id)
        {
            lock(Gate) {
                var x=Items.Find(a=>a.Id==id);if(x==null)throw new ArgumentException("Unknown account");
                // Tombstone prevents the primary account's periodic registration from undoing removal.
                RemovalStore.Set(RemovedConfig,id,true);
                string evidencePath=Path.Combine(Paths.Dir,"verified-native-membership.ini");
                var verified=Ini.Read(evidencePath);verified.Remove(id);Ini.Write(evidencePath,verified);
                x.Pending=false;x.Enabled=false;Publish();Items.Remove(x);Save();
                Log.Write("Removed account "+x.Login+" @ "+x.Server+" from AutoGuard; MT5 data and local protection preserved.");
            }
        }
        public static void AddDialog(TrayApp app)
        {
            using(var f=new Form {Text="AutoGuard — Connect account",ClientSize=new Size(600,586),FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,MinimizeBox=false,StartPosition=FormStartPosition.CenterParent,BackColor=Color.FromArgb(12,18,26),ForeColor=Color.FromArgb(235,241,247),Font=AccountRegular,AutoScaleMode=AutoScaleMode.Dpi})
            {
                f.Controls.Add(new Label {Text="CONNECT / MT5",AutoSize=true,Left=32,Top=24,ForeColor=Color.FromArgb(100,231,194),Font=AccountButtonFont});
                f.Controls.Add(new Label {Text="Add a trading account",AutoSize=true,Left=28,Top=48,Font=AccountStatValue});
                var login=new TextBox {Left=32,Top=156,Width=536,AccessibleName="Account number"};
                var server=new TextBox {Left=32,Top=226,Width=536,AccessibleName="Exact broker server"};
                var path=new TextBox {Left=32,Top=296,Width=422,Text=app.Cfg.Mt5Path,AccessibleName="MT5 program path"};
                foreach(var input in new[]{login,server,path}) {input.BackColor=Color.FromArgb(26,37,50);input.ForeColor=f.ForeColor;input.BorderStyle=BorderStyle.FixedSingle;input.Font=AccountInputFont;}
                f.Controls.Add(new Label {Left=32,Top=130,Width=220,Text="Account number"}); f.Controls.Add(login);
                f.Controls.Add(new Label {Left=32,Top=200,Width=220,Text="Exact broker server"}); f.Controls.Add(server);
                f.Controls.Add(new Label {Left=32,Top=270,Width=220,Text="MT5 program"}); f.Controls.Add(path);
                var browse=new AccountButton {Left=466,Top=289,Width=102,Text="Browse"}; f.Controls.Add(browse);
                browse.Click+=delegate {using(var d=new OpenFileDialog {Filter="MT5|terminal64.exe"}) if(d.ShowDialog()==DialogResult.OK) path.Text=d.FileName;};
                var manual=new CheckBox {Left=32,Top=94,Width=536,Text="Enter account and server manually",AutoSize=true};f.Controls.Add(manual);
                login.Enabled=server.Enabled=false;
                var separate=new CheckBox {Left=32,Top=330,Width=536,Text="Create a separate MT5 session for an additional account",AutoSize=true};f.Controls.Add(separate);
                var hint=new Label {Left=32,Top=355,Width=536,Height=68,ForeColor=Color.FromArgb(151,168,186),Text="Broker search reuses the selected MT5 terminal by default.\r\nSign in or create a demo there, then save the selected account.\r\nYour password stays in MT5. Copying starts OFF."};f.Controls.Add(hint);
                var search=new AccountButton {Left=32,Top=428,Width=536,Text="Find broker / server in MT5",Primary=true};f.Controls.Add(search);
                var cancel=new AccountButton {Left=32,Top=520,Width=112,Text="Close",DialogResult=DialogResult.Cancel};f.Controls.Add(cancel);f.CancelButton=cancel;
                var add=new AccountButton {Left=328,Top=520,Width=240,Text="Use account selected in MT5"}; f.Controls.Add(add);f.AcceptButton=search;
                string setup=Mt5.DataDir(path.Text.Trim());
                string setupExe=path.Text.Trim();
                var status=new Label {Left=32,Top=480,Width=536,Height=32,ForeColor=Color.FromArgb(151,168,186),Text=setup==null?"Start with Find broker / server in MT5.":"An unfinished MT5 login is available; search resumes it."};f.Controls.Add(status);
                manual.CheckedChanged+=delegate {login.Enabled=server.Enabled=manual.Checked;search.Enabled=!manual.Checked;add.Text=manual.Checked?"Open account login":"Use account selected in MT5";f.AcceptButton=manual.Checked?add:search;};
                using(var timer=new Timer {Interval=500}) {
                    DateTime deadline=DateTime.MinValue;
                    timer.Tick+=delegate {
                        try {
                            var running=Mt5.Find(setupExe);
                            try {
                                if(running.Count>0 && running[0].MainWindowHandle!=IntPtr.Zero) {timer.Stop();OpenBrokerSearch(running[0]);status.Text="Finish signing in inside MT5, then use the selected account.";}
                                else if(DateTime.UtcNow>deadline) {timer.Stop();status.Text="MT5 is still starting. Click Find broker / server to retry.";}
                            } finally {Mt5.DisposeAll(running);}
                        } catch(Exception e) {timer.Stop();status.Text=e.Message;}
                    };
                    search.Click+=delegate {try {
                        if(separate.Checked) {setup=StartBrokerSetup(app.Cfg,path.Text.Trim());setupExe=Path.Combine(setup,"terminal64.exe");}
                        else {
                            setupExe=path.Text.Trim();if(!File.Exists(setupExe))throw new FileNotFoundException("Choose an existing MT5 program.");
                            var running=Mt5.Find(setupExe);
                            bool needStart;
                            try {needStart=running.Count==0;}
                            finally {Mt5.DisposeAll(running);}
                            if(needStart) using(Process.Start(new ProcessStartInfo(setupExe){WorkingDirectory=Path.GetDirectoryName(setupExe),UseShellExecute=false})) {}
                            setup=Mt5.DataDir(setupExe);
                        }
                        deadline=DateTime.UtcNow.AddSeconds(30);timer.Start();status.Text="Opening broker search in the selected MT5 session...";
                    }catch(Exception e){MessageBox.Show(f,e.Message,"Broker search");}};
                    add.Click+=delegate {try {if(manual.Checked)Add(app,login.Text.Trim(),server.Text.Trim(),path.Text.Trim(),separate.Checked);else {
                        string targetExe=separate.Checked?setupExe:path.Text.Trim();
                        if(!File.Exists(targetExe))throw new FileNotFoundException("Choose an existing MT5 program.");
                        setup=Mt5.DataDir(targetExe);if(setup==null)throw new InvalidOperationException("MT5 data folder is not ready yet.");
                        RegisterSelectedTerminal(targetExe,setup);app.Cfg.Mt5Path=targetExe;app.Cfg.Save();Tracker.SelectTerminal(targetExe);
                    }f.Close();}catch(Exception e){MessageBox.Show(f,e.Message,"Account connection");}};
                    f.ShowDialog(manager);
                }
            }
        }
        static string PendingFile {get {return Path.Combine(Paths.Dir,"pending-account.ini");}}
        static string PendingSetup()
        {
            string dir;var pending=Ini.Read(PendingFile);
            if(!pending.TryGetValue("Directory",out dir))return null;
            string root=Path.GetFullPath(Path.Combine(Paths.Dir,"terminals"))+Path.DirectorySeparatorChar;
            return Path.GetFullPath(dir).StartsWith(root,StringComparison.OrdinalIgnoreCase)&&File.Exists(Path.Combine(dir,"terminal64.exe"))?dir:null;
        }
        static void PrepareTerminal(string source,string dir)
        {
            if(!File.Exists(source)||!string.Equals(Path.GetFileName(source),"terminal64.exe",StringComparison.OrdinalIgnoreCase))throw new ArgumentException("Choose terminal64.exe.");
            Directory.CreateDirectory(dir);
            // Installation files only: never clone passwords, account databases or trade data.
            foreach(string file in Directory.GetFiles(Path.GetDirectoryName(source)))
                if(IsInstallationFile(file))File.Copy(file,Path.Combine(dir,Path.GetFileName(file)),true);
            foreach(string name in new[]{"bases","config","profiles","logs","MQL5","tester"})Directory.CreateDirectory(Path.Combine(dir,name));
            string data=Mt5.DataDir(source);
            if(data!=null&&Directory.Exists(Path.Combine(data,"config")))foreach(string srv in Directory.GetFiles(Path.Combine(data,"config"),"*.srv"))File.Copy(srv,Path.Combine(dir,"config",Path.GetFileName(srv)),true);
            InstallBundledExperts(dir);
            Directory.CreateDirectory(Path.Combine(dir,@"MQL5\Files"));
        }
        static void InstallBundledExperts(string data)
        {
            var assembly=Assembly.GetExecutingAssembly();
            using(var resource=assembly.GetManifestResourceStream("AutoGuard.ex5")) {
                if(resource==null)throw new InvalidOperationException("Bundled AutoGuard EA missing");
                Directory.CreateDirectory(Path.Combine(data,@"MQL5\Experts"));
                using(var output=File.Create(Path.Combine(data,@"MQL5\Experts\AutoGuard.ex5")))resource.CopyTo(output);
            }
            using(var indicator=assembly.GetManifestResourceStream("AutoGuardMajorSR.ex5")) {
                if(indicator!=null) {
                    Directory.CreateDirectory(Path.Combine(data,@"MQL5\Indicators"));
                    using(var output=File.Create(Path.Combine(data,@"MQL5\Indicators\AutoGuardMajorSR.ex5")))indicator.CopyTo(output);
                }
            }
        }
        static string StartBrokerSetup(Settings cfg,string source)
        {
            string dir=PendingSetup();
            if(dir==null) {
                dir=Path.Combine(Paths.Dir,"terminals","connect-"+Guid.NewGuid().ToString("N"));
                PrepareTerminal(source,dir);
                Ini.Write(PendingFile,new Dictionary<string,string>{{"Directory",dir}});
            }
            string exe=Path.Combine(dir,"terminal64.exe");
            var running=Mt5.Find(exe);
            bool needStart;
            try {needStart=running.Count==0;}
            finally {Mt5.DisposeAll(running);}
            if(needStart) {
                string ini=Path.Combine(dir,"autoguard-setup.ini");
                File.WriteAllText(ini,"[Common]\r\nKeepPrivate=1\r\n[StartUp]\r\nExpert=AutoGuard\r\nSymbol="+cfg.Symbol+"\r\nPeriod="+cfg.Period+"\r\nShutdownTerminal=0\r\n",new UTF8Encoding(false));
                using(Process.Start(new ProcessStartInfo(exe,PortableConfigArguments(ini)){WorkingDirectory=dir,UseShellExecute=false})) {}
            }
            return dir;
        }
        static CopyAccount SelectedSetupAccount(string dir)
        {
            if(dir==null)throw new InvalidOperationException("Open broker search and sign in to an existing account in MT5 first.");
            var selected=Accounts.CurrentIdentity(dir);string login,server;
            if(!selected.TryGetValue("Login",out login)||!selected.TryGetValue("Server",out server)||!Regex.IsMatch(login,"^[0-9]{4,12}$")||!Regex.IsMatch(server,@"^[\p{L}\p{N} ._()\-]{1,100}$"))
                throw new InvalidOperationException("MT5 has not saved an account/server yet. Finish signing in there, then retry. Copy readiness is checked separately.");
            return new CopyAccount {Id=Identity(login,server),Login=login,Server=server,Terminal=Path.Combine(dir,"terminal64.exe"),Enabled=false};
        }
        static void RegisterSelectedTerminal(string exe,string dir)
        {
            var selected=SelectedSetupAccount(dir);
            lock(Gate) {
                RemovalStore.Set(RemovedConfig,selected.Id,false);
                var existing=Items.Find(a=>a.Id==selected.Id);
                if(existing!=null&&!string.Equals(existing.Terminal,exe,StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("This account is registered in another MT5 session. Open its saved account row.");
                RegisterTerminal(exe,dir);
                if(string.Equals(dir,PendingSetup(),StringComparison.OrdinalIgnoreCase))File.Delete(PendingFile);
            }
        }
        static string PortableConfigArguments(string ini)
        {
            // MT5 parses quotes around the value, not around the /config: switch.
            if(ini.IndexOf('"')>=0)throw new ArgumentException("Invalid MT5 configuration path.");
            return "/portable /config:\""+ini+"\"";
        }
        static void CompleteBrokerSetup(string dir)
        {
            if(dir==null||!string.Equals(dir,PendingSetup(),StringComparison.OrdinalIgnoreCase))throw new InvalidOperationException("Open broker search first.");
            var x=SelectedSetupAccount(dir);
            lock(Gate) {
                if(Items.Exists(a=>a.Id==x.Id))throw new InvalidOperationException("This account is already registered. Use Login selected in MT5 in the account directory.");
                File.WriteAllText(Path.Combine(dir,@"MQL5\Files\AutoGuard-copy-id.txt"),x.Id+"\n"+x.Login+"\n"+x.Server,new UTF8Encoding(false));
                Items.Add(x);Save();
                RemovalStore.Set(RemovedConfig,x.Id,false);
                File.Delete(PendingFile);
                Log.Write("Saved account selected in MT5: "+x.Login+" @ "+x.Server+"; copy remains OFF, EA readiness checked separately.");
            }
        }
        static void Add(TrayApp app,string login,string server,string source,bool separate)
        {
            if(!Regex.IsMatch(login,"^[0-9]{4,12}$") || !Regex.IsMatch(server,@"^[\p{L}\p{N} ._()\-]{1,100}$")) throw new ArgumentException("Enter a valid account number and exact MT5 broker server name.");
            if(!File.Exists(source) || !string.Equals(Path.GetFileName(source),"terminal64.exe",StringComparison.OrdinalIgnoreCase)) throw new ArgumentException("Choose terminal64.exe.");
            string id=Identity(login,server), dir=Path.Combine(Paths.Dir,"terminals",id), exe=Path.Combine(dir,"terminal64.exe");
            lock(Gate)
            {
                if(!Items.Exists(x=>x.Id==id)) {
                    if(!separate) {
                        Items.Add(new CopyAccount {Id=id,Login=login,Server=server,Terminal=source,Enabled=false});Save();
                        RemovalStore.Set(RemovedConfig,id,false);
                    } else {
                        PrepareTerminal(source,dir);
                        File.WriteAllText(Path.Combine(dir,@"MQL5\Files\AutoGuard-copy-id.txt"),id+"\n"+login+"\n"+server,new UTF8Encoding(false));
                        Items.Add(new CopyAccount {Id=id,Login=login,Server=server,Terminal=exe,Enabled=false}); Save();
                        RemovalStore.Set(RemovedConfig,id,false);
                    }
                }
            }
            Open(id,app.Cfg,true);
        }
        static bool IsInstallationFile(string file)
        {
            string name=Path.GetFileName(file),extension=Path.GetExtension(file);
            return string.Equals(name,"terminal64.exe",StringComparison.OrdinalIgnoreCase) ||
                string.Equals(extension,".dll",StringComparison.OrdinalIgnoreCase) ||
                string.Equals(extension,".pak",StringComparison.OrdinalIgnoreCase);
        }
        public static string Open(string id,Settings cfg) { return Open(id,cfg,false); }
        internal static string Open(string id,Settings cfg,bool interactive)
        {
            CopyAccount snapshot;
            string symbol=cfg.Symbol;
            lock(Gate)
            {
                CopyAccount x=Items.Find(a=>a.Id==id); if(x==null) throw new ArgumentException("Unknown account");
                // An explicit Login action can repair old registrations that
                // reused one installation for multiple accounts. Never switch
                // the active account out from under its existing positions.
                EnsureIndependentSession(x);
                if(!File.Exists(x.Terminal))throw new FileNotFoundException("MT5 program is missing. Restore the registered terminal before opening this account.");
                string previous=ReadStatus(x);
                string[] fields=previous.Split('|');
                if(fields.Length>=3 && Regex.IsMatch(fields[2].Trim(),@"^[\p{L}\p{N}._#\-]{1,64}$")) symbol=fields[2].Trim();
                snapshot=new CopyAccount {Id=x.Id,Login=x.Login,Server=x.Server,Terminal=x.Terminal};
                cfg.Mt5Path=x.Terminal;cfg.Save();
            }
            Tracker.SelectTerminal(snapshot.Terminal);
            var running=Mt5.Find(snapshot.Terminal);
            try {
                if(running.Count>0) {
                    string data=Mt5.DataDir(snapshot.Terminal);var current=data==null?new Dictionary<string,string>():Accounts.CurrentIdentity(data);string login,server;
                    if(current.TryGetValue("Login",out login)&&current.TryGetValue("Server",out server)&&login==snapshot.Login&&server==snapshot.Server) {
                        ShowWindow(running[0].MainWindowHandle,9);SetForegroundWindow(running[0].MainWindowHandle);
                        return "Focused MT5 for "+snapshot.Login+" @ "+snapshot.Server+".";
                    }
                    return OpenLogin(running[0],interactive);
                }
            } finally {
                Mt5.DisposeAll(running);
            }
            string dir=Path.GetDirectoryName(snapshot.Terminal), ini=Path.Combine(dir,"autoguard-login.ini");
            // The primary installation must retain its ordinary data folder and account settings.
            string portableRoot=Path.GetFullPath(Path.Combine(Paths.Dir,"terminals"))+Path.DirectorySeparatorChar;
            bool portable=Path.GetFullPath(snapshot.Terminal).StartsWith(portableRoot,StringComparison.OrdinalIgnoreCase);
            if(!portable) {
                Process.Start(new ProcessStartInfo(snapshot.Terminal) {WorkingDirectory=dir,UseShellExecute=false});
                return "Opening MT5 for "+snapshot.Login+" @ "+snapshot.Server+".";
            }
            string profile=EnableSavedExpert(dir);
            InstallBundledExperts(dir);
            File.WriteAllText(ini,CopyStartupConfig(snapshot,symbol,cfg.Period,profile),new UTF8Encoding(false));
            Process.Start(new ProcessStartInfo(snapshot.Terminal,PortableConfigArguments(ini)) {WorkingDirectory=dir,UseShellExecute=false});
            string notice="Opening separate MT5 login for "+snapshot.Login+" @ "+snapshot.Server+". Enter password in MT5; configure existing demo/coverage permissions explicitly.";
            Log.Write(notice);
            return notice;
        }
        static uint LoginCommand(IntPtr menu)
        {
            return MenuCommand(menu,"Login to Trade Account");
        }
        static uint MenuCommand(IntPtr menu,string wanted)
        {
            for(int i=0;i<GetMenuItemCount(menu);i++) {
                var text=new StringBuilder(256);GetMenuString(menu,(uint)i,text,text.Capacity,0x400);
                string label=text.ToString().Replace("&","");
                if(label.IndexOf(wanted,StringComparison.OrdinalIgnoreCase)>=0) {uint id=GetMenuItemID(menu,i);if(id!=uint.MaxValue)return id;}
                IntPtr child=GetSubMenu(menu,i);if(child!=IntPtr.Zero) {uint found=MenuCommand(child,wanted);if(found!=0)return found;}
            }
            return 0;
        }
        static void OpenBrokerSearch(Process process)
        {
            IntPtr window=process.MainWindowHandle;ShowWindow(window,9);SetForegroundWindow(window);
            uint command=MenuCommand(GetMenu(window),"Open an Account");
            if(command==0||!PostMessage(window,0x111,new IntPtr(command),IntPtr.Zero))
                MessageBox.Show("In this separate MT5 session, use File > Open an Account. Search for your broker, choose Existing trade account, and select your server. Return to AutoGuard to save the selected account.","MT5 broker search");
        }
        static string OpenLogin(Process process,bool interactive)
        {
            IntPtr window=process.MainWindowHandle;
            if(window==IntPtr.Zero)throw new InvalidOperationException("MT5 is starting. Wait for its window, then click Login again.");
            ShowWindow(window,9);SetForegroundWindow(window);
            uint command=LoginCommand(GetMenu(window));
            if(command==0 || !PostMessage(window,0x111,new IntPtr(command),IntPtr.Zero)) {
                string notice="MT5 is open. Use File > Login to Trade Account to enter your password. The login menu could not be identified in this terminal language.";
                if(interactive) MessageBox.Show(notice,"MT5 login");
                return notice;
            }
            return "MT5 login dialog opened.";
        }
    }
}
