# AutoGuard live rulebook

Rules 2026-12-04.1 | protocol 3 | build 4.81

Generated from `src/tracker/live_rules.json`; research settings do not override live rules.

## Entry

- **authority**: manual acknowledgement only; AI and news never gate execution
- **day boundary**: 00:00 UTC / 08:00 PH
- **daily lifecycles**: unlimited
- **occupancy**: one position or any pending order reserves the entire account
- **origins**: all symbols, magic numbers and opening origins count
- **first loss cooldown seconds**: 3600
- **first loss start**: final exit of the first lifecycle opened today; net of all commission, swap and fees
- **qualifying win fraction**: 0.5
- **qualifying win scope**: immediately preceding completed lifecycle opened today; resets to normal risk after a loss, break-even, non-qualifying exit, open position, or UTC midnight
- **win exclusions**: incomplete lifecycle, nonpositive net, positive SL exit, exit at or within 5% TP distance, missing target evidence
- **minimum lot exception**: only broker minimum; total estimated risk must fit full previous trade net win, selected risk and 1% balance; never raise volume beyond minimum
- **balance risk max percent**: 1
- **acknowledgement**: fresh for new draft, SL/risk/warning/session change or expiry; quote-only refresh retains it; send <= acknowledged and latest reviewed lots
- **netting reversal**: fail closed for the affected UTC day; do not infer lifecycle cost allocation

## Costs

- **basis**: broker-calculated executable-entry-to-exact-SL price loss plus estimated round-turn commission/fees plus configured account-currency execution allowance per lot
- **spread**: already included in executable entry price; never add a second spread reserve
- **freshness days**: 30
- **unknown**: block entry; use recent completed symbol history or explicit nonnegative EA commission override
- **limit**: estimates cannot guarantee maximum realized loss during gaps or exceptional execution

## Protection

- **mobile**: opening origin MOBILE is excluded from adoption, modification, forced closure and copy synchronization; unknown origin waits
- **initial sl**: exact reviewed price; typed off-tick is rejected; only draft chart gesture chooses nearest tick
- **initial tp r**: 2
- **editable tp minimum original r**: 1
- **risk reduction trigger tp fraction**: 0.25
- **remaining original risk fraction**: 0.25
- **profit lock trigger tp fraction**: 0.5
- **profit lock tp fraction**: 0.05
- **transitions**: persist intent; recover broker-accepted pending stop before repair or target edit; never loosen accepted protection
- **failure**: exact integrity restoration; eligible unprotected positions force-close with retries; preserve mobile exclusion
- **trailing**: false

## Membership

stable complete passive native observations only; exact server/login tombstones survive restart; removal never changes positions

## Linked Execution

source first; exact group, draft, caps, versions and expiry; fresh preflight and local send checks; durable request reconciliation; stop further sends on failure, never automatic rollback

## Research

separate research model; only explicitly selected live-rule audit/replay is stamped with this version

## Monitoring

protection health is independent of copy preference and entry readiness; local observer cannot notify while its machine is offline
