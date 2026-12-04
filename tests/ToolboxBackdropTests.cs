using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;

class ToolboxBackdropTests
{
    class QuietForm : Form {protected override bool ShowWithoutActivation {get{return true;}}}
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct Item {public uint mask;public int item,sub;public uint state,stateMask;public IntPtr text;public int textLength,image;public IntPtr value;public int indent,group;public uint columns;public IntPtr columnList,formats;public int finalGroup;}
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct TabItem {public uint mask,state,stateMask;public IntPtr text;public int textLength,image;public IntPtr value;}
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr CreateWindowEx(uint ex,string cls,string text,uint style,int x,int y,int width,int height,IntPtr parent,IntPtr menu,IntPtr instance,IntPtr param);
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr window,uint message,IntPtr w,IntPtr l);
    [DllImport("user32.dll")] static extern IntPtr GetParent(IntPtr window);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll",EntryPoint="GetWindowLongPtrW")] static extern IntPtr GetWindowLongPtr(IntPtr window,int index);
    [DllImport("user32.dll")] static extern IntPtr ChildWindowFromPointEx(IntPtr parent,Point point,uint flags);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] static extern bool IsWindow(IntPtr window);
    static int checks;
    static void Check(bool ok,string label){if(!ok)throw new Exception(label);checks++;Console.WriteLine("PASS "+label);}
    static void AddRow(IntPtr list,int index,string text)
    {
        IntPtr label=Marshal.StringToHGlobalUni(text),memory=Marshal.AllocHGlobal(Marshal.SizeOf(typeof(Item)));
        try {Marshal.StructureToPtr(new Item {mask=1,item=index,text=label},memory,false);SendMessage(list,0x104D,IntPtr.Zero,memory);}finally{Marshal.FreeHGlobal(memory);Marshal.FreeHGlobal(label);}
    }
    static void AddTab(IntPtr tab,int index,string text)
    {
        IntPtr label=Marshal.StringToHGlobalUni(text),memory=Marshal.AllocHGlobal(Marshal.SizeOf(typeof(TabItem)));
        try {Marshal.StructureToPtr(new TabItem {mask=1,text=label},memory,false);SendMessage(tab,0x133E,new IntPtr(index),memory);}finally{Marshal.FreeHGlobal(memory);Marshal.FreeHGlobal(label);}
    }
    [STAThread] static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        string root=Path.GetFullPath(args[0]);
        var assembly=Assembly.Load(File.ReadAllBytes(Path.Combine(root,"build-output/AutoGuard-staging.exe")));
        var type=assembly.GetType("AutoGuard.ToolboxBackdrop");
        using(var form=new QuietForm {Location=new Point(-10000,-10000),ClientSize=new Size(1190,300),ShowInTaskbar=false})
        using(var toolbox=new Panel {Bounds=new Rectangle(0,0,1190,280)})
        {
            form.Controls.Add(toolbox);
            using(var initialize=new ListView()){var unused=initialize.Handle;}
            using(var initialize=new TabControl()){var unused=initialize.Handle;}
            IntPtr list=CreateWindowEx(0,"SysListView32","Fixture",0x50000001,18,1,1172,250,toolbox.Handle,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero);
            IntPtr tab=CreateWindowEx(0,"SysTabControl32","Fixture",0x50000002,18,251,1172,29,toolbox.Handle,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero);
            AddRow(list,0,"Illustrative position");AddRow(list,1,"Account summary");AddTab(tab,0,"Trade");AddTab(tab,1,"History");AddTab(tab,2,"Journal");
            form.Show();Application.DoEvents();IntPtr foreground=GetForegroundWindow();
            object art=Activator.CreateInstance(type,BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic,null,new object[]{toolbox.Handle},null);
            Action refresh=delegate {type.GetMethod("Refresh").Invoke(art,null);};
            Func<string,Rectangle> rect=delegate(string name){return (Rectangle)type.GetProperty(name).GetValue(art,null);};
            try {
                refresh();
                IntPtr window=((NativeWindow)art).Handle;
                Check((bool)type.GetProperty("Presented").GetValue(art,null),"Windows accepts the actual per-pixel-alpha artwork surface");
                Check(GetParent(window)==toolbox.Handle,"Artwork is clipped to the native Toolbox parent");
                long extended=GetWindowLongPtr(window,-20).ToInt64();
                Check((extended&0x08080020)==0x08080020,"Layered mouse transparency and no-activation styles are present");
                Check(SendMessage(window,0x84,IntPtr.Zero,IntPtr.Zero).ToInt64()==-1,"Artwork hit testing passes through to native controls");
                Check(SendMessage(window,0x21,IntPtr.Zero,IntPtr.Zero).ToInt64()==3,"Artwork cannot activate on mouse input");
                Check(ChildWindowFromPointEx(toolbox.Handle,new Point(100,120),4)==list,"Native list remains the underlying input target in the artwork area");
                Check(GetForegroundWindow()==foreground,"Rendering takes neither foreground nor focus");
                var callback=(Delegate)type.GetField("eventProc",BindingFlags.Instance|BindingFlags.NonPublic).GetValue(art);
                for(int i=0;i<20;i++)callback.DynamicInvoke(IntPtr.Zero,(uint)0x800B,list,-4,1,(uint)0,(uint)0);
                Check(IsWindowVisible(window),"Repeated quote/layout notifications do not hide artwork when native row geometry is unchanged");
                Rectangle blank=rect("BlankArea"),selected=rect("SelectedTab");
                Check(blank.Height>70&&blank.Top>40,"Artwork begins below original native rows and summary clearance");
                Check(selected.Width>15&&selected.Top>240,"Selected-tab glow follows actual native tab geometry");
                var render=type.GetMethod("Render",BindingFlags.Static|BindingFlags.NonPublic);
                using(var bitmap=(Bitmap)render.Invoke(null,new object[]{toolbox.ClientSize,blank,selected}))
                {
                    Check(bitmap.GetPixel(100,30).A==0,"Position and summary area pixels remain completely transparent");
                    Check(bitmap.GetPixel(blank.Left+5,blank.Top+10).A>240,"Empty native table space receives the real background artwork");
                    var colors=new System.Collections.Generic.HashSet<int>();for(int y=blank.Top+1;y<blank.Bottom;y+=3)for(int x=blank.Left+1;x<blank.Right;x+=3)colors.Add(bitmap.GetPixel(x,y).ToArgb());
                    Check(colors.Count>500,"Globe, contours, mesh and glow render as artwork rather than a flat theme color");
                    bitmap.Save(Path.Combine(root,"build-output/toolbox-atmosphere-layer.png"),ImageFormat.Png);
                    using(var native=new Bitmap(toolbox.Width,toolbox.Height)){toolbox.DrawToBitmap(native,new Rectangle(Point.Empty,toolbox.Size));using(var g=Graphics.FromImage(native))g.DrawImageUnscaled(bitmap,0,0);native.Save(Path.Combine(root,"build-output/toolbox-artwork-fixture.png"),ImageFormat.Png);}
                }
                int oldTop=blank.Top;AddRow(list,2,"New illustrative position");Application.DoEvents();refresh();
                Check(rect("BlankArea").Top>oldTop,"A new native row moves the artwork below the new content");
                SendMessage(tab,0x130C,new IntPtr(1),IntPtr.Zero);refresh();
                Check(rect("SelectedTab").Left>selected.Left,"The glow follows a changed native tab selection");
                for(int i=0;i<20;i++)refresh();
                Check(SendMessage(list,0x1004,IntPtr.Zero,IntPtr.Zero).ToInt64()==3&&IsWindow(tab),"Repeated decoration leaves original row counts and tabs intact");
                toolbox.Hide();Application.DoEvents();
                Check(!IsWindowVisible(window),"Hiding the native Toolbox hides the child artwork automatically");
            } finally {((IDisposable)art).Dispose();}
            Check(IsWindow(list)&&IsWindow(tab),"Removing the artwork preserves every original native control");
        }
        Console.WriteLine(checks+" artwork checks passed; no mouse, keyboard or broker commands.");
    }
}
