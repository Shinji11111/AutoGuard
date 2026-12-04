using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace AutoGuard
{
    // A decorative, per-pixel-alpha CHILD window. All input passes to MT5.
    // It paints empty table space and thin accents only, never trade rows,
    // headers, tab labels or service pages. Nothing is reparented or cloned.
    sealed class ToolboxBackdrop : NativeWindow,IDisposable
    {
        [StructLayout(LayoutKind.Sequential)] struct Rect {public int L,T,R,B;public Rectangle Box {get{return Rectangle.FromLTRB(L,T,R,B);}}}
        [StructLayout(LayoutKind.Sequential,Pack=1)] struct Blend {public byte Op,Flags,Alpha,Format;}
        delegate bool Each(IntPtr window,IntPtr value);
        delegate void EventProc(IntPtr hook,uint kind,IntPtr window,int objectId,int child,uint thread,uint time);
        [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr window,Each callback,IntPtr value);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr window,StringBuilder text,int length);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
        [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr window,out Rect rect);
        [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window,out Rect rect);
        [DllImport("user32.dll")] static extern bool ScreenToClient(IntPtr window,ref Point point);
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window,out uint process);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window,IntPtr after,int x,int y,int width,int height,uint flags);
        [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr window,int command);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr SendMessageTimeout(IntPtr window,uint message,IntPtr w,IntPtr l,uint flags,uint timeout,out UIntPtr result);
        [DllImport("user32.dll",SetLastError=true)] static extern bool UpdateLayeredWindow(IntPtr window,IntPtr dc,IntPtr destination,ref Size size,IntPtr source,ref Point origin,uint key,ref Blend blend,uint flags);
        [DllImport("user32.dll")] static extern IntPtr SetWinEventHook(uint first,uint last,IntPtr module,EventProc callback,uint process,uint thread,uint flags);
        [DllImport("user32.dll")] static extern bool UnhookWinEvent(IntPtr hook);
        [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
        [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc,IntPtr item);
        [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr item);
        [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
        [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access,bool inherit,uint process);
        [DllImport("kernel32.dll")] static extern IntPtr VirtualAllocEx(IntPtr process,IntPtr address,UIntPtr size,uint allocation,uint protection);
        [DllImport("kernel32.dll")] static extern bool VirtualFreeEx(IntPtr process,IntPtr address,UIntPtr size,uint free);
        [DllImport("kernel32.dll")] static extern bool ReadProcessMemory(IntPtr process,IntPtr address,byte[] bytes,UIntPtr size,out UIntPtr read);
        [DllImport("kernel32.dll")] static extern bool WriteProcessMemory(IntPtr process,IntPtr address,byte[] bytes,UIntPtr size,out UIntPtr written);
        [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
        [DllImport("kernel32.dll")] static extern bool GetProcessTimes(IntPtr handle,out long creation,out long exit,out long kernel,out long user);
        const uint RectangleProcessAccess=0x1038; // Query limited information and read/write VM.
        const long RectangleRetryDelayMs=5000;
        static readonly System.Diagnostics.Stopwatch rectangleClock=System.Diagnostics.Stopwatch.StartNew();
        Tuple<uint,long> rectangleTimeoutOwner;
        long rectangleRetryAt;
        public sealed class Geography {public int[][] c;public int[][] b;public int[] d;}
        static Geography geography;
        readonly IntPtr parent;
        readonly EventProc eventProc;
        IntPtr hook,list,tab;
        string lastGeometry="";
        bool hiddenByEvent;
        int measuredRows=-1,measuredTop=-1,measuredTab=-1;
        public bool Presented {get;private set;}
        public Rectangle BlankArea {get;private set;}
        public Rectangle SelectedTab {get;private set;}
        public ToolboxBackdrop(IntPtr toolbox)
        {
            parent=toolbox;
            CreateHandle(new CreateParams {Caption="AutoGuard Toolbox atmosphere",Parent=toolbox,X=0,Y=0,Width=1,Height=1,Style=0x40000000,ExStyle=0x080800A0});
            uint process;GetWindowThreadProcessId(toolbox,out process);
            eventProc=delegate(IntPtr h,uint kind,IntPtr window,int obj,int child,uint thread,uint time) {
                bool changed=false;int value;
                if(window==list&&(kind<=0x8004||kind==0x800B))
                    changed=(Scalar(list,0x1004,out value)&&value!=measuredRows)||(Scalar(list,0x1027,out value)&&value!=measuredTop);
                if(window==tab&&kind==0x8006)
                    changed=Scalar(tab,0x130B,out value)&&value!=measuredTab;
                if(changed) {
                    // Hide immediately on structural changes; repaint from new
                    // native geometry on the next normal sidebar tick.
                    if(Handle!=IntPtr.Zero)ShowWindow(Handle,0);
                    hiddenByEvent=true;lastGeometry="";
                }
            };
            hook=SetWinEventHook(0x8000,0x800B,IntPtr.Zero,eventProc,process,0,2);
        }
        protected override void WndProc(ref Message message)
        {
            if(message.Msg==0x0084){message.Result=new IntPtr(-1);return;} // HTTRANSPARENT
            if(message.Msg==0x0021){message.Result=new IntPtr(3);return;} // MA_NOACTIVATE
            base.WndProc(ref message);
        }
        static string Class(IntPtr window){var s=new StringBuilder(80);GetClassName(window,s,s.Capacity);return s.ToString();}
        static bool Scalar(IntPtr window,uint message,out int value)
        {
            UIntPtr result;bool ok=SendMessageTimeout(window,message,IntPtr.Zero,IntPtr.Zero,0x23,80,out result)!=IntPtr.Zero;
            value=unchecked((int)result.ToUInt64());return ok;
        }
        bool NativeRectangle(IntPtr window,uint message,int index,out Rectangle rectangle)
        {
            rectangle=Rectangle.Empty;uint process;GetWindowThreadProcessId(window,out process);
            if(process==0)return false;
            IntPtr owner=OpenProcess(RectangleProcessAccess,false,process);if(owner==IntPtr.Zero)return false;
            IntPtr memory=IntPtr.Zero;bool completed=true;
            try {
                long start,exit,kernel,user;
                if(!GetProcessTimes(owner,out start,out exit,out kernel,out user))return false;
                bool retrying=rectangleTimeoutOwner!=null&&rectangleTimeoutOwner.Item1==process&&rectangleTimeoutOwner.Item2==start;
                if(retrying) {
                    if(rectangleClock.ElapsedMilliseconds<rectangleRetryAt)return false;
                    // Check responsiveness before allocating another remote buffer.
                    int ignored;
                    if(!Scalar(window,0,out ignored)) {
                        rectangleRetryAt=rectangleClock.ElapsedMilliseconds+RectangleRetryDelayMs;
                        return false;
                    }
                }
                // Only a 16-byte RECT scratch buffer, PAGE_READWRITE. No code,
                // broker data, hooks in MT5, or executable memory is written.
                memory=VirtualAllocEx(owner,IntPtr.Zero,new UIntPtr(16),0x3000,4);if(memory==IntPtr.Zero)return false;
                var data=new byte[16];UIntPtr copied,result;
                if(!WriteProcessMemory(owner,memory,data,new UIntPtr(16),out copied)||copied.ToUInt64()!=16)return false;
                completed=SendMessageTimeout(window,message,new IntPtr(index),memory,0x23,80,out result)!=IntPtr.Zero;
                if(!completed) {
                    rectangleTimeoutOwner=Tuple.Create(process,start);
                    rectangleRetryAt=rectangleClock.ElapsedMilliseconds+RectangleRetryDelayMs;
                    return false;
                }
                if(retrying)rectangleTimeoutOwner=null;
                if(result==UIntPtr.Zero||!ReadProcessMemory(owner,memory,data,new UIntPtr(16),out copied)||copied.ToUInt64()!=16)return false;
                int l=BitConverter.ToInt32(data,0),t=BitConverter.ToInt32(data,4),r=BitConverter.ToInt32(data,8),b=BitConverter.ToInt32(data,12);
                if(r<l||b<t)return false;
                rectangle=Rectangle.FromLTRB(l,t,r,b);return true;
            } finally {
                // A timed-out receiver might still reference its buffer, so
                // leave that allocation for process-exit cleanup.
                if(memory!=IntPtr.Zero&&completed)VirtualFreeEx(owner,memory,UIntPtr.Zero,0x8000);
                CloseHandle(owner);
            }
        }
        Rectangle InParent(IntPtr window,Rectangle local)
        {
            Rect bounds;if(!GetWindowRect(window,out bounds))return Rectangle.Empty;
            Point p=new Point(bounds.L,bounds.T);ScreenToClient(parent,ref p);
            local.Offset(p);return local;
        }
        public void Refresh()
        {
            Rect client;if(Handle==IntPtr.Zero||!IsWindowVisible(parent)||!GetClientRect(parent,out client)||client.R<20||client.B<20)return;
            list=tab=IntPtr.Zero;int area=0;
            EnumChildWindows(parent,delegate(IntPtr window,IntPtr unused) {
                if(!IsWindowVisible(window))return true;string cls=Class(window);Rect r;
                if(cls=="SysTabControl32")tab=window;
                else if(cls=="SysListView32"&&GetClientRect(window,out r)&&(long)r.R*r.B>area){area=r.R*r.B;list=window;}
                return true;
            },IntPtr.Zero);
            Rectangle blank=Rectangle.Empty,selected=Rectangle.Empty;
            int count,choice;
            if(list!=IntPtr.Zero&&Scalar(list,0x1004,out count)&&GetClientRect(list,out client))
            {
                measuredRows=count;Scalar(list,0x1027,out measuredTop);
                Rectangle last;
                if(count>0&&NativeRectangle(list,0x100E,count-1,out last))
                {
                    // One extra row also protects MT5's native account-summary
                    // row and a newly arriving order between refresh ticks.
                    int top=Math.Max(0,last.Bottom+Math.Max(24,Math.Min(80,last.Height)));
                    if(top<client.B)blank=InParent(list,Rectangle.FromLTRB(0,top,client.R,client.B));
                }
                else if(count==0)
                {
                    // Keep generous room for native column and summary rows.
                    if(client.B>64)blank=InParent(list,Rectangle.FromLTRB(0,64,client.R,client.B));
                }
            }
            if(tab!=IntPtr.Zero&&Scalar(tab,0x130B,out choice)&&choice>=0)
            {measuredTab=choice;Rectangle rect;if(NativeRectangle(tab,0x130A,choice,out rect))selected=InParent(tab,rect);}
            GetClientRect(parent,out client);Size size=new Size(client.R,client.B);
            blank=Rectangle.Intersect(new Rectangle(Point.Empty,size),blank);
            selected=Rectangle.Intersect(new Rectangle(Point.Empty,size),selected);
            string key=size+"|"+blank+"|"+selected+"|"+list+"|"+tab;
            if(key==lastGeometry&&!hiddenByEvent)return;
            using(var bitmap=Render(size,blank,selected))Present(bitmap);
            BlankArea=blank;SelectedTab=selected;lastGeometry=key;hiddenByEvent=false;
        }
        void Present(Bitmap bitmap)
        {
            IntPtr dc=CreateCompatibleDC(IntPtr.Zero),image=bitmap.GetHbitmap(Color.FromArgb(0)),old=SelectObject(dc,image);
            try {
                Size size=bitmap.Size;Point source=Point.Empty;var blend=new Blend {Alpha=255,Format=1};
                if(!UpdateLayeredWindow(Handle,IntPtr.Zero,IntPtr.Zero,ref size,dc,ref source,0,ref blend,2))
                    throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error(),"Toolbox atmosphere presentation failed");
                // Child sibling order only, never topmost/foreground/activation.
                SetWindowPos(Handle,IntPtr.Zero,0,0,0,0,0x0053);
                Presented=true;
            } finally {SelectObject(dc,old);DeleteObject(image);DeleteDC(dc);}
        }
        static void Glow(Graphics g,RectangleF rect,Color color)
        {
            if(rect.Width<=0||rect.Height<=0)return;
            using(var path=new GraphicsPath()) {path.AddEllipse(rect);using(var brush=new PathGradientBrush(path)){brush.CenterColor=color;brush.SurroundColors=new[]{Color.FromArgb(0,color)};g.FillPath(brush,path);}}
        }
        static PointF Project(double lon,double lat,float cx,float cy,float radius,out double z)
        {
            lon=(lon-94)*Math.PI/180;lat*=Math.PI/180;double tilt=16*Math.PI/180;
            z=Math.Sin(tilt)*Math.Sin(lat)+Math.Cos(tilt)*Math.Cos(lat)*Math.Cos(lon);
            return new PointF(cx+(float)(Math.Cos(lat)*Math.Sin(lon))*radius,cy-(float)(Math.Cos(tilt)*Math.Sin(lat)-Math.Sin(tilt)*Math.Cos(lat)*Math.Cos(lon))*radius);
        }
        static void Coast(Graphics g,int[][] rings,float cx,float cy,float radius,int alpha)
        {
            using(var pen=new Pen(Color.FromArgb(alpha,63,224,255),.8f))foreach(var ring in rings){PointF previous=PointF.Empty;double oldZ=-1;for(int i=0;i+1<ring.Length;i+=2){double z;PointF p=Project(ring[i]/10.0,ring[i+1]/10.0,cx,cy,radius,out z);if(z>0&&oldZ>0)g.DrawLine(pen,previous,p);previous=p;oldZ=z;}}
        }
        internal static Bitmap Render(Size size,Rectangle blank,Rectangle selected)
        {
            var bitmap=new Bitmap(Math.Max(1,size.Width),Math.Max(1,size.Height),PixelFormat.Format32bppPArgb);
            using(var g=Graphics.FromImage(bitmap))
            {
                g.Clear(Color.Transparent);g.SmoothingMode=SmoothingMode.AntiAlias;
                if(blank.Width>10&&blank.Height>10)
                {
                    var saved=g.Save();g.SetClip(blank);
                    using(var fill=new LinearGradientBrush(blank,Color.FromArgb(4,10,19),Color.FromArgb(7,22,36),0f))g.FillRectangle(fill,blank);
                    Glow(g,new RectangleF(blank.Left-100,blank.Top-60,blank.Width*.7f,blank.Height*2),Color.FromArgb(80,14,93,143));
                    float radius=Math.Max(135,Math.Min(blank.Width*.32f,blank.Height*.92f));
                    float cx=blank.Right-radius*.94f,cy=blank.Top+blank.Height*.58f;
                    Glow(g,new RectangleF(cx-radius*1.6f,cy-radius*1.4f,radius*3.2f,radius*2.8f),Color.FromArgb(90,15,112,148));
                    if(geography==null)try {using(var stream=typeof(ToolboxBackdrop).Assembly.GetManifestResourceStream("toolbox-geography.json"))using(var reader=new StreamReader(stream))geography=new JavaScriptSerializer().Deserialize<Geography>(reader.ReadToEnd());}catch{geography=new Geography {c=new int[0][],b=new int[0][],d=new int[0]};}
                    using(var pen=new Pen(Color.FromArgb(90,63,224,255),1))g.DrawEllipse(pen,cx-radius,cy-radius,radius*2,radius*2);
                    for(int lat=-60;lat<=60;lat+=30){PointF old=PointF.Empty;double oldZ=-1;using(var pen=new Pen(Color.FromArgb(36,63,224,255),.7f))for(int lon=-180;lon<=180;lon+=3){double z;var p=Project(lon,lat,cx,cy,radius,out z);if(z>0&&oldZ>0)g.DrawLine(pen,old,p);old=p;oldZ=z;}}
                    for(int lon=-180;lon<180;lon+=30){PointF old=PointF.Empty;double oldZ=-1;using(var pen=new Pen(Color.FromArgb(36,63,224,255),.7f))for(int lat=-88;lat<=88;lat+=3){double z;var p=Project(lon,lat,cx,cy,radius,out z);if(z>0&&oldZ>0)g.DrawLine(pen,old,p);old=p;oldZ=z;}}
                    Coast(g,geography.c,cx,cy,radius,135);Coast(g,geography.b,cx,cy,radius,45);
                    using(var dot=new SolidBrush(Color.FromArgb(140,116,224,251)))for(int i=0;i+1<geography.d.Length;i+=2){double z;var p=Project(geography.d[i]/10.0,geography.d[i+1]/10.0,cx,cy,radius,out z);if(z>.05)g.FillEllipse(dot,p.X,p.Y,1.25f,1.25f);}
                    // Decorative surface mesh, independent of prices/trades.
                    for(int row=0;row<12;row++){var points=new PointF[48];for(int col=0;col<points.Length;col++){float x=blank.Left+col*blank.Width/47f;float y=blank.Bottom-10-row*5+(float)Math.Sin(col*.15+row*.12)*row*3;points[col]=new PointF(x,y);}using(var pen=new Pen(Color.FromArgb(18+row*2,63,224,255),.65f))g.DrawLines(pen,points);}
                    using(var veil=new LinearGradientBrush(new Rectangle(blank.Left,blank.Top,Math.Max(2,blank.Width),Math.Max(2,blank.Height)),Color.FromArgb(135,3,8,15),Color.FromArgb(0,3,8,15),0f))g.FillRectangle(veil,blank);
                    if(blank.Height>80&&blank.Width>360)
                    {
                        int x=blank.Left+24,y=blank.Top+Math.Max(20,(blank.Height-55)/2);
                        Glow(g,new RectangleF(x-30,y-30,220,110),Color.FromArgb(48,63,224,255));
                        using(var pen=new Pen(Color.FromArgb(180,63,224,255),1.3f)) {g.DrawLines(pen,new[]{new Point(x,y+4),new Point(x+11,y),new Point(x+22,y+4),new Point(x+21,y+19),new Point(x+11,y+28),new Point(x+1,y+19),new Point(x,y+4)});g.DrawLines(pen,new[]{new Point(x+6,y+13),new Point(x+10,y+17),new Point(x+17,y+9)});}
                        using(var font=new Font("Segoe UI",12,FontStyle.Bold))using(var brush=new SolidBrush(Color.FromArgb(185,207,242,255)))g.DrawString("AUTOGUARD",font,brush,x+34,y+1);
                        using(var font=new Font("Consolas",7.5f))using(var brush=new SolidBrush(Color.FromArgb(180,120,172,195)))g.DrawString("E X E C U T I O N   W O R K S P A C E",font,brush,x,y+40);
                    }
                    using(var pen=new Pen(Color.FromArgb(105,63,224,255),1))g.DrawLine(pen,blank.Left,blank.Top,blank.Right,blank.Top);
                    g.Restore(saved);
                }
                // Accents occupy borders; original native labels remain clear.
                for(int i=8;i>=0;i--)using(var pen=new Pen(Color.FromArgb((9-i)*8,63,224,255),1))g.DrawLine(pen,0,i,size.Width,i);
                if(selected.Width>4&&selected.Height>4)
                {
                    var saved=g.Save();g.SetClip(selected);
                    Glow(g,new RectangleF(selected.Left-10,selected.Bottom-18,selected.Width+20,35),Color.FromArgb(150,63,224,255));
                    using(var pen=new Pen(Color.FromArgb(240,77,232,255),2))g.DrawLine(pen,selected.Left+3,selected.Bottom-2,selected.Right-3,selected.Bottom-2);
                    g.Restore(saved);
                }
            }
            return bitmap;
        }
        public void Dispose(){if(hook!=IntPtr.Zero){UnhookWinEvent(hook);hook=IntPtr.Zero;}if(Handle!=IntPtr.Zero)DestroyHandle();}
    }
}
