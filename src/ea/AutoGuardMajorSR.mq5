// AutoGuard Major Support & Resistance Indicator (Deep Completed-Candle History)
// Tracks Major S/R levels buried across thousands of completed candlesticks (H1/H4/D1+),
// anchored tightly to candlestick wick-to-body turning points with role-reversal tracking.
// Purely visual/informational; never places orders or modifies stops.
#property strict
#property indicator_chart_window
#property indicator_plots 0
#property version "1.00"

input int   InpLookbackBars     = 3000;          // Completed candles to scan (up to 3,000+)
input int   InpMaxZonesPerSide  = 5;             // Maximum Major zones displayed per side
input color InpSupportColor     = C'44,176,138'; // Major Support border/label color
input color InpSupportFill      = C'18,68,56';   // Major Support subtle fill
input color InpResistanceColor  = C'224,96,112'; // Major Resistance border/label color
input color InpResistanceFill   = C'78,28,36';   // Major Resistance subtle fill
input bool  InpShowLabels       = true;          // Show zone strength/age labels on right

#define AGMSR_PREFIX "AGMajorSR_"
#define AGMSR_ATR_PERIOD 14
#define AGMSR_CONTEXT 60

struct MajorPivot
{
   int    index;
   bool   support;
   double anchor;
   double low;
   double high;
   bool   major;
   double impulse;
};

struct MajorCluster
{
   double center;
   double weight;
   double low;
   double high;
   int    originIndex;
   bool   originSupport;
   bool   hasMajor;
   double maxImpulse;
   int    pivotCount;
};

struct MajorZone
{
   bool     support;
   double   low;
   double   high;
   int      touches;
   bool     flipped;
   bool     hasMajor;
   double   impulseAtr;
   int      barsAgo;
   datetime originTime;
   int      strength;
};

datetime g_lastBarTime = 0;
int      g_lastRatesCount = 0;

void TimeframeSpec(ENUM_TIMEFRAMES tf, int &lookback, int &majorPivot, int &minorPivot,
                   int &impulseWindow, double &minImpulse, double &soloImpulse,
                   int &soloMinAge, int &tfWeight, string &tfLabel)
{
   if(tf >= PERIOD_D1)
   {
      lookback = MathMin(InpLookbackBars, 2500);
      majorPivot = 5; minorPivot = 3; impulseWindow = 10;
      minImpulse = 1.35; soloImpulse = 2.35; soloMinAge = 25; tfWeight = 10;
      tfLabel = (tf == PERIOD_D1) ? "D1" : EnumToString(tf);
   }
   else if(tf >= PERIOD_H4)
   {
      lookback = InpLookbackBars;
      majorPivot = 6; minorPivot = 4; impulseWindow = 12;
      minImpulse = 1.35; soloImpulse = 2.45; soloMinAge = 35; tfWeight = 6;
      tfLabel = "H4";
   }
   else
   {
      lookback = InpLookbackBars;
      majorPivot = 8; minorPivot = 5; impulseWindow = 14;
      minImpulse = 1.40; soloImpulse = 2.55; soloMinAge = 45; tfWeight = 2;
      tfLabel = (tf == PERIOD_H1) ? "H1" : StringSubstr(EnumToString(tf), 7);
   }
}

void ClearZones()
{
   ObjectsDeleteAll(0, AGMSR_PREFIX);
}

int OnInit()
{
   IndicatorSetString(INDICATOR_SHORTNAME, "AutoGuard Major S/R");
   g_lastBarTime = 0;
   g_lastRatesCount = 0;
   ClearZones();
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   ClearZones();
}

void ComputeWilderATR(const MqlRates &bars[], int n, double &atr[])
{
   ArrayResize(atr, n);
   double total = 0.0, prev = 0.0;
   for(int i = 0; i < n; i++)
   {
      double tr = bars[i].high - bars[i].low;
      if(i > 0)
      {
         double pc = bars[i - 1].close;
         tr = MathMax(tr, MathMax(MathAbs(bars[i].high - pc), MathAbs(bars[i].low - pc)));
      }
      if(i < AGMSR_ATR_PERIOD)
      {
         total += tr;
         prev = total / (i + 1);
      }
      else
      {
         prev = ((AGMSR_ATR_PERIOD - 1) * prev + tr) / AGMSR_ATR_PERIOD;
      }
      atr[i] = prev;
   }
}

