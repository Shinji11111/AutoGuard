//+------------------------------------------------------------------+
//| SRLP_MarketMap_Indicator.mq5 - MT5 custom chart overlay          |
//| Can run alongside AutoGuard or any EA on the SAME chart.        |
//+------------------------------------------------------------------+
#property strict
#property version "1.11"
#property indicator_chart_window
#property indicator_buffers 0
#property indicator_plots 0

//+------------------------------------------------------------------+
//| SRLP Market Map - deterministic visual structure engine          |
//| No order submission, no future data, no external services.       |
//+------------------------------------------------------------------+
input group "01 | Analysis";
input ENUM_TIMEFRAMES InpAnalysisTimeframe = PERIOD_CURRENT;
input int    InpHistoryBars           = 1200;  // Closed/open bars to inspect
input int    InpATRPeriod             = 14;
input int    InpSwingDepth            = 3;     // Confirm pivot by N newer bars
input int    InpReactionBars          = 8;     // Wait N closed bars for reaction
input double InpMinReactionATR        = 1.25;  // Required move away from pivot

input group "02 | Supply and demand";
input bool   InpShowZones             = true;
input double InpMinZoneHeightATR      = 0.12;
input double InpMaxZoneHeightATR      = 0.90;
input double InpMergeDistanceATR      = 0.00;  // 0 = disable merges (safer)
input double InpBreakBufferATR        = 0.07;
input int    InpBreakCloseCount       = 2;     // Consecutive closed candles
input double InpInstantBreakATR        = 0.80;  // One-close decisive break; 0=off
input int    InpMaxRetests            = 5;     // Exclude exhausted zones (0 = off)
input int    InpZonesPerSide          = 6;

input group "03 | Liquidity (equal highs/lows)";
input bool   InpShowLiquidity         = true;
input double InpEqualLevelATR         = 0.16;
input int    InpLiquidityMinTouches   = 2;
input int    InpMaxPoolSpacing        = 140;   // Bars between equal pivots
input double InpSweepBufferATR        = 0.10;
input double InpPoolPaddingATR        = 0.025;
input int    InpPoolsPerSide          = 5;

input group "04 | Rendering";
input int    InpProjectionBars        = 90;
input bool   InpDrawFromConfirmation  = true;  // No historic backdating
input bool   InpIntrabarPoolSweeps    = true;  // Delete displayed pools on wick sweep
input bool   InpShowLabels            = true;
input string InpInstanceId            = "A"; // Change for multiple instances
input color  InpSupplyFill            = C'255,226,232';
input color  InpDemandFill            = C'237,224,255';
input color  InpLiquidityFill         = C'233,222,255';
input color  InpZoneOutline           = C'187,22,205';
input color  InpLiquidityOutline      = C'104,34,209';

#define KIND_SUPPLY  1
#define KIND_DEMAND -1
#define KIND_BSL     2
#define KIND_SSL    -2

struct SRZone
{
   int kind;
   datetime born;
   int origin_index;       // Earliest pivot backing this zone
   int formed_index;       // Last required confirmation (series index)
   double low;
   double high;
   double impulse;
   int retests;
   double rank;
};

struct SRPivot
{
   int side;
   int index;
   datetime time;
   double price;
   double atr;
};

struct SRPool
{
   int side;
   datetime born;
   int newest_index;
   double low;
   double high;
   double average;
   double atr;
   int touches;
   double rank;
};

struct SRLivePool
{
   string id;
   int side;
   double threshold;
   bool active;
};

SRLivePool g_live_pools[];
string g_srlp_prefix = "";
datetime g_srlp_last_bar = 0;
bool g_srlp_warned = false;

ENUM_TIMEFRAMES SRLP_TF()
{
   if(InpAnalysisTimeframe == PERIOD_CURRENT)
      return (ENUM_TIMEFRAMES)_Period;
   return InpAnalysisTimeframe;
}

