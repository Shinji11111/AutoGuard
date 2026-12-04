// AutoGuard local API: lets the dashboard page (served by the tracker) show and control the launcher.
// Listens on 127.0.0.1 only, accepts only the dashboard's own origin, and needs a custom header for every action.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace AutoGuard
{
    static class Api
    {
        public const int Port = 8766;
        static TcpListener srv;
        static TrayApp app;
        static volatile bool stop;
        static readonly object clientsLock = new object();
        static readonly HashSet<TcpClient> activeClients = new HashSet<TcpClient>();
        const int KeepAliveIdleMs = 15000;
        const int MaxKeepAliveBody = 65536;
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool SetHandleInformation(IntPtr handle, uint mask, uint flags);

        internal static void PreventInheritance(Socket socket)
        {
            // MT5 and Python must not retain our listening socket after the tray app exits.
            if (!SetHandleInformation(socket.Handle, 1, 0))
                throw new IOException("Could not prevent dashboard socket inheritance.");
        }

        public static void Start(TrayApp a)
        {
            app = a;
            stop = false;
            try
            {
                srv = new TcpListener(IPAddress.Loopback, Port);
                srv.Start();
                PreventInheritance(srv.Server);
                var t = new Thread(Loop);
                t.IsBackground = true;
                t.Start();
                Log.Write("Dashboard link ready on 127.0.0.1:" + Port);
            }
            catch (Exception ex)
            {
                try { if (srv != null) srv.Stop(); } catch { }
                Log.Write("Dashboard link could not start (port " + Port + "): " + ex.Message);
            }
        }

        public static void Stop()
        {
            stop = true;
            try { if (srv != null) srv.Stop(); } catch { }
            List<TcpClient> open;
            lock (clientsLock)
            {
                open = new List<TcpClient>(activeClients);
                activeClients.Clear();
            }
            foreach (TcpClient client in open)
            {
                try { client.Close(); } catch { }
            }
        }

        static void Loop()
        {
            while (!stop)
            {
                TcpClient c = null;
                try
                {
                    c = srv.AcceptTcpClient();
                    PreventInheritance(c.Client);
                    lock (clientsLock)
                    {
                        if (stop) { try { c.Close(); } catch { } return; }
                        activeClients.Add(c);
                    }
                    ThreadPool.QueueUserWorkItem(delegate { Handle(c); });
                }
                catch
                {
                    if (c != null)
                    {
                        lock (clientsLock) activeClients.Remove(c);
                        try { c.Close(); } catch { }
                    }
                    if (stop) return;
                    Thread.Sleep(200);
                }
            }
        }

        static bool WaitReadable(Socket socket, int timeoutMs)
        {
            int remaining = timeoutMs;
            while (!stop && remaining > 0)
            {
                int slice = Math.Min(250, remaining);
                if (socket.Poll(slice * 1000, SelectMode.SelectRead)) return true;
                remaining -= slice;
            }
            return false;
        }

        static bool HasToken(string headerValue, string token)
        {
            if (string.IsNullOrEmpty(headerValue)) return false;
            foreach (string part in headerValue.Split(','))
                if (string.Equals(part.Trim(), token, StringComparison.OrdinalIgnoreCase)) return true;
            return false;
        }

        static int ReadHeaders(TcpClient c, NetworkStream ns, byte[] buf, ref int len, bool firstRequest)
        {
            int end = len > 0 ? Encoding.ASCII.GetString(buf, 0, len).IndexOf("\r\n\r\n", StringComparison.Ordinal) : -1;
            while (len < buf.Length && end < 0)
            {
                int waitMs = (len == 0 && !firstRequest) ? KeepAliveIdleMs : 4000;
                if (!WaitReadable(c.Client, waitMs)) return -1;
                int r = ns.Read(buf, len, buf.Length - len);
                if (r <= 0) return -1;
                len += r;
                end = Encoding.ASCII.GetString(buf, 0, len).IndexOf("\r\n\r\n", StringComparison.Ordinal);
            }
            return end;
        }

        static bool DrainBody(TcpClient c, NetworkStream ns, byte[] buf, ref int len, int bodyStart, long contentLength, bool keepAlive)
        {
            int remainingInBuf = len - bodyStart;
            if (remainingInBuf > 0) Buffer.BlockCopy(buf, bodyStart, buf, 0, remainingInBuf);
            len = remainingInBuf;
            if (!keepAlive) { len = 0; return false; }
            if (contentLength <= 0) return true;
            long toConsume = contentLength;
            if (len > 0)
            {
                int take = (int)Math.Min(toConsume, len);
                len -= take;
                if (len > 0) Buffer.BlockCopy(buf, take, buf, 0, len);
                toConsume -= take;
            }
            byte[] discard = toConsume > 0 ? new byte[Math.Min(4096, (int)toConsume)] : null;
            while (toConsume > 0)
            {
                if (!WaitReadable(c.Client, 4000)) return false;
                int r = ns.Read(discard, 0, (int)Math.Min(discard.Length, toConsume));
                if (r <= 0) return false;
                toConsume -= r;
            }
            return true;
        }

        // ------------------------------------------------------------ http
        internal static void Handle(TcpClient c)
        {
            try
            {
                c.ReceiveTimeout = 4000; c.SendTimeout = 4000;
                using (NetworkStream ns = c.GetStream())
                {
                    var buf = new byte[16384];
                    int len = 0;
                    bool firstRequest = true;
                    while (!stop)
                    {
                        int end = ReadHeaders(c, ns, buf, ref len, firstRequest);
                        if (end < 0) return;
                        firstRequest = false;
                        string[] lines = Encoding.ASCII.GetString(buf, 0, end).Split(new string[] { "\r\n" }, StringSplitOptions.None);
                        string[] rl = lines[0].Split(new char[] { ' ' });
                        if (rl.Length < 2) return;
                        string method = rl[0].ToUpperInvariant(), target = rl[1];
                        string proto = rl.Length >= 3 ? rl[2].ToUpperInvariant() : "HTTP/1.0";
                        var h = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
                        for (int i = 1; i < lines.Length; i++)
                        {
                            int k = lines[i].IndexOf(':');
                            if (k > 0) h[lines[i].Substring(0, k).Trim()] = lines[i].Substring(k + 1).Trim();
                        }
                        string conn, te, clStr;
                        h.TryGetValue("Connection", out conn);
                        bool hasTe = h.TryGetValue("Transfer-Encoding", out te) && !string.IsNullOrEmpty(te);
                        bool hasCl = h.TryGetValue("Content-Length", out clStr) && !string.IsNullOrEmpty(clStr);
                        long contentLength = 0;
                        if (hasCl && (!long.TryParse(clStr.Trim(), NumberStyles.None, CultureInfo.InvariantCulture, out contentLength) || contentLength < 0))
                        {
                            Send(ns, 400, "text/plain", "bad request", null, false);
                            return;
                        }
                        bool wantsKeepAlive = proto == "HTTP/1.1" ? !HasToken(conn, "close") : HasToken(conn, "keep-alive");
                        bool keepAlive = DrainBody(c, ns, buf, ref len, end + 4, contentLength,
                            wantsKeepAlive && !hasTe && contentLength <= MaxKeepAliveBody);

                        if (!Dispatch(ns, method, target, h, keepAlive)) return;
                    }
                }
            }
            catch (IOException) { }
            catch (SocketException) { }
            catch (ObjectDisposedException) { }
            catch (Exception ex) { Log.Write("Dashboard link error: " + ex.Message); }
            finally
            {
                lock (clientsLock) activeClients.Remove(c);
                try { c.Close(); } catch (Exception) { }
            }
        }

        static bool Dispatch(NetworkStream ns, string method, string target, Dictionary<string, string> h, bool keepAlive)
        {
            string host, origin;
            h.TryGetValue("Host", out host); h.TryGetValue("Origin", out origin);
            bool hostOk = host == "127.0.0.1:" + Port || host == "localhost:" + Port;
            bool originOk = origin != null && (origin == "http://127.0.0.1:" + Tracker.Port || origin == "http://localhost:" + Tracker.Port);

            string path = target, query = "";
            int q = target.IndexOf('?');
            if (q >= 0) { path = target.Substring(0, q); query = target.Substring(q + 1); }

            if (!hostOk || (origin != null && !originOk)) { Send(ns, 403, "text/plain", "forbidden", null, false); return false; }
            string cors = originOk ? origin : null;

            if (method == "OPTIONS") { Send(ns, 204, "text/plain", "", cors, keepAlive); return keepAlive; }

            string body; int code = 200;
            if (method == "GET" && path == "/ag/status") body = Status();
            else if (method == "GET" && path == "/ag/diag") body = Diag();
            else if (method == "POST" && path == "/ag/closed")
            {
                if (!originOk) { Send(ns, 403, "text/plain", "forbidden", null, false); return false; }
                app.DashboardClosed();
                body = "{\"ok\":true}";
            }
            else if (method == "POST" && path == "/ag/do")
            {
                string x;
                if (!h.TryGetValue("X-AutoGuard", out x) || x != "1") { Send(ns, 403, "text/plain", "forbidden", cors, false); return false; }
                body = Act(ParseQuery(query), out code);
            }
            else { Send(ns, 404, "text/plain", "not found", cors, keepAlive); return keepAlive; }
            Send(ns, code, "application/json; charset=utf-8", body, cors, keepAlive);
            return keepAlive;
        }

        static void Send(NetworkStream ns, int code, string type, string body, string cors, bool keepAlive)
        {
            byte[] b = Encoding.UTF8.GetBytes(body ?? "");
            string status = code == 200 ? "200 OK" : code == 204 ? "204 No Content" : code == 400 ? "400 Bad Request" : code == 403 ? "403 Forbidden" : "404 Not Found";
            var sb = new StringBuilder();
            sb.Append("HTTP/1.1 " + status + "\r\nContent-Type: " + type + "\r\nContent-Length: " + b.Length +
                      "\r\nConnection: " + (keepAlive ? "keep-alive\r\nKeep-Alive: timeout=15" : "close") +
                      "\r\nCache-Control: no-store\r\n");
            if (cors != null)
                sb.Append("Access-Control-Allow-Origin: " + cors + "\r\nVary: Origin\r\nAccess-Control-Allow-Methods: GET, POST, OPTIONS\r\n" +
                          "Access-Control-Allow-Headers: X-AutoGuard, Content-Type\r\nAccess-Control-Allow-Private-Network: true\r\nAccess-Control-Max-Age: 600\r\n");
            sb.Append("\r\n");
            byte[] hd = Encoding.ASCII.GetBytes(sb.ToString());
            ns.Write(hd, 0, hd.Length);
            if (b.Length > 0) ns.Write(b, 0, b.Length);
            ns.Flush();
        }

        static Dictionary<string, string> ParseQuery(string q)
        {
            var d = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (string part in q.Split(new char[] { '&' }))
            {
                if (part.Length == 0) continue;
                int i = part.IndexOf('=');
                string k = i < 0 ? part : part.Substring(0, i), v = i < 0 ? "" : part.Substring(i + 1);
                try { d[Uri.UnescapeDataString(k.Replace('+', ' '))] = Uri.UnescapeDataString(v.Replace('+', ' ')); } catch { }
            }
            return d;
        }

        // ------------------------------------------------------------ json
        static string Q(string s)
        {
            if (s == null) return "\"\"";
            var sb = new StringBuilder("\"");
            foreach (char c in s)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (c < 0x20) sb.Append("\\u" + ((int)c).ToString("x4")); else sb.Append(c);
                        break;
                }
            }
            return sb.Append('"').ToString();
        }

        static string B(bool v) { return v ? "true" : "false"; }
        static string N(double v) { return v.ToString("0.###", CultureInfo.InvariantCulture); }

        static string Fmt(TimeSpan t)
        {
            if (t.TotalHours >= 1) return (int)t.TotalHours + "h " + t.Minutes + "m";
            return t.Minutes + "m " + t.Seconds + "s";
        }

        // Same texts and rules the old launcher window showed on its Dashboard page.
        static string Status()
        {
            app.LastBeat = DateTime.Now;
            Settings c = app.SnapshotCfg();
            bool run = app.IsRunning;
            string title, sub, prot; bool warn;
            if (run)
            {
                title = "MetaTrader 5 is running";
                sub = (app.Mt5Start.HasValue ? "Up " + Fmt(DateTime.Now - app.Mt5Start.Value) + "   \u2022   " : "") + c.Mt5Path;
                prot = Protection.Status(c, run, app.Mt5Start, out warn);
            }
            else
            {
                title = "MetaTrader 5 is not running";
                sub = File.Exists(c.Mt5Path ?? "") ? c.Mt5Path : "MT5 program not found - set the path in Settings.";
                prot = "Automatic protection is stopped because MT5 is closed. Existing broker SL/TP remain in place.";
                warn = true;
            }
            bool op = c.OpenWindowWithMt5 || c.CloseWithMt5;
            string link = (op ? "Open" : "") + (c.CloseMt5WithApp ? (op ? " + " : "") + "Close" : "");
            if (link.Length == 0) link = "Off";

            var sb = new StringBuilder("{");
            sb.Append("\"run\":" + B(run) + ",\"title\":" + Q(title) + ",\"sub\":" + Q(sub) + ",\"prot\":" + Q(prot) + ",\"warn\":" + B(warn));
            sb.Append(",\"link\":" + Q(link) + ",\"lastCheck\":" + Q(app.LastCheck == DateTime.MinValue ? "-" : app.LastCheck.ToString("HH:mm:ss")));
            sb.Append(",\"tracker\":" + Q(app.TrackerState) + ",\"trackerOk\":" + B(app.TrackerOk));

            sb.Append(",\"accounts\":[");
            List<Acct> accts = app.Accts;
            for (int i = 0; i < accts.Count; i++)
            {
                if (i > 0) sb.Append(',');
                sb.Append("{\"login\":" + Q(accts[i].Login) + ",\"server\":" + Q(accts[i].Server) + ",\"label\":" + Q(Mirror.LabelFor(accts[i].Login,accts[i].Server)) + ",\"active\":" + B(accts[i].Login == app.CurrentLogin && accts[i].Server == app.CurrentServer) + "}");
            }
            sb.Append("]");

            sb.Append(",\"copyAccounts\":[");
            var peers=MultiAccount.Snapshot();
            for(int i=0;i<peers.Count;i++) { var peer=peers[i]; string status=MultiAccount.Status(peer); if(i>0) sb.Append(','); sb.Append("{\"id\":"+Q(peer.Id)+",\"login\":"+Q(peer.Login)+",\"server\":"+Q(peer.Server)+",\"enabled\":"+B(peer.Enabled)+",\"requested\":"+B(peer.Enabled)+",\"active\":"+B(MultiAccount.CopyActive(peer,status))+",\"copyState\":"+Q(MultiAccount.CopyState(peer,status))+",\"pending\":"+B(peer.Pending||peer.Connecting)+",\"status\":"+Q(status)+"}"); }
            sb.Append("]");

            sb.Append(",\"copyOutcomes\":"+Q(MultiAccount.GroupOutcomes()));

            DateTime now = DateTime.Now, start = now.AddHours(-24);
            sb.Append(",\"strip\":[");
            for (int i = 0; i < 96; i++)
            {
                if (i > 0) sb.Append(',');
                sb.Append(N(Uptime.Percent(start.AddMinutes(i * 15), start.AddMinutes(i * 15 + 15))));
            }
            sb.Append("],\"stripLabels\":[");
            for (int k = 0; k <= 4; k++) { if (k > 0) sb.Append(','); sb.Append(Q(start.AddHours(k * 6).ToString("HH:mm"))); }
            sb.Append("],\"days\":[");
            for (int d = 0; d < 7; d++)
            {
                DateTime ds = now.Date.AddDays(d - 6);
                if (d > 0) sb.Append(',');
                sb.Append("{\"label\":" + Q(d == 6 ? "Today" : ds.ToString("ddd", CultureInfo.InvariantCulture)) + ",\"p\":" + N(Uptime.Percent(ds, ds.AddDays(1))) + "}");
            }
            sb.Append("],\"cover24\":" + N(Uptime.Percent(now.AddHours(-24), now)) + ",\"cover7\":" + N(Uptime.Percent(now.AddDays(-7), now)));

            sb.Append(",\"buildId\":" + Q(Protection.BuildId) + ",\"updateRepo\":" + Q(Updater.DefaultRepo));
            UpdateSnapshot upd = Updater.Current;
            sb.Append(",\"update\":{\"state\":" + Q(upd.State) + ",\"current\":" + Q(upd.CurrentVersion) +
                ",\"available\":" + Q(upd.AvailableVersion) + ",\"message\":" + Q(upd.Message) +
                ",\"notes\":" + Q(upd.ReleaseNotes) + ",\"url\":" + Q(upd.ReleaseUrl) +
                ",\"checkedAt\":" + Q(upd.CheckedAt) + ",\"ready\":" + B(upd.Ready) + "}");
            sb.Append(",\"settings\":{");
            bool first = true;
            foreach (FieldInfo f in typeof(Settings).GetFields())
            {
                if (f.Name == "TrackingSince") continue;
                if (!first) sb.Append(',');
                first = false;
                object v = f.GetValue(c);
                sb.Append(Q(f.Name) + ":" + (v is bool ? B((bool)v) : Q((string)v)));
            }
            sb.Append("},\"log\":[");
            List<string> log = Log.Snapshot(200);
            for (int i = 0; i < log.Count; i++) { if (i > 0) sb.Append(','); sb.Append(Q(log[i])); }
            sb.Append("]}");
            return sb.ToString();
        }

        static string Diag()
        {
            string dd = Mt5.DataDir(app.Cfg.Mt5Path);
            return "{\"text\":" + Q(dd == null ? "MT5 data folder not found." : Accounts.Diagnostics(dd)) + "}";
        }

        // ------------------------------------------------------------ actions
        static string Act(Dictionary<string, string> p, out int code)
        {
            code = 200;
            string a;
            p.TryGetValue("a", out a);
            switch (a)
            {
                case "copy-add": app.Post(delegate { MultiAccount.AddDialog(app); }); return "{\"ok\":true}";
                case "copy-toggle":
                case "copy-open":
                case "copy-reconnect":
                    try {
                        string id,value; p.TryGetValue("id",out id); p.TryGetValue("value",out value);
                        string message = a=="copy-toggle" ? MultiAccount.Toggle(id,value=="1",app.Cfg)
                            : a=="copy-reconnect" ? MultiAccount.Reconnect(id,app.Cfg)
                            : MultiAccount.Open(id,app.Cfg);
                        return string.IsNullOrEmpty(message) ? "{\"ok\":true}" : "{\"ok\":true,\"message\":"+Q(message)+"}";
                    } catch(Exception ex) { code=400; return "{\"ok\":false,\"error\":"+Q(ex.Message)+"}"; }
                case "start": app.Post(delegate { app.StartMt5(); }); return "{\"ok\":true}";
                case "focus-chart":
                    {
                        string symbol, timeframe, message;
                        p.TryGetValue("symbol", out symbol); p.TryGetValue("timeframe", out timeframe);
                        if (app.FocusChart(symbol, timeframe, out message))
                            return "{\"ok\":true,\"message\":" + Q(message) + "}";
                        code = 400;
                        return "{\"ok\":false,\"error\":" + Q(message) + "}";
                    }
                case "stop": app.Post(delegate { app.StopMt5(true, null); }); return "{\"ok\":true}";
                case "restart": app.Post(delegate { app.RestartMt5(); }); return "{\"ok\":true}";
                case "tracker": app.RestartTracker(); return "{\"ok\":true}";
                case "rescan": app.Post(delegate { app.CheckAccounts(true); }); return "{\"ok\":true}";
                case "update-check": app.CheckForUpdates(true); return "{\"ok\":true}";
                case "update-install":
                    {
                        string err = "";
                        bool ok = false;
                        try
                        {
                            app.Post(delegate
                            {
                                string dummy;
                                app.InstallUpdate(out dummy);
                            });
                            ok = Updater.Current.Ready;
                            if (!ok) err = "No verified update is staged for installation.";
                        }
                        catch (Exception ex) { err = ex.Message; }
                        if (ok) return "{\"ok\":true,\"message\":\"Installing update and restarting AutoGuard...\"}";
                        code = 400;
                        return "{\"ok\":false,\"error\":" + Q(err) + "}";
                    }
                case "selftest": return "{\"text\":" + Q(app.SelfTestReport()) + "}";
                case "detect":
                    { string f = Mt5.Detect(); return "{\"path\":" + Q(f ?? "") + "}"; }
                case "pip":
                    ThreadPool.QueueUserWorkItem(delegate
                    {
                        Log.Write("Installing the MetaTrader5 Python package...");
                        bool ok = Tracker.InstallPackage();
                        Log.Write(ok ? "MetaTrader5 package installed / up to date." : "Could not install the MetaTrader5 package (needs Python 3.10-3.13, 64-bit, and internet).");
                    });
                    return "{\"ok\":true}";
                case "label":
                    {
                        string login, server, val;
                        p.TryGetValue("login", out login);p.TryGetValue("server",out server); p.TryGetValue("value", out val);
                        if (string.IsNullOrEmpty(login)||string.IsNullOrEmpty(server)) { code = 400; return "{\"ok\":false}"; }
                        val = Ini.CleanValue(val).Trim();
                        Mirror.SetLabel(login, server, val);
                        return "{\"ok\":true}";
                    }
                case "save":
                    {
                        var updates = new List<KeyValuePair<FieldInfo, object>>();
                        foreach (FieldInfo f in typeof(Settings).GetFields())
                        {
                            string v;
                            if (f.Name == "TrackingSince" || !p.TryGetValue(f.Name, out v)) continue;
                            if (f.FieldType == typeof(bool))
                            {
                                updates.Add(new KeyValuePair<FieldInfo, object>(f, v == "1"));
                            }
                            else
                            {
                                v = Ini.CleanValue(v).Trim();
                                if (f.Name == "Expert" && v.Length == 0) v = "AutoGuard";
                                if (f.Name == "Symbol" && v.Length == 0) v = "EURUSD";
                                if (f.Name == "Period" && Array.IndexOf(new string[] { "M1", "M5", "M15", "M30", "H1", "H4", "D1" }, v) < 0) v = "M1";
                                updates.Add(new KeyValuePair<FieldInfo, object>(f, v));
                            }
                        }
                        app.Post(delegate
                        {
                            lock (app.CfgLock)
                            {
                                foreach (var kv in updates) kv.Key.SetValue(app.Cfg, kv.Value);
                            }
                            app.SaveSettings();
                        });
                        return "{\"ok\":true}";
                    }
            }
            code = 400;
            return "{\"ok\":false,\"error\":\"unknown action\"}";
        }
    }
}