void DrawZones(const MajorZone &zones[], int total, datetime latestTime, string tfLabel)
{
   ClearZones();
   if(total <= 0) return;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   if(bid <= 0.0) return;

   int shownSup = 0, shownRes = 0;
   datetime futureAnchor = latestTime + PeriodSeconds(_Period) * 4;

   for(int i = 0; i < total; i++)
   {
      MajorZone z = zones[i];
      if(z.support)
      {
         if(shownSup >= InpMaxZonesPerSide) continue;
         shownSup++;
      }
      else
      {
         if(shownRes >= InpMaxZonesPerSide) continue;
         shownRes++;
      }

      string base = AGMSR_PREFIX + (z.support ? "S_" : "R_") + IntegerToString(i);
      color border = z.support ? InpSupportColor : InpResistanceColor;
      color fill   = z.support ? InpSupportFill  : InpResistanceFill;

      if(ObjectCreate(0, base + "_Box", OBJ_RECTANGLE, 0, z.originTime, z.high, futureAnchor, z.low))
      {
         ObjectSetInteger(0, base + "_Box", OBJPROP_COLOR, fill);
         ObjectSetInteger(0, base + "_Box", OBJPROP_FILL, true);
         ObjectSetInteger(0, base + "_Box", OBJPROP_BACK, true);
         ObjectSetInteger(0, base + "_Box", OBJPROP_SELECTABLE, false);
         ObjectSetInteger(0, base + "_Box", OBJPROP_HIDDEN, true);
         string tip = (z.support ? "Major Support" : "Major Resistance") + " (" + tfLabel + ") " +
                      DoubleToString(z.low, _Digits) + " - " + DoubleToString(z.high, _Digits) +
                      " | " + IntegerToString(z.touches) + " touches" +
                      (z.flipped ? " | Role Reversal" : "") +
                      " | " + IntegerToString(z.barsAgo) + " bars deep | Strength " + IntegerToString(z.strength);
         ObjectSetString(0, base + "_Box", OBJPROP_TOOLTIP, tip);
      }

      double keyEdge = z.support ? z.low : z.high;
      if(ObjectCreate(0, base + "_Edge", OBJ_TREND, 0, z.originTime, keyEdge, futureAnchor, keyEdge))
      {
         ObjectSetInteger(0, base + "_Edge", OBJPROP_COLOR, border);
         ObjectSetInteger(0, base + "_Edge", OBJPROP_STYLE, z.strength >= 85 ? STYLE_SOLID : STYLE_DASH);
         ObjectSetInteger(0, base + "_Edge", OBJPROP_WIDTH, z.strength >= 85 ? 2 : 1);
         ObjectSetInteger(0, base + "_Edge", OBJPROP_RAY_RIGHT, false);
         ObjectSetInteger(0, base + "_Edge", OBJPROP_BACK, true);
         ObjectSetInteger(0, base + "_Edge", OBJPROP_SELECTABLE, false);
         ObjectSetInteger(0, base + "_Edge", OBJPROP_HIDDEN, true);
      }

      if(InpShowLabels)
      {
         string tag = (z.strength >= 85 ? "KEY " : "MAJ ") + (z.support ? "SUP " : "RES ") +
                      tfLabel + " " + IntegerToString(z.touches) + "T" +
                      (z.flipped ? " FLIP" : "") + " (" + IntegerToString(z.barsAgo) + "b)";
         if(ObjectCreate(0, base + "_Lbl", OBJ_TEXT, 0, futureAnchor, (z.low + z.high) * 0.5))
         {
            ObjectSetString(0, base + "_Lbl", OBJPROP_TEXT, tag);
            ObjectSetString(0, base + "_Lbl", OBJPROP_FONT, "Segoe UI Semibold");
            ObjectSetInteger(0, base + "_Lbl", OBJPROP_FONTSIZE, 8);
            ObjectSetInteger(0, base + "_Lbl", OBJPROP_COLOR, border);
            ObjectSetInteger(0, base + "_Lbl", OBJPROP_ANCHOR, ANCHOR_LEFT);
            ObjectSetInteger(0, base + "_Lbl", OBJPROP_SELECTABLE, false);
            ObjectSetInteger(0, base + "_Lbl", OBJPROP_HIDDEN, true);
         }
      }
   }
   ChartRedraw(0);
}

