"""Causal learning tests for the live bot cherry-picker (actual fee, unseen tape)."""
from __future__ import annotations

import statistics
from bisect import bisect_left

import numpy as np

import bot_cherry_sim as s

ROOT = s.ROOT
tape = s.Tape(ROOT / "race_bars_back.npz")
T_END = 224 * 1440
HALF = 112 * 1440
FEE = 0.008
STOP, GOAL, HOLD = 0.0125, 0.015, 180
COOLDOWN = 90
MIN_TICKET = 50.0
TRADE_PCT = 0.99


def build_candidate_groups(tape):
    """All candidate coins per minute (gate true, move >= 2.5%)."""
    gate = tape.gate("completed")
    mv = tape.moves()
    groups = []
    for t in range(24, T_END):
        if not gate[t]:
            continue
        cands = []
        for i, c in enumerate(s.COINS):
            m = float(mv[i, t])
            if m >= 0.025:
                out = s.outcome(tape, c, t, STOP, GOAL, HOLD, "close")
                if out is None:
                    continue
                net = s.net_factor(out["gross"], tape.spread[c], FEE)
                cands.append(dict(t=t, coin=c, move=m, out=out, net=net,
                                  win=net > 0))
        if cands:
            cands.sort(key=lambda x: (-x["move"], s.COINS.index(x["coin"])))
            groups.append((t, cands))
    return groups


GROUPS = build_candidate_groups(tape)
print("candidate groups", len(GROUPS), "candidate coin-events",
      sum(len(g[1]) for g in GROUPS), flush=True)


def simulate_learn(start_t, end_t, start_bal=100.0, variant="baseline",
                   alpha=0.3, skip_thresh=-0.005, min_n=2, decay_h=24.0,
                   pause_n=2, pause_h=24.0, rank_alpha=0.0):
    cash = float(start_bal)
    trades = []
    last_buy = {}
    next_free = start_t
    coin_stats = {}
    loss_streak = 0
    pause_until = -1
    # shadow events from this start onward, sorted by exit time
    shadow = []
    if variant.startswith("shadow"):
        for t, cands in GROUPS:
            if t < start_t or t >= end_t:
                continue
            for c in cands:
                shadow.append((c["out"]["exit_t"], c["coin"], c["net"], c["win"]))
        shadow.sort(key=lambda x: x[0])
    sp = 0

    def apply_update(coin, net, win, now_t):
        st = coin_stats.setdefault(coin, dict(n=0, wins=0, losses=0,
                                              score=0.0, last_t=now_t,
                                              last_net=0.0, last_win=None))
        # decay old score to now
        if st["n"] > 0 and decay_h > 0:
            age_h = max(0.0, (now_t - st["last_t"]) / 60.0)
            st["score"] *= 0.5 ** (age_h / decay_h)
        st["score"] = (1.0 - alpha) * st["score"] + alpha * net
        st["n"] += 1
        st["wins" if win else "losses"] += 1
        st["last_t"] = now_t
        st["last_net"] = net
        st["last_win"] = bool(win)

    def eff_score(coin, now_t):
        st = coin_stats.get(coin)
        if not st or st["n"] == 0:
            return 0.0
        sc = st["score"]
        if decay_h > 0:
            age_h = max(0.0, (now_t - st["last_t"]) / 60.0)
            sc *= 0.5 ** (age_h / decay_h)
        return sc

    def should_skip(coin, now_t):
        st = coin_stats.get(coin)
        if not st:
            return False
        if variant in ("skip_last_loss", "skip_last_loss_decay"):
            if st["last_win"] is False:
                if variant == "skip_last_loss":
                    return True
                age_h = (now_t - st["last_t"]) / 60.0
                return age_h < decay_h
        if variant in ("skip_last2_losses", "skip_last2_losses_decay"):
            if st["losses"] >= 2 and st["last_win"] is False:
                if variant == "skip_last2_losses":
                    return True
                age_h = (now_t - st["last_t"]) / 60.0
                return age_h < decay_h
        if variant in ("ewma_skip", "shadow_ewma_skip"):
            if st["n"] >= min_n and eff_score(coin, now_t) < skip_thresh:
                return True
        if variant in ("cum_skip", "shadow_cum_skip"):
            if st["n"] >= min_n and st["score"] < skip_thresh:
                return True
        return False

    for t, cands in GROUPS:
        if t < start_t:
            continue
        if t >= end_t:
            break
        if variant.startswith("shadow"):
            while sp < len(shadow) and shadow[sp][0] < t:
                _, coin, net, win = shadow[sp]
                apply_update(coin, net, win, shadow[sp][0])
                sp += 1
        if t < next_free:
            continue
        if cash < MIN_TICKET:
            break
        if t < pause_until:
            continue
        # rank candidates
        if variant in ("rank_ewma", "shadow_rank_ewma"):
            ordered = sorted(
                cands,
                key=lambda c: -(c["move"] + rank_alpha * eff_score(c["coin"], t)))
        else:
            ordered = cands
        chosen = None
        for c in ordered:
            coin = c["coin"]
            if coin in last_buy and t - last_buy[coin] < COOLDOWN:
                continue
            if variant not in ("baseline", "rank_ewma", "circuit_breaker",
                               "shadow_rank_ewma") and should_skip(coin, t):
                continue
            chosen = c
            break
        if chosen is None:
            continue
        coin = chosen["coin"]
        out = chosen["out"]
        px = float(tape.C[coin][t])
        spend = cash * TRADE_PCT
        if spend < MIN_TICKET:
            break
        if spend / px < s.MIN_ORDER.get(s.BASE[coin], 0.0):
            continue
        if out["exit_t"] >= end_t:
            mark_px = float(tape.C[coin][end_t - 1])
            gross = mark_px / px - 1.0
            exit_t = end_t - 1
            reason = "open_at_end"
        else:
            gross = out["gross"]
            exit_t = out["exit_t"]
            reason = out["reason"]
        cost = tape.spread[coin]
        new_cash = (cash - spend * (1.0 + FEE)
                    + spend * (1.0 + gross) * (1.0 - cost) * (1.0 - FEE))
        net_ret = new_cash / cash - 1.0
        win = new_cash > cash
        trades.append(dict(coin=coin, entry_t=t, exit_t=exit_t,
                           net_pnl=new_cash - cash, net_ret=net_ret,
                           win=win, reason=reason, cash_after=new_cash))
        cash = new_cash
        last_buy[coin] = t
        next_free = exit_t + 1
        if variant in ("circuit_breaker",):
            if win:
                loss_streak = 0
            else:
                loss_streak += 1
                if loss_streak >= pause_n:
                    pause_until = exit_t + int(pause_h * 60)
                    loss_streak = 0
        else:
            apply_update(coin, net_ret, win, exit_t)
    return dict(final=cash, trades=trades)


