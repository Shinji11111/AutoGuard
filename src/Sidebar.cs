using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

namespace AutoGuard
{
    static class SidebarTheme
    {
        public static readonly Color Bg=Color.FromArgb(12,19,25), Deep=Color.FromArgb(10,16,21), Surface=Color.FromArgb(21,33,42), Line=Color.FromArgb(46,65,77),
            Text=Color.FromArgb(237,244,247), Muted=Color.FromArgb(163,182,193), Sell=Color.FromArgb(255,143,155), Buy=Color.FromArgb(103,221,197),
            Warn=Color.FromArgb(245,198,111), Accent=Color.FromArgb(128,187,243), Orange=Color.FromArgb(255,181,105);
        public static readonly Font Small=new Font("Segoe UI",7.5f), Body=new Font("Segoe UI",8.25f), Semi=new Font("Segoe UI",8.25f,FontStyle.Bold),
            Value=new Font("Consolas",10.5f,FontStyle.Bold), Price=new Font("Consolas",31.5f,FontStyle.Bold), Title=new Font("Segoe UI",13.5f,FontStyle.Bold),
            Brand=new Font("Segoe UI",12f,FontStyle.Bold);
        public static readonly Color Dim=Color.FromArgb(113,136,148);
        public static void Label(Graphics g,string text,Rectangle r,Color color,float size,bool bold,bool mono)
        {
            using(var font=new Font(mono?"Consolas":"Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular))
                TextRenderer.DrawText(g,text,font,r,color,Left);
        }
        public const TextFormatFlags Base=TextFormatFlags.NoPadding|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis,
            Left=Base|TextFormatFlags.Left, Right=Base|TextFormatFlags.Right, Center=Base|TextFormatFlags.HorizontalCenter;
        public static GraphicsPath Round(Rectangle r,int radius)
        {
            var p=new GraphicsPath();int d=radius*2;
            p.AddArc(r.X,r.Y,d,d,180,90);p.AddArc(r.Right-d,r.Y,d,d,270,90);
            p.AddArc(r.Right-d,r.Bottom-d,d,d,0,90);p.AddArc(r.X,r.Bottom-d,d,d,90,90);
            p.CloseFigure();return p;
        }
        public static void Fill(Graphics g,Rectangle r,int radius,Color fill,Color border)
        {
            if(r.Width<3||r.Height<3)return;
            using(var path=Round(r,radius))
            {
                using(var b=new SolidBrush(fill))g.FillPath(b,path);
                using(var p=new Pen(border,1f))g.DrawPath(p,path);
            }
        }
        public static bool Num(string s,out double v){return Double.TryParse(s,NumberStyles.Float,CultureInfo.InvariantCulture,out v);}
        public static int Digits(string s){int i=s.IndexOf('.');return i<0?0:s.Length-i-1;}
        // Spread in pips for 5/3-digit forex quotes, otherwise in price units.
        public static string Spread(string bid,string ask)
        {
            double b,a;if(!Num(bid,out b)||!Num(ask,out a))return "";
            int d=Digits(bid);double diff=a-b;
            if(d>=5)return (diff*10000).ToString("0.0",CultureInfo.InvariantCulture);
            if(d==3)return (diff*100).ToString("0.0",CultureInfo.InvariantCulture);
            return diff.ToString("F"+Math.Max(d,1),CultureInfo.InvariantCulture);
        }
    }

    // Shared rendering layer: lit-glass surfaces, inner glows, soft auras and smooth curves.
    // Pure GDI+ so the sidebar stays an ordinary child window of MT5 (no layered windows, no
    // extra runtime) and still builds with the .NET Framework 4 csc used by build.ps1.
    static class Fx
    {
        public static void Hq(Graphics g)
        {
            // Deliberately only what the original controls set. PixelOffsetMode/CompositingQuality change
            // how 1px borders align and how alpha blends, which would shift the pixel-tuned layout.
            g.SmoothingMode=SmoothingMode.AntiAlias;g.InterpolationMode=InterpolationMode.HighQualityBicubic;
        }
        public static Color A(Color c,int alpha){return Color.FromArgb(Math.Max(0,Math.Min(255,alpha)),c);}
        public static Color Lift(Color c,int amount)
        {
            return Color.FromArgb(c.A,Math.Max(0,Math.Min(255,c.R+amount)),Math.Max(0,Math.Min(255,c.G+amount)),Math.Max(0,Math.Min(255,c.B+amount)));
        }
        // Status light: halo, ring and a bright core.
        public static void Dot(Graphics g,float cx,float cy,float radius,Color c,bool lit)
        {
            if(lit)
            {
                using(var b=new SolidBrush(A(c,26)))g.FillEllipse(b,cx-radius*2.6f,cy-radius*2.6f,radius*5.2f,radius*5.2f);
                using(var b=new SolidBrush(A(c,58)))g.FillEllipse(b,cx-radius*1.7f,cy-radius*1.7f,radius*3.4f,radius*3.4f);
            }
            using(var b=new SolidBrush(c))g.FillEllipse(b,cx-radius,cy-radius,radius*2,radius*2);
            if(lit)using(var b=new SolidBrush(A(Color.White,150)))g.FillEllipse(b,cx-radius*0.45f,cy-radius*0.55f,radius*0.9f,radius*0.9f);
        }
    }

    // Small vector icons, drawn instead of shipped as bitmaps so they follow any colour or size.
    static class Icons
    {
        static Pen P(Color c,float w){return new Pen(c,w){StartCap=LineCap.Round,EndCap=LineCap.Round,LineJoin=LineJoin.Round};}
        public static Bitmap Make(Action<Graphics,Rectangle,Color> draw,int size,Color c)
        {
            var b=new Bitmap(size,size);
            using(var g=Graphics.FromImage(b)){g.SmoothingMode=SmoothingMode.AntiAlias;draw(g,new Rectangle(0,0,size,size),c);}
            return b;
        }
        public static void Arrow(Graphics g,Rectangle r,Color c,bool down)
        {
            float cx=r.X+r.Width/2f,t=r.Y+2,b=r.Bottom-2,y2=down?b:t,h=r.Width*0.3f,k=down?-h:h;
            using(var p=P(c,2f)){g.DrawLine(p,cx,down?t:b,cx,y2);g.DrawLine(p,cx-h,y2+k,cx,y2);g.DrawLine(p,cx+h,y2+k,cx,y2);}
        }
        public static void Shield(Graphics g,Rectangle r,Color c)
        {
            float cx=r.X+r.Width/2f;
            var pts=new[]{new PointF(cx,r.Y+1),new PointF(r.Right-2,r.Y+r.Height*0.2f),new PointF(r.Right-2,r.Y+r.Height*0.55f),new PointF(cx,r.Bottom-1),new PointF(r.X+2,r.Y+r.Height*0.55f),new PointF(r.X+2,r.Y+r.Height*0.2f)};
            using(var p=P(c,1.6f))g.DrawPolygon(p,pts);
        }
        public static void Gear(Graphics g,Rectangle r,Color c)
        {
            float cx=r.X+r.Width/2f,cy=r.Y+r.Height/2f,R=r.Width/2f-2;
            using(var p=P(c,1.6f))
            {
                g.DrawEllipse(p,cx-R*0.55f,cy-R*0.55f,R*1.1f,R*1.1f);g.DrawEllipse(p,cx-R*0.2f,cy-R*0.2f,R*0.4f,R*0.4f);
                for(int i=0;i<8;i++){double a=i*Math.PI/4;g.DrawLine(p,cx+(float)Math.Cos(a)*R*0.75f,cy+(float)Math.Sin(a)*R*0.75f,cx+(float)Math.Cos(a)*R,cy+(float)Math.Sin(a)*R);}
            }
        }
        public static void Bars(Graphics g,Rectangle r,Color c)
        {
            using(var b=new SolidBrush(c)){g.FillRectangle(b,r.X+2,r.Y+9,4,r.Height-11);g.FillRectangle(b,r.X+8,r.Y+3,4,r.Height-5);g.FillRectangle(b,r.X+14,r.Y+6,4,r.Height-8);}
        }
        public static void Refresh(Graphics g,Rectangle r,Color c)
        {
            var q=new Rectangle(r.X+3,r.Y+3,r.Width-6,r.Height-6);
            using(var p=P(c,1.6f)){g.DrawArc(p,q,30,290);g.DrawLine(p,q.Right-1,q.Y+q.Height/2-5,q.Right-1,q.Y+q.Height/2+1);g.DrawLine(p,q.Right-1,q.Y+q.Height/2+1,q.Right-6,q.Y+q.Height/2);}
        }
        public static void Plus(Graphics g,Rectangle r,Color c)
        {
            float cx=r.X+r.Width/2f,cy=r.Y+r.Height/2f;
            using(var p=P(c,1.8f)){g.DrawLine(p,cx-6,cy,cx+6,cy);g.DrawLine(p,cx,cy-6,cx,cy+6);}
        }
        public static void Asset(Graphics g,string symbol,Rectangle r)
        {
            string n=(symbol??"").ToUpperInvariant();
            var saved=g.Save();g.TranslateTransform(r.X,r.Y);g.ScaleTransform(r.Width/24f,r.Height/24f);
            g.SmoothingMode=SmoothingMode.AntiAlias;
            try {
                if(n.StartsWith("XAU")||n.Contains("GOLD")||n.StartsWith("XAG")||n.Contains("SILVER")) {
                    Color metal=n.StartsWith("XAG")||n.Contains("SILVER")?Color.FromArgb(190,207,223):Color.FromArgb(247,190,54);
                    using(var b=new SolidBrush(metal))using(var shine=new Pen(Color.FromArgb(255,239,176),1)) {
                        foreach(var p in new[]{new Point(8,5),new Point(2,13),new Point(14,13)}) {
                            var bar=new[]{new Point(p.X+2,p.Y),new Point(p.X+7,p.Y),new Point(p.X+9,p.Y+6),new Point(p.X,p.Y+6)};
                            g.FillPolygon(b,bar);g.DrawLine(shine,p.X+2,p.Y+1,p.X+6,p.Y+1);
                        }
                    }
                }
                else if(n.Contains("OIL")||n.StartsWith("WTI")||n.StartsWith("BRENT")||n.StartsWith("XTI")||n.StartsWith("XBR")||n.Contains("GAS")) {
                    using(var path=new GraphicsPath())using(var b=new SolidBrush(SidebarTheme.Accent)) {
                        path.AddBezier(12,2,10,8,4,11,5,16);path.AddBezier(5,16,7,24,21,22,19,14);path.AddBezier(19,14,18,10,14,6,12,2);g.FillPath(b,path);
                    }
                    using(var p=P(Color.FromArgb(168,224,255),1.5f))g.DrawArc(p,8,12,8,7,70,85);
                }
                else if(n.StartsWith("BTC")||n.Contains("BITCOIN")) {
                    using(var b=new SolidBrush(Color.FromArgb(242,157,35)))g.FillEllipse(b,1,1,22,22);
                    using(var p=P(Color.White,2)) {g.DrawLine(p,8,6,8,18);g.DrawLine(p,10,4,10,20);g.DrawLine(p,13,4,13,20);g.DrawLine(p,7,6,13,6);g.DrawBezier(p,13,6,20,6,20,12,13,12);g.DrawLine(p,8,12,13,12);g.DrawBezier(p,13,12,21,12,21,18,13,18);g.DrawLine(p,7,18,13,18);}
                }
                else if(n.StartsWith("ETH")) {
                    using(var b=new SolidBrush(Color.FromArgb(142,158,238)))g.FillPolygon(b,new[]{new Point(12,1),new Point(4,13),new Point(12,17),new Point(20,13)});
                    using(var b=new SolidBrush(Color.FromArgb(87,105,181)))g.FillPolygon(b,new[]{new Point(4,15),new Point(12,23),new Point(20,15),new Point(12,19)});
                }
                else if(n.StartsWith("NVDA")) {
                    using(var p=P(Color.FromArgb(137,210,52),2)) {g.DrawBezier(p,2,12,8,3,18,4,22,12);g.DrawBezier(p,2,12,8,21,18,20,22,12);g.DrawEllipse(p,8,8,9,8);g.DrawArc(p,11,10,4,4,0,290);}
                }
                else if(n.StartsWith("AMD")) {
                    using(var p=new Pen(Color.FromArgb(123,211,157),4)) {g.DrawLines(p,new[]{new Point(9,4),new Point(20,4),new Point(20,15)});g.DrawLines(p,new[]{new Point(14,10),new Point(14,19),new Point(5,19),new Point(5,10)});}
                }
                else if(n.StartsWith("INTC")) {using(var p=P(SidebarTheme.Accent,2)) {g.DrawEllipse(p,2,6,20,12);g.DrawLine(p,11,10,11,16);g.DrawEllipse(p,10,7,2,2);}}
                else if(n.StartsWith("MSFT")) {
                    Color[] colors={Color.FromArgb(242,80,34),Color.FromArgb(127,186,0),Color.FromArgb(0,164,239),Color.FromArgb(255,185,0)};
                    for(int i=0;i<4;i++)using(var b=new SolidBrush(colors[i]))g.FillRectangle(b,2+(i%2)*11,2+(i/2)*11,9,9);
                }
                else {
                    string currency=n.Length>=6?n.Substring(0,3):"";
                    if("|EUR|USD|GBP|JPY|CHF|CAD|AUD|NZD|CNY|CNH|".Contains("|"+currency+"|")&&currency.Length==3) Flag(g,currency);
                    else if(n.Contains("US30")||n.Contains("US500")||n.Contains("NAS")||n.Contains("SPX")||n.Contains("DAX")||n.Contains("GER")||n.Contains("UK100")||n.Contains("JP225")) {
                        Bars(g,new Rectangle(1,1,22,22),SidebarTheme.Accent);
                    }
                    else { // Unknown broker assets get a neutral instrument icon, never an initial.
                        using(var p=P(Color.FromArgb(149,183,215),1.6f)) {g.DrawRectangle(p,4,6,16,15);g.DrawLines(p,new[]{new Point(3,6),new Point(12,2),new Point(21,6)});for(int x=7;x<20;x+=5)g.DrawLine(p,x,10,x,17);}
                    }
                }
            } finally {g.Restore(saved);}
        }
        static void Flag(Graphics g,string currency)
        {
            using(var clip=new GraphicsPath()) {clip.AddEllipse(1,1,22,22);g.SetClip(clip);}
            Color bg=currency=="JPY"?Color.White:currency=="CHF"||currency=="CNY"||currency=="CNH"?Color.FromArgb(210,43,52):Color.FromArgb(24,65,127);
            using(var b=new SolidBrush(bg))g.FillRectangle(b,0,0,24,24);
            if(currency=="EUR") {
                using(var b=new SolidBrush(Color.FromArgb(255,214,65)))for(int i=0;i<12;i++){double a=i*Math.PI/6;g.FillEllipse(b,11+(float)Math.Cos(a)*7,11+(float)Math.Sin(a)*7,2,2);}
            }
            else if(currency=="JPY") {using(var b=new SolidBrush(Color.FromArgb(203,38,65)))g.FillEllipse(b,7,7,10,10);}
            else if(currency=="CHF") {using(var b=new SolidBrush(Color.White)){g.FillRectangle(b,5,10,14,4);g.FillRectangle(b,10,5,4,14);}}
            else if(currency=="USD") {
                using(var b=new SolidBrush(Color.White))for(int y=2;y<24;y+=4)g.FillRectangle(b,0,y,24,2);
                using(var b=new SolidBrush(Color.FromArgb(210,43,52)))for(int y=0;y<24;y+=4)g.FillRectangle(b,0,y,24,2);
                using(var b=new SolidBrush(Color.FromArgb(24,65,127)))g.FillRectangle(b,0,0,12,12);
                using(var b=new SolidBrush(Color.White))for(int x=3;x<11;x+=4)for(int y=3;y<11;y+=4)g.FillEllipse(b,x,y,1.5f,1.5f);
            }
            else if(currency=="CAD") {
                using(var b=new SolidBrush(Color.White))g.FillRectangle(b,6,0,12,24);
                using(var b=new SolidBrush(Color.FromArgb(224,49,60))){g.FillRectangle(b,0,0,6,24);g.FillRectangle(b,18,0,6,24);g.FillPolygon(b,new[]{new Point(12,5),new Point(14,10),new Point(17,9),new Point(15,14),new Point(12,16),new Point(9,14),new Point(7,9),new Point(10,10)});}
            }
            else if(currency=="CNY"||currency=="CNH") {using(var b=new SolidBrush(Color.Gold))g.FillPolygon(b,new[]{new Point(8,4),new Point(10,9),new Point(15,9),new Point(11,12),new Point(12,17),new Point(8,14),new Point(4,17),new Point(5,12),new Point(1,9),new Point(6,9)});}
            else {
                bool pacific=currency=="AUD"||currency=="NZD";
                float size=pacific?13:24,center=size/2;
                using(var p=new Pen(Color.White,pacific?2:4)) {g.DrawLine(p,0,0,size,size);g.DrawLine(p,size,0,0,size);g.DrawLine(p,center,0,center,size);g.DrawLine(p,0,center,size,center);}
                using(var p=new Pen(Color.FromArgb(219,48,69),pacific?1:2)) {g.DrawLine(p,center,0,center,size);g.DrawLine(p,0,center,size,center);}
                if(pacific)using(var b=new SolidBrush(currency=="AUD"?Color.White:SidebarTheme.Sell))foreach(var dot in new[]{new Point(18,8),new Point(16,15),new Point(21,13),new Point(18,20)})g.FillEllipse(b,dot.X-1,dot.Y-1,2.5f,2.5f);
            }
        }
    }

    // Paint only the native scrollbar chrome. Windows retains thumb dragging,
    // arrows, page clicks, keyboard navigation and accessibility.
    sealed class DarkScrollChrome : NativeWindow
    {
        [StructLayout(LayoutKind.Sequential)] struct R {public int Left,Top,Right,Bottom;}
        [StructLayout(LayoutKind.Sequential)] struct Bar
        {
            public int Size;public R Bounds;public int Line,ThumbTop,ThumbBottom,Reserved;
            [MarshalAs(UnmanagedType.ByValArray,SizeConst=6)] public uint[] State;
        }
        [DllImport("user32.dll")] static extern bool GetScrollBarInfo(IntPtr h,int id,ref Bar bar);
        [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h,out R r);
        [DllImport("user32.dll")] static extern IntPtr GetWindowDC(IntPtr h);
        [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h,IntPtr dc);
        [DllImport("uxtheme.dll",CharSet=CharSet.Unicode)] static extern int SetWindowTheme(IntPtr h,string app,string id);
        public static void Install(Control control)
        {
            var chrome=new DarkScrollChrome();
            control.HandleCreated+=delegate {chrome.Attach(control.Handle);};
            control.HandleDestroyed+=delegate {chrome.ReleaseHandle();};
            if(control.IsHandleCreated)chrome.Attach(control.Handle);
        }
        void Attach(IntPtr handle)
        {
            AssignHandle(handle);
            // The themed scrollbar's hover animation paints outside WM_PAINT and
            // can overwrite our dark chrome later. Disable that theme on this
            // owner-painted control, retaining the native scrollbar interaction.
            SetWindowTheme(handle,"","");
            PaintBars();
        }
        protected override void WndProc(ref Message m)
        {
            if(m.Msg==0x0085){PaintBars();m.Result=IntPtr.Zero;return;}
            base.WndProc(ref m);
            if(m.Msg==0x000F||m.Msg==0x0085||m.Msg==0x0114||m.Msg==0x0115||m.Msg==0x020A||m.Msg==0x020E||
                m.Msg==0x00A0||m.Msg==0x02A2||m.Msg==0x00A1||m.Msg==0x00A2||m.Msg==0x0200||
                m.Msg==0x0202||m.Msg==0x0215||m.Msg==0x0005||m.Msg==0x0113||m.Msg==0x031A)
                PaintBars();
        }
        void PaintBars()
        {
            R window;if(!GetWindowRect(Handle,out window))return;
            IntPtr dc=GetWindowDC(Handle);if(dc==IntPtr.Zero)return;
            try
            {
                using(var g=Graphics.FromHdc(dc))
                {
                    Draw(g,window,-5,true);Draw(g,window,-6,false);
                }
            }
            finally {ReleaseDC(Handle,dc);}
        }
        void Draw(Graphics g,R window,int id,bool vertical)
        {
            var bar=new Bar {Size=Marshal.SizeOf(typeof(Bar)),State=new uint[6]};
            if(!GetScrollBarInfo(Handle,id,ref bar)||(bar.State[0]&0x8000)!=0)return;
            var r=Rectangle.FromLTRB(bar.Bounds.Left-window.Left,bar.Bounds.Top-window.Top,bar.Bounds.Right-window.Left,bar.Bounds.Bottom-window.Top);
            if(r.Width<=0||r.Height<=0)return;
            using(var black=new SolidBrush(Color.FromArgb(5,10,15)))g.FillRectangle(black,r);
            int center=vertical?r.Left+r.Width/2:r.Top+r.Height/2;
            using(var pen=new Pen(SidebarTheme.Muted,1.5f))
            {
                int a=vertical?r.Top+bar.Line/2:r.Left+bar.Line/2;
                int b=vertical?r.Bottom-bar.Line/2:r.Right-bar.Line/2;
                if(vertical)
                {
                    g.DrawLines(pen,new[]{new Point(center-3,a+2),new Point(center,a-1),new Point(center+3,a+2)});
                    g.DrawLines(pen,new[]{new Point(center-3,b-2),new Point(center,b+1),new Point(center+3,b-2)});
                }
                else
                {
                    g.DrawLines(pen,new[]{new Point(a+2,center-3),new Point(a-1,center),new Point(a+2,center+3)});
                    g.DrawLines(pen,new[]{new Point(b-2,center-3),new Point(b+1,center),new Point(b-2,center+3)});
                }
            }
            if(bar.ThumbBottom>bar.ThumbTop)
            {
                var thumb=vertical?new Rectangle(r.Left+4,r.Top+bar.ThumbTop,Math.Max(2,r.Width-8),bar.ThumbBottom-bar.ThumbTop):new Rectangle(r.Left+bar.ThumbTop,r.Top+4,bar.ThumbBottom-bar.ThumbTop,Math.Max(2,r.Height-8));
                using(var brush=new SolidBrush(Color.FromArgb(64,79,93)))g.FillRectangle(brush,thumb);
            }
        }
    }
    sealed class TradeReview : Control
    {
        const TextFormatFlags Wrap=TextFormatFlags.NoPadding|TextFormatFlags.WordBreak|TextFormatFlags.TextBoxControl;
        string[] Blocks {get{return Text.Split(new[]{"\r\n\r\n"},StringSplitOptions.None);}}
        string Heading {get{return Blocks.Length>0?Blocks[0].Replace(" - review before entry",""):"Review trade";}}
        bool IsBuy {get{return Heading.StartsWith("BUY ",StringComparison.Ordinal);}}
        string Formula {get{return IsBuy
            ? "Optional baseline SL: nearest support's lower edge minus 0.5 completed-candle ATR."
            : "Optional baseline SL: nearest resistance's upper edge plus spread and 0.5 completed-candle ATR.";}}
        const string Terms="Planned loss is capped at 1% of balance; lots round down. Target is 2× the stop distance, rounded outward to the broker tick. On confirmation, the stop stays fixed; the target resets to 2R from the fresh quote and lots can only decrease.";
        string Warning {get{
            string source=Blocks.Length>3?Blocks[3]:"";
            const string old="High risk: losses can exceed the planned 1%. SL stays fixed; TP is recalculated to 2R at confirmation. Lots may decrease. Opposing zones do not veto entry.";
            return "Losses can exceed the planned 1% through slippage, gaps and costs."+(source.Length>0&&source!=old?" "+source:"");
        }}
        public TradeReview(){DoubleBuffered=true;Font=SidebarTheme.Body;BackColor=SidebarTheme.Surface;AccessibleRole=AccessibleRole.StaticText;}
        protected override void OnTextChanged(EventArgs e){base.OnTextChanged(e);AccessibleName=Text+" "+Formula+" "+Terms;Invalidate();}
        int TextHeight(string text,int width){return TextRenderer.MeasureText(text,SidebarTheme.Body,new Size(Math.Max(1,width),Int32.MaxValue),Wrap).Height;}
        int Rows(int width){return width>=480?2:3;}
        public int Measure(int width){int inner=width-32;return 74+Rows(width)*56+18+TextHeight(Formula,inner)+8+TextHeight(Terms,inner)+24+TextHeight(Warning,inner)+18+TextHeight("Manual entry · AI/news approval is not required. Opposing zones are informational.",inner)+38;}
        string[] Values()
        {
            var result=new[]{"—","—","—","—","—","2R"};
            string[] parts=Blocks.Length>1?Blocks[1].Split('|'):new string[0];
            foreach(string raw in parts){string p=raw.Trim();double lots;
                if(p.StartsWith("Entry "))result[0]=p.Substring(6);
                else if(p.StartsWith("SL "))result[1]=p.Substring(3);
                else if(p.StartsWith("TP "))result[2]=p.Substring(3);
                else if(p.EndsWith(" lots")&&SidebarTheme.Num(p.Substring(0,p.Length-5),out lots))result[3]=lots.ToString("0.00######",CultureInfo.InvariantCulture);
                else if(p.EndsWith("% risk"))result[4]=p.Replace(" risk","");
            }return result;
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);var g=e.Graphics;g.SmoothingMode=SmoothingMode.AntiAlias;
            SidebarTheme.Fill(g,new Rectangle(0,0,Width-1,Height-1),10,SidebarTheme.Surface,SidebarTheme.Line);
            Color side=IsBuy?SidebarTheme.Buy:SidebarTheme.Sell;
            TextRenderer.DrawText(g,"REVIEW MANUAL TRADE",SidebarTheme.Small,new Rectangle(16,14,Width-32,18),SidebarTheme.Muted,SidebarTheme.Left);
            TextRenderer.DrawText(g,Heading,SidebarTheme.Title,new Rectangle(16,35,Width-32,30),side,SidebarTheme.Left);
            string[] labels={"Entry estimate","Stop loss","Target estimate","Volume · lots","Planned risk","Reward / risk"};string[] values=Values();
            int cols=Rows(Width)==2?3:2,cell=(Width-32)/cols,y=74;
            for(int i=0;i<6;i++){
                int x=16+(i%cols)*cell,top=y+(i/cols)*56;
                TextRenderer.DrawText(g,labels[i],SidebarTheme.Small,new Rectangle(x,top,cell-8,18),SidebarTheme.Muted,SidebarTheme.Left);
                TextRenderer.DrawText(g,values[i],SidebarTheme.Value,new Rectangle(x,top+20,cell-8,24),SidebarTheme.Text,SidebarTheme.Left);
            }
            y+=Rows(Width)*56;
            using(var pen=new Pen(SidebarTheme.Line))g.DrawLine(pen,16,y,Width-16,y);
            y+=18;int inner=Width-32,h=TextHeight(Formula,inner);
            TextRenderer.DrawText(g,Formula,SidebarTheme.Body,new Rectangle(16,y,inner,h),SidebarTheme.Text,Wrap);y+=h+8;
            h=TextHeight(Terms,inner);TextRenderer.DrawText(g,Terms,SidebarTheme.Body,new Rectangle(16,y,inner,h),SidebarTheme.Muted,Wrap);y+=h+24;
            TextRenderer.DrawText(g,"HIGH RISK",SidebarTheme.Semi,new Rectangle(16,y-7,inner,20),SidebarTheme.Warn,SidebarTheme.Left);y+=18;
            h=TextHeight(Warning,inner);TextRenderer.DrawText(g,Warning,SidebarTheme.Body,new Rectangle(16,y,inner,h),SidebarTheme.Warn,Wrap);y+=h+18;
            string note="Manual entry · AI/news approval is not required. Opposing zones are informational.";
            h=TextHeight(note,inner);TextRenderer.DrawText(g,note,SidebarTheme.Body,new Rectangle(16,y,inner,h),SidebarTheme.Muted,Wrap);
        }
    }
    class BufferedListView : ListView
    {
        readonly WatchHeader header;
        public BufferedListView() {DoubleBuffered=true;DarkScrollChrome.Install(this);header=new WatchHeader(this);}
        protected override void OnHandleCreated(EventArgs e) {base.OnHandleCreated(e);header.Attach();}
        protected override void OnHandleDestroyed(EventArgs e) {header.ReleaseHandle();base.OnHandleDestroyed(e);}
        sealed class WatchHeader : NativeWindow
        {
            readonly ListView list;
            [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h,uint m,IntPtr w,IntPtr l);
            [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
            [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h,IntPtr dc);
            [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h,out Bounds r);
            [StructLayout(LayoutKind.Sequential)] struct Bounds {public int Left,Top,Right,Bottom;}
            [StructLayout(LayoutKind.Sequential)] struct HeaderLayout {public IntPtr Rectangle,Position;}
            [StructLayout(LayoutKind.Sequential)] struct WindowPosition {public IntPtr Window,After;public int X,Y,Width,Height;public uint Flags;}
            public WatchHeader(ListView owner){list=owner;}
            public void Attach(){IntPtr h=SendMessage(list.Handle,0x101F,IntPtr.Zero,IntPtr.Zero);if(h!=IntPtr.Zero)AssignHandle(h);}
            protected override void WndProc(ref Message m)
            {
                base.WndProc(ref m);
                if(m.Msg==0x1205&&m.LParam!=IntPtr.Zero)
                {
                    var layout=(HeaderLayout)Marshal.PtrToStructure(m.LParam,typeof(HeaderLayout));
                    var rect=(Bounds)Marshal.PtrToStructure(layout.Rectangle,typeof(Bounds));
                    var pos=(WindowPosition)Marshal.PtrToStructure(layout.Position,typeof(WindowPosition));
                    rect.Top+=28-pos.Height;pos.Height=28;
                    Marshal.StructureToPtr(rect,layout.Rectangle,false);Marshal.StructureToPtr(pos,layout.Position,false);
                }
                if(m.Msg!=0x000F&&m.Msg!=0x0317&&m.Msg!=0x0318)return;
                bool supplied=m.Msg!=0x000F&&m.WParam!=IntPtr.Zero;
                IntPtr dc=supplied?m.WParam:GetDC(Handle);if(dc==IntPtr.Zero)return;
                try {
                    Bounds r;if(!GetClientRect(Handle,out r))return;
                    using(var g=Graphics.FromHdc(dc)) {
                        g.Clear(Color.FromArgb(10,17,23));int x=0;
                        foreach(ColumnHeader column in list.Columns) {
                            using(var pen=new Pen(SidebarTheme.Line))g.DrawLine(pen,x,r.Bottom-1,x+column.Width,r.Bottom-1);
                            TextRenderer.DrawText(g,column.Text.ToUpperInvariant(),SidebarTheme.Small,new Rectangle(x+6,0,Math.Max(1,column.Width-12),r.Bottom),SidebarTheme.Dim,column.Index==0?SidebarTheme.Left:SidebarTheme.Right);
                            x+=column.Width;
                        }
                    }
                } finally {if(!supplied)ReleaseDC(Handle,dc);}
            }
        }
    }