bool SRLP_ValidParameters()
{
   if(InpHistoryBars < 100 || InpHistoryBars > 10000 ||
      InpATRPeriod < 2 || InpSwingDepth < 1 || InpSwingDepth > 20 ||
      InpReactionBars < 2 || InpReactionBars > 100 ||
      InpMinReactionATR <= 0.0 ||
      InpMinZoneHeightATR <= 0.0 ||
      InpMaxZoneHeightATR < InpMinZoneHeightATR ||
      InpMergeDistanceATR < 0.0 ||
      InpBreakBufferATR < 0.0 ||
      InpInstantBreakATR < 0.0 ||
      InpBreakCloseCount < 1 || InpBreakCloseCount > 5 ||
      InpMaxRetests < 0 || InpZonesPerSide < 0 ||
      InpEqualLevelATR <= 0.0 || InpLiquidityMinTouches < 2 ||
      InpMaxPoolSpacing <= InpSwingDepth ||
      InpSweepBufferATR < 0.0 || InpPoolPaddingATR < 0.0 ||
      InpPoolsPerSide < 0 || InpProjectionBars < 1 ||
      InpProjectionBars > 2000)
      return false;
   return true;
}

bool SRLP_Init(const string mode)
{
   if(!SRLP_ValidParameters())
   {
      Print("SRLP: invalid settings. Check Experts/Journal tab.");
      return false;
   }
   g_srlp_prefix = "SRLP_" + mode + "_" + InpInstanceId + "_";
   ObjectsDeleteAll(0, g_srlp_prefix);
   g_srlp_last_bar = 0;
   ArrayResize(g_live_pools, 0);
   EventSetTimer(4);
   return true;
}

void SRLP_Shutdown()
{
   EventKillTimer();
   ObjectsDeleteAll(0, g_srlp_prefix);
   ArrayResize(g_live_pools, 0);
   ChartRedraw(0);
}

// Wilder ATR calculated oldest -> newest, using only available bars.
// Series indexing: 0 is FORMING, 1 is latest CLOSED, n-1 is oldest.
void SRLP_ATR(const MqlRates &r[], const int n, double &atr[])
{
   ArrayResize(atr, n);
   ArraySetAsSeries(atr, true);
   double prev = 0.0;
   double sum  = 0.0;
   int seen = 0;
   for(int i = n - 1; i >= 0; --i)
   {
      double tr = r[i].high - r[i].low;
      if(i + 1 < n)
      {
         tr = MathMax(tr, MathAbs(r[i].high - r[i+1].close));
         tr = MathMax(tr, MathAbs(r[i].low - r[i+1].close));
      }
      if(seen < InpATRPeriod)
      {
         sum += tr;
         ++seen;
         prev = sum / (double)seen;
      }
      else
         prev = ((double)(InpATRPeriod - 1) * prev + tr) / (double)InpATRPeriod;
      atr[i] = MathMax(prev, _Point * 2.0);
   }
}

bool SRLP_PivotHigh(const MqlRates &r[], const int i)
{
   for(int j = 1; j <= InpSwingDepth; ++j)
      if(r[i].high <= r[i+j].high || r[i].high < r[i-j].high)
         return false;
   return true;
}

bool SRLP_PivotLow(const MqlRates &r[], const int i)
{
   for(int j = 1; j <= InpSwingDepth; ++j)
      if(r[i].low >= r[i+j].low || r[i].low > r[i-j].low)
         return false;
   return true;
}

void SRLP_AddPivot(SRPivot &pivots[], const int side, const int i,
                   const MqlRates &r[], const double &atr[])
{
   int n = ArraySize(pivots);
   ArrayResize(pivots, n + 1);
   pivots[n].side = side;
   pivots[n].index = i;
   pivots[n].time = r[i].time;
   pivots[n].price = (side > 0 ? r[i].high : r[i].low);
   pivots[n].atr = atr[i];
}

