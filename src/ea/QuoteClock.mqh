// TimeTradeServer is a client-estimated clock and can lag an incoming tick.
// TimeCurrent is the last broker-reported Market Watch timestamp. Use it as
// a floor; retain the advancing estimate so a stopped feed still becomes stale.
long QuoteClock()
{
   long reported=TimeCurrent(),estimated=TimeTradeServer();
   return reported>estimated ? reported : estimated;
}
