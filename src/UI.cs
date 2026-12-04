// AutoGuard Launcher - user interface
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Windows.Forms;

namespace AutoGuard
{
    sealed class StableListView : ListView
    {
        public StableListView() { DoubleBuffered=true; }
    }
    static class ListRefresh
    {
        public static void Apply(ListView list, List<ListViewItem> rows)
        {
            bool changed=list.Items.Count!=rows.Count;
            for(int i=0;!changed&&i<rows.Count;i++) {
                var old=list.Items[i];var next=rows[i];
                changed=!Object.Equals(old.Tag,next.Tag)||old.SubItems.Count!=next.SubItems.Count;
                for(int c=0;!changed&&c<next.SubItems.Count;c++)changed=old.SubItems[c].Text!=next.SubItems[c].Text;
            }
            if(!changed)return;
            var existing=new Dictionary<string,ListViewItem>();
            var selected=new HashSet<string>();string focused=null;
            foreach(ListViewItem item in list.Items) {
                string key=Convert.ToString(item.Tag);existing[key]=item;
                if(item.Selected)selected.Add(key);if(item.Focused)focused=key;
            }
            var top=list.TopItem;int topIndex=top==null?0:top.Index;
            list.BeginUpdate();
            try {
                for(int i=0;i<rows.Count;i++) {
                    var next=rows[i];ListViewItem item;
                    if(!existing.TryGetValue(Convert.ToString(next.Tag),out item))item=next;
                    else {
                        for(int c=0;c<next.SubItems.Count;c++) {
                            if(c>=item.SubItems.Count)item.SubItems.Add(next.SubItems[c].Text);
                            else if(item.SubItems[c].Text!=next.SubItems[c].Text)item.SubItems[c].Text=next.SubItems[c].Text;
                        }
                        while(item.SubItems.Count>next.SubItems.Count)item.SubItems.RemoveAt(item.SubItems.Count-1);
                        item.ToolTipText=next.ToolTipText;
                    }
                    if(item.Index!=i) {if(item.ListView!=null)list.Items.Remove(item);list.Items.Insert(i,item);}
                }
                while(list.Items.Count>rows.Count)list.Items.RemoveAt(list.Items.Count-1);
                foreach(ListViewItem item in list.Items) {
                    string key=Convert.ToString(item.Tag);
                    item.Selected=selected.Contains(key);if(key==focused)item.Focused=true;
                }
                if(top!=null&&top.ListView==list)list.TopItem=top;
                else if(list.Items.Count>0)list.TopItem=list.Items[Math.Min(topIndex,list.Items.Count-1)];
            } finally {list.EndUpdate();}
        }
    }
    // Register for both WinForms/GDI TextRenderer and GDI+ FontFamily. Keep the
    // memory and collection alive for the process; nothing is installed globally.
    static class AppTypography
    {
        static readonly System.Drawing.Text.PrivateFontCollection Fonts = new System.Drawing.Text.PrivateFontCollection();
        static readonly List<IntPtr> FontMemory = new List<IntPtr>();
        [System.Runtime.InteropServices.DllImport("gdi32.dll")]
        static extern IntPtr AddFontMemResourceEx(IntPtr memory, uint size, IntPtr reserved, ref uint count);
        static AppTypography()
        {
            foreach (string name in new[] { "Inter-Regular.ttf", "Inter-SemiBold.ttf", "Inter-Bold.ttf" })
            {
                using (var stream = typeof(AppTypography).Assembly.GetManifestResourceStream(name))
                {
                    if (stream == null) continue; // Source-only test fixtures may omit resources.
                    byte[] data = new byte[(int)stream.Length];
                    int offset = 0, read;
                    while (offset < data.Length && (read = stream.Read(data, offset, data.Length - offset)) > 0) offset += read;
                    if (offset != data.Length) throw new InvalidDataException("Incomplete bundled font: " + name);
                    IntPtr memory = System.Runtime.InteropServices.Marshal.AllocCoTaskMem(data.Length);
                    System.Runtime.InteropServices.Marshal.Copy(data, 0, memory, data.Length);
                    FontMemory.Add(memory);
                    uint count = 0;
                    if (AddFontMemResourceEx(memory, (uint)data.Length, IntPtr.Zero, ref count) == IntPtr.Zero || count == 0)
                        throw new InvalidDataException("Cannot load bundled font: " + name);
                    Fonts.AddMemoryFont(memory, data.Length);
                }
            }
        }
        public static Font Create(float size, bool strong = false, bool brand = false)
        {
            string wanted = strong ? "Inter SemiBold" : "Inter";
            foreach (FontFamily family in Fonts.Families)
                if (family.Name == wanted)
                    return new Font(family, size, brand ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Point);
            return new Font("Segoe UI", size, strong || brand ? FontStyle.Bold : FontStyle.Regular);
        }
    }

