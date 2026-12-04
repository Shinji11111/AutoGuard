// AutoGuard Launcher - core logic. Written in C# 5 so the Windows built-in compiler can build it too.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Management;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

namespace AutoGuard
{
    static class Paths
    {
        public static readonly string Dir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "AutoGuard");
        public static string SettingsFile { get { return Path.Combine(Dir, "settings.ini"); } }
        public static string LabelsFile { get { return Path.Combine(Dir, "labels.ini"); } }
        public static string KnownFile { get { return Path.Combine(Dir, "known_accounts.txt"); } }
        public static string StartupIni { get { return Path.Combine(Dir, "startup.ini"); } }
        public static string LogFile { get { return Path.Combine(Dir, "autoguard.log"); } }
        public static string UpdatesDir { get { return Path.Combine(Dir, "updates"); } }
        public static void Ensure() { try { Directory.CreateDirectory(Dir); } catch { } }
    }

    static class Ini
    {
        public static Dictionary<string, string> Read(string path)
        {
            var d = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            try
            {
                if (!File.Exists(path)) return d;
                foreach (string l in File.ReadAllLines(path))
                {
                    if (l.Length == 0 || l[0] == ';' || l[0] == '[') continue;
                    int i = l.IndexOf('=');
                    if (i <= 0) continue;
                    d[l.Substring(0, i).Trim()] = l.Substring(i + 1).Trim();
                }
            }
            catch { }
            return d;
        }
        public static string CleanValue(string v)
        {
            return (v ?? "").Replace("\r", "").Replace("\n", "");
        }
        public static void Write(string path, Dictionary<string, string> d)
        {
            var sb = new StringBuilder();
            foreach (var kv in d) sb.AppendLine(CleanValue(kv.Key) + "=" + CleanValue(kv.Value));
            File.WriteAllText(path, sb.ToString(), new UTF8Encoding(false));
        }
    }

    // Removal state is a checksummed, versioned atomic snapshot. A read error
    // must never look like permission to register a previously removed identity.
    static class RemovalStore
    {
        static string Hash(string text) {
            using(var hash=System.Security.Cryptography.SHA256.Create())
                return BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(text))).Replace("-","").ToLowerInvariant();
        }
        static Dictionary<string,string> ReadStrict(string path,out long version) {
            version=0;var result=new Dictionary<string,string>(StringComparer.Ordinal);
            string text;
            try {text=File.ReadAllText(path,Encoding.UTF8).Replace("\r\n","\n");}
            catch(FileNotFoundException) {
                try {File.ReadAllText(path+".bak",Encoding.UTF8);}
                catch(FileNotFoundException) {return result;}
                throw new IOException("Removal snapshot missing; recover last-good state before registration");
            }
            catch(DirectoryNotFoundException) {return result;}
            string[] lines=text.Split('\n');int start=0;
            if(lines.Length>0&&lines[0].StartsWith(";AutoGuardRemoval|",StringComparison.Ordinal)) {
                string[] header=lines[0].Split('|');
                if(header.Length!=4||header[1]!="1"||!long.TryParse(header[2],out version)||version<=0||header[3]!=Hash(text.Substring(text.IndexOf('\n')+1)))
                    throw new IOException("Removal snapshot checksum/version invalid; registration blocked");
                start=1;
            }
            else if(File.Exists(path+".bak"))throw new IOException("Removal snapshot lost its version; registration blocked");
            for(int i=start;i<lines.Length;i++) {
                if(lines[i].Length==0)continue;
                if(!Regex.IsMatch(lines[i],"^[a-f0-9]{24}=1$"))throw new IOException("Invalid removal record; registration blocked");
                result.Add(lines[i].Substring(0,24),"1");
            }
            return result;
        }
        internal static Dictionary<string,string> Read(string path) {
            using(var mutex=new Mutex(false,"Local\\AutoGuard.Removals."+Hash(Path.GetFullPath(path).ToUpperInvariant()))) {
                bool held=false;
                try {try {held=mutex.WaitOne(5000);}catch(AbandonedMutexException){held=true;}
                    if(!held)throw new IOException("Removal state busy");long version;return ReadStrict(path,out version);
                } finally {if(held)mutex.ReleaseMutex();}
            }
        }
        internal static void Set(string path,string id,bool removed) {
            if(!Regex.IsMatch(id,"^[a-f0-9]{24}$"))throw new ArgumentException("Invalid removal identity");
            using(var mutex=new Mutex(false,"Local\\AutoGuard.Removals."+Hash(Path.GetFullPath(path).ToUpperInvariant()))) {
                bool held=false;
                try {
                    try {held=mutex.WaitOne(5000);}catch(AbandonedMutexException){held=true;}
                    if(!held)throw new IOException("Removal state busy");
                    long version;var rows=ReadStrict(path,out version);
                    if(removed)rows[id]="1";else rows.Remove(id);
                    var keys=new List<string>(rows.Keys);keys.Sort(StringComparer.Ordinal);
                    string body=string.Join("\n",keys.ConvertAll(key=>key+"=1").ToArray());if(body.Length>0)body+="\n";
                    string text=";AutoGuardRemoval|1|"+(version+1)+"|"+Hash(body)+"\n"+body;
                    Directory.CreateDirectory(Path.GetDirectoryName(path));string temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
                    try {
                        byte[] bytes=new UTF8Encoding(false).GetBytes(text);
                        using(var stream=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {stream.Write(bytes,0,bytes.Length);stream.Flush(true);}
                        long check;ReadStrict(temp,out check);if(check!=version+1)throw new IOException("Removal verification failed");
                        if(File.Exists(path))File.Replace(temp,path,path+".bak");else File.Move(temp,path);
                        ReadStrict(path,out check);if(check!=version+1)throw new IOException("Removal commit verification failed");
                    } finally {if(File.Exists(temp))File.Delete(temp);}
                } finally {if(held)mutex.ReleaseMutex();}
            }
        }
    }

    static class StopAuthorityMigration
    {
        static string ServerHash(string server) {
            ulong hash=0xcbf29ce484222325UL;
            unchecked {foreach(char value in server)hash=(hash^value)*0x100000001b3UL;}
            return hash.ToString("x16");
        }
        internal static string AccountDirectory(string login,string server) {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),@"MetaQuotes\Terminal\Common\Files\AutoGuardProtection\v2",ServerHash(server),login);
        }
        static string LegacyAccountDirectory(string login,string server) {
            var encoded=new StringBuilder();foreach(char value in server)encoded.Append(((int)value).ToString("x4"));
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),@"MetaQuotes\Terminal\Common\Files\AutoGuardProtection\v1",encoded.ToString(),login);
        }
        static bool TryParseRecord(string raw,bool allowThreeColumn,out string normalized) {
            normalized=null;
            string text=raw.Trim();
            string[] parts=text.Split(',');
            double number;
            if(parts.Length==1) {
                if(!double.TryParse(parts[0],System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out number)||double.IsNaN(number)||double.IsInfinity(number)||number<=0)
                    return false;
                normalized=parts[0]+",1,1\r\n";
                return true;
            }
            if(allowThreeColumn && parts.Length==3) {
                long fence;
                if(!double.TryParse(parts[0],System.Globalization.NumberStyles.Float,System.Globalization.CultureInfo.InvariantCulture,out number)||double.IsNaN(number)||double.IsInfinity(number)||number<=0)
                    return false;
                if(parts[1]!="1"||!long.TryParse(parts[2],System.Globalization.NumberStyles.Integer,System.Globalization.CultureInfo.InvariantCulture,out fence)||fence<=0)
                    return false;
                normalized=text+"\r\n";
                return true;
            }
            return false;
        }
        static long ReadV1Epoch(string legacy) {
            long epoch=1;
            string legacyOwner=Path.Combine(legacy,"owner.bin");
            if(legacyOwner.Length>=260 || !File.Exists(legacyOwner)) return epoch;
            using(var lf=new FileStream(legacyOwner,FileMode.Open,FileAccess.Read,FileShare.ReadWrite)) {
                if(lf.Length!=8) return epoch;
                byte[] rawOwner=new byte[8];
                if(lf.Read(rawOwner,0,8)!=8) return epoch;
                long parsed=BitConverter.ToInt64(rawOwner,0);
                if(parsed>epoch && parsed<9007199254740990L) return parsed;
            }
            return epoch;
        }
        static Dictionary<string,string> ReadV1Records(string login,string server,string stem,out long v1Epoch) {
            v1Epoch=1;
            var v1Records=new Dictionary<string,string>(StringComparer.Ordinal);
            string legacy=LegacyAccountDirectory(login,server);
            if(legacy.Length>=248 || !Directory.Exists(legacy)) return v1Records;
            v1Epoch=ReadV1Epoch(legacy);
            foreach(string file in Directory.GetFiles(legacy,"*.csv")) {
                if(file.Length>=260) continue;
                string name=Path.GetFileName(file);
                string shortName=name.StartsWith(stem,StringComparison.Ordinal)?name.Substring(stem.Length):name;
                if(!Regex.IsMatch(shortName,@"^\d+\.(lockedSL|quarterSL|quarterPending|profitSL(?:5|25)?|profitPending(?:5|25)?|forcedClose|acceptedTP)\.csv$"))continue;
                string normalized;
                if(!TryParseRecord(File.ReadAllText(file),true,out normalized))
                    throw new IOException("Unreadable v1 stop authority: "+file);
                v1Records[shortName]=normalized;
            }
            return v1Records;
        }
        internal static void Prepare(string login,string server,IEnumerable<string> directories) {
            string destination=AccountDirectory(login,server);Directory.CreateDirectory(destination);
            using(var owner=new FileStream(Path.Combine(destination,"owner.bin"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None)) {
                string marker=Path.Combine(destination,"migration.complete");if(File.Exists(marker))return;
                uint hash=2166136261;unchecked {foreach(char value in server)hash=(hash^value)*16777619;}
                string stem="AG4."+login+"."+hash+".";
                long v1Epoch;
                var v1Records=ReadV1Records(login,server,stem,out v1Epoch);
                var records=new Dictionary<string,string>(StringComparer.Ordinal);
                foreach(string directory in directories) {
                    if(!Directory.Exists(directory))continue;
                    foreach(string file in Directory.GetFiles(directory,stem+"*.csv")) {
                        string name=Path.GetFileName(file);
                        if(!Regex.IsMatch(name,@"\.(lockedSL|quarterSL|quarterPending|profitSL(?:5|25)?|profitPending(?:5|25)?|forcedClose|acceptedTP)\.csv$"))continue;
                        string shortName=name.Substring(stem.Length);
                        string normalized;
                        if(!TryParseRecord(File.ReadAllText(file),false,out normalized))
                            throw new IOException("Unreadable legacy stop authority: "+file);
                        string existing;
                        if(records.TryGetValue(shortName,out existing)&&existing!=normalized)
                            throw new IOException("Conflicting legacy stop authority; migration requires reconciliation: "+name);
                        records[shortName]=normalized;
                    }
                }
                // All records are validated before the first publication. Existing
                // shared records always win over a legacy terminal's stale copy.
                foreach(var record in v1Records) {
                    string path=Path.Combine(destination,record.Key);if(File.Exists(path))continue;
                    Atomic(path,record.Value);
                }
                foreach(var record in records) {
                    string path=Path.Combine(destination,record.Key);if(File.Exists(path))continue;
                    Atomic(path,record.Value);
                }
                if(owner.Length==0) {byte[] epoch=BitConverter.GetBytes(v1Epoch);owner.Write(epoch,0,epoch.Length);owner.Flush(true);}
                Atomic(marker,"1\n"+server+"\n"+login+"\n");
            }
        }
        static void Atomic(string path,string text) {
            string temp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
            try {
                byte[] bytes=new UTF8Encoding(false).GetBytes(text);
                using(var file=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {file.Write(bytes,0,bytes.Length);file.Flush(true);}
                if(File.Exists(path))File.Replace(temp,path,null);else File.Move(temp,path);
            }finally {if(File.Exists(temp))File.Delete(temp);}
        }
    }

    static class Log
    {
        static readonly object L = new object();
        public static List<string> History = new List<string>();
        public static Action<string> Sink;

        public static void Write(string msg)
        {
            string line = DateTime.Now.ToString("HH:mm:ss") + "  " + msg;
            lock (L)
            {
                History.Add(line);
                if (History.Count > 500) History.RemoveAt(0);
                try { File.AppendAllText(Paths.LogFile, DateTime.Now.ToString("yyyy-MM-dd ") + line + "\r\n"); } catch { }
            }
            Action<string> s = Sink;
            if (s != null) s(line);
        }

        public static List<string> Snapshot(int max)
        {
            lock (L)
            {
                int from = Math.Max(0, History.Count - max);
                return History.GetRange(from, History.Count - from);
            }
        }

        public static void Trim()
        {
            try
            {
                var fi = new FileInfo(Paths.LogFile);
                if (fi.Exists && fi.Length > 1000000) File.Delete(Paths.LogFile);
            }
            catch { }
        }
    }

    static class Protection
    {
        public const string Protocol="3", Rules="2026-12-04.1", BuildId="4.81";
        internal static string VerifyReport(Dictionary<string,string> report,string data,string login,string server)
        {
            string value;
            if(!report.TryGetValue("Protocol",out value) || value!=Protocol ||
               !report.TryGetValue("Rules",out value) || value!=Rules)
                return "Version mismatch: install matching launcher and EA; entry disabled, eligible EA protection continues.";
            if(string.IsNullOrEmpty(login) || string.IsNullOrEmpty(server) ||
               !report.TryGetValue("Login",out value) || value!=login || !report.TryGetValue("Server",out value) || value!=server)
                return "Protection identity unverified: broker account/server differs from the registered session.";
            if(!report.TryGetValue("Session",out value) || string.IsNullOrEmpty(value) ||
               !report.TryGetValue("DataPath",out value) || !string.Equals(Path.GetFullPath(value).TrimEnd('\\'),Path.GetFullPath(data).TrimEnd('\\'),StringComparison.OrdinalIgnoreCase))
                return "Protection session unverified: heartbeat belongs to another terminal.";
            if(!report.TryGetValue("Connected",out value) || value!="1") return "Protection offline: MT5 broker connection unavailable.";
            if(!report.TryGetValue("Permissions",out value) || value!="1") return "Protection unavailable: Algo Trading or broker/EA permissions are OFF. Enable them inside MT5.";
            return null;
        }
        public static string ExpertPath(Settings cfg)
        {
            string dd = Mt5.DataDir(cfg.Mt5Path);
            return dd == null ? null : Path.Combine(dd, "MQL5", "Experts", cfg.Expert + ".ex5");
        }

        public static string IndicatorPath(Settings cfg, string name)
        {
            string dd = Mt5.DataDir(cfg.Mt5Path);
            return dd == null ? null : Path.Combine(dd, "MQL5", "Indicators", name + ".ex5");
        }

        static void InstallIndicatorResource(Settings cfg, string resourceName, string indicatorName)
        {
            string dest = IndicatorPath(cfg, indicatorName);
            if (dest == null) return;
            try
            {
                using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream(resourceName))
                {
                    if (s == null) return;
                    byte[] data;
                    using (var ms = new MemoryStream()) { s.CopyTo(ms); data = ms.ToArray(); }
                    if (File.Exists(dest))
                    {
                        byte[] old = File.ReadAllBytes(dest);
                        bool same = old.Length == data.Length;
                        for (int i = 0; same && i < old.Length; i++) same = old[i] == data[i];
                        if (same) return;
                    }
                    Directory.CreateDirectory(Path.GetDirectoryName(dest));
                    File.WriteAllBytes(dest, data);
                }
            }
            catch { }
        }

        public static string Install(Settings cfg)
        {
            if (!string.Equals(cfg.Expert, "AutoGuard", StringComparison.OrdinalIgnoreCase)) return null;
            InstallIndicatorResource(cfg, "AutoGuardMajorSR.ex5", "AutoGuardMajorSR");
            string dest = ExpertPath(cfg);
            if (dest == null) return "EA install waiting: start MT5 once to create its data folder.";
            try
            {
                using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("AutoGuard.ex5"))
                {
                    if (s == null) return "EA install failed: this build has no bundled AutoGuard.ex5.";
                    byte[] data;
                    using (var ms = new MemoryStream()) { s.CopyTo(ms); data = ms.ToArray(); }
                    if (File.Exists(dest))
                    {
                        byte[] old = File.ReadAllBytes(dest);
                        bool same = old.Length == data.Length;
                        for (int i = 0; same && i < old.Length; i++) same = old[i] == data[i];
                        if (same) return null;
                        File.WriteAllBytes(dest, data);
                        return "Updated bundled AutoGuard EA: " + dest + "; reattach the EA or restart MT5 to load the update.";
                    }
                    Directory.CreateDirectory(Path.GetDirectoryName(dest));
                    File.WriteAllBytes(dest, data);
                    return "Installed bundled AutoGuard EA: " + dest;
                }
            }
            catch (Exception ex) { return "EA install failed: " + ex.Message; }
        }

        public static string Status(Settings cfg, bool running, DateTime? start, out bool warning)
        {
            warning = true;
            if (!running) return "Automatic protection is stopped because MT5 is closed. Existing broker SL/TP remain in place.";
            string ea = ExpertPath(cfg);
            if (ea == null || !File.Exists(ea)) return "Protection unavailable: " + cfg.Expert + ".ex5 is missing from MT5's Experts folder.";
            if (!string.Equals(cfg.Expert, "AutoGuard", StringComparison.OrdinalIgnoreCase))
                return "Custom EA installed; AutoGuard cannot verify its protection. Check its MT5 Experts log.";
            string dd = Mt5.DataDir(cfg.Mt5Path);
            string heartbeat = Path.Combine(dd, "MQL5", "Files", "AutoGuard-status.ini");
            try
            {
                if (!File.Exists(heartbeat)) return "EA installed but not confirmed running. Restart MT5 through AutoGuard, or attach AutoGuard to a chart.";
                DateTime beat = File.GetLastWriteTimeUtc(heartbeat);
                double age = (DateTime.UtcNow - beat).TotalSeconds;
                if (age < -2 || age > 10 || (start.HasValue && beat < start.Value.ToUniversalTime()))
                    return "EA heartbeat expired. Check that AutoGuard is attached and Algo Trading is enabled in MT5.";
                var report = Ini.Read(heartbeat);
                string state, message;
                if (!report.TryGetValue("State", out state) || !report.TryGetValue("Message", out message))
                    return "EA status is being refreshed; protection is not yet verified.";
                string expectedLogin="",expectedServer="";
                string identityFile=Path.Combine(dd,@"MQL5\Files\AutoGuard-copy-id.txt");
                if(File.Exists(identityFile)) {
                    var identity=File.ReadAllLines(identityFile);
                    if(identity.Length>=3) {expectedLogin=identity[1];expectedServer=identity[2];}
                } else {
                    var identity=Ini.Read(Path.Combine(dd,@"config\common.ini"));
                    identity.TryGetValue("Login",out expectedLogin);identity.TryGetValue("Server",out expectedServer);
                }
                string failure=VerifyReport(report,dd,expectedLogin,expectedServer);
                if(failure!=null) return failure;
                warning = state != "active";
                string login;
                report.TryGetValue("Login", out login);
                string coverage;report.TryGetValue("Coverage",out coverage);
                return message + (string.IsNullOrEmpty(login) ? "" : " (account " + login + ")")+" | coverage: "+coverage;
            }
            catch { return "EA status could not be read; protection is not yet verified."; }
        }
    }

    class Settings
    {
        public string SidebarWidthPercent = "35";
        public string Mt5Path = "";
        public string Expert = "AutoGuard";
        public string Symbol = "EURUSD";
        public string Period = "M1";
        public bool StartWithWindows = true;
        public bool LaunchAtSignIn = true;
        public bool OpenMt5OnLaunch = true;
        public bool OpenWindowWithMt5 = true;
        public bool CloseWithMt5 = true;
        public bool CloseMt5WithApp = true;
        public bool ConfirmClose = true;
        public bool ForceKill = false;
        public bool AttachProfile = false;
        public bool StartTracker = true;
        public bool OpenDashboardOnLaunch = true;
        public bool AutoCheckUpdates = true;
        public string TrackerDir = "";
        public string TrackingSince = "";

        public void Load()
        {
            var d = Ini.Read(Paths.SettingsFile);
            foreach (var f in typeof(Settings).GetFields())
            {
                string v;
                if (!d.TryGetValue(f.Name, out v)) continue;
                if (f.FieldType == typeof(bool)) f.SetValue(this, v == "1");
                else f.SetValue(this, v);
            }
        }

        public Settings Clone() { return (Settings)MemberwiseClone(); }

        public void Save()
        {
            Paths.Ensure();
            var d = new Dictionary<string, string>();
            foreach (var f in typeof(Settings).GetFields())
            {
                object v = f.GetValue(this);
                d[f.Name] = (v is bool) ? ((bool)v ? "1" : "0") : (string)v;
            }
            try { Ini.Write(Paths.SettingsFile, d); } catch (Exception ex) { Log.Write("Could not save settings: " + ex.Message); }
        }
    }

    // ------------------------------------------------------------------ MT5
    static class Mt5
    {
        delegate bool EnumProc(IntPtr h, IntPtr l);
        [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc p, IntPtr l);
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
        [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
        const uint WM_CLOSE = 0x0010;

        internal static string StartupArguments(string path,string ini)
        {
            string root=Path.GetFullPath(Path.Combine(Paths.Dir,"terminals"))+Path.DirectorySeparatorChar;
            // Reopen an existing managed session with its saved account, charts and EA inputs.
            if(Path.GetFullPath(path).StartsWith(root,StringComparison.OrdinalIgnoreCase)) {
                string charts=Path.Combine(Path.GetDirectoryName(path),@"MQL5\Profiles\Charts");
                if(Directory.Exists(charts)&&Directory.GetFiles(charts,"*.chr",SearchOption.AllDirectories).Length>0)return "/portable";
                return "/portable /config:\""+ini+"\"";
            }
            return "/config:\""+ini+"\"";
        }

        internal static void DisposeAll(List<Process> processes)
        {
            if (processes == null) return;
            foreach (Process p in processes)
            {
                if (p != null) p.Dispose();
            }
        }

        public static List<Process> Find(string path)
        {
            var res = new List<Process>();
            if (string.IsNullOrEmpty(path)) return res;
            foreach (Process p in Process.GetProcessesByName("terminal64"))
            {
                string pp = null;
                try { pp = p.MainModule.FileName; } catch { }
                if (string.Equals(pp, path, StringComparison.OrdinalIgnoreCase)) res.Add(p);
                else p.Dispose();
            }
            return res;
        }

        public static string Detect()
        {
            var roots = new List<string>();
            roots.Add(Environment.GetEnvironmentVariable("ProgramFiles"));
            roots.Add(Environment.GetEnvironmentVariable("ProgramFiles(x86)"));
            roots.Add(Environment.GetEnvironmentVariable("ProgramW6432"));
            foreach (string r in roots)
            {
                if (string.IsNullOrEmpty(r) || !Directory.Exists(r)) continue;
                string std = Path.Combine(Path.Combine(r, "MetaTrader 5"), "terminal64.exe");
                if (File.Exists(std)) return std;
                try
                {
                    foreach (string d in Directory.GetDirectories(r, "*MetaTrader*"))
                    {
                        string c = Path.Combine(d, "terminal64.exe");
                        if (File.Exists(c)) return c;
                    }
                }
                catch { }
            }
            Process[] detectedProcs = Process.GetProcessesByName("terminal64");
            try
            {
                foreach (Process p in detectedProcs)
                {
                    try { return p.MainModule.FileName; } catch { }
                }
            }
            finally
            {
                foreach (Process p in detectedProcs) p.Dispose();
            }
            return null;
        }

        static bool HasRunning(string path)
        {
            List<Process> found = Find(path);
            try { return found.Count > 0; }
            finally { DisposeAll(found); }
        }

        // Asks MT5 to close like clicking its X. Optionally kills it after the wait.
        public static bool CloseAll(string path, bool force, int waitMs)
        {
            List<Process> initial = Find(path);
            try
            {
                foreach (Process p in initial) { try { p.CloseMainWindow(); } catch { } }
            }
            finally { DisposeAll(initial); }
            DateTime end = DateTime.Now.AddMilliseconds(waitMs);
            bool posted = false;
            while (HasRunning(path) && DateTime.Now < end)
            {
                Thread.Sleep(300);
                if (!posted && DateTime.Now > end.AddMilliseconds(-(waitMs - 3000)))
                {
                    posted = true;
                    List<Process> toPost = Find(path);
                    try
                    {
                        foreach (Process p in toPost) PostCloseToWindows(p.Id);
                    }
                    finally { DisposeAll(toPost); }
                }
            }
            if (HasRunning(path) && force)
            {
                List<Process> toKill = Find(path);
                try
                {
                    foreach (Process p in toKill) { try { p.Kill(); } catch { } }
                }
                finally { DisposeAll(toKill); }
                Thread.Sleep(800);
            }
            return !HasRunning(path);
        }

        static void PostCloseToWindows(int pid)
        {
            EnumWindows(delegate (IntPtr h, IntPtr l)
            {
                uint wp;
                GetWindowThreadProcessId(h, out wp);
                if (wp == (uint)pid) PostMessage(h, WM_CLOSE, IntPtr.Zero, IntPtr.Zero);
                return true;
            }, IntPtr.Zero);
        }

        // MT5's data folder: %APPDATA%\MetaQuotes\Terminal\<hash>, matched through origin.txt
        public static string DataDir(string exe)
        {
            if (string.IsNullOrEmpty(exe)) return null;
            string inst = Path.GetDirectoryName(exe);
            string managed = Path.GetFullPath(Path.Combine(Paths.Dir, "terminals")) + Path.DirectorySeparatorChar;
            if (Path.GetFullPath(inst).StartsWith(managed, StringComparison.OrdinalIgnoreCase) &&
                Directory.Exists(Path.Combine(inst, "config"))) return inst;
            string root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                                       Path.Combine("MetaQuotes", "Terminal"));
            try
            {
                if (Directory.Exists(root))
                {
                    foreach (string d in Directory.GetDirectories(root))
                    {
                        string o = Path.Combine(d, "origin.txt");
                        if (!File.Exists(o)) continue;
                        string t = File.ReadAllText(o).Replace("\0", "").Trim().TrimEnd(new char[] { '\\' });
                        if (string.Equals(t, inst.TrimEnd(new char[] { '\\' }), StringComparison.OrdinalIgnoreCase)) return d;
                    }
                }
            }
            catch { }
            if (Directory.Exists(Path.Combine(inst, "MQL5")) && Directory.Exists(Path.Combine(inst, "config"))) return inst; // portable
            return null;
        }

        // EXPERIMENTAL: adds the EA to a chart of MT5's Default profile (only call while MT5 is closed).
        public static string AttachExpert(string dataDir, string expert)
        {
            if (dataDir == null) return "Profile attach skipped: MT5 data folder not found.";
            string dir = Path.Combine(dataDir, Path.Combine("MQL5", Path.Combine("Profiles", Path.Combine("Charts", "Default"))));
            if (!Directory.Exists(dir)) return "Profile attach skipped: Default chart profile not found.";
            string[] files = Directory.GetFiles(dir, "*.chr");
            if (files.Length == 0) return "Profile attach skipped: no charts in the Default profile.";
            Array.Sort(files);
            Encoding enc = Encoding.Unicode;
            var texts = new string[files.Length];
            for (int i = 0; i < files.Length; i++)
            {
                try
                {
                    using (var sr = new StreamReader(files[i], true))
                    {
                        texts[i] = sr.ReadToEnd();
                        if (i == 0) enc = sr.CurrentEncoding;
                    }
                }
                catch { texts[i] = ""; }
                if (Regex.IsMatch(texts[i], @"<expert>\s*name=" + Regex.Escape(expert) + @"\b", RegexOptions.IgnoreCase))
                    return "Profile attach: " + expert + " is already on a chart.";
            }
            for (int i = 0; i < files.Length; i++)
            {
                if (texts[i].Length == 0 || texts[i].IndexOf("<expert>", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                int at = texts[i].LastIndexOf("</chart>", StringComparison.OrdinalIgnoreCase);
                if (at < 0) continue;
                string block = "<expert>\r\nname=" + expert + "\r\npath=Experts\\" + expert +
                               ".ex5\r\nexpertmode=1\r\n<inputs>\r\n</inputs>\r\n</expert>\r\n";
                try
                {
                    File.Copy(files[i], files[i] + ".autoguard.bak", true);
                    using (var sw = new StreamWriter(files[i], false, enc))
                        sw.Write(texts[i].Substring(0, at) + block + texts[i].Substring(at));
                    return "Profile attach: " + expert + " added to " + Path.GetFileName(files[i]) + " (backup kept).";
                }
                catch (Exception ex) { return "Profile attach failed: " + ex.Message; }
            }
            return "Profile attach skipped: every chart in the profile already has an EA.";
        }
    }

    // ------------------------------------------------------------- accounts
    class Acct
    {
        public string Login = "";
        public string Server = "?";
    }

    // Read-only native Navigator inventory. TVGN_CHILD/NEXT includes collapsed
    // nodes; no selection, expansion, focus or input messages are sent.
    static class Mt5AccountInventory
    {
        internal interface Tree { string Name(IntPtr item); IntPtr Child(IntPtr item); IntPtr Next(IntPtr item); IntPtr Root(); }
        internal interface CompleteTree : Tree { bool Complete(IntPtr item); string Session {get;} }
        static bool AccountLabel(string name) {
            return new HashSet<string>(StringComparer.OrdinalIgnoreCase) {"Accounts","Cuentas","Comptes","Konten","Conti","Contas","Счета","账户","帐户","帳戶","口座","계좌","Akun","Hesaplar"}.Contains(name);
        }
        internal static List<Acct> ReadTree(Tree tree)
        {
            IntPtr root=tree.Root(); if(root==IntPtr.Zero)return null;
            var complete=tree as CompleteTree;
            if(complete==null || !complete.Complete(root))return null;
            IntPtr accounts=IntPtr.Zero; int count=0;
            for(IntPtr item=tree.Child(root);item!=IntPtr.Zero;item=tree.Next(item)) {
                if(++count>4096)throw new IOException("Invalid Navigator tree");
                // Numeric account leaves under server branches identify populated
                // inventories independently of UI language. Known labels also allow
                // an explicitly complete empty account root.
                bool candidate=AccountLabel(tree.Name(item));
                IntPtr server=tree.Child(item),leaf=server==IntPtr.Zero?IntPtr.Zero:tree.Child(server);
                if(leaf!=IntPtr.Zero&&Regex.IsMatch(tree.Name(leaf),@"^[0-9]{4,12}(?::.*)?$"))candidate=true;
                if(candidate) {if(accounts!=IntPtr.Zero)return null;accounts=item;}
            }
            if(accounts==IntPtr.Zero || !complete.Complete(accounts))return null;
            var result=new List<Acct>();var seen=new HashSet<string>();
            for(IntPtr server=tree.Child(accounts);server!=IntPtr.Zero;server=tree.Next(server)) {
                if(++count>4096)throw new IOException("Invalid Navigator tree");
                string broker=tree.Name(server);
                if(!Regex.IsMatch(broker,@"^[\p{L}\p{N} ._()\-]{1,100}$"))return null;
                // An empty server branch may be a lazy/loading subtree. Repetition
                // cannot turn that indeterminate state into deletion evidence.
                if(!complete.Complete(server) || tree.Child(server)==IntPtr.Zero)return null;
                for(IntPtr item=tree.Child(server);item!=IntPtr.Zero;item=tree.Next(item)) {
                    if(++count>4096)throw new IOException("Invalid Navigator tree");
                    if(!complete.Complete(item) || tree.Child(item)!=IntPtr.Zero)return null;
                    Match match=Regex.Match(tree.Name(item),@"^([0-9]{4,12})(?::.*)?$");
                    if(!match.Success)return null;
                    string login=match.Groups[1].Value,key=broker+"\n"+login;
                    if(!seen.Add(key))return null;
                    result.Add(new Acct {Login=login,Server=broker});
                }
            }
            return result;
        }
        internal static string Key(List<Acct> rows)
        {
            if(rows==null)return "unavailable";
            var keys=rows.ConvertAll(a=>a.Server+"|"+a.Login);keys.Sort(StringComparer.Ordinal);return string.Join("\n",keys.ToArray());
        }
        static readonly object Gate=new object();
        static readonly Dictionary<string,List<Acct>> Cache=new Dictionary<string,List<Acct>>(StringComparer.OrdinalIgnoreCase);
        static readonly Dictionary<string,string> Candidates=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        static readonly Dictionary<string,DateTime> CandidateSince=new Dictionary<string,DateTime>(StringComparer.OrdinalIgnoreCase);
        static readonly Dictionary<string,string> Sessions=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        internal static bool Observe(string terminal,List<Acct> rows,DateTime now)
        {
            lock(Gate) {
                if(rows==null){Candidates.Remove(terminal);CandidateSince.Remove(terminal);return false;}
                string key=Key(rows),previous;
                if(!Candidates.TryGetValue(terminal,out previous)||previous!=key){Candidates[terminal]=key;CandidateSince[terminal]=now;return false;}
                return (now-CandidateSince[terminal]).TotalSeconds>=1;
            }
        }
        static int revision;
        internal static int Revision {get {lock(Gate)return revision;}}
        internal static List<Acct> Current(string terminal)
        {
            lock(Gate) {List<Acct> rows;return Cache.TryGetValue(terminal,out rows)?rows.ConvertAll(a=>new Acct {Login=a.Login,Server=a.Server}):null;}
        }
        internal static void Remember(string terminal,List<Acct> rows)
        {
            lock(Gate) {List<Acct> old;if(!Cache.TryGetValue(terminal,out old)||Key(old)!=Key(rows)){Cache[terminal]=rows;++revision;}}
        }
        internal static List<Acct> Read(string terminal)
        {
            var processes=Mt5.Find(terminal);
            try {
                if(processes.Count!=1||(DateTime.UtcNow-processes[0].StartTime.ToUniversalTime()).TotalSeconds<5)return null;
                using(var tree=new NativeTree(processes[0].Id)) {
                    string session=processes[0].Id+":"+processes[0].StartTime.ToUniversalTime().Ticks+":"+tree.Session;
                    lock(Gate) {
                        string previous;
                        if(!Sessions.TryGetValue(terminal,out previous)||previous!=session) {
                            Sessions[terminal]=session;Candidates.Remove(terminal);CandidateSince.Remove(terminal);Cache.Remove(terminal);++revision;
                        }
                    }
                    var first=ReadTree(tree);if(first==null)return null;
                    var second=ReadTree(tree);return Key(first)==Key(second)?second:null;
                }
            } catch {return null;} finally {Mt5.DisposeAll(processes);}
        }
        sealed class NativeTree : CompleteTree,IDisposable
        {
            delegate bool EnumProc(IntPtr window,IntPtr value);
            [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc callback,IntPtr value);
            [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent,EnumProc callback,IntPtr value);
            [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window,out uint process);
            [DllImport("user32.dll")] static extern int GetDlgCtrlID(IntPtr window);
            [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr window,StringBuilder name,int size);
            [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr SendMessageTimeout(IntPtr window,uint message,IntPtr w,IntPtr l,uint flags,uint timeout,out IntPtr result);
            [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr window,uint objectId,ref Guid iid,[MarshalAs(UnmanagedType.Interface)]out object accessible);
            IntPtr handle;object accessible;
            public NativeTree(int process)
            {
                var trees=new List<IntPtr>();
                EnumWindows(delegate(IntPtr window,IntPtr unused) {
                    uint pid;GetWindowThreadProcessId(window,out pid);if(pid!=process)return true;
                    var kind=new StringBuilder(128);GetClassName(window,kind,kind.Capacity);
                    if(kind.ToString()!="MetaQuotes::MetaTrader::5.00")return true;
                    EnumChildWindows(window,delegate(IntPtr child,IntPtr ignored) {
                        var name=new StringBuilder(128);GetClassName(child,name,name.Capacity);
                        if(GetDlgCtrlID(child)==10064&&name.ToString()=="SysTreeView32")trees.Add(child);return true;
                    },IntPtr.Zero);return true;
                },IntPtr.Zero);
                if(trees.Count!=1)throw new IOException("MT5 Navigator unavailable");handle=trees[0];
                var iid=new Guid("618736e0-3c3d-11cf-810c-00aa00389b71");
                if(AccessibleObjectFromWindow(handle,0xfffffffc,ref iid,out accessible)!=0||accessible==null)throw new IOException("MT5 account names unavailable");
            }
            IntPtr Query(uint message,IntPtr w,IntPtr l)
            {
                IntPtr result;if(SendMessageTimeout(handle,message,w,l,0x0003,250,out result)==IntPtr.Zero)throw new IOException("MT5 Navigator timed out");return result;
            }
            public IntPtr Root(){return Query(0x110a,IntPtr.Zero,IntPtr.Zero);}
            public IntPtr Child(IntPtr item){return Query(0x110a,new IntPtr(4),item);}
            public IntPtr Next(IntPtr item){return Query(0x110a,new IntPtr(1),item);}
            public string Session {get {return handle.ToInt64().ToString();}}
            public bool Complete(IntPtr item) {
                int child=Query(0x112b,item,IntPtr.Zero).ToInt32();if(child<=0)return false;
                int state=Convert.ToInt32(accessible.GetType().InvokeMember("accState",BindingFlags.GetProperty,null,accessible,new object[]{child}));
                // MSAA busy/unavailable and tree partial expansion are explicit
                // loading evidence. The child list must agree with branch semantics.
                if((state&(0x800|0x1))!=0)return false;
                long treeState=Query(0x1127,item,new IntPtr(0x80)).ToInt64(); // TVM_GETITEMSTATE / TVIS_EXPANDPARTIAL
                if((treeState&0x80)!=0)return false;
                bool branch=(state&(0x200|0x400))!=0;
                if(branch&&Child(item)==IntPtr.Zero)return false;
                return true;
            }
            public string Name(IntPtr item)
            {
                int child=Query(0x112b,item,IntPtr.Zero).ToInt32();if(child<=0)throw new IOException("MT5 account identity unavailable");
                return (string)accessible.GetType().InvokeMember("accName",BindingFlags.GetProperty,null,accessible,new object[]{child});
            }
            public void Dispose(){if(accessible!=null&&Marshal.IsComObject(accessible))Marshal.ReleaseComObject(accessible);accessible=null;}
        }
    }

    static class Accounts
    {
        public static string FilePath(string dd) { return Path.Combine(dd, Path.Combine("config", "accounts.dat")); }

        public static string Signature(string dd)
        {
            try
            {
                var fi = new FileInfo(FilePath(dd));
                return fi.Exists ? fi.LastWriteTimeUtc.Ticks + ":" + fi.Length : "";
            }
            catch { return ""; }
        }

        public static string CurrentLogin(string dd)
        {
            try
            {
                var d = CurrentIdentity(dd);
                string v;
                return d.TryGetValue("Login", out v) ? v : "";
            }
            catch { return ""; }
        }

        internal static Dictionary<string,string> CurrentIdentity(string dd)
        {
            string beat = Path.Combine(dd, @"MQL5\Files\AutoGuard-status.ini");
            if (File.Exists(beat) && File.GetLastWriteTimeUtc(beat) > DateTime.UtcNow.AddSeconds(-20)) {
                var live = Ini.Read(beat); string login, server;
                if (live.TryGetValue("Login", out login) && Regex.IsMatch(login, @"^\d{4,12}$") &&
                    live.TryGetValue("Server", out server) && Regex.IsMatch(server, @"^[\p{L}\p{N} ._()\-]{1,100}$")) return live;
            }
            return Ini.Read(Path.Combine(dd, @"config\common.ini"));
        }

        // Returns null when the file could not be read (caller must not change anything then).
        public static List<Acct> Read(string dd, out string note, out List<string> tokens)
        {
            note = "";
            tokens = new List<string>();
            var res = new List<Acct>();
            string f = FilePath(dd);
            if (!File.Exists(f)) { note = "accounts.dat not found"; return res; }
            byte[] b;
            try
            {
                using (var fs = new FileStream(f, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                {
                    b = new byte[fs.Length];
                    int n = 0;
                    while (n < b.Length) { int r = fs.Read(b, n, b.Length - n); if (r <= 0) break; n += r; }
                }
            }
            catch (Exception ex) { note = "cannot read accounts.dat: " + ex.Message; return null; }

            tokens = Utf16(b);
            if (CountLogins(tokens) == 0) tokens = Ascii(b);

            var logins = new List<int>();
            var servers = new List<int>();
            for (int i = 0; i < tokens.Count; i++)
            {
                string t = tokens[i].Trim();
                if (Regex.IsMatch(t, @"^\d{5,10}$")) logins.Add(i);
                else if (t.Length <= 48 && Regex.IsMatch(t, @"^[A-Za-z][A-Za-z0-9_.]*-[A-Za-z0-9_.\-]+$")) servers.Add(i);
            }
            var seen = new Dictionary<string, bool>();
            foreach (int li in logins)
            {
                string login = tokens[li].Trim();
                if (seen.ContainsKey(login)) continue;
                seen[login] = true;
                int best = -1, bd = int.MaxValue;
                foreach (int si in servers)
                {
                    int d = Math.Abs(si - li);
                    if (d < bd) { bd = d; best = si; }
                }
                var a = new Acct();
                a.Login = login;
                if (best >= 0) a.Server = tokens[best].Trim();
                res.Add(a);
            }
            if (res.Count == 0) note = "no account numbers recognised in accounts.dat";
            return res;
        }

        // Saved trade history is archival data, never evidence of current MT5 membership.
        // If the broker file is unreadable, show only the current identity; callers
        // may also add explicit independent AutoGuard registrations.
        public static List<Acct> Fallback(string dd, string trackerDir)
        {
            var res = new List<Acct>();
            try {
                var ini = CurrentIdentity(dd); string login,server;
                if(ini.TryGetValue("Login",out login) && Regex.IsMatch(login.Trim(), @"^\d{4,12}$")) {
                    res.Add(new Acct {Login=login.Trim(),Server=ini.TryGetValue("Server",out server)&&server.Trim().Length>0?server.Trim():"?"});
                }
            } catch { }
            return res;
        }

        static int CountLogins(List<string> toks)
        {
            int n = 0;
            foreach (string t in toks) if (Regex.IsMatch(t.Trim(), @"^\d{5,10}$")) n++;
            return n;
        }

        static List<string> Utf16(byte[] b)
        {
            var r = new List<string>();
            int i = 0;
            while (i + 1 < b.Length)
            {
                if (b[i] >= 0x20 && b[i] < 0x7F && b[i + 1] == 0)
                {
                    var sb = new StringBuilder();
                    int j = i;
                    while (j + 1 < b.Length && b[j] >= 0x20 && b[j] < 0x7F && b[j + 1] == 0) { sb.Append((char)b[j]); j += 2; }
                    if (sb.Length >= 3) r.Add(sb.ToString());
                    i = j;
                }
                else i++;
            }
            return r;
        }

        static List<string> Ascii(byte[] b)
        {
            var r = new List<string>();
            int i = 0;
            while (i < b.Length)
            {
                if (b[i] >= 0x20 && b[i] < 0x7F)
                {
                    var sb = new StringBuilder();
                    int j = i;
                    while (j < b.Length && b[j] >= 0x20 && b[j] < 0x7F) { sb.Append((char)b[j]); j++; }
                    if (sb.Length >= 5) r.Add(sb.ToString());
                    i = j;
                }
                else i++;
            }
            return r;
        }

        public static string Diagnostics(string dd)
        {
            var sb = new StringBuilder();
            string note; List<string> toks;
            string f = FilePath(dd);
            sb.AppendLine("AutoGuard account diagnostics");
            sb.AppendLine("Data folder : " + dd);
            sb.AppendLine("accounts.dat: " + (File.Exists(f) ? new FileInfo(f).Length + " bytes, " + File.GetLastWriteTime(f) : "MISSING"));
            sb.AppendLine("common.ini Login: " + CurrentLogin(dd));
            var list = Read(dd, out note, out toks);
            sb.AppendLine("Parsed accounts: " + (list == null ? "read error" : list.Count.ToString()) + "  " + note);
            if (list != null) foreach (Acct a in list) sb.AppendLine("  " + a.Login + "  @  " + a.Server);
            sb.AppendLine("Text fragments found (first 120):");
            for (int i = 0; i < toks.Count && i < 120; i++) sb.AppendLine("  [" + i + "] " + toks[i]);
            return sb.ToString();
        }
    }

    // ---------------------------------------------------- labels + mirror
    static class Mirror
    {
        static readonly object LabelsLock = new object();
        static Dictionary<string, string> Labels = new Dictionary<string, string>();

        public static void Load()
        {
            var loaded = Ini.Read(Paths.LabelsFile);
            lock (LabelsLock) Labels = loaded;
        }
        static void WriteLabelsLocked()
        {
            Paths.Ensure();
            string temp = Paths.LabelsFile + ".tmp";
            try
            {
                Ini.Write(temp, Labels);
                if (File.Exists(Paths.LabelsFile)) File.Replace(temp, Paths.LabelsFile, null);
                else File.Move(temp, Paths.LabelsFile);
            }
            catch
            {
                try { if (File.Exists(temp)) File.Delete(temp); } catch { }
            }
        }
        public static void SaveLabels() { lock (LabelsLock) WriteLabelsLocked(); }
        public static void SetLabel(string login, string server, string val)
        {
            string key = AccountKey(login, server);
            string clean = Ini.CleanValue(val).Trim();
            lock (LabelsLock)
            {
                if (clean.Length == 0) Labels.Remove(key); else Labels[key] = clean;
                WriteLabelsLocked();
            }
        }

        public static string AccountKey(string login,string server)
        {
            using(var hash=System.Security.Cryptography.SHA256.Create())return BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(server+"\n"+login))).Replace("-","").Substring(0,24).ToLowerInvariant();
        }
        public static string LabelFor(string login,string server)
        {
            string key = AccountKey(login, server);
            string v;
            lock (LabelsLock) return Labels.TryGetValue(key, out v) ? v : "";
        }

        // Compares MT5's accounts with the last known list and drops everything for removed accounts.
        public static List<string> Reconcile(List<Acct> current)
        {
            var removed = new List<string>();
            var known = new List<string>();
            try { if (File.Exists(Paths.KnownFile)) known.AddRange(File.ReadAllLines(Paths.KnownFile)); } catch { }
            var now = new Dictionary<string, bool>();
            foreach (Acct a in current) now[AccountKey(a.Login,a.Server)] = true;

            if (current.Count == 0 && known.Count > 0)
            {
                Log.Write("MT5 reports no accounts - keeping the app's list unchanged (safety rule).");
                return removed;
            }
            lock (LabelsLock)
            {
                foreach (string k in known)
                {
                    string key = k.Trim();
                    if (!Regex.IsMatch(key,"^[a-f0-9]{24}$") || now.ContainsKey(key)) continue;
                    removed.Add(key);
                    Labels.Remove(key);
                }
                if (removed.Count > 0) WriteLabelsLocked();
            }
            var lines = new List<string>();
            foreach (Acct a in current) lines.Add(AccountKey(a.Login,a.Server));
            Paths.Ensure();
            try { File.WriteAllLines(Paths.KnownFile, lines.ToArray()); } catch { }
            return removed;
        }
    }

    // ------------------------------------------------------- trade tracker
    // Runs the Python trade tracker (tracker\tracker.py): finds it, starts it hidden, checks it is alive.
    static class Tracker
    {
        static string ExeDir { get { return Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location); } }
        public static string EmbeddedDir { get { return Path.Combine(Paths.Dir, "tracker"); } }

        public static bool Has(string dir)
        {
            try { return !string.IsNullOrEmpty(dir) && File.Exists(Path.Combine(dir, "tracker.py")); }
            catch { return false; }
        }

        // 1) folder chosen in Settings  2) "tracker" folder next to AutoGuard.exe  3) tracker packed inside the exe
        public static string FindDir(Settings cfg)
        {
            if (Has(cfg.TrackerDir)) return cfg.TrackerDir;
            string beside = Path.Combine(ExeDir, "tracker");
            if (Has(beside)) return beside;
            if (Has(EmbeddedDir)) return EmbeddedDir;
            return null;
        }

        public const int Port = 8765;      // tracker\\config.json "port" default

        public static void SelectTerminal(string terminalPath)
        {
            try {
                var request=(System.Net.HttpWebRequest)System.Net.WebRequest.Create("http://127.0.0.1:"+Port+"/api/terminal");
                request.Method="POST";request.ContentType="application/json";request.Headers["X-AutoGuard"]="1";request.Timeout=3000;
                byte[] body=Encoding.UTF8.GetBytes(new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(new {terminal_path=terminalPath}));
                request.ContentLength=body.Length;using(var stream=request.GetRequestStream())stream.Write(body,0,body.Length);
                using(request.GetResponse()) { }
            } catch(System.Net.WebException ex) {if(ex.Response!=null)ex.Response.Close();Log.Write("Tracker terminal selection pending: "+ex.Message);}
            catch(Exception ex) {Log.Write("Tracker terminal selection pending: "+ex.Message);}
        }

        // Asks the tracker to close the dashboard window (it owns the window lookup). Fire-and-forget.
        public static void CloseDashboard(bool wait)
        {
            Action close = delegate
            {
                try
                {
                    var rq = (System.Net.HttpWebRequest)System.Net.WebRequest.Create("http://127.0.0.1:" + Port + "/api/closewin");
                    rq.Headers["X-AutoGuard"] = "1";
                    rq.Timeout = 2500;
                    using (rq.GetResponse()) { }
                }
                catch (System.Net.WebException ex) { if (ex.Response != null) ex.Response.Close(); Log.Write("Dashboard close failed: " + ex.Message); }
                catch (Exception ex) { Log.Write("Dashboard close failed: " + ex.Message); }
            };
            if (wait) close();
            else System.Threading.ThreadPool.QueueUserWorkItem(delegate { close(); });
        }

        // Unpacks the tracker that build.bat packed into the exe. Never overwrites config.json or the data folder.
        // Returns a log line, or null when there is nothing to do.
        public static string ExtractEmbedded()
        {
            try
            {
                Assembly asm = Assembly.GetExecutingAssembly();
                string stampFile = Path.Combine(EmbeddedDir, ".embedded");
                string stamp = asm.ManifestModule.ModuleVersionId.ToString();
                using (Stream s = asm.GetManifestResourceStream("tracker.zip"))
                {
                    if (s == null) return null;
                    if (File.Exists(stampFile) && File.ReadAllText(stampFile).Trim() == stamp && Has(EmbeddedDir)) return null;
                    Directory.CreateDirectory(EmbeddedDir);
                    string root = Path.GetFullPath(EmbeddedDir).TrimEnd('\\', '/') + Path.DirectorySeparatorChar;
                    int n = 0;
                    using (var za = new ZipArchive(s, ZipArchiveMode.Read))
                    {
                        foreach (ZipArchiveEntry e in za.Entries)
                        {
                            string rel = e.FullName.Replace('\\', '/');
                            if (rel.EndsWith("/") || rel.Length == 0) continue;
                            string dest = Path.GetFullPath(Path.Combine(EmbeddedDir, rel.Replace('/', Path.DirectorySeparatorChar)));
                            if (!dest.StartsWith(root, StringComparison.OrdinalIgnoreCase)) continue;   // zip-slip guard
                            string low = rel.ToLowerInvariant();
                            bool userFile = low == "config.json" || low.StartsWith("data/");
                            if (userFile && File.Exists(dest)) continue;
                            Directory.CreateDirectory(Path.GetDirectoryName(dest));
                            e.ExtractToFile(dest, true);
                            n++;
                        }
                    }
                    File.WriteAllText(stampFile, stamp);
                    return "Tracker unpacked from AutoGuard.exe (" + n + " files): " + EmbeddedDir;
                }
            }
            catch (Exception ex) { return "Could not unpack the built-in tracker: " + ex.Message; }
        }

        // Starts tracker.py hidden. Returns null on success, otherwise a short error.
        public static string Launch(string dir, bool open, string terminalPath)
        {
            bool alreadyRunning = false;
            try
            {
                var request = (System.Net.HttpWebRequest)System.Net.WebRequest.Create("http://127.0.0.1:" + Port + "/api/state");
                request.Timeout = 1500;
                using (request.GetResponse()) { }
                alreadyRunning = true;
            }
            catch (System.Net.WebException ex) { if (ex.Response != null) ex.Response.Close(); }
            catch { }
            if (alreadyRunning)
            {
                if (!string.IsNullOrEmpty(terminalPath)) SelectTerminal(terminalPath);
                if (open)
                {
                    try
                    {
                        var openRequest = (System.Net.HttpWebRequest)System.Net.WebRequest.Create("http://127.0.0.1:" + Port + "/api/open");
                        openRequest.Headers["X-AutoGuard"] = "1";
                        openRequest.Timeout = 3000;
                        using (openRequest.GetResponse()) { }
                    }
                    catch (System.Net.WebException ex)
                    {
                        if (ex.Response != null) ex.Response.Close();
                        Log.Write("Tracker dashboard open failed: " + ex.Message);
                    }
                    catch (Exception ex) { Log.Write("Tracker dashboard open failed: " + ex.Message); }
                }
                return null;
            }
            string script = "\"" + Path.Combine(dir, "tracker.py") + "\"";
            string args = script + (open ? " --open" : "");
            string[][] tries = { new string[] { "pyw", "-3 " + args }, new string[] { "pythonw", args } };
            string last = "";
            foreach (string[] t in tries)
            {
                try
                {
                    var psi = new ProcessStartInfo(t[0], t[1]);
                    psi.WorkingDirectory = dir;
                    psi.UseShellExecute = false;
                    psi.CreateNoWindow = true;
                    psi.EnvironmentVariables["AUTOGUARD_TERMINAL_PATH"] = terminalPath ?? "";
                    if (!open) psi.EnvironmentVariables["AG_QUIET"] = "1";   // same quiet mode the old .bat kit used
                    using (Process.Start(psi)) { }
                    return null;
                }
                catch (Exception ex) { last = ex.Message; }
            }
            return "Python not found (" + last + ")";
        }

        static List<string> TrackerScriptPaths()
        {
            var paths = new List<string>();
            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            Action<string> addDir = delegate (string d)
            {
                if (string.IsNullOrEmpty(d)) return;
                try
                {
                    string full = Path.GetFullPath(Path.Combine(d, "tracker.py"));
                    if (seen.Add(full)) paths.Add(full);
                }
                catch { }
            };
            try
            {
                var ini = Ini.Read(Paths.SettingsFile);
                string configured;
                if (ini.TryGetValue("TrackerDir", out configured)) addDir(configured);
            }
            catch { }
            try { addDir(Path.Combine(ExeDir, "tracker")); } catch { }
            addDir(EmbeddedDir);
            return paths;
        }

        static bool CommandLineMatchesScript(string commandLine, string scriptPath)
        {
            if (string.IsNullOrEmpty(commandLine) || string.IsNullOrEmpty(scriptPath)) return false;
            string normalized = commandLine.Replace('/', '\\');
            int idx = 0;
            while ((idx = normalized.IndexOf(scriptPath, idx, StringComparison.OrdinalIgnoreCase)) >= 0)
            {
                bool startOk = idx == 0 || normalized[idx - 1] == '"' || char.IsWhiteSpace(normalized[idx - 1]);
                int end = idx + scriptPath.Length;
                bool endOk = end == normalized.Length || normalized[end] == '"' || char.IsWhiteSpace(normalized[end]);
                if (startOk && endOk) return true;
                idx += scriptPath.Length;
            }
            return false;
        }

        // Process ids of running AutoGuard tracker.py processes; null when Windows would not tell us.
        public static List<int> Running()
        {
            try
            {
                var res = new List<int>();
                List<string> scripts = TrackerScriptPaths();
                if (scripts.Count == 0) return res;
                using (var q = new ManagementObjectSearcher(
                    "SELECT ProcessId, CommandLine FROM Win32_Process WHERE Name='pythonw.exe' OR Name='python.exe' OR Name='pyw.exe' OR Name='py.exe'"))
                using (ManagementObjectCollection coll = q.Get())
                {
                    foreach (ManagementObject mo in coll)
                    {
                        try
                        {
                            string cl = mo["CommandLine"] as string;
                            if (cl == null) continue;
                            foreach (string script in scripts)
                            {
                                if (CommandLineMatchesScript(cl, script))
                                {
                                    res.Add(Convert.ToInt32(mo["ProcessId"]));
                                    break;
                                }
                            }
                        }
                        finally { mo.Dispose(); }
                    }
                }
                return res;
            }
            catch { return null; }
        }

        public static int StopAll()
        {
            int n = 0;
            List<int> ids = Running();
            if (ids == null) return 0;
            foreach (int id in ids)
            {
                try
                {
                    using (Process p = Process.GetProcessById(id))
                    {
                        p.Kill();
                        n++;
                    }
                }
                catch { }
            }
            return n;
        }

        // Runs "py -3 <args>" (or "python <args>"), hidden. Returns false if Python could not be started.
        static bool RunPy(string args, int timeoutMs, out int code, out string output)
        {
            code = -1; output = "";
            string[][] tries = { new string[] { "py", "-3 " + args }, new string[] { "python", args } };
            foreach (string[] t in tries)
            {
                try
                {
                    var psi = new ProcessStartInfo(t[0], t[1]);
                    psi.UseShellExecute = false;
                    psi.CreateNoWindow = true;
                    psi.RedirectStandardOutput = true;
                    using (Process p = Process.Start(psi))
                    {
                        var captured = new StringBuilder();
                        p.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e)
                        {
                            if (e.Data != null) lock (captured) captured.AppendLine(e.Data);
                        };
                        p.BeginOutputReadLine();
                        if (!p.WaitForExit(timeoutMs))
                        {
                            try { p.Kill(); p.WaitForExit(2000); } catch { }
                            lock (captured) output = captured.ToString();
                            return true;
                        }
                        p.WaitForExit(); // Drain asynchronous output after the process exits.
                        lock (captured) output = captured.ToString();
                        code = p.ExitCode;
                        return true;
                    }
                }
                catch { }
            }
            return false;
        }

        public static string PythonVersion()
        {
            int code; string o;
            if (RunPy("--version", 15000, out code, out o) && code == 0) return o.Trim();
            return null;
        }

        public static bool PackageOk()
        {
            int code; string o;
            return RunPy("-c \"import MetaTrader5\"", 20000, out code, out o) && code == 0;
        }

        public static bool InstallPackage()
        {
            int code; string o;
            return RunPy("-m pip install --upgrade MetaTrader5", 300000, out code, out o) && code == 0;
        }
    }

    // ------------------------------------------------------- uptime history
    // Records when MT5 (and so the AutoGuard EA) was running; feeds the dashboard charts.
    static class Uptime
    {
        public static List<DateTime[]> Sessions = new List<DateTime[]>();
        public static DateTime Since = DateTime.Now;
        static readonly object UL = new object();
        static DateTime[] cur;
        static int n;
        static string FileP { get { return Path.Combine(Paths.Dir, "sessions.csv"); } }

        public static void Load(string sinceTicks)
        {
            long t;
            if (long.TryParse(sinceTicks, out t) && t > 0) Since = new DateTime(t);
            try
            {
                if (!File.Exists(FileP)) return;
                foreach (string l in File.ReadAllLines(FileP))
                {
                    string[] p = l.Split(new char[] { ',' });
                    long a, b;
                    if (p.Length == 2 && long.TryParse(p[0], out a) && long.TryParse(p[1], out b) && new DateTime(b) > DateTime.Now.AddDays(-8))
                        Sessions.Add(new DateTime[] { new DateTime(a), new DateTime(b) });
                }
            }
            catch { }
        }

        public static void Update(bool running, DateTime? procStart)
        {
            DateTime now = DateTime.Now;
            if (running)
            {
                if (cur == null)
                {
                    cur = new DateTime[] { procStart.HasValue ? procStart.Value : now, now };
                    lock (UL) Sessions.Add(cur);
                }
                cur[1] = now;
            }
            else if (cur != null) { cur[1] = now; cur = null; Save(); }
            if (++n % 40 == 0) Save();
        }

        public static void Save()
        {
            Paths.Ensure();
            try
            {
                var sb = new StringBuilder();
                lock (UL) foreach (DateTime[] s in Sessions)
                    if (s[1] > DateTime.Now.AddDays(-8)) sb.AppendLine(s[0].Ticks + "," + s[1].Ticks);
                File.WriteAllText(FileP, sb.ToString());
            }
            catch { }
        }

        static List<DateTime[]> Merged()
        {
            List<DateTime[]> l;
            lock (UL) l = new List<DateTime[]>(Sessions);
            l.Sort(delegate (DateTime[] x, DateTime[] y) { return x[0].CompareTo(y[0]); });
            var r = new List<DateTime[]>();
            foreach (DateTime[] s in l)
            {
                if (r.Count > 0 && s[0] <= r[r.Count - 1][1]) { if (s[1] > r[r.Count - 1][1]) r[r.Count - 1][1] = s[1]; }
                else r.Add(new DateTime[] { s[0], s[1] });
            }
            return r;
        }

        // Share (0..1) of [a,b] during which MT5 was running; -1 when there is no tracked time in the span.
        public static double Percent(DateTime a, DateTime b)
        {
            if (a < Since) a = Since;
            if (b > DateTime.Now) b = DateTime.Now;
            double tot = (b - a).TotalSeconds;
            if (tot <= 1) return -1;
            double cov = 0;
            foreach (DateTime[] m in Merged())
            {
                DateTime s = m[0] > a ? m[0] : a;
                DateTime e = m[1] < b ? m[1] : b;
                if (e > s) cov += (e - s).TotalSeconds;
            }
            return Math.Min(1.0, cov / tot);
        }
    }
}