// Zones exist only AFTER all necessary confirmation bars have CLOSED.
// They expire after N consecutive breaks or one decisive ATR break.
bool SRLP_ZoneStillValid(SRZone &z, const int pivot_index,
                         const int formed_index,
                         const MqlRates &r[], const double &atr[])
{
   int closes_beyond = 0;
   bool previous_touch = false;
   z.retests = 0;
   // Check invalidation from the pivot itself, including confirmation bars.
   // Count retests only AFTER the zone could actually have been known.
   for(int j = pivot_index - 1; j >= 1; --j)
   {
      bool beyond = false;
      if(z.kind == KIND_SUPPLY)
         beyond = (r[j].close > z.high + InpBreakBufferATR * atr[j]);
      else
         beyond = (r[j].close < z.low - InpBreakBufferATR * atr[j]);
      // An unusually strong break should not be forgiven merely because
      // the next candle closes back inside the zone.
      if(InpInstantBreakATR > 0.0)
      {
         double displacement = (z.kind == KIND_SUPPLY ?
                                r[j].close - z.high : z.low - r[j].close);
         if(displacement >= InpInstantBreakATR * atr[j])
            return false;
      }
      closes_beyond = beyond ? closes_beyond + 1 : 0;
      if(closes_beyond >= InpBreakCloseCount)
         return false;

      bool touch = (r[j].high >= z.low && r[j].low <= z.high);
      if(j < formed_index)
      {
         if(touch && !previous_touch)
            ++z.retests;
         previous_touch = touch;
      }
   }
   if(InpMaxRetests > 0 && z.retests > InpMaxRetests)
      return false;
   return true;
}

// Optional merging. Default OFF to avoid inventing composite price regions.
// When enabled, recalculate merged retests and validity on the UNION.
// The merged zone is only drawn after the NEWEST confirmation candle CLOSES.
void SRLP_AddZone(SRZone &zones[], SRZone &candidate,
                  const double atr_at_pivot, const MqlRates &r[],
                  const double &atr[])
{
   int n = ArraySize(zones);
   int winner = -1;
   double best_distance = DBL_MAX;
   SRZone best_merge;
   if(InpMergeDistanceATR > 0.0)
   {
      // Only select a candidate if its union ACTUALLY passes validation.
      // An invalid closest union must not prevent trying the next closest.
      for(int i = 0; i < n; ++i)
      {
         if(zones[i].kind != candidate.kind)
            continue;
         double mid_a = (zones[i].low + zones[i].high) * 0.5;
         double mid_b = (candidate.low + candidate.high) * 0.5;
         double gap = MathAbs(mid_a - mid_b);
         if(gap >= best_distance)
            continue;
         double union_low = MathMin(zones[i].low, candidate.low);
         double union_high = MathMax(zones[i].high, candidate.high);
         double separation = MathMax(zones[i].low, candidate.low) -
                             MathMin(zones[i].high, candidate.high);
         if(separation > InpMergeDistanceATR * atr_at_pivot)
            continue;
         if(union_high - union_low > InpMaxZoneHeightATR * atr_at_pivot * 1.50)
            continue;

         SRZone merged = zones[i];
         merged.low = union_low;
         merged.high = union_high;
         merged.impulse = MathMax(merged.impulse, candidate.impulse);
         merged.origin_index = (int)MathMax(merged.origin_index, candidate.origin_index);
         merged.formed_index = (int)MathMin(merged.formed_index, candidate.formed_index);
         merged.born = (InpDrawFromConfirmation ? r[merged.formed_index - 1].time :
                        r[merged.origin_index].time);
         if(!SRLP_ZoneStillValid(merged, merged.origin_index,
                                 merged.formed_index, r, atr))
            continue;
         winner = i;
         best_distance = gap;
         best_merge = merged;
      }
   }
   if(winner >= 0)
   {
      zones[winner] = best_merge;
      return;
   }
   ArrayResize(zones, n + 1);
   zones[n] = candidate;
}

