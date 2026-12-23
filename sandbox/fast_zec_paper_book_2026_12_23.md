# Fast ZECUSD-alone paper book (2026-12-23)

- Book key: `watchpath_fast_zec_w24_x2p5_g1p5_s1_h180`
- Coin: ZECUSD alone
- Rule: +2.5% move over 24 minutes; watch row at signal close; $0.10 push entry; goal +1.5%, stop -1.0%, hold 180 minutes; full $1,000 slot; own coin round-trip spread cost
- Slot rule: full $1,000 slot; one position; ZECUSD alone
- Rambo whole-year test (2026-01-01..2026-12-23, corrected $1,000 funded principal, Anthony's real money rule): 13 paychecks, 1.111 a month, net $1,008 after fees
- Three-coin set: 10 paychecks, 0.855 a month, net $500
- Candidate +3.5%/48m entry lost: 11 paychecks, 0.940 a month, net $896
- Flags: paper_only true, sent false, phone_push false, live_config_changed false

The per-coin model entry carries the rule in `params`; it omits the scanner-read top-level goal keys so the live scanner goal watch stays unchanged. The three-coin book is kept unchanged and both books record side by side.
