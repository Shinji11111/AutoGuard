// Retain objects through a presentation pass. Delete only names no longer drawn,
// after the replacement view is complete, so MT5 never paints an empty overlay.
string renderScope="",renderNames[];
void BeginOverlay(string scope)
{
   renderScope=scope;
   ArrayResize(renderNames,0);
}
void KeepOverlay(string name)
{
   if(renderScope=="" || StringFind(name,renderScope)!=0) return;
   int n=ArraySize(renderNames);
   ArrayResize(renderNames,n+1); renderNames[n]=name;
}
void EndOverlay()
{
   if(renderScope=="") return; // Never retire unrelated objects outside a pass.
   for(int i=ObjectsTotal(0)-1;i>=0;i--)
   {
      string name=ObjectName(0,i);
      if(StringFind(name,renderScope)!=0) continue;
      bool keep=false;
      for(int j=0;j<ArraySize(renderNames);j++)
         if(renderNames[j]==name) { keep=true; break; }
      if(!keep) ObjectDelete(0,name);
   }
   renderScope=""; ArrayResize(renderNames,0);
}
bool OverlayObject(long chart,string name,ENUM_OBJECT type,int window,
                   datetime t1,double p1,datetime t2=0,double p2=0)
{
   KeepOverlay(name);
   if(ObjectFind(chart,name)<0) return ObjectCreate(chart,name,type,window,t1,p1,t2,p2);
   bool ok=true;
   if((type!=OBJ_HLINE && ObjectGetInteger(chart,name,OBJPROP_TIME,0)!=t1) ||
      (type!=OBJ_VLINE && ObjectGetDouble(chart,name,OBJPROP_PRICE,0)!=p1))
      ok=ObjectMove(chart,name,0,t1,p1);
   if(type==OBJ_TREND || type==OBJ_RECTANGLE)
      if(ObjectGetInteger(chart,name,OBJPROP_TIME,1)!=t2 || ObjectGetDouble(chart,name,OBJPROP_PRICE,1)!=p2)
         ok=ObjectMove(chart,name,1,t2,p2) && ok;
   return ok;
}
// Presentation setters leave unchanged native objects alone. These never
// submit orders or modify broker SL/TP; editable price-line movement stays explicit.
void OverlayInteger(long chart,string name,ENUM_OBJECT_PROPERTY_INTEGER property,long value)
{
   if(ObjectGetInteger(chart,name,property)!=value) ObjectSetInteger(chart,name,property,value);
}
void OverlayString(long chart,string name,ENUM_OBJECT_PROPERTY_STRING property,string value)
{
   if(ObjectGetString(chart,name,property)!=value) ObjectSetString(chart,name,property,value);
}