    static class Theme
    {
        public static readonly Color Bg = Color.FromArgb(12, 19, 25);
        public static readonly Color Side = Color.FromArgb(15, 24, 31);
        public static readonly Color Card = Color.FromArgb(21, 33, 42);
        public static readonly Color Line = Color.FromArgb(46, 65, 77);
        public static readonly Color Text = Color.FromArgb(237, 244, 247);
        public static readonly Color Muted = Color.FromArgb(163, 182, 193);
        public static readonly Color Accent = Color.FromArgb(103, 221, 197);
        public static readonly Color Warn = Color.FromArgb(245, 184, 75);
        public static readonly Color Danger = Color.FromArgb(240, 97, 109);
        public static readonly Font Body = AppTypography.Create(9.5f);
        public static readonly Font Bold = AppTypography.Create(10f, true);
        public static readonly Font Title = AppTypography.Create(20f, true);
        public static readonly Font Big = AppTypography.Create(16f, true);
        public static readonly Font Small = AppTypography.Create(8.5f);
    }

    class Card : Panel
    {
        public Card() { DoubleBuffered = true; ResizeRedraw = true; BackColor = Theme.Bg; }
        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            using (var p = Rounded(new Rectangle(0, 0, Width - 1, Height - 1), 14))
            using (var b = new SolidBrush(Theme.Card))
            using (var pen = new Pen(Theme.Line))
            {
                e.Graphics.FillPath(b, p);
                e.Graphics.DrawPath(pen, p);
            }
        }
        public static GraphicsPath Rounded(Rectangle r, int rad)
        {
            var p = new GraphicsPath();
            int d = rad * 2;
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }
    }

    class Dot : Control
    {
        public Color Fill = Theme.Muted;
        public Dot() { SetStyle(ControlStyles.SupportsTransparentBackColor | ControlStyles.OptimizedDoubleBuffer, true); BackColor = Theme.Card; Size = new Size(18, 18); }
        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            using (var halo = new SolidBrush(Color.FromArgb(60, Fill))) e.Graphics.FillEllipse(halo, 0, 0, Width - 1, Height - 1);
            using (var b = new SolidBrush(Fill)) e.Graphics.FillEllipse(b, 4, 4, Width - 9, Height - 9);
        }
    }


    // Dashboard chart: 24-hour timeline strip + 7-day coverage bars, drawn from Uptime data.
    class CoverageChart : Control
    {
        static readonly Color NoData = Color.FromArgb(30, 39, 58);
        static readonly Color Down = Color.FromArgb(78, 36, 48);

        public CoverageChart()
        {
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint, true);
            BackColor = Theme.Card; ForeColor = Theme.Muted;
        }

        static Color Blend(Color a, Color b, double t)
        {
            return Color.FromArgb((int)(a.R + (b.R - a.R) * t), (int)(a.G + (b.G - a.G) * t), (int)(a.B + (b.B - a.B) * t));
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            DateTime now = DateTime.Now;
            int W = Width;

            // ---- last 24 hours (96 buckets of 15 min)
            TextRenderer.DrawText(g, "LAST 24 HOURS  -  green = MetaTrader 5 and AutoGuard running", Theme.Small, new Point(0, 0), Theme.Muted);
            DateTime start = now.AddHours(-24);
            const int N = 96;
            float bw = (W - 2f) / N;
            for (int i = 0; i < N; i++)
            {
                DateTime a = start.AddMinutes(i * 15), b = a.AddMinutes(15);
                double p = Uptime.Percent(a, b);
                Color c = p < 0 ? NoData : Blend(Down, Theme.Accent, p);
                using (var br = new SolidBrush(c)) g.FillRectangle(br, 1 + i * bw, 20, Math.Max(1f, bw - 1.5f), 26);
            }
            for (int k = 0; k <= 4; k++)
            {
                DateTime t = start.AddHours(k * 6);
                string txt = t.ToString("HH:mm");
                Size sz = TextRenderer.MeasureText(txt, Theme.Small);
                int x = (int)(1 + (W - 2f) * k / 4f) - (k == 0 ? 0 : (k == 4 ? sz.Width : sz.Width / 2));
                TextRenderer.DrawText(g, txt, Theme.Small, new Point(x, 48), Theme.Muted);
            }

            // ---- last 7 days
            TextRenderer.DrawText(g, "LAST 7 DAYS  -  daily coverage", Theme.Small, new Point(0, 76), Theme.Muted);
            float slot = W / 7f;
            int top = 112, bottom = 152;
            for (int d = 0; d < 7; d++)
            {
                DateTime ds = now.Date.AddDays(d - 6), de = ds.AddDays(1);
                double p = Uptime.Percent(ds, de);
                float bwid = Math.Min(48f, slot - 24f);
                float x = d * slot + (slot - bwid) / 2f;
                using (var track = new SolidBrush(NoData))
                using (var path = Card.Rounded(new Rectangle((int)x, top, (int)bwid, bottom - top), 5))
                    g.FillPath(track, path);
                string label = d == 6 ? "Today" : ds.ToString("ddd");
                Size ls = TextRenderer.MeasureText(label, Theme.Small);
                TextRenderer.DrawText(g, label, Theme.Small, new Point((int)(x + bwid / 2 - ls.Width / 2), bottom + 4), Theme.Muted);
                if (p < 0)
                {
                    TextRenderer.DrawText(g, "-", Theme.Small, new Point((int)(x + bwid / 2 - 3), top + 12), Theme.Muted);
                    continue;
                }
                int h = Math.Max(4, (int)((bottom - top) * p));
                Color c = p >= 0.9 ? Theme.Accent : (p >= 0.6 ? Theme.Warn : Theme.Danger);
                using (var fill = new SolidBrush(c))
                using (var path = Card.Rounded(new Rectangle((int)x, bottom - h, (int)bwid, h), 5))
                    g.FillPath(fill, path);
                string v = (int)Math.Round(p * 100) + "%";
                Size vs = TextRenderer.MeasureText(v, Theme.Small);
                TextRenderer.DrawText(g, v, Theme.Small, new Point((int)(x + bwid / 2 - vs.Width / 2), top - 16), Theme.Text);
            }
        }
    }

    class MainForm : Form
    {
        // Present the WinForms child windows together, including native labels/list rows.
        protected override CreateParams CreateParams
        {
            get {var cp=base.CreateParams;cp.ExStyle|=0x02000000;return cp;}
        }
        readonly TrayApp app;
        readonly Panel[] pages = new Panel[4];
        readonly Button[] navs = new Button[4];
        Dot dot;
        Label stTitle, stSub, stProt, vAcc, vLink, vCheck, vCover, vTrk;
        CoverageChart chart;
        Button btnStart, btnStop, btnRestart;
        ListView lv;
        ImageList rowH;
        TextBox logBox, tbPath, tbExpert, tbSymbol, tbTracker;
        Font logFont;
        ComboBox cbPeriod;
        Label saveMsg;
        readonly Dictionary<string, CheckBox> checks = new Dictionary<string, CheckBox>();
        public bool Silent;

        public MainForm(TrayApp a)
        {
            app = a;
            DoubleBuffered = true;
            AutoScaleDimensions = new SizeF(96F, 96F);
            AutoScaleMode = AutoScaleMode.Dpi;
            Text = "AutoGuard";
            ClientSize = new Size(940, 640);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Theme.Bg;
            ForeColor = Theme.Text;
            Font = Theme.Body;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            BuildSidebar();
            var host = new Canvas();
            host.SetBounds(200, 0, 740, 640);
            host.BackColor = Theme.Bg;
            Controls.Add(host);
            for (int i = 0; i < 4; i++)
            {
                pages[i] = new Canvas();
                pages[i].SetBounds(0, 0, 740, 640);
                pages[i].BackColor = Theme.Bg;
                host.Controls.Add(pages[i]);
            }
            BuildDashboard(pages[0]);
            BuildAccounts(pages[1]);
            BuildSettings(pages[2]);
            BuildLog(pages[3]);
            foreach (string l in Log.Snapshot(500)) logBox.AppendText(l + "\r\n");
            ShowPage(0);
            RefreshStatus();
            RefreshAccounts();
            FormClosing += OnClosing;
        }

        // ------------------------------------------------------------ helpers
        static Label Lbl(Control parent, string text, int x, int y, int w, int h, Font f, Color c, Color back)
        {
            var l = new Label();
            l.Text = text; l.SetBounds(x, y, w, h); l.Font = f; l.ForeColor = c; l.BackColor = back;
            parent.Controls.Add(l);
            return l;
        }

        static Button Btn(Control parent, string text, int x, int y, int w, bool accent)
        {
            var b = new Button();
            b.Text = text; b.SetBounds(x, y, w, 38);
            b.FlatStyle = FlatStyle.Flat;
            b.Cursor = Cursors.Hand;
            b.Font = Theme.Bold;
            b.UseVisualStyleBackColor = false;
            if (accent)
            {
                b.BackColor = Theme.Accent; b.ForeColor = Color.FromArgb(8, 30, 22);
                b.FlatAppearance.BorderSize = 0;
                b.FlatAppearance.MouseOverBackColor = Color.FromArgb(80, 230, 180);
            }
            else
            {
                b.BackColor = Theme.Card; b.ForeColor = Theme.Text;
                b.FlatAppearance.BorderColor = Theme.Line;
                b.FlatAppearance.MouseOverBackColor = Color.FromArgb(32, 42, 64);
            }
            parent.Controls.Add(b);
            return b;
        }

        static TextBox Tb(Control parent, int x, int y, int w)
        {
            var t = new TextBox();
            t.SetBounds(x, y, w, 28);
            t.BackColor = Theme.Card; t.ForeColor = Theme.Text; t.BorderStyle = BorderStyle.FixedSingle;
            parent.Controls.Add(t);
            return t;
        }

        // ------------------------------------------------------------ sidebar
        void BuildSidebar()
        {
            var side = new Panel();
            side.SetBounds(0, 0, 200, 640);
            side.BackColor = Theme.Side;
            Controls.Add(side);

            var logo = new Panel();
            logo.SetBounds(22, 26, 34, 34);
            logo.BackColor = Theme.Side;
            logo.Paint += delegate (object s, PaintEventArgs e)
            {
                e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
                using (var p = Card.Rounded(new Rectangle(0, 0, 33, 33), 9))
                using (var b = new LinearGradientBrush(new Rectangle(0, 0, 34, 34), Color.FromArgb(45, 212, 160), Color.FromArgb(30, 130, 200), 60f))
                    e.Graphics.FillPath(b, p);
                var pts = new PointF[] { new PointF(17, 7), new PointF(27, 11), new PointF(26, 20), new PointF(17, 28), new PointF(8, 20), new PointF(7, 11) };
                using (var br = new SolidBrush(Color.FromArgb(10, 24, 32))) e.Graphics.FillPolygon(br, pts);
            };
            side.Controls.Add(logo);
            Lbl(side, "AutoGuard", 64, 24, 130, 26, Theme.Bold, Theme.Text, Theme.Side);
            Lbl(side, "MT5 + tracker", 64, 44, 130, 18, Theme.Small, Theme.Muted, Theme.Side);

            string[] names = { "Dashboard", "Accounts", "Settings", "Log" };
            for (int i = 0; i < 4; i++)
            {
                int idx = i;
                var b = new Button();
                b.Text = "   " + names[i];
                b.SetBounds(0, 100 + i * 46, 200, 42);
                b.FlatStyle = FlatStyle.Flat;
                b.FlatAppearance.BorderSize = 0;
                b.FlatAppearance.MouseOverBackColor = Color.FromArgb(20, 27, 42);
                b.TextAlign = ContentAlignment.MiddleLeft;
                b.Padding = new Padding(18, 0, 0, 0);
                b.Font = Theme.Bold;
                b.Cursor = Cursors.Hand;
                b.UseVisualStyleBackColor = false;
                b.Click += delegate { ShowPage(idx); };
                side.Controls.Add(b);
                navs[i] = b;
            }
            Lbl(side, "Closing this window also\ncloses MetaTrader 5\n(see Settings).", 20, 562, 170, 54, Theme.Small, Theme.Muted, Theme.Side);
        }

        void ShowPage(int i)
        {
            for (int k = 0; k < 4; k++)
            {
                pages[k].Visible = (k == i);
                navs[k].BackColor = (k == i) ? Theme.Card : Theme.Side;
                navs[k].ForeColor = (k == i) ? Theme.Accent : Theme.Muted;
            }
            if (i == 2) LoadSettingsToUi();
        }

        // ---------------------------------------------------------- dashboard
        void BuildDashboard(Panel p)
        {
            Lbl(p, "Dashboard", 32, 22, 400, 40, Theme.Title, Theme.Text, Theme.Bg);

            var card = new Card();
            card.SetBounds(32, 70, 676, 130);
            p.Controls.Add(card);
            dot = new Dot();
            dot.Location = new Point(24, 24);
            card.Controls.Add(dot);
            stTitle = Lbl(card, "", 54, 14, 600, 32, Theme.Big, Theme.Text, Theme.Card);
            stSub = Lbl(card, "", 56, 48, 600, 22, Theme.Body, Theme.Muted, Theme.Card);
            stProt = Lbl(card, "", 24, 82, 630, 40, Theme.Body, Theme.Warn, Theme.Card);

            btnStart = Btn(p, "Start MetaTrader 5", 32, 214, 170, true);
            btnStop = Btn(p, "Stop MetaTrader 5", 214, 214, 170, false);
            btnRestart = Btn(p, "Restart", 396, 214, 120, false);
            btnStart.Click += delegate { app.StartMt5(); };
            btnStop.Click += delegate { app.StopMt5(true, null); };
            btnRestart.Click += delegate { app.RestartMt5(); };
            var btnTrk = Btn(p, "Trade dashboard", 528, 214, 180, false);
            btnTrk.Click += delegate { app.StartTracker(true); };

            string[] caps = { "ACCOUNTS IN MT5", "LINKING", "LAST CHECK", "TRADE TRACKER" };
            Label[] vals = new Label[4];
            for (int i = 0; i < 4; i++)
            {
                var c = new Card();
                c.SetBounds(32 + i * 172, 264, 160, 80);
                p.Controls.Add(c);
                Lbl(c, caps[i], 16, 12, 140, 16, Theme.Small, Theme.Muted, Theme.Card);
                vals[i] = Lbl(c, "-", 16, 32, 140, 34, Theme.Big, Theme.Text, Theme.Card);
            }
            vAcc = vals[0]; vLink = vals[1]; vCheck = vals[2]; vTrk = vals[3];

            var cc = new Card();
            cc.SetBounds(32, 360, 676, 252);
            p.Controls.Add(cc);
            Lbl(cc, "Terminal uptime", 20, 14, 300, 24, Theme.Bold, Theme.Text, Theme.Card);
            vCover = Lbl(cc, "", 330, 16, 326, 20, Theme.Body, Theme.Accent, Theme.Card);
            vCover.TextAlign = ContentAlignment.MiddleRight;
            chart = new CoverageChart();
            chart.SetBounds(16, 48, 644, 190);
            cc.Controls.Add(chart);
        }

        // ----------------------------------------------------------- accounts
        void BuildAccounts(Panel p)
        {
            Lbl(p, "Accounts", 32, 26, 400, 40, Theme.Title, Theme.Text, Theme.Bg);
            Lbl(p, "Mirrors the accounts saved in MetaTrader 5. Delete one in MT5 and it disappears here too.", 32, 70, 676, 20, Theme.Body, Theme.Muted, Theme.Bg);

            lv = new StableListView();
            lv.SetBounds(32, 104, 676, 370);
            lv.View = View.Details; lv.FullRowSelect = true; lv.MultiSelect = false; lv.HideSelection = false;
            lv.BorderStyle = BorderStyle.None; lv.BackColor = Theme.Card; lv.ForeColor = Theme.Text;
            lv.OwnerDraw = true;
            rowH = new ImageList(); rowH.ImageSize = new Size(1, 34); lv.SmallImageList = rowH;   // taller rows
            lv.Columns.Add("Login", 150);
            lv.Columns.Add("Server", 220);
            lv.Columns.Add("Label", 200);
            lv.Columns.Add("", 90);
            lv.DrawItem += delegate (object s, DrawListViewItemEventArgs e) { };
            lv.DrawColumnHeader += delegate (object s, DrawListViewColumnHeaderEventArgs e)
            {
                using (var b = new SolidBrush(Theme.Side)) e.Graphics.FillRectangle(b, e.Bounds);
                TextRenderer.DrawText(e.Graphics, e.Header.Text, Theme.Small, new Rectangle(e.Bounds.X + 10, e.Bounds.Y, e.Bounds.Width - 10, e.Bounds.Height),
                    Theme.Muted, TextFormatFlags.VerticalCenter | TextFormatFlags.Left);
            };
            lv.DrawSubItem += delegate (object s, DrawListViewSubItemEventArgs e)
            {
                Color back = e.Item.Selected ? Color.FromArgb(32, 46, 70) : Theme.Card;
                using (var b = new SolidBrush(back)) e.Graphics.FillRectangle(b, e.Bounds);
                Color fc = e.ColumnIndex == 3 ? Theme.Accent : (e.ColumnIndex == 2 ? Theme.Muted : Theme.Text);
                TextRenderer.DrawText(e.Graphics, e.SubItem.Text, lv.Font, new Rectangle(e.Bounds.X + 10, e.Bounds.Y, e.Bounds.Width - 10, e.Bounds.Height),
                    fc, TextFormatFlags.VerticalCenter | TextFormatFlags.Left | TextFormatFlags.EndEllipsis);
            };
            lv.DoubleClick += delegate { EditLabel(); };
            p.Controls.Add(lv);

            var b1 = Btn(p, "Edit label", 32, 490, 130, false);
            var b2 = Btn(p, "Rescan now", 174, 490, 130, false);
            var b3 = Btn(p, "Copy diagnostics", 316, 490, 160, false);
            b1.Click += delegate { EditLabel(); };
            b2.Click += delegate { app.CheckAccounts(true); };
            b3.Click += delegate
            {
                string dd = Mt5.DataDir(app.Cfg.Mt5Path);
                string rep = dd == null ? "MT5 data folder not found." : Accounts.Diagnostics(dd);
                try { Clipboard.SetText(rep); MessageBox.Show(this, "Diagnostics copied to the clipboard.", "AutoGuard"); }
                catch { }
            };
        }

        void EditLabel()
        {
            if (lv.SelectedItems.Count == 0) return;
            ListViewItem it = lv.SelectedItems[0];
            string v = Prompt(this, "Label for account " + it.Text, "Short name (optional):", it.SubItems[2].Text);
            if (v == null) return;
            Mirror.SetLabel(it.Text, it.SubItems[1].Text, v);
            RefreshAccounts();
        }

        static string Prompt(IWin32Window owner, string title, string text, string def)
        {
            using (var f = new Form())
            {
                f.Text = title; f.ClientSize = new Size(380, 130); f.FormBorderStyle = FormBorderStyle.FixedDialog;
                f.StartPosition = FormStartPosition.CenterParent; f.MaximizeBox = false; f.MinimizeBox = false; f.ShowInTaskbar = false;
                f.BackColor = Theme.Bg; f.ForeColor = Theme.Text; f.Font = Theme.Body;
                Lbl(f, text, 16, 14, 340, 20, Theme.Body, Theme.Muted, Theme.Bg);
                var t = Tb(f, 16, 40, 348); t.Text = def;
                var ok = Btn(f, "OK", 168, 80, 90, true); var cancel = Btn(f, "Cancel", 270, 80, 94, false);
                ok.DialogResult = DialogResult.OK; cancel.DialogResult = DialogResult.Cancel;
                f.AcceptButton = ok; f.CancelButton = cancel;
                return f.ShowDialog(owner) == DialogResult.OK ? t.Text.Trim() : null;
            }
        }

        // ----------------------------------------------------------- settings
        void BuildSettings(Panel p)
        {
            Lbl(p, "Settings", 32, 26, 400, 40, Theme.Title, Theme.Text, Theme.Bg);
            Lbl(p, "MetaTrader 5 program (terminal64.exe)", 32, 78, 400, 18, Theme.Small, Theme.Muted, Theme.Bg);
            tbPath = Tb(p, 32, 100, 500);
            var browse = Btn(p, "Browse", 542, 96, 80, false);
            var detect = Btn(p, "Detect", 630, 96, 78, false);
            browse.Click += delegate
            {
                using (var d = new OpenFileDialog())
                {
                    d.Filter = "terminal64.exe|terminal64.exe|Programs|*.exe";
                    if (d.ShowDialog(this) == DialogResult.OK) tbPath.Text = d.FileName;
                }
            };
            detect.Click += delegate
            {
                string f = Mt5.Detect();
                if (f != null) tbPath.Text = f; else MessageBox.Show(this, "MetaTrader 5 was not found. Use Browse.", "AutoGuard");
            };

            Lbl(p, "Expert Advisor name", 32, 148, 200, 18, Theme.Small, Theme.Muted, Theme.Bg);
            Lbl(p, "Home symbol", 248, 148, 200, 18, Theme.Small, Theme.Muted, Theme.Bg);
            Lbl(p, "Timeframe", 464, 148, 200, 18, Theme.Small, Theme.Muted, Theme.Bg);
            tbExpert = Tb(p, 32, 170, 200);
            tbSymbol = Tb(p, 248, 170, 200);
            cbPeriod = new ComboBox();
            cbPeriod.SetBounds(464, 170, 120, 28);
            cbPeriod.DropDownStyle = ComboBoxStyle.DropDownList;
            cbPeriod.FlatStyle = FlatStyle.Flat;
            cbPeriod.BackColor = Theme.Card; cbPeriod.ForeColor = Theme.Text;
            cbPeriod.Items.AddRange(new object[] { "M1", "M5", "M15", "M30", "H1", "H4", "D1" });
            p.Controls.Add(cbPeriod);

            string[,] opts = {
                { "StartWithWindows", "Start AutoGuard with Windows (tray)" },
                { "LaunchAtSignIn", "Launch MetaTrader 5 at sign-in" },
                { "OpenMt5OnLaunch", "Launch MT5 when I open this app" },
                { "OpenWindowWithMt5", "Open this window when MT5 starts" },
                { "CloseWithMt5", "Close this window when MT5 closes" },
                { "CloseMt5WithApp", "Close MT5 when this window is closed" },
                { "ConfirmClose", "Ask before closing MT5" },
                { "ForceKill", "Force-close MT5 if it ignores close (20 s)" },
                { "AttachProfile", "Attach EA via default chart (experimental)" },
                { "StartTracker", "Run the trade tracker with MT5 / this app" },
                { "OpenDashboardOnLaunch", "Open trade dashboard when I open this" },
                { "AutoCheckUpdates", "Check GitHub for updates automatically" } };
            for (int i = 0; i < 12; i++)
            {
                var c = new CheckBox();
                c.Text = opts[i, 1];
                int col = i < 6 ? 0 : 1, row = i < 6 ? i : i - 6;
                c.SetBounds(32 + col * 340, 220 + row * 32, 330, 26);
                c.ForeColor = Theme.Text; c.BackColor = Theme.Bg; c.Cursor = Cursors.Hand;
                p.Controls.Add(c);
                checks[opts[i, 0]] = c;
            }

            Lbl(p, "Tracker folder (contains tracker.py) - leave empty to use the 'tracker' folder next to AutoGuard.exe", 32, 420, 680, 18, Theme.Small, Theme.Muted, Theme.Bg);
            tbTracker = Tb(p, 32, 442, 500);
            var tBrowse = Btn(p, "Browse", 542, 438, 80, false);
            var tOpen = Btn(p, "Open", 630, 438, 78, false);
            tBrowse.Click += delegate
            {
                using (var d = new FolderBrowserDialog())
                {
                    d.Description = "Select the tracker folder (the one that contains tracker.py)";
                    if (d.ShowDialog(this) == DialogResult.OK) tbTracker.Text = d.SelectedPath;
                }
            };
            tOpen.Click += delegate
            {
                string td = Tracker.FindDir(app.Cfg);
                if (td != null) { try { System.Diagnostics.Process.Start("explorer.exe", "\"" + td + "\""); } catch { } }
                else MessageBox.Show(this, "No tracker folder found yet.", "AutoGuard");
            };

            var save = Btn(p, "Save settings", 32, 500, 140, true);
            var test = Btn(p, "Run self-test", 184, 500, 140, false);
            var pip = Btn(p, "Install / repair Python package", 336, 500, 230, false);
            var upd = Btn(p, "Check updates", 578, 500, 130, false);
            saveMsg = Lbl(p, "AutoGuard v" + Protection.BuildId + " (" + Updater.DefaultRepo + ")", 32, 548, 676, 40, Theme.Body, Theme.Accent, Theme.Bg);
            upd.Click += delegate
            {
                UpdateSnapshot snap = Updater.Current;
                if (snap.Ready)
                {
                    DialogResult r = MessageBox.Show(this,
                        "AutoGuard v" + snap.AvailableVersion + " is downloaded and verified.\r\nInstall and restart AutoGuard now? (MT5 stays open.)",
                        "AutoGuard Update", MessageBoxButtons.YesNo, MessageBoxIcon.Information);
                    if (r == DialogResult.Yes)
                    {
                        string err;
                        if (!app.InstallUpdate(out err)) saveMsg.Text = err;
                    }
                    return;
                }
                saveMsg.Text = "Checking GitHub for updates...";
                app.CheckForUpdates(true);
            };
            pip.Click += delegate
            {
                saveMsg.Text = "Installing the MetaTrader5 package... this can take a minute.";
                pip.Enabled = false;
                System.Threading.ThreadPool.QueueUserWorkItem(delegate
                {
                    bool ok = Tracker.InstallPackage();
                    Log.Write(ok ? "MetaTrader5 package installed / up to date." : "Could not install the MetaTrader5 package (needs Python 3.10-3.13, 64-bit, and internet).");
                    try
                    {
                        BeginInvoke((Action)delegate
                        {
                            pip.Enabled = true;
                            saveMsg.Text = ok ? "MetaTrader5 package is installed." : "Install failed - see the Log page.";
                        });
                    }
                    catch { }
                });
            };
            save.Click += delegate
            {
                lock (app.CfgLock)
                {
                    app.Cfg.Mt5Path = Ini.CleanValue(tbPath.Text).Trim();
                    string exp = Ini.CleanValue(tbExpert.Text).Trim();
                    app.Cfg.Expert = exp.Length > 0 ? exp : "AutoGuard";
                    string sym = Ini.CleanValue(tbSymbol.Text).Trim();
                    app.Cfg.Symbol = sym.Length > 0 ? sym : "EURUSD";
                    app.Cfg.Period = cbPeriod.SelectedItem != null ? (string)cbPeriod.SelectedItem : "M1";
                    app.Cfg.TrackerDir = Ini.CleanValue(tbTracker.Text).Trim();
                    foreach (var f in typeof(Settings).GetFields())
                    {
                        CheckBox cb;
                        if (checks.TryGetValue(f.Name, out cb)) f.SetValue(app.Cfg, cb.Checked);
                    }
                }
                app.SaveSettings();
                saveMsg.Text = "Saved.";
            };
            test.Click += delegate { app.SelfTest(this); };
        }

        void LoadSettingsToUi()
        {
            Settings c = app.Cfg;
            tbPath.Text = c.Mt5Path; tbExpert.Text = c.Expert; tbSymbol.Text = c.Symbol; tbTracker.Text = c.TrackerDir;
            cbPeriod.SelectedItem = c.Period;
            if (cbPeriod.SelectedIndex < 0) cbPeriod.SelectedIndex = 0;
            foreach (var f in typeof(Settings).GetFields())
            {
                CheckBox cb;
                if (checks.TryGetValue(f.Name, out cb)) cb.Checked = (bool)f.GetValue(c);
            }
            saveMsg.Text = "AutoGuard v" + Protection.BuildId + " | " + Updater.Current.Message;
        }

        // ---------------------------------------------------------------- log
        void BuildLog(Panel p)
        {
            Lbl(p, "Log", 32, 26, 400, 40, Theme.Title, Theme.Text, Theme.Bg);
            logBox = new TextBox();
            logBox.SetBounds(32, 84, 676, 490);
            logBox.Multiline = true; logBox.ReadOnly = true; logBox.ScrollBars = ScrollBars.Vertical;
            logBox.BackColor = Theme.Card; logBox.ForeColor = Theme.Text; logBox.BorderStyle = BorderStyle.None;
            logFont = new Font("Consolas", 9.5f);
            logBox.Font = logFont;
            p.Controls.Add(logBox);
        }

        public void AppendLog(string line)
        {
            if (logBox != null && !logBox.IsDisposed) logBox.AppendText(line + "\r\n");
        }

        // ------------------------------------------------------------ refresh
        public void RefreshStatus()
        {
            bool run = app.IsRunning;
            Color statusColor = run ? Theme.Accent : Theme.Muted;
            if(dot.Fill != statusColor) {dot.Fill = statusColor; dot.Invalidate();}
            if (run)
            {
                stTitle.Text = "MetaTrader 5 is running";
                string up = app.Mt5Start.HasValue ? "Up " + Fmt(DateTime.Now - app.Mt5Start.Value) + "   \u2022   " : "";
                stSub.Text = up + app.Cfg.Mt5Path;
                bool protectionWarning;
                stProt.Text = Protection.Status(app.Cfg, run, app.Mt5Start, out protectionWarning);
                stProt.ForeColor = protectionWarning ? Theme.Warn : Theme.Accent;
            }
            else
            {
                stTitle.Text = "MetaTrader 5 is not running";
                stSub.Text = File.Exists(app.Cfg.Mt5Path ?? "") ? app.Cfg.Mt5Path : "MT5 program not found - set the path in Settings.";
                stProt.Text = "Automatic protection is stopped because MT5 is closed. Existing broker SL/TP remain in place.";
                stProt.ForeColor = Theme.Warn;
            }
            btnStart.Enabled = !run; btnStop.Enabled = run; btnRestart.Enabled = run;
            string link = (app.Cfg.OpenWindowWithMt5 || app.Cfg.CloseWithMt5 ? "Open" : "") + (app.Cfg.CloseMt5WithApp ? (app.Cfg.OpenWindowWithMt5 || app.Cfg.CloseWithMt5 ? " + " : "") + "Close" : "");
            vLink.Text = link.Length > 0 ? link : "Off";
            vAcc.Text = app.Accts.Count.ToString();
            vCheck.Text = app.LastCheck == DateTime.MinValue ? "-" : app.LastCheck.ToString("HH:mm:ss");
            vTrk.Text = app.TrackerState;
            vTrk.ForeColor = app.TrackerOk ? Theme.Accent : (app.TrackerState == "Off" || app.TrackerState == "Starting" ? Theme.Muted : Theme.Warn);
            double d1 = Uptime.Percent(DateTime.Now.AddHours(-24), DateTime.Now);
            double d7 = Uptime.Percent(DateTime.Now.AddDays(-7), DateTime.Now);
            vCover.Text = "24 h: " + (d1 < 0 ? "-" : (int)Math.Round(d1 * 100) + "%") + "     7 days: " + (d7 < 0 ? "-" : (int)Math.Round(d7 * 100) + "%");
            chart.Invalidate();
        }

        static string Fmt(TimeSpan t)
        {
            if (t.TotalHours >= 1) return (int)t.TotalHours + "h " + t.Minutes + "m";
            return t.Minutes + "m " + t.Seconds + "s";
        }

        public void RefreshAccounts()
        {
            if (lv == null) return;
            var rows=new List<ListViewItem>();
            foreach (Acct a in app.Accts)
            {
                var it = new ListViewItem(a.Login) {Tag=a.Server+"|"+a.Login};
                it.SubItems.Add(a.Server);
                it.SubItems.Add(Mirror.LabelFor(a.Login,a.Server));
                it.SubItems.Add(a.Login == app.CurrentLogin && a.Server == app.CurrentServer ? "\u25CF active" : "");
                rows.Add(it);
            }
            ListRefresh.Apply(lv,rows);
            RefreshStatus();
        }

        // ------------------------------------------------------------ closing
        void OnClosing(object s, FormClosingEventArgs e)
        {
            if (Silent || e.CloseReason != CloseReason.UserClosing) return;
            if (app.Cfg.CloseMt5WithApp && app.IsRunning)
            {
                if (app.Cfg.ConfirmClose)
                {
                    DialogResult r = MessageBox.Show(this,
                        "Closing AutoGuard will also close MetaTrader 5.\r\nOrders are not protected while MT5 is closed.\r\n\r\nClose both?",
                        "AutoGuard", MessageBoxButtons.YesNo, MessageBoxIcon.Warning);
                    if (r != DialogResult.Yes) { e.Cancel = true; return; }
                }
                app.StopMt5(false, null);
            }
        }

        public void CloseSilently() { Silent = true; Close(); }

        protected override void Dispose(bool disposing)
        {
            base.Dispose(disposing);
            if (disposing)
            {
                if (rowH != null) { rowH.Dispose(); rowH = null; }
                if (logFont != null) { logFont.Dispose(); logFont = null; }
            }
        }
    }
}
