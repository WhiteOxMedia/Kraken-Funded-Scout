"""Quick read-only exploration of the back tape for the bot cherry-picker rule."""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
z = np.load(ROOT / "race_bars_back.npz")
COINS = ["ADAUSD", "AVAXUSD", "BTCUSD", "ETHUSD", "HYPEUSD", "NEARUSD",
         "SOLUSD", "SUIUSD", "TAOUSD", "TRXUSD", "UNIUSD", "XRPUSD", "ZECUSD"]
T = len(z["BTCUSD_C"])
print("T", T, "days", T / 1440)

# BTC gate from completed 15m buckets
btc_c = z["BTCUSD_C"].astype(np.float64)
nb = T // 15
bclose = btc_c[15 - 1::15][:nb]
ema = np.empty(nb)
ema[:] = np.nan
if nb >= 20:
    ema[19] = bclose[:20].mean()
    k = 2.0 / 21.0
    for i in range(20, nb):
        ema[i] = (bclose[i] - ema[i - 1]) * k + ema[i - 1]
gate_b = np.zeros(nb, dtype=bool)
gate_b[20:] = (bclose[20:] > ema[20:]) & (ema[20:] > ema[19:-1])
# minute t uses last completed bucket (t+1)//15 - 1
last_b = (np.arange(T) + 1) // 15 - 1
gate = np.zeros(T, dtype=bool)
ok_b = last_b >= 20
gate[ok_b] = gate_b[last_b[ok_b]]
print("gate true minutes", int(gate.sum()), "frac", gate.mean())

# move 24m
for c in COINS:
    C = z[f"{c}_C"].astype(np.float64)
    OK = z[f"{c}_OK"]
    mv = np.full(T, np.nan)
    mv[24:] = C[24:] / C[:-24] - 1.0
    sig = (mv >= 0.025) & gate
    sig_ok = sig & OK & np.r_[np.zeros(24, dtype=bool), OK[:-24]]
    print(f"{c:8s} sig={int(sig.sum()):6d} sig_ok={int(sig_ok.sum()):6d} "
          f"max_move={np.nanmax(mv)*100:6.2f}% "
          f"sig_ok_frac={sig_ok.sum()/max(1,sig.sum()):.2f} "
          f"ok_frac={OK.mean():.2f}")

# all coins max move per minute, candidate count
mvs = np.vstack([np.r_[np.full(24, np.nan), z[f"{c}_C"].astype(np.float64)[24:] / z[f"{c}_C"].astype(np.float64)[:-24] - 1.0] for c in COINS])
best = np.nanmax(mvs, axis=0)
cand = (best >= 0.025) & gate
print("minutes with >=1 candidate and gate:", int(cand.sum()), "per day", cand.sum() / (T / 1440))
# count candidate minutes by hour
hours = (np.arange(T) % 1440) // 60
print("cand by hour:", [int(cand[hours == h].sum()) for h in range(24)])