void Recompute()
{
   int lookback, majorPivot, minorPivot, impulseWindow, soloMinAge, tfWeight;
   double minImpulse, soloImpulse;
   string tfLabel;
   TimeframeSpec(_Period, lookback, majorPivot, minorPivot, impulseWindow,
                 minImpulse, soloImpulse, soloMinAge, tfWeight, tfLabel);

   int requested = lookback + AGMSR_CONTEXT;
   MqlRates raw[];
   ArraySetAsSeries(raw, false); // chronological: oldest -> newest
   // Start at shift 1 to strictly exclude the forming candle
   int copied = CopyRates(_Symbol, _Period, 1, requested, raw);
   if(copied < AGMSR_ATR_PERIOD + 2 * minorPivot + 4) return;

   double atr[];
   ComputeWilderATR(raw, copied, atr);
   double currentAtr = atr[copied - 1];
   if(!MathIsValidNumber(currentAtr) || currentAtr <= 0.0) return;

   // 1. Detect candlestick-anchored pivots with impulse departure
   MajorPivot pivots[];
   int pCount = 0;
   int start = MathMax(AGMSR_ATR_PERIOD, minorPivot);
   int end = copied - minorPivot;

   for(int i = start; i < end; i++)
   {
      double a = atr[i];
      if(a <= 0.0) continue;

      // Swing low
      double loI = raw[i].low;
      bool isLow = true;
      for(int k = i - minorPivot; k < i; k++)
         if(raw[k].low <= loI) { isLow = false; break; }
      if(isLow)
         for(int k = i + 1; k <= i + minorPivot; k++)
            if(raw[k].low < loI) { isLow = false; break; }

      if(isLow)
      {
         bool isMajor = false;
         if(i >= majorPivot && i + majorPivot < copied)
         {
            isMajor = true;
            for(int k = i - majorPivot; k < i; k++)
               if(raw[k].low <= loI) { isMajor = false; break; }
            if(isMajor)
               for(int k = i + 1; k <= i + majorPivot; k++)
                  if(raw[k].low < loI) { isMajor = false; break; }
         }
         double maxMove = 0.0;
         int lim = MathMin(copied, i + impulseWindow + 1);
         for(int k = i + 1; k < lim; k++)
         {
            if(raw[k].low < loI) break;
            double mv = raw[k].high - loI;
            if(mv > maxMove) maxMove = mv;
         }
         double imp = maxMove / a;
         if(imp >= minImpulse)
         {
            double body = MathMin(raw[i].open, raw[i].close);
            if(MathAbs(raw[i - 1].low - loI) <= 0.15 * a)
               body = MathMax(body, MathMin(raw[i - 1].open, raw[i - 1].close));
            if(MathAbs(raw[i + 1].low - loI) <= 0.15 * a)
               body = MathMax(body, MathMin(raw[i + 1].open, raw[i + 1].close));
            double zLo = loI;
            double zHi = MathMin(MathMax(body, loI + 0.12 * a), loI + 0.42 * a);
            ArrayResize(pivots, pCount + 1, 64);
            pivots[pCount].index = i; pivots[pCount].support = true;
            pivots[pCount].anchor = loI; pivots[pCount].low = zLo; pivots[pCount].high = zHi;
            pivots[pCount].major = isMajor; pivots[pCount].impulse = imp;
            pCount++;
         }
      }

      // Swing high
      double hiI = raw[i].high;
      bool isHigh = true;
      for(int k = i - minorPivot; k < i; k++)
         if(raw[k].high >= hiI) { isHigh = false; break; }
      if(isHigh)
         for(int k = i + 1; k <= i + minorPivot; k++)
            if(raw[k].high > hiI) { isHigh = false; break; }

      if(isHigh)
      {
         bool isMajor = false;
         if(i >= majorPivot && i + majorPivot < copied)
         {
            isMajor = true;
            for(int k = i - majorPivot; k < i; k++)
               if(raw[k].high >= hiI) { isMajor = false; break; }
            if(isMajor)
               for(int k = i + 1; k <= i + majorPivot; k++)
                  if(raw[k].high > hiI) { isMajor = false; break; }
         }
         double maxMove = 0.0;
         int lim = MathMin(copied, i + impulseWindow + 1);
         for(int k = i + 1; k < lim; k++)
         {
            if(raw[k].high > hiI) break;
            double mv = hiI - raw[k].low;
            if(mv > maxMove) maxMove = mv;
         }
         double imp = maxMove / a;
         if(imp >= minImpulse)
         {
            double body = MathMax(raw[i].open, raw[i].close);
            if(MathAbs(raw[i - 1].high - hiI) <= 0.15 * a)
               body = MathMin(body, MathMax(raw[i - 1].open, raw[i - 1].close));
            if(MathAbs(raw[i + 1].high - hiI) <= 0.15 * a)
               body = MathMin(body, MathMax(raw[i + 1].open, raw[i + 1].close));
            double zHi = hiI;
            double zLo = MathMax(MathMin(body, hiI - 0.12 * a), hiI - 0.42 * a);
            ArrayResize(pivots, pCount + 1, 64);
            pivots[pCount].index = i; pivots[pCount].support = false;
            pivots[pCount].anchor = hiI; pivots[pCount].low = zLo; pivots[pCount].high = zHi;
            pivots[pCount].major = isMajor; pivots[pCount].impulse = imp;
            pCount++;
         }
      }
   }

   if(pCount == 0) { ClearZones(); return; }

   // Sort pivots by anchor price (simple insertion sort — pCount is typically 20..120)
   for(int i = 1; i < pCount; i++)
   {
      MajorPivot key = pivots[i];
      int j = i - 1;
      while(j >= 0 && pivots[j].anchor > key.anchor)
      {
         pivots[j + 1] = pivots[j];
         j--;
      }
      pivots[j + 1] = key;
   }

   // 2. Cluster nearby pivots within 0.35 ATR (capped at 0.65 ATR width)
   double mergeDist = 0.35 * currentAtr;
   double maxWidth  = 0.65 * currentAtr;
   MajorCluster clusters[];
   int cCount = 0;

   for(int i = 0; i < pCount; i++)
   {
      MajorPivot p = pivots[i];
      int best = -1;
      double bestDist = mergeDist;
      for(int c = 0; c < cCount; c++)
      {
         double dist = MathAbs(p.anchor - clusters[c].center);
         if(dist <= bestDist)
         {
            double candLo = MathMin(clusters[c].low, p.low);
            double candHi = MathMax(clusters[c].high, p.high);
            if(candHi - candLo <= maxWidth * 1.15)
            {
               best = c;
               bestDist = dist;
            }
         }
      }
      double w = (p.major ? 2.0 : 1.0) * p.impulse;
      if(best < 0)
      {
         ArrayResize(clusters, cCount + 1, 32);
         clusters[cCount].center = p.anchor;
         clusters[cCount].weight = w;
         clusters[cCount].low = p.low;
         clusters[cCount].high = p.high;
         clusters[cCount].originIndex = p.index;
         clusters[cCount].originSupport = p.support;
         clusters[cCount].hasMajor = p.major;
         clusters[cCount].maxImpulse = p.impulse;
         clusters[cCount].pivotCount = 1;
         cCount++;
      }
      else
      {
         double tw = clusters[best].weight + w;
         clusters[best].center = (clusters[best].center * clusters[best].weight + p.anchor * w) / tw;
         clusters[best].weight = tw;
         clusters[best].low = MathMin(clusters[best].low, p.low);
         clusters[best].high = MathMax(clusters[best].high, p.high);
         if(p.index < clusters[best].originIndex)
         {
            clusters[best].originIndex = p.index;
            clusters[best].originSupport = p.support;
         }
         clusters[best].hasMajor = clusters[best].hasMajor || p.major;
         if(p.impulse > clusters[best].maxImpulse) clusters[best].maxImpulse = p.impulse;
         clusters[best].pivotCount++;
      }
   }

   // 3. Chronological lifecycle check per cluster
   MajorZone zones[];
   int zCount = 0;
   double lastClose = raw[copied - 1].close;

   for(int c = 0; c < cCount; c++)
   {
      double zLo = clusters[c].low;
      double zHi = clusters[c].high;
      if(zHi - zLo > maxWidth)
      {
         double half = maxWidth * 0.5;
         zLo = MathMax(zLo, clusters[c].center - half);
         zHi = MathMin(zHi, clusters[c].center + half);
         if(zHi - zLo < maxWidth * 0.4) { zLo = clusters[c].center - half; zHi = clusters[c].center + half; }
      }

      int originIdx = clusters[c].originIndex;
      bool roleSupport = clusters[c].originSupport;
      int touches = 1, lastTouchIdx = originIdx;
      int pendingFlip = 0; // 0=none, 1=support, -1=resistance
      int flipCount = 0, chopBreaks = 0, consecBreak = 0, lastRoleChangeIdx = originIdx;
      bool flipped = false, retired = false;

      for(int j = originIdx + 1; j < copied; j++)
      {
         double a = atr[j] > 0.0 ? atr[j] : currentAtr;
         double tol = 0.15 * a;
         double pad = 0.08 * a;
         double cJ = raw[j].close, hJ = raw[j].high, lJ = raw[j].low;

         if(pendingFlip != 0)
         {
            if(pendingFlip == -1) // waiting for resistance confirmation
            {
               if(cJ > zHi + tol)
               {
                  chopBreaks++; pendingFlip = 0; roleSupport = true; consecBreak = 0;
                  if(chopBreaks >= 2) { retired = true; break; }
                  continue;
               }
               if(hJ >= zLo - pad && cJ <= zHi && (cJ < raw[j].open || cJ <= zLo))
               {
                  roleSupport = false; pendingFlip = 0; flipped = true; flipCount++;
                  touches++; lastTouchIdx = j; lastRoleChangeIdx = j; consecBreak = 0;
               }
            }
            else // waiting for support confirmation
            {
               if(cJ < zLo - tol)
               {
                  chopBreaks++; pendingFlip = 0; roleSupport = false; consecBreak = 0;
                  if(chopBreaks >= 2) { retired = true; break; }
                  continue;
               }
               if(lJ <= zHi + pad && cJ >= zLo && (cJ > raw[j].open || cJ >= zHi))
               {
                  roleSupport = true; pendingFlip = 0; flipped = true; flipCount++;
                  touches++; lastTouchIdx = j; lastRoleChangeIdx = j; consecBreak = 0;
               }
            }
            continue;
         }

         if(roleSupport)
         {
            bool hardBreak = cJ < zLo - tol;
            if(cJ < zLo) consecBreak++; else consecBreak = 0;
            if(hardBreak || consecBreak >= 2)
            {
               if(j - lastRoleChangeIdx < 8) chopBreaks++;
               if(flipCount >= 2 || chopBreaks >= 2) { retired = true; break; }
               pendingFlip = -1; consecBreak = 0; continue;
            }
            if(j - lastTouchIdx >= 4 && lJ <= zHi + pad && cJ >= zLo)
            {
               touches++; lastTouchIdx = j;
            }
         }
         else
         {
            bool hardBreak = cJ > zHi + tol;
            if(cJ > zHi) consecBreak++; else consecBreak = 0;
            if(hardBreak || consecBreak >= 2)
            {
               if(j - lastRoleChangeIdx < 8) chopBreaks++;
               if(flipCount >= 2 || chopBreaks >= 2) { retired = true; break; }
               pendingFlip = 1; consecBreak = 0; continue;
            }
            if(j - lastTouchIdx >= 4 && hJ >= zLo - pad && cJ <= zHi)
            {
               touches++; lastTouchIdx = j;
            }
         }
      }

      if(retired || pendingFlip != 0) continue;
      if(roleSupport && lastClose < zLo - 0.15 * currentAtr) continue;
      if(!roleSupport && lastClose > zHi + 0.15 * currentAtr) continue;

      int barsAgo = (copied - 1) - originIdx;
      bool multiTouchOk = (touches >= 2 && clusters[c].maxImpulse >= 1.50);
      bool soloMacroOk  = (clusters[c].hasMajor && !flipped && flipCount == 0 &&
                           clusters[c].maxImpulse >= soloImpulse && barsAgo >= soloMinAge);
      if(!multiTouchOk && !soloMacroOk) continue;

      int score = MathMin(42, touches * 14);
      if(clusters[c].hasMajor) score += 14;
      score += MathMin(20, (int)MathRound(clusters[c].maxImpulse * 6.0));
      if(flipped) score += 12;
      score += MathMin(12, (int)MathRound(MathLog10((double)MathMax(10, barsAgo)) * 4.0));
      score += tfWeight;
      int strength = MathMin(100, score);
      if(strength < 55) continue;

      ArrayResize(zones, zCount + 1, 16);
      zones[zCount].support = roleSupport;
      zones[zCount].low = zLo;
      zones[zCount].high = zHi;
      zones[zCount].touches = touches;
      zones[zCount].flipped = flipped;
      zones[zCount].hasMajor = clusters[c].hasMajor;
      zones[zCount].impulseAtr = clusters[c].maxImpulse;
      zones[zCount].barsAgo = barsAgo;
      zones[zCount].originTime = raw[originIdx].time;
      zones[zCount].strength = strength;
      zCount++;
   }

   // Deduplicate overlapping surviving zones of the same role (strongest first)
   for(int i = 1; i < zCount; i++)
   {
      MajorZone key = zones[i];
      int j = i - 1;
      while(j >= 0 && (zones[j].strength < key.strength || (zones[j].strength == key.strength && !zones[j].flipped && key.flipped)))
      {
         zones[j + 1] = zones[j];
         j--;
      }
      zones[j + 1] = key;
   }
   MajorZone deduped[];
   int dCount = 0;
   double padMerge = 0.25 * currentAtr;
   for(int i = 0; i < zCount; i++)
   {
      int match = -1;
      for(int d = 0; d < dCount; d++)
      {
         if(deduped[d].support == zones[i].support &&
            zones[i].low <= deduped[d].high + padMerge &&
            zones[i].high >= deduped[d].low - padMerge)
         {
            match = d;
            break;
         }
      }
      if(match < 0)
      {
         ArrayResize(deduped, dCount + 1, 16);
         deduped[dCount] = zones[i];
         dCount++;
      }
      else
      {
         deduped[match].flipped = deduped[match].flipped || zones[i].flipped;
         deduped[match].touches = MathMax(deduped[match].touches, zones[i].touches);
         deduped[match].barsAgo = MathMax(deduped[match].barsAgo, zones[i].barsAgo);
         deduped[match].originTime = MathMin(deduped[match].originTime, zones[i].originTime);
         deduped[match].strength = MathMax(deduped[match].strength, zones[i].strength);
         double candLo = MathMin(deduped[match].low, zones[i].low);
         double candHi = MathMax(deduped[match].high, zones[i].high);
         if(candHi - candLo <= maxWidth) { deduped[match].low = candLo; deduped[match].high = candHi; }
      }
   }

   // Sort by distance from current close (nearest first, tie-break by strength)
   for(int i = 1; i < dCount; i++)
   {
      MajorZone key = deduped[i];
      double keyDist = key.support ? MathMax(0.0, lastClose - key.high) : MathMax(0.0, key.low - lastClose);
      int j = i - 1;
      while(j >= 0)
      {
         double jDist = deduped[j].support ? MathMax(0.0, lastClose - deduped[j].high) : MathMax(0.0, deduped[j].low - lastClose);
         if(jDist > keyDist || (jDist == keyDist && deduped[j].strength < key.strength))
         {
            deduped[j + 1] = deduped[j];
            j--;
         }
         else break;
      }
      deduped[j + 1] = key;
   }

   DrawZones(deduped, dCount, raw[copied - 1].time, tfLabel);
}

int OnCalculate(const int rates_total,
                const int prev_calculated,
                const datetime &time[],
                const double &open[],
                const double &high[],
                const double &low[],
                const double &close[],
                const long &tick_volume[],
                const long &volume[],
                const int &spread[])
{
   if(rates_total < 40) return rates_total;
   datetime latestClosed = (datetime)SeriesInfoInteger(_Symbol, _Period, SERIES_LASTBAR_DATE);
   if(latestClosed == g_lastBarTime && rates_total == g_lastRatesCount && prev_calculated > 0)
      return rates_total;

   g_lastBarTime = latestClosed;
   g_lastRatesCount = rates_total;
   Recompute();
   return rates_total;
}
