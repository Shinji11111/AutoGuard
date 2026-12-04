# Accounts and copying

Run AutoGuard.exe and use ACCOUNTS / LOGIN to register/select an account. Complete
broker authentication inside its own MT5 session. Reconnect session opens a
stopped independent session without changing the primary selection, credentials,
saved copy preference or existing trades. Broker login requires actual evidence.
Opening any registered session opens all saved sessions, including copy OFF.
Preserve EA demo/account/coverage inputs; do not silently change them.

Saved copy ON/OFF is a preference. OFF, OFFLINE, WAITING and READY describe current
process, matching EA heartbeat and pending connection state. All selected accounts
must prepare valid plans for a manual group trade and fresh acknowledgement.
Unavailable followers leave the draft open within its original expiry. Recovery
does not send an order automatically. Each account enforces its own occupancy,
two daily lifecycle slots, first-win risk cap, exact SL and broker/margin checks.
See README.txt and AGENTS.md for the complete current risk contract.

Account identity includes server and login. Each account needs an independent
terminal; do not clone passwords or assume symbol aliases between brokers.
Linked fills are sequential, not atomic; inspect each account's actual result.
Uncertain sends retain persistent claims to prevent duplicate orders. Late fills
recover links without resubmission. TP and closure synchronization applies only
to eligible linked positions. Failed/partial closures retry; impossible minimum
lot reductions remain visible rather than silently closing the whole position.
No volume increase or new native order is copied into a replacement position.

Use the checked AutoGuard TP editor; original filled-entry/user-SL risk defines
the minimum 1R. Keep accepted authoritative SL on every TP change. Local 25% risk
reduction and 50% progress/5% profit lock never loosen accepted protection.
Copy OFF stops synchronization without closing positions or disabling eligible
local stop protection. Re-enabling may resume a pending adjustment for an existing
link; expired entry commands cannot reopen trades.

Mobile-origin positions remain entirely under user control, regardless of copy
membership or old local lock records. Opening-origin broker metadata determines
this; unknown origin waits without trading. All origins count for occupancy and
daily entries. No private positions/trades go to AI.

Sessions/profile settings are under %APPDATA%\AutoGuard. Copy messages and durable
links use MT5 Common\Files\AutoGuardCopy, independently of optional research.
Protection requires connected MT5, enabled EA and broker permission. Offline or
disabled client software cannot prevent external broker edits.