    class Canvas : Panel { public Canvas() {DoubleBuffered=true;ResizeRedraw=true;} }
    class WatchSplitter : Canvas
    {
        public WatchSplitter(){SetStyle(ControlStyles.Selectable,true);TabStop=true;}
        protected override bool IsInputKey(Keys keyData){Keys k=keyData&Keys.KeyCode;return k==Keys.Up||k==Keys.Down||base.IsInputKey(keyData);}
    }

    // Sell / Buy card with live sparkline and its own action button. Still an ordinary Button for
    // keyboard focus, accessibility and the existing review handlers.
    class QuoteButton : Button
    {
        public string Side="", Price="--", Spread="", ActionText="", Age="--", Change="--";
        public bool Ready, Down;
        public Color Accent, Fill;
        public List<double> Spark=new List<double>();
        bool hover;
        public QuoteButton(){DoubleBuffered=true;FlatStyle=FlatStyle.Flat;FlatAppearance.BorderSize=0;}
        protected override void OnMouseEnter(EventArgs e){hover=true;Invalidate();base.OnMouseEnter(e);}
        protected override void OnMouseLeave(EventArgs e){hover=false;Invalidate();base.OnMouseLeave(e);}
        void DrawSpark(Graphics g,Rectangle r,Color ink)
        {
            using(var grid=new Pen(Color.FromArgb(25,SidebarTheme.Muted)))
            {
                for(int i=1;i<3;i++)g.DrawLine(grid,r.Left,r.Top+i*r.Height/3,r.Right,r.Top+i*r.Height/3);
                for(int i=1;i<4;i++)g.DrawLine(grid,r.Left+i*r.Width/4,r.Top,r.Left+i*r.Width/4,r.Bottom);
            }
            using(var pen=new Pen(SidebarTheme.Line))g.DrawLine(pen,r.Left,r.Bottom,r.Right,r.Bottom);
            if(Spark.Count<2){TextRenderer.DrawText(g,"Collecting quotes",SidebarTheme.Small,r,SidebarTheme.Dim,SidebarTheme.Center);return;}
            double lo=Double.MaxValue,hi=Double.MinValue;
            foreach(double v in Spark){lo=Math.Min(lo,v);hi=Math.Max(hi,v);}
            double range=Math.Max(hi-lo,Math.Pow(10,-SidebarTheme.Digits(Price))*2);
            var points=new PointF[Spark.Count];
            for(int i=0;i<points.Length;i++)points[i]=new PointF(r.Left+i*r.Width/(float)(points.Length-1),r.Bottom-4-(float)((Spark[i]-lo)/range)*(r.Height-8));
            using(var pen=new Pen(ink,2f){LineJoin=LineJoin.Round})g.DrawLines(pen,points);
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;Fx.Hq(g);g.Clear(Parent==null?SidebarTheme.Bg:Parent.BackColor);
            if(Width<40||Height<100)return;
            Color ink=Enabled?Accent:SidebarTheme.Muted;
            var card=new Rectangle(0,0,Width-1,Height-1);
            using(var path=SidebarTheme.Round(card,10))
            {
                using(var brush=new LinearGradientBrush(card,Color.FromArgb(25,41,52),Color.FromArgb(13,23,30),155f))g.FillPath(brush,path);
                using(var pen=new Pen(Down?Color.FromArgb(103,54,68):Color.FromArgb(40,93,85)))g.DrawPath(pen,path);
            }
            bool compact=Width<220;int badge=compact?24:30;
            var badgeRect=new Rectangle(12,12,badge,badge);
            SidebarTheme.Fill(g,badgeRect,7,Down?Color.FromArgb(75,24,34):Color.FromArgb(11,59,53),Color.Transparent);
            Icons.Arrow(g,new Rectangle(12+(badge-17)/2,12+(badge-17)/2,17,17),ink,Down);
            string title=Down?"SELL":"BUY",suffix=Down?" / BID":" / ASK";
            int titleX=12+badge+8;
            SidebarTheme.Label(g,title,new Rectangle(titleX,12,compact?34:40,badge),ink,compact?8f:9.75f,true,false);
            SidebarTheme.Label(g,suffix,new Rectangle(titleX+(compact?32:38),12,46,badge),SidebarTheme.Muted,compact?7f:8.25f,false,false);
            string spread=Spread.Length>0?"Spread "+Spread:"Spread --";
            int sw=Math.Min(101,TextRenderer.MeasureText(spread,SidebarTheme.Small).Width+12);
            var pill=compact?new Rectangle(12,44,Math.Min(Width-24,sw),22):new Rectangle(Width-sw-12,15,sw,22);
            SidebarTheme.Fill(g,pill,11,Color.FromArgb(15,27,35),SidebarTheme.Line);
            TextRenderer.DrawText(g,spread,SidebarTheme.Small,pill,SidebarTheme.Muted,SidebarTheme.Center);
            int py=compact?71:55;float size=compact?25.5f:31.5f;
            while(size>9f){using(var f=new Font("Consolas",size,FontStyle.Bold))if(TextRenderer.MeasureText(g,Price,f,Size.Empty,TextFormatFlags.NoPadding).Width<=Width-24)break;size-=0.5f;}
            SidebarTheme.Label(g,Price,new Rectangle(12,py,Width-24,44),Enabled?Color.FromArgb(248,252,255):SidebarTheme.Muted,size,true,true);
            SidebarTheme.Label(g,Age=="--"?"Quote unavailable":"Updated "+Age+"s ago",new Rectangle(12,py+46,Width-24,17),SidebarTheme.Muted,7.5f,false,false);
            if(Width>=220)TextRenderer.DrawText(g,Change,SidebarTheme.Small,new Rectangle(Width-66,py+46,54,17),SidebarTheme.Muted,SidebarTheme.Right);
            var spark=new Rectangle(12,Height-111,Width-24,48);DrawSpark(g,spark,ink);
            var btn=new Rectangle(10,Height-53,Width-20,42);
            bool ready=Enabled&&Ready;
            Color fill=ready?(Down?Color.FromArgb(93,30,43):Color.FromArgb(18,76,67)):SidebarTheme.Surface;
            if(hover&&ready)fill=Fx.Lift(fill,9);
            SidebarTheme.Fill(g,btn,7,fill,ready?(Down?Color.FromArgb(168,81,97):Color.FromArgb(49,138,123)):SidebarTheme.Line);
            TextRenderer.DrawText(g,Enabled&&!Ready?"Why blocked":ready?"Review "+title:ActionText,SidebarTheme.Semi,btn,ready?Color.White:SidebarTheme.Muted,SidebarTheme.Center);
            if(Focused)ControlPaint.DrawFocusRectangle(g,new Rectangle(5,5,Width-11,Height-11),ink,Fill);
        }
    }

