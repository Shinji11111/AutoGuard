#ifndef AUTOGUARD_QUOTE_TYPOGRAPHY
#define AUTOGUARD_QUOTE_TYPOGRAPHY
#define QP_FONT "Segoe UI Semibold"
#define QP_SMALL 10
#define QP_BIG 22
int QPWidth(const string text,const int pt,const string font=QP_FONT)
{
   if(text=="") return 0;
   uint w=0,h=0;
   TextSetFont(font,-pt*10,0);
   TextGetSize(text,w,h);
   return (int)w;
}

int QPHeight(const int pt,const string font=QP_FONT)
{
   uint w=0,h=0;
   TextSetFont(font,-pt*10,0);
   TextGetSize("0",w,h);
   return (int)h;
}

// Space under the baseline, about 19% of the text box for Segoe UI.
int QPDescent(const int boxHeight)
{
   return (int)MathRound(boxHeight*0.19);
}

void QPLabel(const string name,const string text,const int x,const int y,const int pt,
             const color ink,const ENUM_ANCHOR_POINT anchor=ANCHOR_LEFT_UPPER,
             const string font=QP_FONT)
{
   // An empty OBJ_LABEL renders the platform's default 'Label' on some builds.
   if(text=="") { ObjectDelete(0,name); return; }
   if(ObjectFind(0,name)<0) ObjectCreate(0,name,OBJ_LABEL,panelWindow,0,0);
   OverlayInteger(0,name,OBJPROP_CORNER,CORNER_LEFT_UPPER);
   OverlayInteger(0,name,OBJPROP_ANCHOR,anchor);
   OverlayInteger(0,name,OBJPROP_XDISTANCE,x);
   OverlayInteger(0,name,OBJPROP_YDISTANCE,y);
   OverlayInteger(0,name,OBJPROP_FONTSIZE,pt);
   OverlayInteger(0,name,OBJPROP_COLOR,ink);
   OverlayInteger(0,name,OBJPROP_SELECTABLE,false);
   OverlayInteger(0,name,OBJPROP_BACK,false);
   OverlayInteger(0,name,OBJPROP_ZORDER,21);
   OverlayString(0,name,OBJPROP_FONT,font);
   OverlayString(0,name,OBJPROP_TEXT,text);
}

//+------------------------------------------------------------------+
//| Price: small prefix, large two digits, small pipette, centred in  |
//| the tile on one shared baseline. The prefix and pipette are dimmer |
//| so the eye lands on the digits that actually move.                |
//+------------------------------------------------------------------+
void QPPrice(const string name,const double price,const bool available,
             const int x,const int width,const int baseline,
             const color bright,const color soft)
{
   string value=available ? DoubleToString(price,_Digits) : "--";
   const int tail=(_Digits==3 || _Digits==5) ? 1 : 0;
   const int len=StringLen(value);
   const int split=MathMax(0,len-tail-2);
   string head=StringSubstr(value,0,split);
   string core=StringSubstr(value,split,2);
   string pip =tail>0 ? StringSubstr(value,len-1) : "";
   if(!available) { head=""; core="--"; pip=""; }

   const int wHead=QPWidth(head,QP_SMALL);
   const int wCore=QPWidth(core,QP_BIG);
   const int wPip =QPWidth(pip,QP_SMALL);
   const int left =x+(width-(wHead+wCore+wPip))/2;

   // ANCHOR_LEFT_LOWER aligns the bottoms of the text boxes. Each size has
   // a different descent, so lift each one by its own to share one baseline.
   const int yBig  =baseline+QPDescent(QPHeight(QP_BIG));
   const int ySmall=baseline+QPDescent(QPHeight(QP_SMALL));
   QPLabel(name+"Price",  head,left,                ySmall,QP_SMALL,soft,  ANCHOR_LEFT_LOWER);
   QPLabel(name+"Digits", core,left+wHead,          yBig,  QP_BIG,  bright,ANCHOR_LEFT_LOWER);
   QPLabel(name+"Pipette",pip, left+wHead+wCore,    ySmall,QP_SMALL,soft,  ANCHOR_LEFT_LOWER);
}


#endif

