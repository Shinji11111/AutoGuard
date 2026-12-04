AutoGuard 4.78 update (23 October 2026): current live rules are in RULEBOOK.md.
Cost-aware total sizing, matching EA protocol and activation instructions are in
OPERATIONAL_TOOLS.md. These current rules supersede older cost wording below.
Run AutoGuard.exe. Preserve the tracker during installation; restart it deliberately
to activate the new Python backend. See CURRENT_UPDATE.md for verification scope.

# Current manual risk and stop protection

AGENTS.md is authoritative; research/replay settings are separate.

MANUAL ENTRY AND REVIEW
BUY/SELL opens an editable chart review; it sends no order. The optional baseline
uses nearest support minus 0.5 completed-candle ATR for BUY, or nearest resistance
plus spread plus 0.5 ATR for SELL. An unavailable baseline leaves SL empty.
Choose the exact SL and risk greater than zero, up to 1% of balance. Typed off-tick
SL is rejected unchanged; a deliberate draft chart drag selects the nearest tick.
A valid user SL does not require structure or ATR. Opposition is informational.
Lots round down to broker increments; initial TP is fixed 2R, rounded outward.
Fresh quotes refresh entry, lots and TP without moving chosen SL. Every trade
requires risk acknowledgement. Quote-only refresh retains acknowledgement for
the same draft, SL, risk and warnings. Submission cannot exceed acknowledged or
latest reviewed lots; final quote checks may reduce volume. SL/risk edits,
changed warnings, expiry, cancel or a new draft require acknowledgement again.
Quote freshness, spread, margin, broker, account/demo, occupancy, daily-entry,
copy-readiness and duplicate-submission checks still apply.

ACCOUNT LIMITS
Only one open position per account across all symbols/origins; any pending order
also reserves the account. There is no daily limit on the number of trades per
UTC day (daily accounting resets at 00:00 UTC / 08:00 PH). Count all origins,
including mobile. History reconstructs daily state on restart.
Every new entry waits for complete closure of any prior position. Whenever the
immediately preceding completed trade opened today closes as a qualifying net
win, aim for half of that previous trade's lifecycle net profit on the next
entry. If the broker minimum exceeds half, allow ONLY that minimum within the
FULL previous trade net win, chosen risk and 1% balance hard ceilings. Never use
a larger lot just because it fits the full-win ceiling.
Include commission, swap and fees. Positive SL exits, zero/net losses, exits
within the entry-to-5%-of-TP buffer and missing target evidence do not qualify
(returning risk to normal chosen risk up to 1%).
Minimum volume above any hard ceiling blocks entry; never move stops to fit it.

LIVE PROTECTION
Mobile-origin trades remain untouched: no adoption, SL/TP changes, forced closure
or copy synchronization. Opening-origin broker metadata governs; unknown origin
waits without trading. Occupancy and daily counts still include these trades.
For eligible AutoGuard positions, the committed initial SL stays exact.
At 25% of filled-entry-to-current-TP distance, reduce remaining original price
risk to 25%. At 50%, lock 5% of that full TP distance beyond entry toward profit.
BUY progress uses Bid; SELL uses Ask. Authorized promotions round toward profit,
never loosen tighter stops and never trail. Preserve old locks until upgrades
are accepted. Recover broker-accepted pending stops before integrity/TP edits.
Restore external edits/deletion to the authoritative accepted lock. If no valid
lock can be recovered, or exact restoration fails, close eligible positions and
report/retry failed or partial closures. Retain original SL for risk/journaling.
Only TP may be edited mid-trade through checked AutoGuard controls, with at least
1R measured from original filled entry/user SL. TP edits preserve accepted locks.
Protection requires connected MT5, enabled EA and broker trading permission.
Costs, gaps and slippage can exceed planned price risk; buffers do not guarantee
net profit. Client enforcement cannot prevent edits while offline or disabled.


Sizing uses loss-side broker tick value: risk per lot = abs(entry - SL) / tick size * tick value. Divide the applicable cash budget by risk per lot and round volume down to broker increments; recheck margin and projected loss. Never move SL to fit volume or a risk percentage.


21 October 2026 - First-loss cooldown: If today's first trade fully closes at a
net loss including fees, AutoGuard waits one hour from its final exit before
allowing the second entry. Broker history restores the timer across restarts.
The sidebar shows minutes remaining. UTC reset at 08:00 PH clears the timer.
All symbols/origins count; mobile trades remain untouched. Run AutoGuard.exe.
