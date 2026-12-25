# Fast ZEC/SUI/NEAR paper book (2026-12-23)

- Book key: `watchpath_fast_zec_sui_near_w24_x2p5_g1p5_s1_h180`
- Coins: ZECUSD, SUIUSD, NEARUSD (tie order ZEC first)
- Rule: +2.5% move over 24 minutes; watch row at signal close; $0.10 push entry; goal +1.5%, stop -1.0%, hold 180 minutes; full $1,000 slot; own coin round-trip spread cost
- Slot rule: one position; earliest push takes the slot; exact tie: ZECUSD, then SUIUSD, then NEARUSD
- Rambo 356-day test (2026-01-01..2026-12-23): 10 paychecks, net $740.95 after fees, held 3 of 4 quarters (Q1 2026 failed)
- Flags: paper_only true, sent false, phone_push false, live_config_changed false

Per-coin model entries carry the rule in `params`; they omit the scanner-read top-level goal keys so the live scanner goal watch stays unchanged.