void SRLP_TryReactionZone(SRZone &zones[], const int side, const int i,
                          const MqlRates &r[], const double &atr[])
{
   // index 0 is never used in classification or confirmation.
   int confirmed_at = i - (int)MathMax(InpSwingDepth, InpReactionBars);
   if(confirmed_at < 1)
      return;

   double favorable = 0.0;
   for(int j = i - 1; j >= i - InpReactionBars; --j)
   {
      // The original pivot must remain the reaction window's extreme.
      // Otherwise the decline/rally belongs to a subsequent pivot.
      if(side > 0 && r[j].high > r[i].high)
         return;
      if(side < 0 && r[j].low < r[i].low)
         return;
      if(side > 0)
         favorable = MathMax(favorable, r[i].high - r[j].low);
      else
         favorable = MathMax(favorable, r[j].high - r[i].low);
   }
   double reaction_atr = favorable / atr[i];
   if(reaction_atr < InpMinReactionATR)
      return;

   SRZone z;
   z.kind = (side > 0 ? KIND_SUPPLY : KIND_DEMAND);
   z.origin_index = i;
   z.formed_index = confirmed_at;
   z.born = (InpDrawFromConfirmation ? r[confirmed_at - 1].time : r[i].time);
   z.impulse = reaction_atr;
   z.retests = 0;
   z.rank = 0.0;
   if(side > 0)
   {
      z.high = r[i].high;
      double raw_low = MathMin(r[i].open, r[i].close);
      z.low = MathMax(raw_low, z.high - InpMaxZoneHeightATR * atr[i]);
      z.low = MathMin(z.low, z.high - InpMinZoneHeightATR * atr[i]);
   }
   else
   {
      z.low = r[i].low;
      double raw_high = MathMax(r[i].open, r[i].close);
      z.high = MathMin(raw_high, z.low + InpMaxZoneHeightATR * atr[i]);
      z.high = MathMax(z.high, z.low + InpMinZoneHeightATR * atr[i]);
   }
   if(SRLP_ZoneStillValid(z, i, confirmed_at, r, atr))
      SRLP_AddZone(zones, z, atr[i], r, atr);
}

// Sweep threshold uses ATR from the bar immediately BEFORE the evaluated
// bar, not its completed range. This is exactly the value available live.
// A dramatic wick must not expand its own ATR-based sweep threshold.
bool SRLP_SweepReached(const int side, const double extreme,
                        const double observed, const double prior_atr)
{
   return (side > 0 ?
           observed > extreme + InpSweepBufferATR * prior_atr :
           observed < extreme - InpSweepBufferATR * prior_atr);
}

void SRLP_AddPoolPivot(SRPool &pools[], const SRPivot &p,
                       const MqlRates &r[], const double &atr[])
{
   int size = ArraySize(pools);
   int closest = -1;
   double nearest = DBL_MAX;
   for(int j = 0; j < size; ++j)
   {
      if(pools[j].side != p.side)
         continue;
      if(pools[j].newest_index - p.index > InpMaxPoolSpacing)
         continue;
      // A prior liquidity level must not have been swept between pivots.
      bool swept_between = false;
      for(int b = pools[j].newest_index - 1; b > p.index; --b)
      {
         double observed = (p.side > 0 ? r[b].high : r[b].low);
         if(SRLP_SweepReached(p.side, (p.side > 0 ? pools[j].high : pools[j].low),
                               observed, atr[b+1]))
            swept_between = true;
         if(swept_between) break;
      }
      if(swept_between)
         continue;
      // Evaluate the new pivot's wick against the older cluster using the
      // ATR known BEFORE this pivot candle began, not its own wider ATR.
      if(SRLP_SweepReached(p.side, (p.side > 0 ? pools[j].high : pools[j].low),
                            p.price, atr[p.index+1]))
         continue;
      double distance = MathAbs(p.price - pools[j].average);
      if(distance > InpEqualLevelATR * MathMin(p.atr, pools[j].atr))
         continue;
      // Bound total cluster spread as well as distance to its mean.
      double lo = MathMin(pools[j].low, p.price);
      double hi = MathMax(pools[j].high, p.price);
      if(hi - lo > 2.0 * InpEqualLevelATR * MathMin(p.atr, pools[j].atr))
         continue;
      if(distance < nearest)
      {
         closest = j;
         nearest = distance;
      }
   }
   if(closest >= 0)
   {
      int ct = pools[closest].touches;
      pools[closest].average = (pools[closest].average * ct + p.price) / (ct + 1);
      pools[closest].low = MathMin(pools[closest].low, p.price);
      pools[closest].high = MathMax(pools[closest].high, p.price);
      pools[closest].newest_index = p.index;
      pools[closest].touches = ct + 1;
      // Draw an N-touch pool only AFTER its Nth confirmation bar closes.
      if(ct + 1 == InpLiquidityMinTouches)
         pools[closest].born = r[p.index - InpSwingDepth - 1].time;
      pools[closest].atr = MathMin(pools[closest].atr, p.atr);
      return;
   }
   ArrayResize(pools, size + 1);
   pools[size].side = p.side;
   pools[size].born = p.time;
   pools[size].newest_index = p.index;
   pools[size].low = p.price;
   pools[size].high = p.price;
   pools[size].average = p.price;
   pools[size].atr = p.atr;
   pools[size].touches = 1;
   pools[size].rank = 0.0;
}