def run_variant(name, variant, starts, start_bal=100.0, **kw):
    finals = []
    trades = []
    for d in starts:
        st = d * 1440
        en = min(st + 60 * 1440, T_END)
        res = simulate_learn(st, en, start_bal=start_bal, variant=variant, **kw)
        finals.append(res["final"])
        trades.extend(res["trades"])
    return dict(median=statistics.median(finals), mean=statistics.mean(finals),
                trades=len(trades),
                win_pct=100 * sum(1 for x in trades if x["win"]) / max(1, len(trades)),
                pct_pos=100 * sum(1 for x in finals if x > start_bal) / len(finals))


VARIANTS = [
    ("baseline", dict(variant="baseline")),
    ("skip_last_loss", dict(variant="skip_last_loss")),
    ("skip_last_loss_decay24", dict(variant="skip_last_loss_decay", decay_h=24.0)),
    ("skip_last_loss_decay72", dict(variant="skip_last_loss_decay", decay_h=72.0)),
    ("skip_last2_losses_decay24", dict(variant="skip_last2_losses_decay", decay_h=24.0)),
    ("ewma_skip_a.3_th-.5_n2", dict(variant="ewma_skip", alpha=0.3, skip_thresh=-0.005, min_n=2, decay_h=24.0)),
    ("ewma_skip_a.3_th-.2_n2", dict(variant="ewma_skip", alpha=0.3, skip_thresh=-0.002, min_n=2, decay_h=24.0)),
    ("shadow_ewma_skip_a.3_th-.5_n3", dict(variant="shadow_ewma_skip", alpha=0.3, skip_thresh=-0.005, min_n=3, decay_h=24.0)),
    ("shadow_ewma_skip_a.3_th-.2_n3", dict(variant="shadow_ewma_skip", alpha=0.3, skip_thresh=-0.002, min_n=3, decay_h=24.0)),
    ("circuit_1loss_24h", dict(variant="circuit_breaker", pause_n=1, pause_h=24.0)),
    ("circuit_2loss_24h", dict(variant="circuit_breaker", pause_n=2, pause_h=24.0)),
    ("circuit_2loss_72h", dict(variant="circuit_breaker", pause_n=2, pause_h=72.0)),
    ("circuit_3loss_72h", dict(variant="circuit_breaker", pause_n=3, pause_h=72.0)),
    ("rank_ewma_a1", dict(variant="rank_ewma", alpha=0.3, rank_alpha=1.0, decay_h=24.0)),
    ("rank_ewma_a2", dict(variant="rank_ewma", alpha=0.3, rank_alpha=2.0, decay_h=24.0)),
    ("shadow_rank_ewma_a1", dict(variant="shadow_rank_ewma", alpha=0.3, rank_alpha=1.0, decay_h=24.0)),
]

if __name__ == "__main__":
    print(f"{'variant':<32s} {'H1 med':>8s} {'H1 mean':>8s} {'tr':>6s} {'win%':>6s} | {'H2 med':>8s} {'H2 mean':>8s} {'tr':>6s} {'win%':>6s}")
    for name, kw in VARIANTS:
        a = run_variant(name, starts=range(0, 83), **kw)
        b = run_variant(name, starts=range(83, 165), **kw)
        print(f"{name:<32s} {a['median']:8.2f} {a['mean']:8.2f} {a['trades']:6d} {a['win_pct']:6.1f} | "
              f"{b['median']:8.2f} {b['mean']:8.2f} {b['trades']:6d} {b['win_pct']:6.1f}", flush=True)