    class SymbolBar : Control
    {
        public string Symbol="", Frame="", Account="";
        public List<double> Spark=new List<double>();
        public bool Live;
        public event Action GearClicked;
        Rectangle gear;
        public SymbolBar() {DoubleBuffered=true;}
        protected override void OnMouseDown(MouseEventArgs e) {if(gear.Contains(e.Location)&&GearClicked!=null)GearClicked();base.OnMouseDown(e);}
        protected override void OnMouseMove(MouseEventArgs e) {Cursor=gear.Contains(e.Location)?Cursors.Hand:Cursors.Default;base.OnMouseMove(e);}
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;Fx.Hq(g);g.Clear(SidebarTheme.Bg);
            SidebarTheme.Fill(g,new Rectangle(8,5,40,38),7,SidebarTheme.Surface,SidebarTheme.Line);
            Icons.Asset(g,Symbol,new Rectangle(14,10,28,28));
            int titleWidth=Math.Min(Width-155,TextRenderer.MeasureText(g,Symbol,SidebarTheme.Semi,Size.Empty,TextFormatFlags.NoPadding).Width+8);
            TextRenderer.DrawText(g,Symbol,SidebarTheme.Semi,new Rectangle(60,4,titleWidth,25),SidebarTheme.Text,SidebarTheme.Left);
            var frame=new Rectangle(60+titleWidth+4,6,54,22);
            SidebarTheme.Fill(g,frame,5,SidebarTheme.Surface,SidebarTheme.Line);
            TextRenderer.DrawText(g,Frame,SidebarTheme.Small,new Rectangle(frame.X+7,frame.Y,32,22),SidebarTheme.Muted,SidebarTheme.Left);
            Fx.Dot(g,frame.Right-9,frame.Y+11,3f,Live?SidebarTheme.Buy:SidebarTheme.Muted,Live);
            if(Width>=500&&Spark.Count>1) {
                var chart=new Rectangle(Math.Max(340,Width-205),8,Math.Min(160,Width-390),30);
                double lo=Double.MaxValue,hi=Double.MinValue;foreach(double v in Spark){lo=Math.Min(lo,v);hi=Math.Max(hi,v);}
                double span=Math.Max(hi-lo,0.000001);var points=new PointF[Spark.Count];
                for(int i=0;i<points.Length;i++)points[i]=new PointF(chart.X+i*chart.Width/(float)(points.Length-1),chart.Bottom-3-(float)((Spark[i]-lo)/span)*(chart.Height-6));
                {using(var glow=new Pen(Color.FromArgb(38,247,190,54),5f))g.DrawCurve(glow,points,0.3f);using(var pen=new Pen(Color.FromArgb(222,182,64),1.6f){LineJoin=LineJoin.Round})g.DrawCurve(pen,points,0.3f);}
            }
            TextRenderer.DrawText(g,"ACCOUNT "+Account+"   |   MANUAL ENTRY",SidebarTheme.Small,new Rectangle(60,29,Width-104,18),SidebarTheme.Muted,SidebarTheme.Left);
            gear=new Rectangle(Width-34,12,22,22);Icons.Gear(g,gear,SidebarTheme.Accent);
            using(var p=new Pen(SidebarTheme.Line))g.DrawLine(p,0,Height-1,Width,Height-1);
        }
    }

    class TabBar : Control
    {
        static readonly string[] Names={"TRADE","ZONES","CHECKS","INFO"};
        public int Active;
        public event Action<int> Changed;
        public TabBar() {DoubleBuffered=true;Cursor=Cursors.Hand;TabStop=true;SetStyle(ControlStyles.Selectable,true);AccessibleRole=AccessibleRole.PageTabList;Set(0);}
        public void Set(int i) {i=Math.Max(0,Math.Min(Names.Length-1,i));Active=i;AccessibleName="Sidebar tabs. Selected: "+Names[i]+". Use Left and Right arrows, Home or End.";Invalidate();}
        protected override bool IsInputKey(Keys keyData)
        {
            Keys k=keyData&Keys.KeyCode;
            return k==Keys.Left||k==Keys.Right||k==Keys.Home||k==Keys.End||base.IsInputKey(keyData);
        }
        protected override void OnKeyDown(KeyEventArgs e)
        {
            if(!Enabled)return;
            int i=Active;
            if(e.KeyCode==Keys.Left)i=(Active+Names.Length-1)%Names.Length;
            else if(e.KeyCode==Keys.Right)i=(Active+1)%Names.Length;
            else if(e.KeyCode==Keys.Home)i=0;
            else if(e.KeyCode==Keys.End)i=Names.Length-1;
            else {base.OnKeyDown(e);return;}
            if(i!=Active){Set(i);if(Changed!=null)Changed(i);}
            e.Handled=true;e.SuppressKeyPress=true;
        }
        protected override void OnGotFocus(EventArgs e) {base.OnGotFocus(e);Invalidate();}
        protected override void OnLostFocus(EventArgs e) {base.OnLostFocus(e);Invalidate();}
        protected override void OnMouseDown(MouseEventArgs e)
        {
            Focus();int i=Math.Max(0,Math.Min(Names.Length-1,e.X*Names.Length/Math.Max(1,Width)));
            if(i!=Active){Set(i);if(Changed!=null)Changed(i);}
            base.OnMouseDown(e);
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;g.Clear(SidebarTheme.Deep);int w=Width/Names.Length;
            for(int i=0;i<Names.Length;i++)
            {
                var r=new Rectangle(i*w,0,i==3?Width-i*w:w,Height-1);
                if(i==Active)using(var brush=new SolidBrush(Color.FromArgb(16,28,37)))g.FillRectangle(brush,r);
                using(var font=new Font("Segoe UI",8.25f,FontStyle.Bold))TextRenderer.DrawText(g,Names[i],font,r,i==Active?SidebarTheme.Accent:SidebarTheme.Muted,SidebarTheme.Center);
                if(i==Active)using(var brush=new SolidBrush(SidebarTheme.Accent))g.FillRectangle(brush,r.Left,Height-3,r.Width,2);
            }
            using(var pen=new Pen(SidebarTheme.Line))g.DrawLine(pen,0,Height-1,Width,Height-1);
            if(Focused)ControlPaint.DrawFocusRectangle(g,new Rectangle(Active*w+4,4,w-8,Height-9),SidebarTheme.Accent,SidebarTheme.Deep);
        }
    }

    // Lot size, risk, SL and TP for whichever side the pointer last touched.
    class StatStrip : Control
    {
        public string Lot="--", Risk="--", Sl="--", Tp="--", Side="Sell",Budget="--",SlDistance="--",TpDistance="--";
        public Color Edge=SidebarTheme.Sell;
        public StatStrip(){DoubleBuffered=true;}
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;Fx.Hq(g);g.Clear(SidebarTheme.Bg);
            SidebarTheme.Fill(g,new Rectangle(0,0,Width-1,Height+12),9,SidebarTheme.Surface,SidebarTheme.Line);
            SidebarTheme.Label(g,"SELECTED PLAN · "+Side.ToUpperInvariant(),new Rectangle(12,0,Width-24,38),SidebarTheme.Text,9f,true,false);
            if(Width>=440)TextRenderer.DrawText(g,"Structure-based preview",SidebarTheme.Small,new Rectangle(Width-165,0,153,38),SidebarTheme.Muted,SidebarTheme.Right);
            using(var pen=new Pen(SidebarTheme.Line))g.DrawLine(pen,0,38,Width,38);
            string[] labels={"Volume","Planned risk","Stop loss","Target · 2R"},values={Lot=="--"?"--":Lot+" lots",Risk,Sl,Tp},notes={"Rounded down",Budget+" cap",SlDistance,TpDistance};
            int cols=Width<390?2:4,cw=Width/cols;
            for(int i=0;i<4;i++)
            {
                int x=i%cols*cw,y=39+i/cols*71;
                if(i%cols!=0)using(var pen=new Pen(SidebarTheme.Line))g.DrawLine(pen,x,y,x,y+71);
                if(i>=cols)using(var pen=new Pen(SidebarTheme.Line))g.DrawLine(pen,x,y,x+cw,y);
                SidebarTheme.Label(g,labels[i],new Rectangle(x+11,y+8,cw-18,15),SidebarTheme.Muted,7.5f,false,false);
                SidebarTheme.Label(g,values[i],new Rectangle(x+11,y+26,cw-18,19),SidebarTheme.Text,10.5f,true,true);
                SidebarTheme.Label(g,notes[i],new Rectangle(x+11,y+47,cw-18,14),SidebarTheme.Dim,6.75f,false,false);
            }
        }
    }

    class StructureView : Control
    {
        public string Bars="", Support="", Resistance="";
        public double Price=Double.NaN;
        public bool ShowBar, Collapsed;
        public event Action Toggled;
        public StructureView() {DoubleBuffered=true;}
        public int PreferredHeight {get{return Collapsed?38:196+(ShowBar?38:0);}}
        protected override void OnMouseDown(MouseEventArgs e) {if(e.Y<28){Collapsed=!Collapsed;if(Toggled!=null)Toggled();}base.OnMouseDown(e);}
        protected override void OnMouseMove(MouseEventArgs e) {Cursor=e.Y<28?Cursors.Hand:Cursors.Default;base.OnMouseMove(e);}
        static bool Range(string s,out double lo,out double hi)
        {
            lo=hi=0;if(String.IsNullOrEmpty(s))return false;
            string[] p=s.Split(new[]{'-','\u2013'},StringSplitOptions.RemoveEmptyEntries);
            return p.Length>=2&&SidebarTheme.Num(p[0].Trim(),out lo)&&SidebarTheme.Num(p[1].Trim(),out hi);
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;Fx.Hq(g);g.Clear(SidebarTheme.Bg);
            SidebarTheme.Fill(g,new Rectangle(0,0,Width-1,Height-1),9,SidebarTheme.Surface,SidebarTheme.Line);
            SidebarTheme.Label(g,"MARKET STRUCTURE",new Rectangle(12,0,Width-38,38),SidebarTheme.Text,9f,true,false);
            if(Width>=420)TextRenderer.DrawText(g,Bars,SidebarTheme.Small,new Rectangle(Width-190,0,162,38),SidebarTheme.Muted,SidebarTheme.Right);
            using(var p=new Pen(SidebarTheme.Muted,1.4f))g.DrawLines(p,new[]{new Point(Width-23,17),new Point(Width-19,Collapsed?21:13),new Point(Width-15,17)});
            if(Collapsed)return;
            using(var p=new Pen(SidebarTheme.Line))g.DrawLine(p,0,38,Width,38);
            int y=50;if(ShowBar){DrawBar(g,y);y+=38;}
            Row(g,"Resistance",Resistance,SidebarTheme.Sell,y);Row(g,"Support",Support,SidebarTheme.Buy,y+47);
            int fy=y+96;
            SidebarTheme.Label(g,Width<420?Bars:"Merged planner + overlay zones",new Rectangle(12,fy,Width-24,18),SidebarTheme.Buy,7.5f,false,false);
            SidebarTheme.Label(g,"Older active zones retained · Forming candle excluded",new Rectangle(12,fy+21,Width-24,18),SidebarTheme.Muted,7.5f,false,false);
        }
        void Row(Graphics g,string name,string range,Color edge,int y)
        {
            var r=new Rectangle(12,y,Width-25,40);
            SidebarTheme.Fill(g,r,7,Color.FromArgb(16,27,34),SidebarTheme.Line);
            using(var pen=new Pen(edge,3f))g.DrawLine(pen,13,y+6,13,y+34);
            int labelWidth=Width<380?73:94;
            SidebarTheme.Label(g,name,new Rectangle(24,y,labelWidth,40),SidebarTheme.Muted,8.25f,false,false);
            SidebarTheme.Label(g,range,new Rectangle(24+labelWidth,y,Width-labelWidth-48,40),SidebarTheme.Text,9f,true,true);
        }
        void DrawBar(Graphics g,int y)
        {
            double sl,sh,rl,rh;bool hs=Range(Support,out sl,out sh),hr=Range(Resistance,out rl,out rh);
            var bar=new Rectangle(0,y,Width-1,22);
            SidebarTheme.Fill(g,bar,6,SidebarTheme.Surface,SidebarTheme.Line);
            if(!hs&&!hr)return;
            double lo=Double.MaxValue,hi=Double.MinValue;
            if(hs){lo=Math.Min(lo,sl);hi=Math.Max(hi,sh);}
            if(hr){lo=Math.Min(lo,rl);hi=Math.Max(hi,rh);}
            if(!Double.IsNaN(Price)){lo=Math.Min(lo,Price);hi=Math.Max(hi,Price);}
            double pad=Math.Max((hi-lo)*0.08,0.01);lo-=pad;hi+=pad;
            Func<double,int> X=v=>bar.X+(int)Math.Round((v-lo)/(hi-lo)*bar.Width);
            if(hs)Zone(g,X(sl),X(sh),bar,SidebarTheme.Buy,true);
            if(hr)Zone(g,X(rl),X(rh),bar,SidebarTheme.Sell,false);
            if(!Double.IsNaN(Price))
            {
                int px=X(Price);
                {using(var halo=new Pen(Color.FromArgb(46,255,255,255),7f))g.DrawLine(halo,px,bar.Y-3,px,bar.Bottom+3);using(var pen=new Pen(Color.White,2f){StartCap=LineCap.Round,EndCap=LineCap.Round})g.DrawLine(pen,px,bar.Y-3,px,bar.Bottom+3);}
            }
        }
        static void Zone(Graphics g,int x1,int x2,Rectangle bar,Color c,bool edgeRight)
        {
            x2=Math.Max(x2,x1+4);
            var r=new Rectangle(x1,bar.Y+1,x2-x1,bar.Height-2);
            using(var b=new LinearGradientBrush(r,Color.FromArgb(edgeRight?26:132,c),Color.FromArgb(edgeRight?132:26,c),0f))g.FillRectangle(b,r);
            using(var b=new SolidBrush(c))g.FillRectangle(b,edgeRight?r.Right-2:r.X,r.Y,2,r.Height);
        }
    }

