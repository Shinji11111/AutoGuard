# AutoGuard 4.79 operational tools

The current rule contract is `src/tracker/live_rules.json`. Generate `RULEBOOK.md`
and the EA rule stamp using `python tests/generate_rulebook.py`; `--check` verifies
that both generated files match. Live entries remain manual and require fresh
acknowledgement. Research settings never authorize or block them.

## Cost-aware sizing

Review shows price loss, estimated round-turn commission/fees, execution allowance
and their total. Volume fits the total budget, with the same broker calculations
on the source and followers. Executable Ask/Bid already includes spread; there is
no second spread charge. The optional dashboard baseline uses the matching live
EA policy and symbol; it is an estimate, not entry readiness.

`InpCommissionPerLot=-1` selects the maximum observed round-turn commission and
fees per lot among fully completed, non-reversed symbol lifecycles closed within
30 days in this account's broker history. Missing/stale history blocks new entries.
Set an explicit nonnegative override in the EA inputs when appropriate for the
account, including explicit zero for a commission-free symbol. Demo status alone
does not establish zero costs. `InpExecutionAllowancePerLot` adds a nonnegative
account-currency reserve per lot. These estimates cannot guarantee realized loss
during gaps, changing fees or exceptional execution. Stops are never moved to fit
the budget. First-win sizing retains the minimum-lot-only exception and full-net-win
hard ceiling, now also reserving estimated costs.

`InpSpreadProfiles` accepts exact, case-sensitive entries separated by semicolons:
`Broker-Demo|EURUSD|50|20;Broker-Demo|XAUUSD|80|15`.
The last two values are maximum spread points and spread as a percentage of stop
distance. Unmatched symbols use `InpMaxSpreadPoints` and
`InpMaxSpreadStopPercent`; malformed/duplicate matching profiles block entry.

## Health and copy outcomes

Protection health checks process existence, report age, current process start,
account/server, terminal directory, session, protocol/rules, connectivity and
permissions. It is separate from saved copy preference and entry readiness.
Meaningful failures and recovery produce deduplicated local notifications.
Local monitoring cannot notify while its own computer/launcher is offline.
A remote observer would have to run separately; this release does not provide one.
Incompatible entry commands are rejected while eligible EA protection continues.

The account manager's **Group outcomes** button and dashboard group panel show
durable per-account states: prepared, submitted, filled, rejected, expired or
uncertain. A displayed fill requires broker evidence. No evidence remains
unavailable/uncertain. Reconciliation never resends a claimed request. Source-first
execution stops further submissions after rejection, timeout/uncertainty or
expiration; it does not automatically roll back already-filled positions.
All selected accounts must provide fresh matching preflight; each send rechecks
locally. Saved copy ON/OFF choices and mobile protection exclusions remain intact.

External opening deals trigger local notices and count toward occupancy/daily
slots. Starting the observer does not replay older notices. Unknown or mobile
opening origin never gives AutoGuard management authority. Algo Trading recovery
uses the existing checked control state; unknown/disabled states are not blindly
toggled, and failed restoration remains visible through protection health.

## Local recorded-event replay

In the dashboard's Structure & risk planner, open **Rule verification & export
privacy**, choose a JSON event file and select **Replay events**. Alternatively run
`python src/tracker/live_replay.py tests/fixtures/live-rule-events.json`.
Events are ordered UTC timestamps with kinds `deal`, `snapshot`, `review`,
`protection` or `ohlc`. See the example file for the complete schema. Supply all
broker deals (including commission/swap/fees), current position IDs and pending
orders, exact SL, broker sizing snapshot and cost estimates.

This audits recorded lifecycle accounting, cooldown, first-win risk, exact-stop
sizing and protection candidates. It does not generate hypothetical broker fills,
simulate connectivity/permissions, or treat a candidate stop as broker accepted.
Supply the actual accepted stop in each protection event. OHLC bars cannot prove
intrabar stop/target/trigger order and are explicitly marked ambiguous. Reversal
cost allocation that cannot be reconstructed blocks the affected UTC day.
The separate research replay remains a research model.

## Privacy and independent structure outcomes

Sheets field selection/redaction runs before hashing and every export. The UI
selects all, selected, or no trade fields and recursively redacts named fields; the local API/config
also supports field lists for other sections. Account login remains necessary for
sheet routing, but may be replaced by a stable HMAC alias keyed by the configured
Sheets token. Changing the token changes aliases. Transport authentication is
still sent to the configured receiver; the local preview omits the token.
Redaction does not erase information already exported. It may create an aliased
sheet alongside earlier identifiable sheets. Install the matching
`google_sheet/Code.gs` receiver to support omitted fields and empty series.
No remote sheet or deployment is modified by installing this package.
An empty trade field list stays empty when saving other privacy choices. Saving
is disabled until existing preferences have loaded, so a delayed or failed read
cannot replace them with defaults.

The local structure tool accepts public, explicitly completed candles and zones
with confirmation timestamps. It measures the latest 2,000 completed candles,
retains supplied older context to avoid reviving previously broken zones, reports touches and close breaks, and flags
touch-plus-break bars as ambiguous. It does not redetect algorithms or correlate
private trades with AI. Use `tests/fixtures/structure-outcomes.json` as the schema.

New journal records carry the applicable rule version; reconstructed old records
are labelled with the observing version rather than claiming original execution
under it. Uncached trades up to one day prefer returned broker Bid ticks (BUY) or
Ask ticks (SELL) for MAE/MFE, with tick count, observed span and maximum gap. Larger
or unavailable tick samples fall back to labelled M1 reconstruction. Previously
cached excursions retain their source. Observed span does not prove gap-free
history; boundary seconds and pre-fee, original-volume estimates remain uncertain.

## Activation and verification

Run `AutoGuard.exe`; `AutoGuard.zip` contains the matching launcher and EA.
Installation preserves the running tracker. The new Python API, replay, policy and
export logic activate after the tracker is restarted deliberately. Reload the
dashboard afterward. Updating its assets alone cannot replace running Python code.

The release evidence distinguishes deterministic broker/demo fixtures, native
compilation and isolated headless UI checks from an authenticated broker session.
No test order or live mouse/keyboard interaction is used for these regressions.
This is not a claim of broker authentication or live fill verification.
