using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

namespace AutoGuard
{
    // Presentation only. MT5 continues to own every Toolbox window, row, menu,
    // service and trade action. Scalar color messages need no remote pointers,
    // hooks, injected DLLs or replacement controls.
    sealed class NativeToolboxStyle
    {
        delegate bool EachWindow(IntPtr window,IntPtr value);
        [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr window,EachWindow callback,IntPtr value);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr window,StringBuilder text,int length);
        [DllImport("user32.dll")] static extern bool IsWindow(IntPtr window);
        [DllImport("user32.dll")] static extern bool IsChild(IntPtr parent,IntPtr child);
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window,out uint process);
        [DllImport("user32.dll")] static extern IntPtr GetMenu(IntPtr window);
        [DllImport("user32.dll")] static extern IntPtr GetSubMenu(IntPtr menu,int index);
        [DllImport("user32.dll")] static extern int GetMenuItemCount(IntPtr menu);
        [DllImport("user32.dll")] static extern uint GetMenuItemID(IntPtr menu,int index);
        [DllImport("user32.dll")] static extern uint GetMenuState(IntPtr menu,uint item,uint flags);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetMenuString(IntPtr menu,uint item,StringBuilder text,int length,uint flags);
        [DllImport("user32.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern IntPtr SendMessageTimeout(IntPtr window,uint message,IntPtr w,IntPtr l,uint flags,uint timeout,out UIntPtr result);
        [DllImport("user32.dll")] static extern bool InvalidateRect(IntPtr window,IntPtr rect,bool erase);
        const uint GetBackground=0x1000,SetBackground=0x1001,GetText=0x1023,SetText=0x1024,GetTextBackground=0x1025,SetTextBackground=0x1026;
        const uint Background=0x00231408,Text=0x00faf3ea;
        readonly Dictionary<IntPtr,uint> themedRoots=new Dictionary<IntPtr,uint>();
        readonly Dictionary<IntPtr,Colors> original=new Dictionary<IntPtr,Colors>();
        DateTime nextRefresh=DateTime.MinValue;
        IntPtr currentToolbox;
        ToolboxBackdrop backdrop;
        IntPtr backdropParent;
        bool dark;
        bool artworkFailed;
        sealed class Colors {public uint Process,Background,Text,TextBackground;public IntPtr Toolbox;}

        static bool Message(IntPtr window,uint message,uint value,out uint result)
        {
            UIntPtr answer;
            // SMTO_BLOCK | SMTO_ABORTIFHUNG | SMTO_ERRORONEXIT. A stopped or
            // busy terminal must never hang the launcher or reenter its timer.
            bool ok=SendMessageTimeout(window,message,IntPtr.Zero,new IntPtr(unchecked((int)value)),0x23,100,out answer)!=IntPtr.Zero;
            result=unchecked((uint)answer.ToUInt64());return ok;
        }
        static string MenuLabel(IntPtr menu,int index)
        {
            var text=new StringBuilder(160);GetMenuString(menu,(uint)index,text,text.Capacity,0x400);
            return text.ToString().Replace("&","").Trim();
        }
        static bool RefreshThemeMenu(IntPtr terminal,IntPtr themes,int index)
        {
            // MFC updates radio/check states lazily. This refreshes the submenu
            // state without opening a menu, activating a chart or taking focus.
            UIntPtr result;
            return SendMessageTimeout(terminal,0x0117,themes,new IntPtr(index),0x23,100,out result)!=IntPtr.Zero;
        }
        static bool DarkSelected(IntPtr terminal)
        {
            IntPtr menu=GetMenu(terminal);
            for(int i=0;i<GetMenuItemCount(menu);i++)
            {
                if(MenuLabel(menu,i)!="View")continue;
                IntPtr view=GetSubMenu(menu,i);
                for(int j=0;j<GetMenuItemCount(view);j++)
                {
                    if(MenuLabel(view,j)!="Color Themes")continue;
                    IntPtr themes=GetSubMenu(view,j);
                    if(!RefreshThemeMenu(terminal,themes,j))return false;
                    for(int k=0;k<GetMenuItemCount(themes);k++)
                        if(MenuLabel(themes,k)=="Dark") {
                            uint state=GetMenuState(themes,(uint)k,0x400);
                            return state!=UInt32.MaxValue&&(state&8)!=0;
                        }
                }
            }
            return false;
        }
        public bool EnsureDark(IntPtr terminal)
        {
            uint process,known;GetWindowThreadProcessId(terminal,out process);
            if(process==0||(themedRoots.TryGetValue(terminal,out known)&&known==process))return false;
            IntPtr menu=GetMenu(terminal);
            // Resolve the observed native menu, never guess a numeric command.
            // Other languages/builds without this menu keep their native theme.
            for(int i=0;i<GetMenuItemCount(menu);i++)
            {
                if(MenuLabel(menu,i)!="View")continue;
                IntPtr view=GetSubMenu(menu,i);
                for(int j=0;j<GetMenuItemCount(view);j++)
                {
                    if(MenuLabel(view,j)!="Color Themes")continue;
                    IntPtr themes=GetSubMenu(view,j);
                    if(!RefreshThemeMenu(terminal,themes,j))return false;
                    for(int k=0;k<GetMenuItemCount(themes);k++)
                    {
                        if(MenuLabel(themes,k)!="Dark")continue;
                        uint command=GetMenuItemID(themes,k),state=GetMenuState(themes,(uint)k,0x400);
                        if(command==0||command==UInt32.MaxValue||state==UInt32.MaxValue||(state&3)!=0)return false;
                        if((state&8)!=0){themedRoots[terminal]=process;return false;}
                        // Theme changes repaint the entire terminal. Never resend
                        // the command on every poll when confirmation is slow/unavailable.
                        themedRoots[terminal]=process;
                        UIntPtr result;
                        if(SendMessageTimeout(terminal,0x0111,new IntPtr(command),IntPtr.Zero,0x23,500,out result)==IntPtr.Zero)return false;
                        // Confirm acceptance; the operation changes appearance only.
                        if(!RefreshThemeMenu(terminal,themes,j))return false;
                        if((GetMenuState(themes,(uint)k,0x400)&8)==0)return false;
                        themedRoots[terminal]=process;
                        Log.Write("Native MT5 dark theme applied; Toolbox controls retained.");
                        return true;
                    }
                }
            }
            themedRoots[terminal]=process;return false;
        }
        public void Apply(IntPtr terminal,IntPtr toolbox)
        {
            if(toolbox==IntPtr.Zero||!IsChild(terminal,toolbox))return;
            if(toolbox==currentToolbox&&DateTime.UtcNow<nextRefresh)return;
            currentToolbox=toolbox;nextRefresh=DateTime.UtcNow.AddSeconds(1);
            dark=DarkSelected(terminal);
            if(!dark)
            {
                // Unsupported terminals and a deliberate later Light selection
                // retain their native theme. Do not put pale text on light rows.
                var reset=new List<IntPtr>();foreach(var pair in original)if(pair.Value.Toolbox==toolbox)reset.Add(pair.Key);
                foreach(IntPtr window in reset)original.Remove(window);
                return;
            }
            var dead=new List<IntPtr>();foreach(var pair in original)if(!IsWindow(pair.Key))dead.Add(pair.Key);
            foreach(IntPtr window in dead)original.Remove(window);
            uint owner;GetWindowThreadProcessId(terminal,out owner);
            EnumChildWindows(toolbox,delegate(IntPtr window,IntPtr unused) {
                var name=new StringBuilder(80);GetClassName(window,name,name.Capacity);
                uint process;GetWindowThreadProcessId(window,out process);
                if(name.ToString()!="SysListView32"||process!=owner)return true;
                uint background,text,textBackground;
                if(!Message(window,GetBackground,0,out background)||!Message(window,GetText,0,out text)||!Message(window,GetTextBackground,0,out textBackground))return true;
                Colors saved;
                if(!original.TryGetValue(window,out saved)||saved.Process!=process||saved.Toolbox!=toolbox)
                    original[window]=new Colors {Process=process,Toolbox=toolbox,Background=background,Text=text,TextBackground=textBackground};
                uint ignored;bool changed=false;
                if(background!=Background)changed|=Message(window,SetBackground,Background,out ignored);
                if(text!=Text)changed|=Message(window,SetText,Text,out ignored);
                // Transparent default text background preserves MT5's selected,
                // profit/loss and summary-row rendering.
                if(textBackground!=UInt32.MaxValue)changed|=Message(window,SetTextBackground,UInt32.MaxValue,out ignored);
                if(changed)InvalidateRect(window,IntPtr.Zero,true);
                return true;
            },IntPtr.Zero);
        }
        public void Decorate(IntPtr toolbox)
        {
            if(!dark||artworkFailed||!IsWindowVisible(toolbox)){ClearBackdrop();return;}
            try {
                if(backdrop==null||backdropParent!=toolbox){ClearBackdrop();backdrop=new ToolboxBackdrop(toolbox);backdropParent=toolbox;}
                backdrop.Refresh();
            } catch(Exception ex){ClearBackdrop();artworkFailed=true;Log.Write("Toolbox artwork unavailable; native controls retained: "+ex.Message);}
        }
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
        void ClearBackdrop(){if(backdrop!=null){backdrop.Dispose();backdrop=null;}backdropParent=IntPtr.Zero;}
        public void Restore()
        {
            ClearBackdrop();artworkFailed=false;dark=false;
            foreach(var pair in original)
            {
                uint process;GetWindowThreadProcessId(pair.Key,out process);
                if(process!=pair.Value.Process||!IsWindow(pair.Key)||!IsChild(pair.Value.Toolbox,pair.Key))continue;
                uint current;
                // A native theme change takes priority over an earlier snapshot.
                if(!Message(pair.Key,GetBackground,0,out current)||current!=Background)continue;
                uint ignored;
                Message(pair.Key,SetBackground,pair.Value.Background,out ignored);
                Message(pair.Key,SetText,pair.Value.Text,out ignored);
                Message(pair.Key,SetTextBackground,pair.Value.TextBackground,out ignored);
                InvalidateRect(pair.Key,IntPtr.Zero,true);
            }
            original.Clear();currentToolbox=IntPtr.Zero;nextRefresh=DateTime.MinValue;
            // MT5's selected Dark theme is its own persisted user preference.
        }
    }
}