    class SessionStatus : Control
    {
        public string Session="",EntryStatus="BLOCKED",QuoteAge="--",Account="--";
        public bool Live,Connected;
        public SessionStatus(){DoubleBuffered=true;}
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;Fx.Hq(g);g.Clear(SidebarTheme.Deep);
            string[] labels={"MT5 CONNECTION","BROKER QUOTE","EXECUTION","ACCOUNT"};
            string[] values={Connected?"Connected":"Waiting",Live?(QuoteAge=="--"?"Live":"Live · "+QuoteAge+"s"):"Waiting","Manual · "+(Live?EntryStatus:"WAITING"),Account};
            int cols=Width<400&&Height>=80?2:4,cw=(Width-24-(cols-1)*6)/cols;
            for(int i=0;i<4;i++)
            {
                int x=12+(i%cols)*(cw+6),y=1+(i/cols)*50;var r=new Rectangle(x,y,cw,44);
                SidebarTheme.Fill(g,r,6,Color.FromArgb(16,27,34),SidebarTheme.Line);
                Color dot=i==3?SidebarTheme.Warn:(i==0?Connected:Live)?SidebarTheme.Buy:SidebarTheme.Dim;
                Fx.Dot(g,x+11,y+22,3.5f,dot,false);
                SidebarTheme.Label(g,labels[i],new Rectangle(x+22,y+5,cw-27,13),SidebarTheme.Dim,6.75f,false,false);
                SidebarTheme.Label(g,values[i],new Rectangle(x+22,y+19,cw-27,18),SidebarTheme.Text,8.25f,true,false);
            }
            using(var p=new Pen(SidebarTheme.Line))g.DrawLine(p,0,Height-1,Width,Height-1);
        }
    }

    // Amber notice with its own wrapped-text measurement, so it never clips.
    class Callout : Control
    {
        public Callout(){DoubleBuffered=true;}
        public int Measure(int w)
        {
            var size=TextRenderer.MeasureText(Text,SidebarTheme.Body,new Size(Math.Max(60,w-58),0),TextFormatFlags.WordBreak|TextFormatFlags.NoPadding);
            return Math.Max(65,size.Height+40);
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;Fx.Hq(g);g.Clear(Parent==null?SidebarTheme.Bg:Parent.BackColor);
            SidebarTheme.Fill(g,new Rectangle(0,0,Width-1,Height-1),8,Color.FromArgb(44,39,24),Color.FromArgb(107,89,44));
            using(var p=new Pen(SidebarTheme.Warn,1.4f))g.DrawPolygon(p,new[]{new Point(20,12),new Point(11,29),new Point(29,29)});
            TextRenderer.DrawText(g,"!",SidebarTheme.Semi,new Rectangle(12,14,17,15),SidebarTheme.Warn,SidebarTheme.Center);
            SidebarTheme.Label(g,"MANUAL EXECUTION ONLY",new Rectangle(45,8,Width-57,18),Color.FromArgb(247,216,137),8.25f,true,false);
            TextRenderer.DrawText(g,Text,SidebarTheme.Body,new Rectangle(45,29,Width-57,Height-35),Color.FromArgb(231,201,120),TextFormatFlags.WordBreak|TextFormatFlags.NoPadding);
        }
    }

    class MarketBar : Control
    {
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr SendMessage(IntPtr h,uint message,IntPtr w,string text);
        public event Action RefreshClicked, AddClicked, SearchChanged;
        readonly TextBox search=new TextBox();
        public string Query {get{return search.Text.Trim();}}
        public MarketBar() {
            DoubleBuffered=true;
            search.BorderStyle=BorderStyle.None;search.BackColor=SidebarTheme.Deep;search.ForeColor=SidebarTheme.Text;
            search.Font=SidebarTheme.Small;search.AccessibleName="Search Market Watch symbols";
            search.HandleCreated+=delegate {SendMessage(search.Handle,0x1501,new IntPtr(1),"Search symbol...");};
            search.TextChanged+=delegate {Invalidate();if(SearchChanged!=null)SearchChanged();};Controls.Add(search);
        }
        protected override void OnResize(EventArgs e) {
            base.OnResize(e);int width=Math.Max(48,Math.Min(160,Width-198));
            search.SetBounds(Width-76-width+27,12,width-36,18);Invalidate();
        }
        protected override void OnMouseDown(MouseEventArgs e)
        {
            if(e.X>Width-36){if(AddClicked!=null)AddClicked();}
            else if(e.X>Width-72){if(RefreshClicked!=null)RefreshClicked();}
            base.OnMouseDown(e);
        }
        protected override void OnMouseMove(MouseEventArgs e) {Cursor=e.X>Width-72?Cursors.Hand:Cursors.Default;base.OnMouseMove(e);}
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;Fx.Hq(g);g.Clear(Color.FromArgb(12,22,29));
            SidebarTheme.Label(g,"MARKET WATCH",new Rectangle(8,0,132,Height),SidebarTheme.Text,8.25f,true,false);
            var box=new Rectangle(search.Left-27,5,search.Width+36,28);
            SidebarTheme.Fill(g,box,6,Color.FromArgb(17,30,38),SidebarTheme.Line);
            search.BackColor=Color.FromArgb(17,30,38);
            using(var p=new Pen(SidebarTheme.Muted,1.3f)){g.DrawEllipse(p,box.X+8,12,8,8);g.DrawLine(p,box.X+15,19,box.X+19,23);}
            SidebarTheme.Fill(g,new Rectangle(Width-68,5,28,28),6,Color.FromArgb(17,30,38),SidebarTheme.Line);
            SidebarTheme.Fill(g,new Rectangle(Width-34,5,28,28),6,Color.FromArgb(17,30,38),SidebarTheme.Line);
            Icons.Refresh(g,new Rectangle(Width-62,11,16,16),SidebarTheme.Muted);Icons.Plus(g,new Rectangle(Width-28,11,16,16),SidebarTheme.Muted);
            using(var p=new Pen(SidebarTheme.Line))g.DrawLine(p,0,Height-1,Width,Height-1);
        }
    }

    class ReferenceButton : Button
    {
        bool hover;
        public ReferenceButton(){DoubleBuffered=true;FlatStyle=FlatStyle.Flat;}
        protected override void OnMouseEnter(EventArgs e){hover=true;Invalidate();base.OnMouseEnter(e);}
        protected override void OnMouseLeave(EventArgs e){hover=false;Invalidate();base.OnMouseLeave(e);}
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;Fx.Hq(g);g.Clear(Parent==null?SidebarTheme.Bg:Parent.BackColor);
            SidebarTheme.Fill(g,new Rectangle(0,0,Width-1,Height-1),7,Enabled?(hover?Fx.Lift(BackColor,9):BackColor):Color.FromArgb(23,48,72),FlatAppearance.BorderColor);
            if(Image!=null)g.DrawImage(Image,new Rectangle((Width-Image.Width)/2,(Height-Image.Height)/2,Image.Width,Image.Height));
            else TextRenderer.DrawText(g,Text,Font,ClientRectangle,Enabled?ForeColor:SidebarTheme.Dim,SidebarTheme.Center);
            if(Focused)ControlPaint.DrawFocusRectangle(g,new Rectangle(4,4,Width-9,Height-9));
        }
    }

    class PlanDisclosure : Button
    {
        public PlanDisclosure(){DoubleBuffered=true;FlatStyle=FlatStyle.Flat;FlatAppearance.BorderSize=0;}
        protected override void OnPaint(PaintEventArgs e)
        {
            var g=e.Graphics;Fx.Hq(g);g.Clear(SidebarTheme.Bg);
            SidebarTheme.Fill(g,new Rectangle(0,-12,Width-1,Height+11),9,SidebarTheme.Surface,SidebarTheme.Line);
            TextRenderer.DrawText(g,Text,SidebarTheme.Semi,new Rectangle(12,0,Width-45,Height),SidebarTheme.Text,SidebarTheme.Left);
            TextRenderer.DrawText(g,"⌄",SidebarTheme.Semi,new Rectangle(Width-32,0,20,Height),SidebarTheme.Muted,SidebarTheme.Center);
            if(Focused)ControlPaint.DrawFocusRectangle(g,new Rectangle(4,4,Width-9,Height-9));
        }
    }

    // Native equivalents of the prototype's cards; values come only from the local EA snapshot.
    class SidebarDocument : ScrollableControl
    {
        public string View="checks";
        public Dictionary<string,string> Snapshot=new Dictionary<string,string>();
        string Value(string k){string v;return Snapshot.TryGetValue(k,out v)?v:"";}
        public SidebarDocument(){DoubleBuffered=true;AutoScroll=false;BackColor=SidebarTheme.Bg;AccessibleRole=AccessibleRole.Document;}
        protected override void OnTextChanged(EventArgs e){base.OnTextChanged(e);AccessibleName=Text;UpdateExtent();Invalidate();}
        protected override void OnResize(EventArgs e){base.OnResize(e);UpdateExtent();}
        void UpdateExtent(){Invalidate();}
        public int Measure(int width){return DrawDocument(null,Math.Max(120,width));}
        int TextHeight(string text,int w){return TextRenderer.MeasureText(text,SidebarTheme.Body,new Size(Math.Max(20,w),Int32.MaxValue),TextFormatFlags.WordBreak|TextFormatFlags.NoPadding).Height;}
        void Label(Graphics g,string text,int x,int y,int w,int h,Color color,bool bold)
        {if(g!=null)SidebarTheme.Label(g,text,new Rectangle(x,y,w,h),color,bold?9f:8.25f,bold,false);}
        int Card(Graphics g,string title,string text,int y,int w,bool research)
        {
            int h=48+TextHeight(text,w-26);
            if(g!=null){SidebarTheme.Fill(g,new Rectangle(0,y,w-1,h),8,research?Color.FromArgb(17,29,37):SidebarTheme.Surface,research?Color.FromArgb(66,88,106):SidebarTheme.Line);Label(g,title,12,y+8,w-24,23,SidebarTheme.Text,true);TextRenderer.DrawText(g,text,SidebarTheme.Body,new Rectangle(12,y+37,w-24,h-42),SidebarTheme.Muted,TextFormatFlags.WordBreak|TextFormatFlags.NoPadding);}
            return y+h+10;
        }
        int DrawDocument(Graphics g,int w)
        {
            int y=0;
            if(View=="info")
            {
                Label(g,"ACCOUNT & POLICY",0,y,w,25,SidebarTheme.Text,true);y+=26;
                Label(g,"Current broker account · "+Value("account"),0,y,w,20,SidebarTheme.Muted,false);y+=30;
                int cols=w<390?2:4,cw=w/cols;
                string[] names={"Balance","Equity","Risk cap","Account"},values={Value("balance"),Value("equity"),Value("risk_percent")+"%",Value("account")},notes={Value("currency"),Value("currency"),"Per trade","No silent change"};
                if(g!=null)SidebarTheme.Fill(g,new Rectangle(0,y,w-1,cols==2?144:72),8,SidebarTheme.Surface,SidebarTheme.Line);
                for(int i=0;i<4;i++){int x=i%cols*cw,cy=y+i/cols*72;Label(g,names[i],x+11,cy+8,cw-20,18,SidebarTheme.Muted,false);if(g!=null)SidebarTheme.Label(g,values[i],new Rectangle(x+11,cy+28,cw-20,19),SidebarTheme.Text,10.5f,true,true);Label(g,notes[i],x+11,cy+49,cw-20,16,SidebarTheme.Dim,false);}
                y+=(cols==2?144:72)+10;
                y=Card(g,"Execution policy","All entries are manual. Confirmation retains the reviewed stop, recalculates the target to 2R from the fresh quote, and may only reduce reviewed volume when fresh limits require it.\r\n\r\nPlanned risk is capped at 1% of balance. TP = 2R. Opposing zones and reward space remain informational; they do not veto entry or cap the target.",y,w,false);
                y=Card(g,"Privacy boundary","Private positions and trades are not passed to AI providers. AutoGuard does not correlate news with an account or a trade.",y,w,false);
                y=Card(g,"Optional research · separate from execution","Research has no trade authority. NO TRADE, disagreement, stale review, unavailable provider and quota states describe research only. They never stop, delay or change a manual entry.\r\n\r\nOpen the tracker dashboard for current research. Research statuses are not included in the sidebar snapshot.",y,w,true);
                y=Card(g,"Broker conventions","Spread and stop/target distances use broker points. Market Watch change uses the broker's previous session close; -- means unavailable. Lot sizes retain the broker's volume-step precision.\r\n\r\n"+Value("message"),y,w,false);
                return y;
            }
            if(View=="zones")
            {
                Label(g,"ACTIVE CHART STRUCTURE",0,y,w,26,SidebarTheme.Text,true);y+=27;
                Label(g,Value("history"),0,y,w,22,SidebarTheme.Muted,false);y+=32;
                int count;Int32.TryParse(Value("zone_count"),out count);
                for(int i=0;i<count;i++)
                {
                    string[] p=Value("zone_"+i).Split('|');string line=p[0].Trim();bool support=line.StartsWith("Support",StringComparison.OrdinalIgnoreCase);string name=support?"Support":"Resistance",range=line.StartsWith(name)?line.Substring(name.Length).Trim():line;
                    int h=66;
                    if(g!=null){SidebarTheme.Fill(g,new Rectangle(0,y,w-1,h),7,Color.FromArgb(16,27,34),SidebarTheme.Line);using(var pen=new Pen(support?SidebarTheme.Buy:SidebarTheme.Sell,3))g.DrawLine(pen,1,y+7,1,y+h-7);Label(g,name,12,y+7,80,22,SidebarTheme.Muted,false);SidebarTheme.Label(g,range,new Rectangle(94,y+7,w-106,22),SidebarTheme.Text,9f,true,true);Label(g,p.Length>1?String.Join(" · ",p,1,p.Length-1).Trim():"Active",12,y+34,w-24,22,SidebarTheme.Dim,false);}
                    y+=h+7;
                }
                if(count==0)y=Card(g,"Confirmed structure","Waiting for confirmed structure.",y,w,false);
                return Card(g,"Detection context","Structure detection uses 2,000 completed candles plus confirmation context. All loaded active merged zones remain listed until invalidated. Forming-candle signals are never confirmed. Visual density does not truncate detection history.",y+3,w,false);
            }
            Label(g,"EXECUTION SAFEGUARDS",0,y,w,26,SidebarTheme.Text,true);y+=27;
            Label(g,"Fresh broker and chart checks run again at confirmation.",0,y,w,25,SidebarTheme.Muted,false);y+=35;
            foreach(string raw in Text.Split(new[]{"\r\n","\n"},StringSplitOptions.RemoveEmptyEntries))
            {
                string line=raw.Trim();bool heading=line=="Sell"||line=="Buy"||line.EndsWith(" PLAN"),pass=line.StartsWith("OK:"),block=line.StartsWith("BLOCK:");
                if(heading){Label(g,line.ToUpperInvariant(),0,y+3,w,26,SidebarTheme.Text,true);y+=36;continue;}
                string body=pass?line.Substring(3).Trim():block?line.Substring(6).Trim():line;
                int h=Math.Max(42,TextHeight(body,w-69)+22);
                if(g!=null){SidebarTheme.Fill(g,new Rectangle(0,y,w-1,h),7,SidebarTheme.Surface,SidebarTheme.Line);Color color=pass?SidebarTheme.Buy:block?SidebarTheme.Warn:SidebarTheme.Accent;SidebarTheme.Fill(g,new Rectangle(12,y+12,17,17),8,pass?Color.FromArgb(18,62,56):block?Color.FromArgb(55,43,22):Color.FromArgb(23,52,75),Color.Transparent);TextRenderer.DrawText(g,pass?"✓":block?"!":"i",SidebarTheme.Small,new Rectangle(12,y+11,17,18),color,SidebarTheme.Center);TextRenderer.DrawText(g,body,SidebarTheme.Body,new Rectangle(39,y+11,w-51,h-16),SidebarTheme.Muted,TextFormatFlags.WordBreak|TextFormatFlags.NoPadding);}
                y+=h+7;
            }
            y=Card(g,"SELL baseline (optional)","Nearest resistance upper edge + current spread + 0.5 completed-candle ATR. Your chosen SL controls sizing and fixed 2R TP.",y+3,w,false);
            y=Card(g,"BUY baseline (optional)","Nearest supporting zone lower edge − 0.5 completed-candle ATR. Your chosen SL controls sizing and fixed 2R TP.",y,w,false);
            return y;
        }
        protected override void OnPaint(PaintEventArgs e){base.OnPaint(e);var g=e.Graphics;Fx.Hq(g);g.Clear(SidebarTheme.Bg);var saved=g.Save();g.TranslateTransform(AutoScrollPosition.X,AutoScrollPosition.Y);DrawDocument(g,Math.Max(120,ClientSize.Width));g.Restore(saved);}
    }

    class SidebarForm : Form
    {
        // Composite only standalone previews. The embedded HWND shares a native MFC
        // host: compositing its non-client chrome can copy MT5's menu over our header.
        protected override CreateParams CreateParams
        {
            get {var cp=base.CreateParams;if(TopLevel)cp.ExStyle|=0x02000000;cp.Style|=0x04000000;return cp;}
        }
        protected override void WndProc(ref Message m)
        {
            // A borderless embedded panel has no native menu/frame area. Keep the
            // whole HWND as client space and never paint inherited native chrome.
            // MT5's own HWND still handles its normal menu and Symbols commands.
            if(!TopLevel&&(m.Msg==0x0083||m.Msg==0x0085)) // WM_NCCALCSIZE / WM_NCPAINT
            {m.Result=IntPtr.Zero;return;}
            base.WndProc(ref m);
        }
        [StructLayout(LayoutKind.Sequential)] struct Rect { public int Left,Top,Right,Bottom; }
        [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h,out Rect r);
        [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h,out Rect r);
        [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h,ref Point p);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
        [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h,int cmd);
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
        [DllImport("user32.dll")] static extern bool BringWindowToTop(IntPtr h);
        [DllImport("user32.dll")] static extern bool AttachThreadInput(uint attach,uint attachTo,bool flag);
        [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint id);
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern IntPtr GetParent(IntPtr h);
        [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h,uint command);
        [DllImport("user32.dll",SetLastError=true)] static extern IntPtr SetParent(IntPtr child,IntPtr parent);
        [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h,uint flags);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h,IntPtr after,int x,int y,int width,int height,uint flags);
        [DllImport("user32.dll")] static extern bool RedrawWindow(IntPtr h,IntPtr rect,IntPtr region,uint flags);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h,StringBuilder s,int n);
        [DllImport("user32.dll")] static extern IntPtr SendMessageTimeout(IntPtr h,uint m,IntPtr w,IntPtr l,uint flags,uint timeout,out IntPtr result);
        const uint SmtoBlock=0x0001,SmtoAbortIfHung=0x0002,SmtoErrorOnExit=0x0020;
        const uint DockMessageFlags=SmtoBlock|SmtoAbortIfHung|SmtoErrorOnExit,DockMessageTimeoutMs=200;
        [DllImport("user32.dll")] static extern bool IsChild(IntPtr parent,IntPtr child);
        [DllImport("user32.dll")] static extern IntPtr GetMenu(IntPtr window);
        [DllImport("user32.dll")] static extern IntPtr GetSubMenu(IntPtr menu,int position);
        [DllImport("user32.dll")] static extern int GetMenuItemCount(IntPtr menu);
        [DllImport("user32.dll")] static extern uint GetMenuItemID(IntPtr menu,int position);
        [DllImport("user32.dll")] static extern uint GetMenuState(IntPtr menu,uint item,uint flags);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetMenuString(IntPtr menu,uint item,StringBuilder text,int length,uint flags);
        [DllImport("user32.dll")] static extern bool PostMessage(IntPtr window,uint message,IntPtr w,IntPtr l);
        delegate bool EnumWindowProc(IntPtr h,IntPtr p);
        [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr h,EnumWindowProc callback,IntPtr p);
        string layoutKey="",watchKey="";
        bool layingOut;
        readonly TrayApp app;
        readonly Timer refresh = new Timer();
        readonly ToolTip hints = new ToolTip();
        readonly Panel upper = new Panel(), content = new Panel();
        readonly Canvas header = new Canvas();
        readonly Canvas splitter = new WatchSplitter();
        double watchFraction=0.31;
        readonly Canvas reviewLayer = new Canvas();
        readonly CheckBox riskAck = new CheckBox();
        readonly Button reviewParams = new Button();
        string acknowledgedReview="";
        string acknowledgementScope="";
        double acknowledgedLots;
        bool wasPending;
        Control webSurface;
        bool webReady;
        Action<object> pushWeb;
        readonly Button widthButton = new ReferenceButton();
        readonly ContextMenuStrip widthMenu = new ContextMenuStrip();
        readonly SymbolBar symbolBar = new SymbolBar();
        readonly TabBar tabs = new TabBar();
        readonly MarketBar marketBar = new MarketBar();
        readonly ListView watch = new BufferedListView();
        readonly QuoteButton sell = new QuoteButton(), buy = new QuoteButton();
        readonly StatStrip stats = new StatStrip();
        readonly StructureView structure = new StructureView();
        readonly SessionStatus sessionStatus = new SessionStatus();
        readonly Callout message = new Callout();
        readonly TradeReview review = new TradeReview();
        readonly SidebarDocument checks = new SidebarDocument(), section = new SidebarDocument();
        readonly Button yes, cancel, details;
        readonly Dictionary<Control,bool> want = new Dictionary<Control,bool>();
        readonly List<double> bidHist = new List<double>(), askHist = new List<double>();
        readonly Dictionary<string,string> assetImages = new Dictionary<string,string>();
        string sparkBinding="";
        Dictionary<string,string> state = new Dictionary<string,string>();
        bool expanded, fresh;
        string binding="", dataDir, sel="sell", lastQuoteTime="";
        string lastDockError="";
        int dockedTerminalId;
        bool updatingDock;
        readonly HashSet<IntPtr> pendingDockRequests=new HashSet<IntPtr>();
        IntPtr toolbox=IntPtr.Zero;
        int toolboxOriginalLeft;
        Rectangle? toolboxResizeTarget;
        readonly NativeToolboxStyle toolboxStyle=new NativeToolboxStyle();
        protected override bool ShowWithoutActivation { get { return true; } }
        // Show quietly, but let a deliberate click activate the controls normally.

        public SidebarForm(TrayApp owner)
        {
            app=owner; Text="AutoGuard MT5 Sidebar"; FormBorderStyle=FormBorderStyle.None; ShowInTaskbar=false;
            StartPosition=FormStartPosition.Manual; BackColor=SidebarTheme.Bg; ForeColor=SidebarTheme.Text;
            Font=SidebarTheme.Body; MinimumSize=new Size(260,240); DoubleBuffered=true;

            header.Dock=DockStyle.Top;header.Height=54;header.BackColor=SidebarTheme.Deep;
            header.Paint+=delegate(object sender,PaintEventArgs e) {
                var g=e.Graphics;Fx.Hq(g);g.Clear(SidebarTheme.Deep);
                SidebarTheme.Fill(g,new Rectangle(12,13,30,30),8,Color.FromArgb(16,42,53),SidebarTheme.Accent);
                Icons.Shield(g,new Rectangle(18,18,19,20),SidebarTheme.Accent);
                using(var font=new Font("Segoe UI",header.Width<400?10.5f:12f,FontStyle.Bold)) {
                    TextRenderer.DrawText(g,"AUTO",font,new Rectangle(51,9,49,38),SidebarTheme.Text,SidebarTheme.Left);
                    TextRenderer.DrawText(g,"GUARD",font,new Rectangle(96,9,69,38),SidebarTheme.Accent,SidebarTheme.Left);
                }
                int ix=header.Width<400?(header.Height<80?142:12):180,iy=header.Width<400?(header.Height<80?4:49):10;
                if(header.Width>=400)using(var pen=new Pen(SidebarTheme.Line))g.DrawLine(pen,ix,10,ix,46);
                Icons.Asset(g,symbolBar.Symbol,new Rectangle(ix+10,iy+4,22,22));
                SidebarTheme.Label(g,symbolBar.Symbol,new Rectangle(ix+39,iy,Math.Max(40,header.Width-ix-165),22),SidebarTheme.Text,11.25f,true,false);
                SidebarTheme.Label(g,symbolBar.Frame+" · Broker display",new Rectangle(ix+39,iy+22,Math.Max(40,header.Width-ix-50),16),SidebarTheme.Muted,8.25f,false,false);
            };
            var native=new ReferenceButton {Width=34,Height=32,FlatStyle=FlatStyle.Flat,ForeColor=SidebarTheme.Muted,BackColor=SidebarTheme.Surface,Cursor=Cursors.Hand};
            native.Image=Icons.Make(Icons.Gear,17,SidebarTheme.Muted);native.FlatAppearance.BorderColor=SidebarTheme.Line;header.Controls.Add(native);
            widthButton.Text="Width 35%";widthButton.Width=82;widthButton.Height=32;
            widthButton.FlatStyle=FlatStyle.Flat;widthButton.FlatAppearance.BorderSize=1;widthButton.FlatAppearance.BorderColor=SidebarTheme.Line;
            widthButton.ForeColor=SidebarTheme.Accent;widthButton.BackColor=SidebarTheme.Surface;widthButton.Font=SidebarTheme.Semi;
            widthButton.Cursor=Cursors.Hand;widthButton.AccessibleName="AutoGuard panel width";
            hints.SetToolTip(widthButton,"Panel width as a percentage of MT5; saved automatically");
            foreach(int choice in new[]{20,25,30,35,40,45,50})
            {
                int percent=choice;
                var item=new ToolStripMenuItem(percent+"%"+(percent==35?" (default)":""));
                item.Tag=percent;
                item.Click+=delegate {
                    if(app!=null){app.Cfg.SidebarWidthPercent=percent.ToString(CultureInfo.InvariantCulture);app.Cfg.Save();}
                    UpdateDock();
                };
                widthMenu.Items.Add(item);
            }
            widthButton.Click+=delegate {
                foreach(ToolStripMenuItem item in widthMenu.Items)item.Checked=(int)item.Tag==WidthPercent(app==null?null:app.Cfg.SidebarWidthPercent);
                widthMenu.Show(widthButton,new Point(0,widthButton.Height));
            };
            header.Controls.Add(widthButton);
            header.Resize+=delegate {widthButton.SetBounds(header.Width-134,12,82,32);native.SetBounds(header.Width-46,12,34,32);header.Invalidate();};
            native.Click+=delegate {if(app!=null&&Value("confirm")!="1")MultiAccount.ManageDialog(app);};
            hints.SetToolTip(native,"Accounts / Login");native.AccessibleName="Accounts / Login";

            symbolBar.Height=0;symbolBar.Visible=false;symbolBar.Spark=bidHist;
            sessionStatus.Dock=DockStyle.Top;sessionStatus.Height=55;
            symbolBar.GearClicked+=delegate {tabs.Set(3);OnTab();};
            tabs.Dock=DockStyle.Top;tabs.Height=42;tabs.Changed+=delegate(int i) {OnTab();};

            upper.Dock=DockStyle.Top;upper.Height=322;upper.AutoScroll=true;upper.BackColor=SidebarTheme.Bg;
            DarkScrollChrome.Install(upper);
            content.Dock=DockStyle.Top;content.Height=322;content.BackColor=SidebarTheme.Bg;upper.Controls.Add(content);

            sell.Side="SELL / BID";sell.Accent=SidebarTheme.Sell;sell.Fill=Color.FromArgb(34,14,22);sell.Down=true;sell.Spark=bidHist;
            buy.Side="BUY / ASK";buy.Accent=SidebarTheme.Buy;buy.Fill=Color.FromArgb(8,34,30);buy.Down=false;buy.Spark=askHist;
            sell.Click+=delegate {Send("draft_sell");};buy.Click+=delegate {Send("draft_buy");};
            reviewParams.Text="Adjust user SL / risk (TP = 2R)";reviewParams.FlatStyle=FlatStyle.Flat;
            reviewParams.BackColor=SidebarTheme.Surface;reviewParams.ForeColor=SidebarTheme.Text;
            reviewParams.Click+=delegate {EditManualParameters();};
            reviewLayer.Controls.Add(reviewParams);
            sell.MouseEnter+=delegate {sel="sell";Render();};buy.MouseEnter+=delegate {sel="buy";Render();};
            sell.GotFocus+=delegate {sel="sell";Render();};buy.GotFocus+=delegate {sel="buy";Render();};
            structure.Toggled+=delegate {LayoutContent();};
            details=new PlanDisclosure();details.Cursor=Cursors.Hand;details.Click+=delegate {expanded=!expanded;Render();};
            yes=ActionButton(Color.FromArgb(33,103,173),delegate {if(riskAck.Checked)Send("confirm");});yes.Text="Accept risk & submit";
            yes.Font=SidebarTheme.Semi;yes.ForeColor=Color.White;
            yes.FlatAppearance.BorderColor=Color.FromArgb(62,139,231);
            yes.FlatAppearance.MouseOverBackColor=Color.FromArgb(36,119,214);
            yes.FlatAppearance.MouseDownBackColor=Color.FromArgb(20,79,151);
            cancel=ActionButton(SidebarTheme.Surface,delegate {Send("cancel");});cancel.Text="Cancel";
            cancel.Font=SidebarTheme.Semi;cancel.ForeColor=Color.White;
            cancel.FlatAppearance.BorderColor=SidebarTheme.Line;
            cancel.FlatAppearance.MouseOverBackColor=SidebarTheme.Line;
            cancel.FlatAppearance.MouseDownBackColor=SidebarTheme.Deep;
            foreach(SidebarDocument t in new[]{checks,section})
            {
                t.BackColor=SidebarTheme.Bg;t.Font=SidebarTheme.Body;
                DarkScrollChrome.Install(t);
            }
            section.ForeColor=SidebarTheme.Text;checks.ForeColor=SidebarTheme.Muted;
            foreach(Control c in new Control[]{sell,buy,stats,details,checks,structure,section,message,review,yes,cancel})content.Controls.Add(c);
            foreach(Control c in content.Controls)want[c]=false;
            reviewLayer.Dock=DockStyle.None;reviewLayer.BackColor=SidebarTheme.Deep;reviewLayer.AutoScroll=true;reviewLayer.Visible=false;
            DarkScrollChrome.Install(reviewLayer);
            riskAck.Text="I acknowledge this formula and the high-risk manual submission. The reviewed SL stays fixed; TP resets to 2R from the fresh quote, and reviewed volume can only decrease.";
            riskAck.ForeColor=SidebarTheme.Warn;riskAck.BackColor=Color.FromArgb(43,38,23);riskAck.Font=SidebarTheme.Body;riskAck.Padding=new Padding(12,8,12,8);riskAck.AutoSize=false;
            riskAck.AccessibleName="Fresh high-risk acknowledgement for the reviewed manual trade";
            riskAck.CheckedChanged+=delegate {
                acknowledgedLots=0;
                if(riskAck.Checked) {
                    if(Value("confirm_valid")!="0") {
                        var match=System.Text.RegularExpressions.Regex.Match(Value("confirm_plan"),@"([0-9.]+) lots");
                        Double.TryParse(match.Groups[1].Value,NumberStyles.Float,CultureInfo.InvariantCulture,out acknowledgedLots);
                    }
                    if(acknowledgedLots<=0){riskAck.Checked=false;return;}
                }
                yes.Enabled=fresh&&Value("quote_valid")!="0"&&Value("confirm_valid")!="0"&&riskAck.Checked&&acknowledgedLots>0;
            };
            reviewLayer.Controls.Add(review);reviewLayer.Controls.Add(riskAck);reviewLayer.Controls.Add(yes);reviewLayer.Controls.Add(cancel);want[riskAck]=false;
            Controls.Add(header);Controls.Add(sessionStatus);Controls.Add(tabs);Controls.Add(upper);
            splitter.Dock=DockStyle.Top;splitter.Height=7;splitter.Cursor=Cursors.HSplit;splitter.TabStop=true;splitter.AccessibleName="Resize Market Watch";
            splitter.Paint+=delegate(object sender,PaintEventArgs e){e.Graphics.Clear(Color.FromArgb(8,16,23));using(var p=new Pen(SidebarTheme.Line)){e.Graphics.DrawLine(p,0,0,splitter.Width,0);e.Graphics.DrawLine(p,0,6,splitter.Width,6);}using(var p=new Pen(Color.FromArgb(75,100,114),2f))e.Graphics.DrawLine(p,splitter.Width/2-19,3,splitter.Width/2+19,3);};
            splitter.MouseDown+=delegate(object sender,MouseEventArgs e){if(e.Button==MouseButtons.Left){splitter.Focus();splitter.Capture=true;}};
            splitter.MouseMove+=delegate(object sender,MouseEventArgs e){if(splitter.Capture){int y=PointToClient(splitter.PointToScreen(e.Location)).Y;watchFraction=Math.Max(0.17,Math.Min(0.55,(ClientSize.Height-y)/(double)Math.Max(1,ClientSize.Height)));layoutKey="";LayoutContent();}};
            splitter.MouseUp+=delegate {splitter.Capture=false;};
            splitter.KeyDown+=delegate(object sender,KeyEventArgs e){if(e.KeyCode==Keys.Up||e.KeyCode==Keys.Down){watchFraction=Math.Max(0.17,Math.Min(0.55,watchFraction+(e.KeyCode==Keys.Up?12.0:-12.0)/Math.Max(1,ClientSize.Height)));layoutKey="";LayoutContent();e.Handled=true;}};
            Controls.Add(splitter);

            marketBar.Dock=DockStyle.Top;marketBar.Height=38;
            marketBar.SearchChanged+=delegate {UpdateWatch();};
            marketBar.RefreshClicked+=delegate {UpdateDock();};
            marketBar.AddClicked+=delegate {ShowSymbols();};
            hints.SetToolTip(marketBar,"+ opens MT5 Symbols to add Market Watch instruments without hiding AutoGuard.");
            Controls.Add(marketBar);
            watch.Dock=DockStyle.Fill;watch.View=View.Details;watch.FullRowSelect=true;watch.GridLines=false;
            watch.BackColor=SidebarTheme.Bg;watch.ForeColor=Color.White;watch.BorderStyle=BorderStyle.None;
            foreach(string c in new[]{"Symbol","Bid","Ask","SPR","CHG"})watch.Columns.Add(c,60);
            Controls.Add(watch);
            watch.OwnerDraw=true;
            watch.DrawColumnHeader+=delegate(object sender,DrawListViewColumnHeaderEventArgs e) {
                using(var brush=new SolidBrush(Color.FromArgb(10,17,23)))e.Graphics.FillRectangle(brush,e.Bounds);
                using(var pen=new Pen(SidebarTheme.Line))e.Graphics.DrawRectangle(pen,e.Bounds.X,e.Bounds.Y,e.Bounds.Width,e.Bounds.Height-1);
                var f=e.ColumnIndex==0?SidebarTheme.Left:SidebarTheme.Right;
                TextRenderer.DrawText(e.Graphics,e.Header.Text,SidebarTheme.Small,new Rectangle(e.Bounds.X+6,e.Bounds.Y,e.Bounds.Width-12,e.Bounds.Height),SidebarTheme.Muted,f);
            };
            watch.DrawSubItem+=delegate(object sender,DrawListViewSubItemEventArgs e) {
                bool current=e.Item.Text==Value("symbol");
                Color background=current||e.Item.Selected?Color.FromArgb(23,43,59):Color.FromArgb(10,17,23);
                using(var brush=new SolidBrush(background))e.Graphics.FillRectangle(brush,e.Bounds);
                using(var pen=new Pen(Color.FromArgb(29,41,57)))e.Graphics.DrawLine(pen,e.Bounds.Left,e.Bounds.Bottom-1,e.Bounds.Right,e.Bounds.Bottom-1);
                string t=e.SubItem.Text;Color c=SidebarTheme.Text;
                var textBounds=new Rectangle(e.Bounds.X+6,e.Bounds.Y,e.Bounds.Width-12,e.Bounds.Height);
                if(e.ColumnIndex==0) {
                    c=SidebarTheme.Text;
                    if(current)using(var brush=new SolidBrush(SidebarTheme.Accent))e.Graphics.FillRectangle(brush,e.Bounds.X,e.Bounds.Y,2,e.Bounds.Height);
                    DrawSymbolBadge(e.Graphics,e.Item.Text,new Rectangle(e.Bounds.X+6,e.Bounds.Y+(e.Bounds.Height-16)/2,16,16));
                    textBounds.X+=22;textBounds.Width-=22;
                }
                else if(e.ColumnIndex==2)c=Color.FromArgb(102,197,162);
                else if(e.ColumnIndex==3)c=SidebarTheme.Muted;
                else if(e.ColumnIndex==4) {
                    bool negative=t.StartsWith("-"),positive=t.StartsWith("+");
                    c=negative?SidebarTheme.Sell:positive?SidebarTheme.Buy:SidebarTheme.Muted;

                }
                using(var rowFont=new Font(e.ColumnIndex==0?"Segoe UI":"Consolas",8.25f,e.ColumnIndex==0?FontStyle.Bold:FontStyle.Regular))
                    TextRenderer.DrawText(e.Graphics,t,rowFont,textBounds,c,e.ColumnIndex==0?SidebarTheme.Left:SidebarTheme.Right);
            };
            var rowHeight=new ImageList {ImageSize=new Size(1,29)};watch.SmallImageList=rowHeight;
            watch.Disposed+=delegate {rowHeight.Dispose();};
            watch.MouseDoubleClick+=delegate(object sender,MouseEventArgs e) {
                var hit=watch.HitTest(e.Location);
                if(e.Button==MouseButtons.Left&&hit.Item!=null) Send("switch_symbol",hit.Item.Text);
            };
            // Dock order is explicit so quotes occupy the bottom, even when review needs scrolling.
            header.BringToFront();sessionStatus.BringToFront();tabs.BringToFront();upper.BringToFront();splitter.BringToFront();marketBar.BringToFront();watch.BringToFront();
            Controls.Add(reviewLayer);reviewLayer.BringToFront();
            Resize+=delegate {LayoutContent();};
            watch.Resize+=delegate {if(IsHandleCreated)BeginInvoke((Action)LayoutWatchColumns);};
            refresh.Interval=250;refresh.Tick+=delegate {UpdateDock();};refresh.Start();
            VisibleChanged+=delegate {if(!Visible)RestoreToolbox();};
            FormClosed+=delegate {RestoreToolbox();refresh.Stop();refresh.Dispose();hints.Dispose();widthMenu.Dispose();};
            Render();
            if(app!=null||Environment.GetEnvironmentVariable("AUTOGUARD_WEBVIEW_PREVIEW")=="1") {
                try {WebSidebarRuntime.Install();CreateWebSidebar();}
                catch(Exception ex){Log.Write("Exact sidebar unavailable: "+ex.Message);}
            }
        }
        void CreateWebSidebar()
        {
            var web=new WebSidebar();webSurface=web;pushWeb=web.Push;
            web.Visible=false; // Keep the native controls visible while the browser starts.
            web.Bounds=ClientRectangle;web.Anchor=AnchorStyles.Top|AnchorStyles.Bottom|AnchorStyles.Left|AnchorStyles.Right;
            web.Command+=WebCommand;
            web.Loaded+=delegate {webReady=true;web.Visible=true;layoutKey="";LayoutContent();web.BringToFront();PublishWeb();Log.Write("MT5 sidebar: exact reference HTML/CSS ready");};
            web.Failed+=delegate(string error){webReady=false;web.Visible=false;layoutKey="";LayoutContent();Log.Write("Exact sidebar unavailable: "+error);};
            Controls.Add(web);web.BringToFront();PublishWeb();
            // A hidden control does not create its HWND automatically.
            var webHandle=web.Handle;
        }
        internal sealed class ReviewCommandResult
        {
            public string commandResult {get;set;}
            public string nonce {get;set;}
            public bool accepted {get;set;}
        }
        void ReportReviewCommand(string action,string nonce,bool accepted)
        {
            if(!accepted)PublishWeb();
            if(pushWeb!=null)pushWeb(new ReviewCommandResult {commandResult=action,nonce=nonce,accepted=accepted});
        }
        void WebCommand(string action,string value,string key)
        {
            bool pending=Value("confirm")=="1";
            if(action=="ack") {
                if(value=="0")riskAck.Checked=false;
                else if(value=="1"&&pending&&key==acknowledgedReview&&Value("confirm_valid")!="0")riskAck.Checked=true;
            } else if(action=="confirm") {
                bool accepted=pending&&key==acknowledgedReview&&riskAck.Checked&&yes.Enabled&&Send("confirm","");
                ReportReviewCommand(action,value,accepted);
            } else if(action=="cancel") {if(pending&&cancel.Enabled)Send("cancel");}
            else if(action=="review_sell"||action=="review_buy"||action=="draft_sell"||action=="draft_buy") {
                if(!pending&&fresh&&Value("quote_valid")!="0") {sel=action.EndsWith("buy")?"buy":"sell";Send(action);}
            } else if(action=="parameters") {
                string[] fields=value.Split(new[]{'|'},4);double b,z,r;
                bool accepted=false;
                if(fields.Length==4&&fresh&&(!pending||key==acknowledgedReview||(Value("draft")!=""&&key==Value("draft")))) {
                    if(Double.TryParse(fields[1],NumberStyles.Float,CultureInfo.InvariantCulture,out b)&&
                       Double.TryParse(fields[2],NumberStyles.Float,CultureInfo.InvariantCulture,out z)&&
                       Double.TryParse(fields[3],NumberStyles.Float,CultureInfo.InvariantCulture,out r)&&
                       !Double.IsNaN(b)&&!Double.IsInfinity(b)&&b>=0&&!Double.IsNaN(z)&&!Double.IsInfinity(z)&&z>=0&&r>0&&r<=1) {
                        riskAck.Checked=false;yes.Enabled=false;accepted=Send(action,String.Join("|",fields,1,3));
                    }
                }
                ReportReviewCommand(action,fields[0],accepted);
            } else if(action=="select") {if(!pending&&(value=="sell"||value=="buy")){sel=value;Render();}}
            else if(action=="switch_symbol") {if(!pending)Send("switch_symbol",value);}
            else if(action=="accounts") {if(app!=null&&!pending)MultiAccount.ManageDialog(app);}
            else if(action=="refresh") {UpdateDock();}
            else if(action=="symbols") {if(!pending)ShowSymbols();}
            else if(action=="width") {
                int pixels;if(Int32.TryParse(value,out pixels)&&pixels>=300&&pixels<=780&&app!=null) {
                    int current=WidthPercent(app.Cfg.SidebarWidthPercent);
                    int percent=Math.Max(20,Math.Min(50,(int)Math.Round(pixels*current/(double)Math.Max(1,ClientSize.Width))));
                    app.Cfg.SidebarWidthPercent=percent.ToString(CultureInfo.InvariantCulture);app.Cfg.Save();UpdateDock();
                }
            }
            PublishWeb();
        }
        void EditManualParameters()
        {
            using(var dialog=new Form {Text="Manual stop prices / risk",Size=new Size(360,270),StartPosition=FormStartPosition.CenterParent,FormBorderStyle=FormBorderStyle.FixedDialog,MinimizeBox=false,MaximizeBox=false}) {
                string[] labels={"BUY SL price | recommended "+(Value("buy_sl_recommendation")==""?"unavailable":Value("buy_sl_recommendation")),"SELL SL price | recommended "+(Value("sell_sl_recommendation")==""?"unavailable":Value("sell_sl_recommendation")),"Balance risk % (maximum 1%)"};
                string[] keys={"buy_sl_input","sell_sl_input","risk_input"};var inputs=new TextBox[3];
                for(int i=0;i<3;i++) {
                    dialog.Controls.Add(new Label {Text=labels[i],Left=12,Top=12+i*48,Width=310});
                    inputs[i]=new TextBox {Text=i==2&&Value(keys[i])==""?Value("risk_percent"):Value(keys[i]),Left=12,Top=30+i*48,Width=310};dialog.Controls.Add(inputs[i]);
                }
                var save=new Button {Text="Apply / recalculate",Left=12,Top=180,Width=200};dialog.Controls.Add(save);
                save.Click+=delegate {string value=String.Join("|",Array.ConvertAll(inputs,x=>x.Text==""?"0":x.Text));
                    WebCommand("parameters",value,acknowledgedReview);dialog.Close();};
                dialog.ShowDialog(this);
            }
        }
        void PublishWeb()
        {
            if(pushWeb==null)return;
            var icons=new Dictionary<string,string>();
            string symbol=Value("symbol");if(symbol!="")icons[symbol]=AssetImage(symbol);
            int count;Int32.TryParse(Value("watch_count"),out count);
            for(int i=0;i<Math.Min(1000,Math.Max(0,count));i++) {
                string[] row=Value("watch_"+i).Split('\t');
                if(row.Length>0&&row[0]!="")icons[row[0]]=AssetImage(row[0]);
            }
            pushWeb(new {state=state,fresh=fresh,side=sel,ack=riskAck.Checked,ackLots=acknowledgedLots,key=acknowledgedReview,
                confirmEnabled=yes.Enabled&&fresh,cancelEnabled=cancel.Enabled&&fresh,
                lot=stats.Lot,risk=stats.Risk,sl=stats.Sl,tp=stats.Tp,budget=stats.Budget,
                slDistance=stats.SlDistance,tpDistance=stats.TpDistance,bidHistory=bidHist.ToArray(),askHistory=askHist.ToArray(),
                widthPercent=WidthPercent(app==null?null:app.Cfg.SidebarWidthPercent),assetIcons=icons});
        }
        string AssetImage(string symbol)
        {
            string data;if(assetImages.TryGetValue(symbol,out data))return data;
            using(var bitmap=new Bitmap(48,48)) {
                using(var g=Graphics.FromImage(bitmap))Icons.Asset(g,symbol,new Rectangle(0,0,48,48));
                using(var stream=new MemoryStream()) {
                    bitmap.Save(stream,System.Drawing.Imaging.ImageFormat.Png);
                    data="data:image/png;base64,"+Convert.ToBase64String(stream.ToArray());
                }
            }
            if(assetImages.Count>=1000)assetImages.Clear();
            assetImages[symbol]=data;return data;
        }
        Button ActionButton(Color color,Action action)
        {
            var b=new ReferenceButton {BackColor=color,ForeColor=SidebarTheme.Text,FlatStyle=FlatStyle.Flat,Cursor=Cursors.Hand,UseMnemonic=false};
            b.FlatAppearance.BorderColor=SidebarTheme.Line;b.FlatAppearance.MouseOverBackColor=SidebarTheme.Line;b.Click+=delegate {action();};return b;
        }
        void OnTab() {upper.AutoScrollPosition=Point.Empty;Render();}
        string Value(string k) {string v;return state.TryGetValue(k,out v)?v:"";}
        string LotValue(string side,bool liveQuote)
        {
            double lot;
            string raw=First(Value(side+"_size"));
            // Zero is also the EA's initial/reset value when planning exits before sizing.
            // It must never be presented as a calculated trade volume.
            return liveQuote&&SidebarTheme.Num(raw,out lot)&&!Double.IsNaN(lot)&&!Double.IsInfinity(lot)&&lot>0
                ? lot.ToString("0.00######",CultureInfo.InvariantCulture) : "--";
        }
        string SizeSummary(string side,bool liveQuote)
        {
            if(!liveQuote)return "Lot size unavailable | Waiting for a fresh broker quote and chart plan";
            if(LotValue(side,liveQuote)!="--")return Value(side+"_size");
            string reason=Value(side+"_reason");
            return "Lot size unavailable | "+(reason!="" ? reason : "Plan has not produced a valid size");
        }
        static string[] Parts(string s)
        {
            if(String.IsNullOrEmpty(s))return new string[0];
            string[] p=s.Split('|');for(int i=0;i<p.Length;i++)p[i]=p[i].Trim();return p;
        }
        static string First(string s) {return s.Split(' ')[0];}
        static string PlanValue(string[] plan,string key)
        {
            foreach(string item in plan)if(item.StartsWith(key+" "))return item.Substring(key.Length+1).Trim();
            return "--";
        }
        public void Reveal() {UpdateDock();}

        static void BringTerminalToFront(IntPtr parent)
        {
            if(parent==IntPtr.Zero) return;
            if(IsIconic(parent)) ShowWindow(parent,9); // SW_RESTORE
            IntPtr fg=GetForegroundWindow();
            uint fgPid,targetPid;
            uint fgThread=fg!=IntPtr.Zero ? GetWindowThreadProcessId(fg,out fgPid) : 0;
            uint targetThread=GetWindowThreadProcessId(parent,out targetPid);
            uint currentThread=GetCurrentThreadId();
            bool attachedFg=fgThread!=0&&fgThread!=currentThread&&AttachThreadInput(currentThread,fgThread,true);
            bool attachedTarget=targetThread!=0&&targetThread!=currentThread&&AttachThreadInput(currentThread,targetThread,true);
            try { SetForegroundWindow(parent); BringWindowToTop(parent); }
            finally
            {
                if(attachedTarget) AttachThreadInput(currentThread,targetThread,false);
                if(attachedFg) AttachThreadInput(currentThread,fgThread,false);
            }
        }

        void ScheduleDockFollowUp(int delayMs)
        {
            var retry=new Timer {Interval=delayMs};
            retry.Tick+=delegate { retry.Stop(); retry.Dispose(); if(!IsDisposed) UpdateDock(); };
            retry.Start();
        }

        public bool FocusChart(string symbol,string timeframe,out string error)
        {
            error="";
            symbol=(symbol??"").Trim();
            timeframe=(timeframe??"").Trim().ToUpperInvariant();
            if(symbol.Length==0||symbol.Length>64||symbol.IndexOfAny(new[]{'|','\r','\n','\t'})>=0)
            { error="Invalid symbol name."; return false; }
            if(Array.IndexOf(new[]{"M1","M5","M15","M30","H1","H4","D1","W1","MN1"},timeframe)<0)
            { error="Unsupported timeframe."; return false; }
            if(app==null) { error="Launcher host unavailable."; return false; }

            var processes=new List<Process>();
            try
            {
                if(!String.IsNullOrEmpty(app.Cfg.Mt5Path)) processes.AddRange(Mt5.Find(app.Cfg.Mt5Path));
                foreach(var peer in MultiAccount.Snapshot())
                    if(!String.Equals(peer.Terminal,app.Cfg.Mt5Path,StringComparison.OrdinalIgnoreCase))
                        processes.AddRange(Mt5.Find(peer.Terminal));
                if(processes.Count==0)
                { error="MetaTrader 5 is not running. Start MT5 from the AutoGuard tab first."; return false; }

                int preferredId=dockedTerminalId!=0&&processes.Exists(p=>p.Id==dockedTerminalId) ? dockedTerminalId : processes[0].Id;
                Process terminal=processes.Find(p=>p.Id==preferredId) ?? processes[0];

                string dir=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),"MetaQuotes","Terminal","Common","Files","AutoGuardSidebar");
                if(!Directory.Exists(dir))
                {
                    if(terminal.MainWindowHandle!=IntPtr.Zero) BringTerminalToFront(terminal.MainWindowHandle);
                    error="No live AutoGuard EA chart found in MT5. Attach AutoGuard to a chart in MT5 first.";
                    return false;
                }

                Dictionary<string,string> chosen=null;
                IntPtr chartHwnd=IntPtr.Zero;
                bool chosenActive=false;
                foreach(string file in Directory.GetFiles(dir,"chart-*.ini"))
                {
                    var s=Ini.Read(file);
                    string h,session,chartId,snap;
                    long handle;
                    if(!s.TryGetValue("session",out session)||String.IsNullOrEmpty(session)||
                       !s.TryGetValue("chart",out chartId)||String.IsNullOrEmpty(chartId)||
                       !s.TryGetValue("snapshot",out snap)||String.IsNullOrEmpty(snap)||
                       !s.TryGetValue("handle",out h)||!Int64.TryParse(h,out handle)) continue;
                    IntPtr candidate=new IntPtr(handle);
                    uint pid; GetWindowThreadProcessId(candidate,out pid);
                    if(pid!=(uint)terminal.Id) continue;
                    double age=(DateTime.UtcNow-File.GetLastWriteTimeUtc(file)).TotalSeconds;
                    if(age < -2||age>=10) continue;
                    bool isActive=IsWindowVisible(candidate)&&ActiveChart(candidate);
                    if(chosen==null||(isActive&&!chosenActive))
                    { chosen=s; chartHwnd=candidate; chosenActive=isActive; }
                    if(isActive) break;
                }

                if(chosen==null)
                {
                    if(terminal.MainWindowHandle!=IntPtr.Zero) BringTerminalToFront(terminal.MainWindowHandle);
                    error="No live AutoGuard EA chart found in MT5. Attach AutoGuard to a chart in MT5 first.";
                    return false;
                }

                IntPtr parent=GetAncestor(chartHwnd,2);
                if(parent==IntPtr.Zero) parent=terminal.MainWindowHandle;
                BringTerminalToFront(parent);

                string target=Path.Combine(dir,"cmd-"+chosen["chart"]+"-"+Guid.NewGuid().ToString("N")+".txt");
                string temp=target+".tmp";
                File.WriteAllText(temp,"switch_chart\n"+chosen["session"]+"\n\n"+chosen["snapshot"]+"\n"+symbol+"|"+timeframe+"\n"+Protection.Protocol+"\n"+Protection.Rules+"\n",new UTF8Encoding(false));
                File.Move(temp,target);

                dockedTerminalId=terminal.Id;
                UpdateDock();
                ScheduleDockFollowUp(250);
                ScheduleDockFollowUp(700);
                ScheduleDockFollowUp(1400);
                Log.Write("Directed MT5 to "+symbol+" "+timeframe+" with AutoGuard sidebar.");
                return true;
            }
            catch(Exception ex)
            {
                error="Could not direct MT5 to "+symbol+" "+timeframe+": "+ex.Message;
                return false;
            }
            finally { foreach(var process in processes) process.Dispose(); }
        }

        static uint SymbolsCommand(IntPtr menu)
        {return ShortcutCommand(menu,"Ctrl+U","Symbols");}
        static uint ShortcutCommand(IntPtr menu,string shortcut,string name)
        {
            for(int i=0;i<GetMenuItemCount(menu);i++)
            {
                var text=new StringBuilder(256);GetMenuString(menu,(uint)i,text,text.Capacity,0x0400);
                string label=text.ToString().Replace("&","");
                // Use the command from this terminal's menu, never a hard-coded MT5 ID.
                if(label.IndexOf(shortcut,StringComparison.OrdinalIgnoreCase)>=0||
                    label.Split('\t')[0].Trim().TrimEnd('.','…').Equals(name,StringComparison.OrdinalIgnoreCase))
                    return GetMenuItemID(menu,i);
                IntPtr child=GetSubMenu(menu,i);
                if(child!=IntPtr.Zero){uint command=ShortcutCommand(child,shortcut,name);if(command!=0&&command!=UInt32.MaxValue)return command;}
            }
            return 0;
        }
        void ShowSymbols()
        {
            IntPtr parent=GetParent(Handle);
            uint command=SymbolsCommand(GetMenu(parent));
            if(parent!=IntPtr.Zero&&command!=0&&command!=UInt32.MaxValue)
                PostMessage(parent,0x0111,new IntPtr((long)command),IntPtr.Zero);
            else
                MessageBox.Show(this,"In MT5, use View > Symbols (Ctrl+U) to add instruments to Market Watch. AutoGuard stays visible.","Market Watch instruments",MessageBoxButtons.OK,MessageBoxIcon.Information);
        }

        // Each tab stacks its own controls. Compact quotes leave more room for Market Watch when the pane
        // is tall enough and otherwise scrolls under the fixed header, tabs and Market Watch.
        void Put(Control c,int x,int y,int w,int h) {c.SetBounds(x,y,w,h);want[c]=true;}
        int Place(int w)
        {
            const int M=12;bool pending=Value("confirm")=="1";int t=pending?0:tabs.Active,y=12;
            foreach(Control c in new List<Control>(want.Keys))want[c]=false;
            int cw=(w-10)/2;
            if(pending)
            {
                sell.SetBounds(M,12,cw,cw>=220?244:264);buy.SetBounds(M+cw+10,12,w-cw-10,cw>=220?244:264);
                int rh=review.Measure(w);Put(review,M,y,w,rh);y+=rh+10;
                Put(reviewParams,M,y,w,36);y+=46;
                int ah=Math.Max(72,TextRenderer.MeasureText(riskAck.Text,SidebarTheme.Body,new Size(Math.Max(60,w-44),0),TextFormatFlags.WordBreak).Height+24);
                Put(riskAck,M,y,w,ah);y+=ah+12;
                int cancelWidth=Math.Max(80,(w-8)/3);
                Put(cancel,M,y,cancelWidth,42);Put(yes,M+cancelWidth+8,y,w-cancelWidth-8,42);y+=56;
                reviewLayer.AutoScrollMinSize=new Size(0,y);return y;
            }
            if(t==0)
            {
                int cardHeight=cw>=220?244:264;
                Put(sell,M,y,cw,cardHeight);Put(buy,M+cw+10,y,w-cw-10,cardHeight);y+=cardHeight+10;
                int sh=w<390?181:110;Put(stats,M,y,w,sh);y+=sh;
                Put(details,M,y,w,40);y+=50;
                // Surface the current execution explanation before secondary structure details.
                if(message.Text.Length>0){int h=message.Measure(w);Put(message,M,y,w,h);y+=h+14;}
                if(expanded){int ch=checks.Measure(w);Put(checks,M,y,w,ch);y+=ch+10;}
                structure.ShowBar=false;Put(structure,M,y,w,structure.PreferredHeight);y+=structure.PreferredHeight+12;
            }
            else if(t==1){structure.ShowBar=true;Put(structure,M,y,w,structure.PreferredHeight);y+=structure.PreferredHeight+14;int zh=section.Measure(w);Put(section,M,y,w,zh);y+=zh+14;}
            else if(t==2){int ch=checks.Measure(w);Put(checks,M,y,w,ch);y+=ch+14;}
            else
            {
                int ih=section.Measure(w);Put(section,M,y,w,ih);y+=ih+16;
                if(message.Text.Length>0){int h=message.Measure(w);Put(message,M,y,w,h);y+=h+14;}
            }
            return y;
        }
        void LayoutContent()
        {
            sell.Invalidate();buy.Invalidate();structure.Invalidate();message.Invalidate();
            string key=ClientSize.ToString()+"|"+tabs.Active+"|"+expanded+"|"+Value("confirm")+"|"+structure.PreferredHeight+"|"+message.Text+"|"+review.Text+"|"+checks.Measure(ClientSize.Width-24)+"|"+section.Measure(ClientSize.Width-24);
            if(layingOut||key==layoutKey)return;
            layingOut=true;
            SuspendLayout();upper.SuspendLayout();content.SuspendLayout();
            try {
            layoutKey=key;
            int h=Place(ClientSize.Width-24);
            bool shortPane=ClientSize.Height<450;
            header.Height=shortPane?46:ClientSize.Width<400?96:54;sessionStatus.Height=shortPane?47:ClientSize.Width<400?105:55;tabs.Height=shortPane?34:42;
            int fixedTop=header.Height+sessionStatus.Height+tabs.Height;
            int watchHeight=Math.Max(shortPane?128:148,(int)(ClientSize.Height*watchFraction));
            upper.Height=Math.Max(24,ClientSize.Height-fixedTop-splitter.Height-watchHeight);
            if(h>upper.Height)h=Place(ClientSize.Width-24-SystemInformation.VerticalScrollBarWidth);
            content.Height=h;
            foreach(KeyValuePair<Control,bool> kv in new List<KeyValuePair<Control,bool>>(want))kv.Key.Visible=kv.Value;
            reviewLayer.Visible=!webReady&&Value("confirm")=="1";
            if(reviewLayer.Visible){reviewLayer.Bounds=ClientRectangle;reviewLayer.BringToFront();}
            LayoutWatchColumns();
            } finally {content.ResumeLayout();upper.ResumeLayout();ResumeLayout();layingOut=false;if(webSurface!=null){webSurface.Bounds=ClientRectangle;webSurface.BringToFront();}}
        }
        static void DrawSymbolBadge(Graphics g,string symbol,Rectangle r)
        {
            Icons.Asset(g,symbol,r);
        }
        void LayoutWatchColumns()
        {
            if(IsDisposed||watch.Columns.Count!=5)return;
            int tw=watch.ClientSize.Width;
            double[] frac={0.28,0.205,0.205,0.13,0.18};int used=0;
            for(int i=0;i<5;i++){int cwid=i<4?(int)(tw*frac[i]):tw-used;cwid=Math.Max(0,cwid);if(watch.Columns[i].Width!=cwid)watch.Columns[i].Width=cwid;used+=cwid;}
        }
        void Render()
        {
            bool pending=Value("confirm")=="1";
            string reviewKey=Value("session")+"|"+Value("review");
            string scope=Value("session")+"|"+(Value("draft")==""?Value("review"):Value("draft"))+"|"+Value("confirm_title")+"|"+System.Text.RegularExpressions.Regex.Match(Value("confirm_plan"),@"\| SL ([^|]+)").Value+"|"+Value("buy_sl_input")+"|"+Value("sell_sl_input")+"|"+Value("risk_input")+"|"+Value("risk_percent")+"|"+Value("confirm_warning")+"|"+Value("confirm_cost_contract")+"|"+Value("confirm_valid");
            if(!pending||!wasPending||scope!=acknowledgementScope){riskAck.Checked=false;reviewLayer.AutoScrollPosition=Point.Empty;}
            acknowledgementScope=scope;acknowledgedReview=reviewKey;
            wasPending=pending;
            bool sr=Value("sell_ready")=="1",br=Value("buy_ready")=="1";
            if(pending)tabs.Set(0);tabs.Enabled=!pending;bool liveQuote=fresh&&Value("quote_valid")!="0";
            widthButton.Text="Width "+WidthPercent(app==null?null:app.Cfg.SidebarWidthPercent)+"%";
            symbolBar.Symbol=Value("symbol");symbolBar.Frame=Value("timeframe");symbolBar.Account=Value("account");symbolBar.Live=liveQuote;symbolBar.Invalidate();header.Invalidate();
            sell.Price=Value("bid");buy.Price=Value("ask");
            sell.Spread=buy.Spread=Value("spread_points")+" pts";
            sell.Age=buy.Age=liveQuote&&Value("quote_age")!=""?Value("quote_age"):"--";
            sell.Change=buy.Change="--";int wc;Int32.TryParse(Value("watch_count"),out wc);for(int wi=0;wi<wc;wi++){string[] row=Value("watch_"+wi).Split('\t');if(row.Length>=5&&row[0]==Value("symbol")){sell.Change=buy.Change=row[4];break;}}
            string nextSparkBinding=Value("session")+"|"+Value("symbol")+"|"+Value("timeframe");
            if(nextSparkBinding!=sparkBinding){sparkBinding=nextSparkBinding;lastQuoteTime="";bidHist.Clear();askHist.Clear();}
            // Presentation samples can show the last available broker quote during a closed
            // session. Quote freshness still controls every review/confirmation action above.
            if(Value("quote_time")!=""&&Value("quote_time")!=lastQuoteTime)
            {
                lastQuoteTime=Value("quote_time");double b,a;
                if(SidebarTheme.Num(Value("bid"),out b)&&SidebarTheme.Num(Value("ask"),out a)&&!Double.IsNaN(b)&&!Double.IsInfinity(b)&&!Double.IsNaN(a)&&!Double.IsInfinity(a)&&b>0&&a>=b)
                {bidHist.Add(b);askHist.Add(a);while(bidHist.Count>90)bidHist.RemoveAt(0);while(askHist.Count>90)askHist.RemoveAt(0);}
            }
            sell.Ready=sr;buy.Ready=br;
            sell.Text=sr?"Sell, ready to review":"Sell, blocked";buy.Text=br?"Buy, ready to review":"Buy, blocked";
            string sellSize=SizeSummary("sell",liveQuote),buySize=SizeSummary("buy",liveQuote);
            sell.AccessibleName="Sell at bid "+Value("bid")+", "+sellSize+", "+sell.Text;
            buy.AccessibleName="Buy at ask "+Value("ask")+", "+buySize+", "+buy.Text;
            sell.ActionText=pending?"Reviewing":(!liveQuote?"Waiting":sr?"SELL":"Why blocked");
            buy.ActionText=pending?"Reviewing":(!liveQuote?"Waiting":br?"BUY":"Why blocked");
            // Blocked cards stay clickable to reveal the EA's explanation, never to submit.
            sell.Enabled=buy.Enabled=liveQuote&&!pending;
            hints.SetToolTip(sell,"SELL manual review. Mini chart: recent quote samples, not completed candles.\n"+Value("sell_reason"));hints.SetToolTip(buy,"BUY manual review. Mini chart: recent quote samples, not completed candles.\n"+Value("buy_reason"));
            string[] plan=Parts(Value(sel+"_plan"));
            stats.Lot=LotValue(sel,liveQuote);
            stats.Risk=liveQuote&&stats.Lot!="--"&&Value(sel+"_actual_risk")!="" ? Value(sel+"_actual_risk")+"%" : "--";
            stats.Side=sel=="sell"?"Sell":"Buy";stats.Sl=PlanValue(plan,"SL");stats.Tp=PlanValue(plan,"TP");stats.Edge=sel=="sell"?SidebarTheme.Sell:SidebarTheme.Buy;stats.Invalidate();
            hints.SetToolTip(stats,sel.ToUpperInvariant()+" · "+(sel=="sell"?sellSize:buySize)+"\n"+
                (stats.Lot=="--" ? "-- means no valid size is available. A plan can stop before sizing or fail sizing/margin checks." : "Calculated preview from risk budget, stop distance and broker limits; rechecked before entry.")+"\n"+
                Value(sel+"_plan")+"\n"+Value(sel+"_distance")+"\n"+Value("risk_regime")+" · Risk budget "+Value("risk_budget")+" "+Value("currency"));
            stats.AccessibleName=hints.GetToolTip(stats);
            stats.Budget=Value("risk_budget")+" "+Value("currency");string[] distances=Parts(Value(sel+"_distance"));stats.SlDistance=PlanValue(distances,"SL");stats.TpDistance=PlanValue(distances,"TP");
            structure.Bars=Value("history").Replace(" closed candles"," bars");
            structure.Support=Value("support");structure.Resistance=Value("resistance");
            double bid,ask;
            structure.Price=SidebarTheme.Num(Value("bid"),out bid)&&SidebarTheme.Num(Value("ask"),out ask)?(bid+ask)/2:Double.NaN;
            sessionStatus.Session=Value("sessions");sessionStatus.Live=liveQuote;
            sessionStatus.EntryStatus=pending?"REVIEW":sr||br?"READY":"BLOCKED";
            sessionStatus.AccessibleName="Entry status: "+(liveQuote?sessionStatus.EntryStatus:"WAITING")+". Quotes: "+(liveQuote?"live":"waiting")+". Check each side before review.";
            hints.SetToolTip(sessionStatus,sessionStatus.AccessibleName+"\nSELL: "+Value("sell_reason")+"\nBUY: "+Value("buy_reason"));
            sessionStatus.Connected=fresh&&Value("connected")=="1";sessionStatus.QuoteAge=Value("quote_age")==""?"--":Value("quote_age");sessionStatus.Account=Value("account")+" · "+Value("currency");
            sessionStatus.Invalidate();
            message.Text="Every submission opens a fresh review and acknowledgement. Research never approves, vetoes, delays, or changes the trade."+(fresh?(Value("message")==""?"":"\r\n"+Value("message")):"\r\nWaiting for a fresh AutoGuard chart. Entries are disabled.");
            hints.SetToolTip(message,message.Text);
            checks.Snapshot=section.Snapshot=state;section.View=tabs.Active==1?"zones":"info";
            if(tabs.Active==1){var zones=new StringBuilder("ACTIVE CHART STRUCTURE\r\n"+Value("history")+"\r\nSame merged zones used by the chart and planner.\r\n\r\n");int count;Int32.TryParse(Value("zone_count"),out count);for(int i=0;i<count;i++)zones.AppendLine(Value("zone_"+i).Replace(" | ","\r\n" )+"\r\n");if(count==0)zones.AppendLine("Waiting for confirmed structure.");section.Text=zones.ToString();}
            else if(tabs.Active==3)section.Text="ACCOUNT  "+Value("account")+"\r\nBalance  "+Value("balance")+" "+Value("currency")+"\r\nEquity  "+Value("equity")+" "+Value("currency")+"\r\n\r\n"+(Value("risk_regime")+" · "+Value("risk_percent")+"% of balance\r\nRisk budget "+Value("risk_budget")+" "+Value("currency"))+"\r\n\r\nPlanned risk is capped at 1% of balance. TP = 2R.\r\nYou set the initial SL. At 25% of TP, SL leaves 25% of the original stop distance; at 50% of TP, SL locks entry +5% TP distance toward profit. TP follows the confirmation quote at 2R.\r\nLot size is rounded down to the broker volume step and may be reduced for available margin.\r\nSL and TP show prices, followed by distance in broker points.\r\nRisk budget is the planned price loss at SL; costs and slippage can affect the realized result.\r\n\r\nSpread is shown in broker points. Market Watch change uses the broker's previous session close; -- means unavailable.\r\n\r\nAll entries require manual review and acknowledgement.\r\n"+Value("message");
            details.Text="Plan formula & entry checks";
            details.AccessibleName=details.Text+". Select a quote card with pointer or keyboard focus to preview that side.";
            string checkText="Sell\r\n"+Value("sell_checks").Replace(" | ","\r\n")+"\r\n\r\nBuy\r\n"+Value("buy_checks").Replace(" | ","\r\n")+"\r\n\r\nManual entry: support/resistance assistance.\r\nAI, news and market positioning do not block trades.\r\nFresh risk acknowledgement required for every order.";
            checkText+="\r\n\r\nSELL PLAN\r\n"+sellSize+"\r\n"+Value("sell_plan")+"\r\n"+Value("sell_distance")+"\r\n\r\nBUY PLAN\r\n"+buySize+"\r\n"+Value("buy_plan")+"\r\n"+Value("buy_distance")+"\r\n\r\n"+Value("risk_regime")+" · Risk budget "+Value("risk_budget")+" "+Value("currency");
            if(checks.Text!=checkText)checks.Text=checkText;
            yes.Enabled=liveQuote&&riskAck.Checked&&acknowledgedLots>0&&Value("confirm_valid")!="0";cancel.Enabled=fresh;
            review.Text=Value("confirm_title")+"\r\n\r\n"+Value("confirm_plan")+"\r\n"+Value("confirm_costs")+"\r\n\r\nRecommended baseline SL: "+(Value("confirm_sl_recommendation")==""?"unavailable":Value("confirm_sl_recommendation"))+"\r\n"+Value("confirm_sl_recommendation_reason")+"\r\n\r\n"+Value("confirm_warning")+(Value("confirm_cost_contract")==""?"":"\r\n"+Value("confirm_cost_contract"));
            yes.AccessibleName="I accept the high risk and submit this manual trade";
            hints.SetToolTip(review,review.Text);
            LayoutContent();
            PublishWeb();
        }
        void Send(string action) {Send(action,"");}
        bool Send(string action,string instrument)
        {
            if(!fresh||String.IsNullOrEmpty(dataDir)||Value("session")=="")return false;
            if(app!=null)
            {
                long handle;
                if(!Int64.TryParse(Value("handle"),out handle)||!IsWindowVisible(new IntPtr(handle))||!ActiveChart(new IntPtr(handle)))
                {fresh=false;Render();return false;}
            }
            if(action=="confirm"&&(Value("confirm")!="1"||Value("review")==""))return false;
            if(action=="confirm") {
                if(Value("protocol")!=Protection.Protocol || Value("rules")!=Protection.Rules) {message.Text="Entry blocked: launcher/EA version mismatch. Install the matching package.";return false;}
                if(!riskAck.Checked||acknowledgedLots<=0)return false;
                instrument=acknowledgedLots.ToString("R",CultureInfo.InvariantCulture);
            }
            try
            {
                string target=Path.Combine(dataDir,"cmd-"+Value("chart")+"-"+Guid.NewGuid().ToString("N")+".txt");
                string temp=target+".tmp";
                string commandReview=action=="parameters"&&Value("draft")!="" ? Value("draft") : Value("review");
                File.WriteAllText(temp,action+"\n"+Value("session")+"\n"+commandReview+"\n"+Value("snapshot")+"\n"+instrument+"\n"+Protection.Protocol+"\n"+Protection.Rules+"\n",new UTF8Encoding(false));
                File.Move(temp,target);
                if(action!="parameters") {fresh=false;sell.Enabled=buy.Enabled=yes.Enabled=cancel.Enabled=false;}
                else {yes.Enabled=false;}
                return true;
            }
            catch(Exception ex) {message.Text="Request failed: "+ex.Message;return false;}
        }
        static bool ActiveChart(IntPtr chart)
        {
            for(IntPtr p=GetParent(chart);p!=IntPtr.Zero;p=GetParent(p))
            {
                var cls=new StringBuilder(128);GetClassName(p,cls,cls.Capacity);
                if(cls.ToString()=="MDIClient"||cls.ToString().StartsWith("WindowsForms10.MDICLIENT",StringComparison.OrdinalIgnoreCase))
                {
                    IntPtr active;
                    if(SendMessageTimeout(p,0x0229,IntPtr.Zero,IntPtr.Zero,DockMessageFlags,DockMessageTimeoutMs,out active)==IntPtr.Zero)return false;
                    return active!=IntPtr.Zero&&(active==chart||IsChild(active,chart));
                }
            }
            return IsWindowVisible(chart);
        }
        internal static int SelectTerminalId(int[] running,int foreground,int attached)
        {
            if(Array.IndexOf(running,foreground)>=0) return foreground;
            if(Array.IndexOf(running,attached)>=0) return attached;
            return running.Length>0 ? running[0] : 0;
        }
        static bool PreferChart(bool hasSelection,bool candidateActive,bool sameBinding)
        {return !hasSelection||candidateActive||sameBinding;}
        static IntPtr ChartWorkspace(IntPtr chart)
        {
            for(IntPtr p=GetParent(chart);p!=IntPtr.Zero;p=GetParent(p))
            {
                var cls=new StringBuilder(128);GetClassName(p,cls,cls.Capacity);
                if(cls.ToString()=="MDIClient"||cls.ToString().StartsWith("WindowsForms10.MDICLIENT",StringComparison.OrdinalIgnoreCase)) return p;
            }
            return IntPtr.Zero;
        }
        static bool MouseCaptured(Control control)
        {
            if(control.Capture) return true;
            foreach(Control child in control.Controls) if(MouseCaptured(child)) return true;
            return false;
        }
        void AttachToTerminal(IntPtr parent)
        {
            if(!TopLevel&&GetParent(Handle)==parent)return;
            Hide();
            TopLevel=false; // WS_CHILD: one MT5 Alt+Tab entry, shared movement and clipping.
            SetParent(Handle,parent);
            if(GetParent(Handle)!=parent)
                throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error(),"Cannot embed sidebar in MT5");
        }
        static Rectangle DockBounds(Point origin,Rectangle workspace)
        {
            // Workspace includes the Toolbox's bottom; its white content stays beside us.
            return new Rectangle(2,workspace.Top-origin.Y,workspace.Left-origin.X-4,workspace.Height);
        }
        static int WidthPercent(string value)
        {
            int percent;
            return Int32.TryParse(value,out percent)&&percent>=20&&percent<=50?percent:35;
        }
        static int SidebarColumn(int availableWidth,string value)
        {
            // Keep both the panel and chart usable on small terminal windows.
            if(availableWidth<524)return 0;
            return Math.Min(availableWidth-260,Math.Max(264,(int)Math.Round(availableWidth*WidthPercent(value)/100.0)+4));
        }
        bool ReserveColumn(IntPtr parent,Point origin,Rect workspace,int column)
        {
            // MT5 recalculates MDI bounds when a maximized chart changes size.
            // Resize its native left dock panes so that recalculation reserves
            // the column itself, including the chart-tab strip underneath.
            bool found=false,changed=false;
            EnumChildWindows(parent,delegate(IntPtr h,IntPtr unused) {
                if(GetParent(h)!=parent||!IsWindowVisible(h))return true;
                var cls=new StringBuilder(160);GetClassName(h,cls,cls.Capacity);
                Rect r;
                if(!cls.ToString().StartsWith("Afx:ControlBar:")||!GetWindowRect(h,out r)||
                    Math.Abs(r.Left-origin.X)>8||r.Top<workspace.Top-8||r.Bottom>workspace.Bottom+32||
                    r.Bottom-r.Top<100||r.Right>workspace.Left+8)return true;
                found=true;
                int width=column-4;
                if(r.Right-r.Left!=width)
                {
                    if(!SetWindowPos(h,IntPtr.Zero,0,r.Top-origin.Y,width,r.Bottom-r.Top,0x0014))
                        throw new InvalidOperationException("Cannot resize MT5 left dock pane");
                    changed=true;
                }
                return true;
            },IntPtr.Zero);
            if(!found)
            {
                // Market Watch is the native docking anchor, covered by our own
                // quotes. Discover the command from this terminal's menu.
                RequestDockAnchor(parent);
                return false;
            }
            pendingDockRequests.Remove(parent);
            // MFC borders can keep the workspace a few pixels from the requested
            // column. Only an actual pane resize needs a host relayout/redraw.
            if(changed)
            {
                Rect client;GetClientRect(parent,out client);
                IntPtr result;
                if(SendMessageTimeout(parent,0x0005,IntPtr.Zero,new IntPtr((client.Right-client.Left)|((client.Bottom-client.Top)<<16)),
                    DockMessageFlags,DockMessageTimeoutMs,out result)==IntPtr.Zero)return false;
                RedrawWindow(parent,IntPtr.Zero,IntPtr.Zero,0x0101); // No background erase flash.
            }
            return true;
        }
        static uint MenuCommandState(IntPtr menu,uint command)
        {
            for(int i=0;i<GetMenuItemCount(menu);i++)
            {
                if(GetMenuItemID(menu,i)==command)return GetMenuState(menu,(uint)i,0x0400);
                IntPtr child=GetSubMenu(menu,i);
                if(child!=IntPtr.Zero){uint state=MenuCommandState(child,command);if(state!=UInt32.MaxValue)return state;}
            }
            return UInt32.MaxValue;
        }
        void RequestDockAnchor(IntPtr parent)
        {
            IntPtr menu=GetMenu(parent);
            uint command=ShortcutCommand(menu,"Ctrl+M","Market Watch");
            if(command==0||command==UInt32.MaxValue)return;
            uint flags=MenuCommandState(menu,command);
            // Ctrl+M is a toggle, not a show command. A checked item can mean a
            // floating/right-docked pane or a layout still settling on another PC.
            // Never hide it or enqueue repeated toggles while MT5 is busy.
            if(flags==UInt32.MaxValue||(flags&0x000B)!=0||pendingDockRequests.Contains(parent))return;
            if(PostMessage(parent,0x0111,new IntPtr((long)command),IntPtr.Zero))pendingDockRequests.Add(parent);
        }
        void PauseDock(string status,int selectedTerminal)
        {
            fresh=false;Render();DockStatus(status);
            uint owner=0;
            IntPtr parent=IsHandleCreated&&!TopLevel?GetParent(Handle):IntPtr.Zero;
            if(parent!=IntPtr.Zero)GetWindowThreadProcessId(parent,out owner);
            // Keep the last layout during missing/unreadable snapshots. It is
            // display-only until a fresh active chart is verified again.
            if(selectedTerminal==0||owner!=(uint)selectedTerminal||parent==IntPtr.Zero||IsIconic(parent))Hide();
        }
        IntPtr FindToolbox(IntPtr parent,Rect workspace)
        {
            IntPtr found=IntPtr.Zero;
            EnumChildWindows(parent,delegate(IntPtr h,IntPtr unused) {
                if(GetParent(h)!=parent||!IsWindowVisible(h))return true;
                var cls=new StringBuilder(160);GetClassName(h,cls,cls.Capacity);
                Rect r;
                if(!cls.ToString().StartsWith("Afx:ControlBar:")||!GetWindowRect(h,out r)||r.Top<workspace.Bottom||r.Bottom-r.Top<60)return true;
                bool tabs=false;
                EnumChildWindows(h,delegate(IntPtr child,IntPtr p) {
                    var name=new StringBuilder(80);GetClassName(child,name,name.Capacity);
                    tabs|=name.ToString()=="SysTabControl32";return true;
                },IntPtr.Zero);
                // Tabs identify Toolbox even when its selected page is a browser,
                // journal or another view without a native ListView.
                if(tabs)found=h;
                return true;
            },IntPtr.Zero);
            return found;
        }
        static Rectangle ToolboxBounds(Point origin,Rectangle native,int chartLeft)
        {
            return Rectangle.FromLTRB(chartLeft-origin.X,native.Top-origin.Y,native.Right-origin.X,native.Bottom-origin.Y);
        }
        void RestoreToolbox()
        {
            toolboxStyle.Restore();
            Rect r;
            if(toolbox!=IntPtr.Zero&&GetWindowRect(toolbox,out r))
            {
                var origin=Point.Empty;ClientToScreen(GetParent(toolbox),ref origin);
                int left=origin.X+toolboxOriginalLeft;
                SetWindowPos(toolbox,IntPtr.Zero,toolboxOriginalLeft,r.Top-origin.Y,r.Right-left,r.Bottom-r.Top,0x0014);
            }
            toolbox=IntPtr.Zero;
            toolboxResizeTarget=null;
        }
        int LayoutToolbox(IntPtr parent,Point origin,Rect workspace)
        {
            toolboxStyle.EnsureDark(parent);
            IntPtr found=FindToolbox(parent,workspace);
            if(found!=toolbox)
            {
                RestoreToolbox();toolbox=found;
                Rect original;
                if(found!=IntPtr.Zero&&GetWindowRect(found,out original))toolboxOriginalLeft=original.Left-origin.X;
            }
            Rect r;
            if(found==IntPtr.Zero||!GetWindowRect(found,out r))return workspace.Bottom;
            toolboxStyle.Apply(parent,found);
            var native=Rectangle.FromLTRB(r.Left,r.Top,workspace.Right,r.Bottom);
            var target=ToolboxBounds(origin,native,workspace.Left);
            bool sameWidthAndLeft=toolboxResizeTarget.HasValue&&
                toolboxResizeTarget.Value.X==target.X&&toolboxResizeTarget.Value.Width==target.Width;
            // MFC can clamp the right edge by one pixel after a successful resize.
            if(r.Left!=target.Left+origin.X||Math.Abs(r.Right-workspace.Right)>(sameWidthAndLeft?1:0))
            {
                if(!SetWindowPos(found,IntPtr.Zero,target.X,target.Y,target.Width,target.Height,0x0014))
                    throw new InvalidOperationException("Cannot resize MT5 Toolbox");
                toolboxResizeTarget=target;
                RedrawWindow(found,IntPtr.Zero,IntPtr.Zero,0x0101);
            }
            toolboxStyle.Decorate(found);
            return r.Bottom;
        }
        void UpdateDock()
        {
            if(app==null)return;
            // A refresh must not move, hide or disable a button between mouse-down and mouse-up.
            if(updatingDock||MouseCaptured(this))return;
            updatingDock=true;
            int selected=0;
            var processes=new List<Process>();
            try
            {
                if(!String.IsNullOrEmpty(app.Cfg.Mt5Path)) processes.AddRange(Mt5.Find(app.Cfg.Mt5Path));
                foreach(var peer in MultiAccount.Snapshot())
                    if(!String.Equals(peer.Terminal,app.Cfg.Mt5Path,StringComparison.OrdinalIgnoreCase))
                        processes.AddRange(Mt5.Find(peer.Terminal));
                if(processes.Count==0) {PauseDock("Waiting for associated MT5",0);return;}
                // Follow a deliberate switch to a registered terminal. Other apps,
                // task switching and child UI must not reparent us to the primary.
                IntPtr foreground=GetAncestor(GetForegroundWindow(),2); uint foregroundPid; GetWindowThreadProcessId(foreground,out foregroundPid);
                selected=SelectTerminalId(processes.ConvertAll(p=>p.Id).ToArray(),(int)foregroundPid,dockedTerminalId);
                Process terminal=processes.Find(p=>p.Id==selected);
                dataDir=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),"MetaQuotes","Terminal","Common","Files","AutoGuardSidebar");
                if(!Directory.Exists(dataDir)){PauseDock("Waiting for sidebar data",selected);return;}
                Dictionary<string,string> chosen=null;IntPtr chart=IntPtr.Zero;bool live=false,active=false;
                foreach(string file in Directory.GetFiles(dataDir,"chart-*.ini"))
                {
                    var s=Ini.Read(file);string h,session;long handle;
                    if(!s.TryGetValue("session",out session)||String.IsNullOrEmpty(session)||!s.ContainsKey("chart")||
                        !s.TryGetValue("handle",out h)||!Int64.TryParse(h,out handle))continue;
                    IntPtr candidate=new IntPtr(handle);uint pid;GetWindowThreadProcessId(candidate,out pid);
                    if(pid!=(uint)terminal.Id)continue;
                    double age=(DateTime.UtcNow-File.GetLastWriteTimeUtc(file)).TotalSeconds;
                    bool candidateLive=age>=-2&&age<5;
                    bool candidateActive=IsWindowVisible(candidate)&&ActiveChart(candidate);
                    // Tiling can activate a chart without the EA. Keep a verified EA
                    // snapshot for display, but authorize commands only on the active EA chart.
                    if(chosen==null||(candidateLive&&!live)||(candidateLive==live&&PreferChart(true,candidateActive,session==binding)))
                    {chosen=s;chart=candidate;live=candidateLive;active=candidateActive;}
                    if(candidateActive&&candidateLive)break;
                }
                if(chosen==null){PauseDock("Waiting for AutoGuard chart: "+terminal.Id,selected);return;}
                // Process.MainWindowHandle may identify an MT5 tooltip or dialog. Resolve
                // the actual terminal root from the verified chart instead.
                IntPtr parent=GetAncestor(chart,2); // GA_ROOT (not the owner of a popup)
                if(parent==IntPtr.Zero||IsIconic(parent)) {PauseDock("MT5 main window unavailable or minimized: "+parent,0);return;}
                // Respect the selected chart. Inactive EA snapshots may be displayed,
                // but manual commands stay paused until the user selects that chart.
                // The inner chart HWND can slide outside its viewport while MT5 scrolls or
                // rearranges charts. The MDI workspace is the stable edge of the left panes.
                IntPtr workspace=ChartWorkspace(chart);
                Rect cr,client;
                if(workspace==IntPtr.Zero||!GetWindowRect(workspace,out cr)||!GetClientRect(parent,out client))
                {PauseDock("Waiting for MT5 chart workspace",selected);return;}
                var origin=new Point(client.Left,client.Top);ClientToScreen(parent,ref origin);
                int column=SidebarColumn(cr.Right-origin.X,app.Cfg.SidebarWidthPercent);
                // Reserve the requested share of MT5, independent of native pane width.
                // Reapply after MT5 relayouts (resize, tiling or pane changes).
                if(column==0){PauseDock("MT5 window too narrow for sidebar and chart",selected);return;}
                if(!ReserveColumn(parent,origin,cr,column)||!GetWindowRect(workspace,out cr))
                {PauseDock("Waiting for MT5 left dock pane (dock Market Watch on the left)",selected);return;}
                if(cr.Bottom-cr.Top<240){PauseDock("Waiting for usable MT5 workspace height",selected);return;}
                string newBinding=chosen["session"];
                if(newBinding!=binding){expanded=false;tabs.Set(0);binding=newBinding;lastQuoteTime="";bidHist.Clear();askHist.Clear();structure.Collapsed=false;upper.AutoScrollPosition=Point.Empty;}
                state=chosen;fresh=live&&active;
                AttachToTerminal(parent);
                dockedTerminalId=terminal.Id;
                var dockBounds=DockBounds(origin,Rectangle.FromLTRB(cr.Left,cr.Top,cr.Right,LayoutToolbox(parent,origin,cr)));
                if(Bounds!=dockBounds)Bounds=dockBounds;
                Render();UpdateWatch();
                if(!Visible)Show();
                // Keep the child above native left panes even when MT5 activates one on hover.
                // HWND_TOP orders siblings only; the sidebar can never float above another app.
                if(GetWindow(Handle,3)!=IntPtr.Zero) // GW_HWNDPREV: already first needs no repaint.
                    SetWindowPos(Handle,IntPtr.Zero,0,0,0,0,0x0013); // NOSIZE | NOMOVE | NOACTIVATE
                DockStatus("Attached to "+Value("symbol")+" "+Value("timeframe"));
            }
            catch(Exception ex) {fresh=false;sell.Enabled=buy.Enabled=yes.Enabled=cancel.Enabled=false;try{PauseDock(ex.Message,selected);}catch{Hide();}}
            finally {foreach(var process in processes)process.Dispose();updatingDock=false;}
        }
        void DockStatus(string status) {if(lastDockError!=status){lastDockError=status;Log.Write("MT5 sidebar: "+status);}}
        void UpdateWatch()
        {
            int count;Int32.TryParse(Value("watch_count"),out count);count=Math.Min(1000,Math.Max(0,count));
            var signature=new StringBuilder(count.ToString());
            signature.Append("|"+marketBar.Query);
            for(int i=0;i<count;i++)signature.Append('\n').Append(Value("watch_"+i));
            string next=signature.ToString();if(next==watchKey)return;
            watchKey=next;
            watch.BeginUpdate();
            try
            {
                int row=0;
                for(int i=0;i<count;i++)
                {
                    string[] values=Value("watch_"+i).Split('\t');if(values.Length==3)values=new[]{values[0],values[1],values[2],"--","--"};if(values.Length!=5)continue;
                    if(marketBar.Query.Length>0&&values[0].IndexOf(marketBar.Query,StringComparison.OrdinalIgnoreCase)<0)continue;
                    if(row>=watch.Items.Count)watch.Items.Add(new ListViewItem(values));
                    else {var item=watch.Items[row];for(int j=0;j<5;j++)if(item.SubItems[j].Text!=values[j])item.SubItems[j].Text=values[j];}
                    row++;
                }
                while(watch.Items.Count>row)watch.Items.RemoveAt(watch.Items.Count-1);
            }
            finally {watch.EndUpdate();}
        }
    }
}