bool SRLP_PoolStillUntaken(const SRPool &p, const MqlRates &r[],
                           const double &atr[])
{
   // Pool forms at its LAST matching pivot. Test later bars for a sweep.
   for(int j = p.newest_index - 1; j >= 1; --j)
   {
      double observed = (p.side > 0 ? r[j].high : r[j].low);
      if(SRLP_SweepReached(p.side, (p.side > 0 ? p.high : p.low),
                            observed, atr[j+1]))
         return false;
   }
   return true;
}

// A higher rank favors strong reactions and proximity to current price.
double SRLP_Proximity(const double lo, const double hi, const double price,
                      const double current_atr)
{
   double distance = 0.0;
   if(price < lo) distance = lo - price;
   if(price > hi) distance = price - hi;
   return 2.0 / (1.0 + distance / MathMax(current_atr, _Point));
}

void SRLP_RankAndSortZones(SRZone &zones[], const double price, const double atr)
{
   int n = ArraySize(zones);
   for(int i = 0; i < n; ++i)
      zones[i].rank = MathMin(zones[i].impulse, 5.0) +
                      (zones[i].retests == 0 ? 0.70 : 0.0) -
                      0.18 * zones[i].retests +
                      SRLP_Proximity(zones[i].low, zones[i].high, price, atr);
   // Selection-sort only small pivot arrays, no custom operator reliance.
   for(int i = 0; i < n; ++i)
   {
      int best = i;
      for(int j = i+1; j < n; ++j)
         if(zones[j].rank > zones[best].rank) best = j;
      if(best != i)
      {
         SRZone tmp = zones[i]; zones[i] = zones[best]; zones[best] = tmp;
      }
   }
}

void SRLP_RankAndSortPools(SRPool &pools[], const double price, const double atr)
{
   int n = ArraySize(pools);
   for(int i = 0; i < n; ++i)
      pools[i].rank = 0.80 * pools[i].touches +
                      SRLP_Proximity(pools[i].low, pools[i].high, price, atr);
   for(int i = 0; i < n; ++i)
   {
      int best = i;
      for(int j = i+1; j < n; ++j)
         if(pools[j].rank > pools[best].rank) best = j;
      if(best != i)
      {
         SRPool tmp = pools[i]; pools[i] = pools[best]; pools[best] = tmp;
      }
   }
}

