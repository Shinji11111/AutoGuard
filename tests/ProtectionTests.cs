using System;
using System.IO;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using AutoGuard;

class ProtectionTests
{
    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool GetHandleInformation(IntPtr handle, out uint flags);
    static void Check(bool condition, string name)
    {
        if (!condition) throw new Exception(name);
        Console.WriteLine("PASS " + name);
    }
    static void Main()
    {
        using (var socket = new Socket(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp))
        {
            Api.PreventInheritance(socket);
            uint flags;
            Check(GetHandleInformation(socket.Handle, out flags) && (flags & 1) == 0, "dashboard socket cannot be inherited by MT5");
        }
        string dir = Path.Combine(Path.GetTempPath(), "autoguard-protection-tests-" + Guid.NewGuid());
        Directory.CreateDirectory(Path.Combine(dir, "MQL5", "Files"));
        Directory.CreateDirectory(Path.Combine(dir, "config"));
        var cfg = new Settings(); cfg.Mt5Path = Path.Combine(dir, "terminal64.exe");
        File.WriteAllText(cfg.Mt5Path, "test");
        bool warn;
        Check(Protection.Status(cfg, true, null, out warn).Contains("missing") && warn, "missing EA cannot report active");
        Check(Protection.Install(cfg).Contains("Installed"), "bundled EA is installed");
        Check(Protection.Install(cfg) == null, "same EA is left unchanged");
        Check(Protection.Status(cfg, true, null, out warn).Contains("not confirmed") && warn, "startup does not imply protection");
        string beat = Path.Combine(dir, "MQL5", "Files", "AutoGuard-status.ini");
        File.WriteAllText(Path.Combine(dir,"config","common.ini"),"Login=123\nServer=Demo\n");
        string contract="Login=123\nServer=Demo\nProtocol="+Protection.Protocol+"\nRules="+Protection.Rules+"\nSession=fixture\nConnected=1\nPermissions=1\nDataPath="+dir+"\nCoverage=all symbols; mobile excluded\n";
        File.WriteAllText(beat, contract+"State=active\nMessage=EA running\n");
        Check(Protection.Status(cfg, true, null, out warn).Contains("EA running") && !warn, "fresh active heartbeat");
        File.WriteAllText(beat,contract.Replace("Login=123","Login=456")+"State=active\nMessage=EA running\n");
        Check(Protection.Status(cfg,true,null,out warn).Contains("identity")&&warn,"wrong-account heartbeat cannot show healthy protection");
        File.WriteAllText(beat,contract.Replace("Protocol="+Protection.Protocol,"Protocol=1")+"State=active\nMessage=EA running\n");
        Check(Protection.Status(cfg,true,null,out warn).Contains("mismatch")&&warn,"incompatible heartbeat cannot show healthy protection");
        File.WriteAllText(beat,contract+"State=active\nMessage=EA running\n");
        Check(Protection.Status(cfg, true, DateTime.Now.AddSeconds(5), out warn).Contains("expired") && warn, "old terminal session rejected");
        File.WriteAllText(beat, contract+"State=blocked\nMessage=Algo Trading is OFF\n");
        Check(Protection.Status(cfg, true, null, out warn).Contains("OFF") && warn, "disabled trading warning");
        File.WriteAllText(beat, contract+"State=waiting\nMessage=Broker rejected SL/TP\n");
        Check(Protection.Status(cfg, true, null, out warn).Contains("rejected") && warn, "broker failure warning");
        File.SetLastWriteTimeUtc(beat, DateTime.UtcNow.AddSeconds(-30));
        Check(Protection.Status(cfg, true, null, out warn).Contains("expired") && warn, "stale heartbeat rejected");
        Check(Protection.Status(cfg, false, null, out warn).Contains("closed") && warn, "closed terminal cannot report active");
        string ea = Protection.ExpertPath(cfg);
        File.WriteAllText(ea, "user's custom EA");
        Check(Protection.Install(cfg).Contains("Updated") && File.ReadAllText(ea) != "user's custom EA", "existing AutoGuard EA replaced with latest bundle");
        TestApiKeepAlive();
        TestProtectionNoticeDebounce();
        Console.WriteLine("14 protection checks passed. Temporary fixture: " + dir);
    }
    static void TestProtectionNoticeDebounce()
    {
        var health=new System.Collections.Generic.Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        var streaks=new System.Collections.Generic.Dictionary<string,int>(StringComparer.OrdinalIgnoreCase);
        Check(TrayApp.NextProtectionNotice(health,streaks,"t1",true,"AutoGuard loaded; checking trading permissions")==null,
            "transient startup/switch permission check does not immediately alert");
        Check(TrayApp.NextProtectionNotice(health,streaks,"t1",true,"AutoGuard loaded; checking trading permissions")==null,
            "second poll during reload stays silent");
        Check(TrayApp.NextProtectionNotice(health,streaks,"t1",false,"EA running")==null,
            "recovering from unnotified transient check does not emit recovery toast");
        Check(TrayApp.NextProtectionNotice(health,streaks,"t1",true,"Algo Trading is OFF")==null &&
              TrayApp.NextProtectionNotice(health,streaks,"t1",true,"Algo Trading is OFF")==null,
            "first two polls of a new warning wait before popping");
        var alert=TrayApp.NextProtectionNotice(health,streaks,"t1",true,"Algo Trading is OFF");
        Check(alert!=null && alert.IsWarning && alert.Title.Contains("needs attention"),
            "persistent warning notifies on third poll");
        var recovered=TrayApp.NextProtectionNotice(health,streaks,"t1",false,"EA running");
        Check(recovered!=null && !recovered.IsWarning && recovered.Title.Contains("recovered"),
            "recovery after an alerted warning notifies once");
    }
    static string ReadHttpResponse(StreamReader reader, out System.Collections.Generic.Dictionary<string, string> headers)
    {
        headers = new System.Collections.Generic.Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        string status = reader.ReadLine();
        if (status == null) return null;
        string line;
        while (!string.IsNullOrEmpty(line = reader.ReadLine()))
        {
            int idx = line.IndexOf(':');
            if (idx > 0) headers[line.Substring(0, idx).Trim()] = line.Substring(idx + 1).Trim();
        }
        int len = int.Parse(headers["Content-Length"]);
        char[] buf = new char[len];
        int read = 0;
        while (read < len)
        {
            int n = reader.Read(buf, read, len - read);
            if (n <= 0) break;
            read += n;
        }
        return status + "\n" + new string(buf, 0, read);
    }
    static void TestApiKeepAlive()
    {
        var listener = new TcpListener(System.Net.IPAddress.Loopback, 0);
        listener.Start();
        int port = ((System.Net.IPEndPoint)listener.LocalEndpoint).Port;
        System.Threading.Thread server = new System.Threading.Thread(delegate()
        {
            using (TcpClient serverClient = listener.AcceptTcpClient())
            {
                Api.Handle(serverClient);
            }
        });
        server.IsBackground = true;
        server.Start();
        try
        {
            using (var client = new TcpClient("127.0.0.1", port))
            using (NetworkStream ns = client.GetStream())
            using (var reader = new StreamReader(ns, System.Text.Encoding.UTF8, false, 4096, true))
            {
                client.ReceiveTimeout = 4000;
                string req1 = "OPTIONS /ag/do?a=detect HTTP/1.1\r\nHost: 127.0.0.1:" + Api.Port + "\r\nOrigin: http://127.0.0.1:" + Tracker.Port + "\r\n\r\n";
                byte[] b1 = System.Text.Encoding.ASCII.GetBytes(req1);
                ns.Write(b1, 0, b1.Length);
                System.Collections.Generic.Dictionary<string, string> h1;
                string r1 = ReadHttpResponse(reader, out h1);
                Check(r1.StartsWith("HTTP/1.1 204") && h1["Connection"] == "keep-alive", "API OPTIONS reuses HTTP/1.1 connection");

                string req2 = "POST /ag/do?a=detect HTTP/1.1\r\nHost: 127.0.0.1:" + Api.Port + "\r\nOrigin: http://127.0.0.1:" + Tracker.Port + "\r\nX-AutoGuard: 1\r\nContent-Length: 1\r\n\r\nx";
                byte[] b2 = System.Text.Encoding.ASCII.GetBytes(req2);
                ns.Write(b2, 0, b2.Length);
                System.Collections.Generic.Dictionary<string, string> h2;
                string r2 = ReadHttpResponse(reader, out h2);
                Check(r2.StartsWith("HTTP/1.1 200") && r2.Contains("\"path\"") && h2["Connection"] == "keep-alive", "API POST drains body and keeps connection open");

                string req3 = "GET /unknown HTTP/1.1\r\nHost: 127.0.0.1:" + Api.Port + "\r\nConnection: close\r\n\r\n";
                byte[] b3 = System.Text.Encoding.ASCII.GetBytes(req3);
                ns.Write(b3, 0, b3.Length);
                System.Collections.Generic.Dictionary<string, string> h3;
                string r3 = ReadHttpResponse(reader, out h3);
                Check(r3.StartsWith("HTTP/1.1 404") && h3["Connection"] == "close", "API honors Connection: close on reused socket");
            }
            server.Join(4000);
        }
        finally
        {
            listener.Stop();
        }
    }
}

