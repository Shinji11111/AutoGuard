using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace AutoGuard
{
    // Embedded SDK dependencies keep the delivery launcher self-contained.
    static class WebSidebarRuntime
    {
        static bool installed;
        [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] static extern IntPtr LoadLibrary(string path);
        public static void Install()
        {
            if(installed)return;
            installed=true;
            AppDomain.CurrentDomain.AssemblyResolve+=delegate(object sender,ResolveEventArgs e) {
                string name=new AssemblyName(e.Name).Name;
                if(name!="Microsoft.Web.WebView2.Core"&&name!="Microsoft.Web.WebView2.WinForms")return null;
                using(var s=typeof(WebSidebarRuntime).Assembly.GetManifestResourceStream(name+".dll")) {
                    if(s==null)return null;
                    using(var m=new MemoryStream()){s.CopyTo(m);return Assembly.Load(m.ToArray());}
                }
            };
            string folder=Environment.GetEnvironmentVariable("AUTOGUARD_WEBVIEW_DATA");
            if(String.IsNullOrEmpty(folder))folder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"AutoGuard","sidebar-webview");
            Directory.CreateDirectory(folder);
            string loader=Path.Combine(folder,"WebView2Loader-1.0.2903.40.dll");
            if(!File.Exists(loader))using(var s=typeof(WebSidebarRuntime).Assembly.GetManifestResourceStream("WebView2Loader.dll"))using(var f=File.Create(loader))s.CopyTo(f);
            // The SDK resolves this native entry point by its standard filename.
            string canonical=Path.Combine(folder,"WebView2Loader.dll");
            if(!File.Exists(canonical))File.Copy(loader,canonical);
            if(LoadLibrary(canonical)==IntPtr.Zero)throw new InvalidOperationException("WebView2 loader could not be loaded.");
        }
        public static string Resource(string name)
        {
            using(var s=typeof(WebSidebarRuntime).Assembly.GetManifestResourceStream(name))using(var r=new StreamReader(s))return r.ReadToEnd();
        }
    }

    sealed class WebSidebar : Panel
    {
        readonly WebView2 browser=new WebView2();
        readonly JavaScriptSerializer json=new JavaScriptSerializer();
        object latest;
        string lastJson;
        bool ready;
        bool initializing;
        public event Action<string,string,string> Command;
        public event Action Loaded;
        public event Action<string> Failed;
        public WebSidebar()
        {
            BackColor=Color.FromArgb(8,13,17);browser.DefaultBackgroundColor=BackColor;browser.Dock=DockStyle.Fill;Controls.Add(browser);
            HandleCreated+=delegate {Initialize();};
        }
        async void Initialize()
        {
            // Reparenting into another MT5 window recreates handles. One WebView
            // must keep its original environment and initialize only once.
            if(initializing||ready||IsDisposed)return;
            initializing=true;
            try {
                string folder=Environment.GetEnvironmentVariable("AUTOGUARD_WEBVIEW_DATA");
                if(String.IsNullOrEmpty(folder))folder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"AutoGuard","sidebar-webview","profile");
                var env=await CoreWebView2Environment.CreateAsync(null,folder,null);
                if(IsDisposed)return;
                await browser.EnsureCoreWebView2Async(env);
                if(IsDisposed)return;
                var core=browser.CoreWebView2;
                bool processFailed=false;
                core.ProcessFailed+=delegate(object s,CoreWebView2ProcessFailedEventArgs e) {
                    if(IsDisposed||processFailed)return;
                    if(e.ProcessFailedKind!=CoreWebView2ProcessFailedKind.BrowserProcessExited&&
                       e.ProcessFailedKind!=CoreWebView2ProcessFailedKind.RenderProcessExited)return;
                    processFailed=true;
                    ready=false;
                    if(Failed!=null)Failed("Sidebar WebView2 process exited: "+e.ProcessFailedKind);
                };
                core.Settings.AreDefaultContextMenusEnabled=false;core.Settings.AreDevToolsEnabled=false;
                core.Settings.AreBrowserAcceleratorKeysEnabled=false;core.Settings.IsZoomControlEnabled=false;
                core.Settings.AreHostObjectsAllowed=false;
                core.NewWindowRequested+=delegate(object s,CoreWebView2NewWindowRequestedEventArgs e){e.Handled=true;};
                core.NavigationStarting+=delegate(object s,CoreWebView2NavigationStartingEventArgs e){if(ready&&e.Uri!="about:blank")e.Cancel=true;};
                core.WebMessageReceived+=delegate(object s,CoreWebView2WebMessageReceivedEventArgs e) {
                    if(processFailed||e.Source!="about:blank")return;
                    try {
                        var data=json.Deserialize<Dictionary<string,string>>(e.WebMessageAsJson);
                        string action,value,key;
                        if(!data.TryGetValue("action",out action))return;
                        if(!data.TryGetValue("value",out value))value="";
                        if(!data.TryGetValue("key",out key))key="";
                        if(Command!=null)Command(action,value,key);
                    } catch(Exception ex){Log.Write("Sidebar message rejected: "+ex.Message);}
                };
                core.NavigationCompleted+=delegate(object s,CoreWebView2NavigationCompletedEventArgs e) {
                    if(processFailed)return;
                    if(!e.IsSuccess){if(Failed!=null)Failed("Sidebar page failed to load: "+e.WebErrorStatus);return;}
                    ready=true;Push(latest);if(Loaded!=null)Loaded();
                };
                string html=WebSidebarRuntime.Resource("sidebar-reference.html");
                // The preview and live host share styles. The bridge replaces the preview script.
                int start=html.IndexOf("  <script>",StringComparison.Ordinal),end=html.IndexOf("  </script>",start,StringComparison.Ordinal);
                if(start<0||end<0)throw new InvalidOperationException("Reference script boundary missing");
                html=html.Substring(0,start)+"<script>"+WebSidebarRuntime.Resource("sidebar-live.js")+"</script><script>"+WebSidebarRuntime.Resource("sidebar-effects.js")+"</script>"+html.Substring(end+11);
                html=html.Replace("<link rel=\"stylesheet\" href=\"sidebar-effects.css\">","<style>"+WebSidebarRuntime.Resource("sidebar-effects.css")+"</style>");
                html=html.Replace("</head>","<script>"+WebSidebarRuntime.Resource("ui-refresh.js")+"</script></head>");
                html=html.Replace("<head>","<head><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; form-action 'none'\">");
                core.NavigateToString(html);
            } catch(Exception ex){if(!IsDisposed&&Failed!=null)Failed(ex.Message);}
        }
        public void Push(object snapshot)
        {
            bool commandResult=snapshot is SidebarForm.ReviewCommandResult;
            if(!commandResult)latest=snapshot;
            if(ready&&!IsDisposed&&snapshot!=null) {
                var core=browser.CoreWebView2;
                if(core==null)return;
                string payload=json.Serialize(snapshot);
                if(!commandResult) {
                    if(payload==lastJson)return;
                    lastJson=payload;
                }
                core.PostWebMessageAsJson(payload);
            }
        }
        public System.Threading.Tasks.Task CaptureImage(Stream stream)
        {return browser.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,stream);}
    }
}