// Pastel filled rectangle + strong independent outline, on candle background.
void SRLP_Rect(const string id, const datetime start, const datetime until,
               const double lo, const double hi, const color fill,
               const color border, const string title, const datetime label_time)
{
   if(hi <= lo || until <= start)
      return;
   string base = g_srlp_prefix + id;
   string bg = base + "_BG";
   string ed = base + "_ED";
   if(ObjectCreate(0, bg, OBJ_RECTANGLE, 0, start, hi, until, lo))
   {
      ObjectSetInteger(0, bg, OBJPROP_COLOR, fill);
      ObjectSetInteger(0, bg, OBJPROP_FILL, true);
      ObjectSetInteger(0, bg, OBJPROP_BACK, true);
      ObjectSetInteger(0, bg, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, bg, OBJPROP_HIDDEN, true);
   }
   if(ObjectCreate(0, ed, OBJ_RECTANGLE, 0, start, hi, until, lo))
   {
      ObjectSetInteger(0, ed, OBJPROP_COLOR, border);
      ObjectSetInteger(0, ed, OBJPROP_WIDTH, 2);
      ObjectSetInteger(0, ed, OBJPROP_FILL, false);
      ObjectSetInteger(0, ed, OBJPROP_BACK, true);
      ObjectSetInteger(0, ed, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, ed, OBJPROP_HIDDEN, true);
   }
   if(InpShowLabels)
   {
      string label = base + "_TXT";
      if(ObjectCreate(0, label, OBJ_TEXT, 0, label_time, hi))
      {
         ObjectSetString(0, label, OBJPROP_TEXT, title);
         ObjectSetString(0, label, OBJPROP_FONT, "Arial");
         ObjectSetInteger(0, label, OBJPROP_FONTSIZE, 8);
         ObjectSetInteger(0, label, OBJPROP_COLOR, border);
         ObjectSetInteger(0, label, OBJPROP_ANCHOR, ANCHOR_LEFT_LOWER);
         ObjectSetInteger(0, label, OBJPROP_BACK, false);
         ObjectSetInteger(0, label, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(0, label, OBJPROP_HIDDEN, true);
      }
   }
}

void SRLP_Rebuild()
{
   ENUM_TIMEFRAMES tf = SRLP_TF();
   // Cheap early exit: no full-history copy on every tick.
   datetime newest_bar = iTime(_Symbol, tf, 0);
   if(newest_bar == 0 || newest_bar == g_srlp_last_bar)
      return;
   MqlRates r[];
   ArraySetAsSeries(r, true);
   int n = CopyRates(_Symbol, tf, 0, InpHistoryBars, r);
   if(n < InpATRPeriod + InpSwingDepth * 2 + InpReactionBars + 25)
   {
      if(!g_srlp_warned)
      {
         Print("SRLP: waiting for historical candles (received ", n, ").");
         g_srlp_warned = true;
      }
      return;
   }
   g_srlp_warned = false;
   double atr[];
   SRLP_ATR(r, n, atr);
   SRZone zones[];
   SRPivot pivots[];
   SRPool pools[];

   // Oldest -> newest. Pivot formation never inspects index 0.
   // Liquidity only needs swing confirmation; reaction zones separately
   // enforce their longer confirmation horizon in SRLP_TryReactionZone.
   int newest_pivot = InpSwingDepth + 1;
   // Skip insufficient ATR warmup on the oldest end of the buffer.
   int oldest_pivot = n - (int)MathMax(InpATRPeriod, InpSwingDepth) - 2;
   for(int i = oldest_pivot; i >= newest_pivot; --i)
   {
      if(SRLP_PivotHigh(r, i))
      {
         SRLP_AddPivot(pivots, +1, i, r, atr);
         if(InpShowZones) SRLP_TryReactionZone(zones, +1, i, r, atr);
      }
      if(SRLP_PivotLow(r, i))
      {
         SRLP_AddPivot(pivots, -1, i, r, atr);
         if(InpShowZones) SRLP_TryReactionZone(zones, -1, i, r, atr);
      }
   }
   if(InpShowLiquidity)
      for(int k = 0; k < ArraySize(pivots); ++k)
         SRLP_AddPoolPivot(pools, pivots[k], r, atr);

   SRLP_RankAndSortZones(zones, r[1].close, atr[1]);
   SRLP_RankAndSortPools(pools, r[1].close, atr[1]);

   // Delete only our own objects; no interference with AutoGuard/UI.
   ObjectsDeleteAll(0, g_srlp_prefix);
   ArrayResize(g_live_pools, 0);
   int step = PeriodSeconds(tf);
   if(step <= 0) step = PeriodSeconds((ENUM_TIMEFRAMES)_Period);
   if(step <= 0) step = 60;
   datetime until = (datetime)((long)r[0].time + (long)step * (long)InpProjectionBars);
   datetime label_time = (datetime)((long)r[0].time + (long)step * 3);
   int drawn_supply = 0;
   int drawn_demand = 0;
   int digits = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);
   for(int k = 0; k < ArraySize(zones); ++k)
   {
      SRZone z = zones[k];
      if(z.kind == KIND_SUPPLY && drawn_supply >= InpZonesPerSide) continue;
      if(z.kind == KIND_DEMAND && drawn_demand >= InpZonesPerSide) continue;
      string id = "ZONE_" + IntegerToString(k);
      string type = (z.kind == KIND_SUPPLY ? "SUPPLY / R" : "DEMAND / S");
      string title = type + " " + DoubleToString(z.low, digits) + "-" +
                     DoubleToString(z.high, digits);
      SRLP_Rect(id, z.born, until, z.low, z.high,
                (z.kind == KIND_SUPPLY ? InpSupplyFill : InpDemandFill),
                InpZoneOutline, title,
                (datetime)((long)label_time + (long)step * (long)(2 * (k % 5))));
      if(z.kind == KIND_SUPPLY) ++drawn_supply; else ++drawn_demand;
   }
   int drawn_bsl = 0;
   int drawn_ssl = 0;
   for(int k = 0; k < ArraySize(pools); ++k)
   {
      SRPool p = pools[k];
      if(p.touches < InpLiquidityMinTouches || !SRLP_PoolStillUntaken(p, r, atr))
         continue;
      if(p.side > 0 && drawn_bsl >= InpPoolsPerSide) continue;
      if(p.side < 0 && drawn_ssl >= InpPoolsPerSide) continue;
      double lo = p.low - InpPoolPaddingATR * p.atr;
      double hi = p.high + InpPoolPaddingATR * p.atr;
      string side = (p.side > 0 ? "BSL" : "SSL");
      string title = side + " EQ x" + IntegerToString(p.touches) + " @" +
                     DoubleToString(p.average, digits);
      SRLP_Rect("POOL_" + IntegerToString(k), p.born, until, lo, hi,
                InpLiquidityFill, InpLiquidityOutline, title,
                (datetime)((long)label_time + (long)step * (long)(2 * (k % 5))));
      if(InpIntrabarPoolSweeps)
      {
         int pos = ArraySize(g_live_pools);
         ArrayResize(g_live_pools, pos + 1);
         g_live_pools[pos].id = "POOL_" + IntegerToString(k);
         g_live_pools[pos].side = p.side;
         // ATR[1] is the previous CLOSED candle during the forming bar,
         // matching atr[j+1] for that bar on the next rebuild.
         g_live_pools[pos].threshold = (p.side > 0 ?
              p.high + InpSweepBufferATR * atr[1] :
              p.low - InpSweepBufferATR * atr[1]);
         g_live_pools[pos].active = true;
      }
      if(p.side > 0) ++drawn_bsl; else ++drawn_ssl;
   }
   g_srlp_last_bar = r[0].time;
   ChartRedraw(0);
}

// No need to rescan history every tick to update a swept liquidity pool.
// A forming candle's accumulated high/low is observable LIVE (not future).
// Pool removals due to wick sweeps are immediate; new pools still require
// closed-candle swing confirmation. The next bar rebuilds the full map.
void SRLP_CheckLiveSweeps()
{
   if(!InpIntrabarPoolSweeps || ArraySize(g_live_pools) == 0)
      return;
   ENUM_TIMEFRAMES tf = SRLP_TF();
   double hi = iHigh(_Symbol, tf, 0);
   double lo = iLow(_Symbol, tf, 0);
   if(hi <= 0.0 || lo <= 0.0)
      return;
   bool changed = false;
   for(int k = 0; k < ArraySize(g_live_pools); ++k)
   {
      if(!g_live_pools[k].active)
         continue;
      bool swept = (g_live_pools[k].side > 0 ?
                   hi > g_live_pools[k].threshold :
                   lo < g_live_pools[k].threshold);
      if(!swept)
         continue;
      string base = g_srlp_prefix + g_live_pools[k].id;
      ObjectDelete(0, base + "_BG");
      ObjectDelete(0, base + "_ED");
      ObjectDelete(0, base + "_TXT");
      g_live_pools[k].active = false;
      changed = true;
   }
   if(changed)
      ChartRedraw(0);
}

void SRLP_Update()
{
   SRLP_Rebuild();
   SRLP_CheckLiveSweeps();
}

int OnInit()
{
   if(!SRLP_Init("IND")) return INIT_PARAMETERS_INCORRECT;
   SRLP_Update();
   return INIT_SUCCEEDED;
}
int OnCalculate(const int rates_total, const int prev_calculated,
                const datetime &time[], const double &open[],
                const double &high[], const double &low[],
                const double &close[], const long &tick_volume[],
                const long &volume[], const int &spread[])
{
   SRLP_Update();
   return rates_total;
}
void OnTimer() { SRLP_Update(); }
void OnDeinit(const int reason) { SRLP_Shutdown(); }
