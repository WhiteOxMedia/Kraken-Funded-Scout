"""Self-adjusting Champion/Challenger paper-paycheck loop (2026-12-25).

Paper only.  Never writes a live exit rule or live account state.  The loop:

1. Tracks the FRESH forward holdout from 2026-12-21T00:00:00Z with a clear
   "X / 31 days · READY / NOT READY" status (the old Dec 15 holdout is
   retired; its failed metadata is replaced on the fresh holdout).
2. Scores the live Champion and Challengers on chronological forward paper
   records only, using funded_score's order: lifetime net funded paychecks
   after entry fees, 2+ win streak accounts / streak length, floor survival,
   post-payout buffer.  No reshuffled Monte Carlo.
3. Auto-promotes a Challenger only when it beats the Champion out-of-sample
   on fresh forward data, with minimum resolved paths/days met, more net
   paper paychecks, and equal or better floor survival.
4. Auto-rolls back a newly promoted Champion that breaches a live drawdown or
   consecutive-loss guardrail (to the prior Champion, or defensive sizing).
5. Saves every promotion and rollback with its metrics to a JSON audit log
   and a Markdown audit log.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import funded_score as fs

ROOT = Path(__file__).resolve().parent
SANDBOX = ROOT / "sandbox"
DEFAULT_STATE_DIR = Path(os.environ.get("SCOUT_FUNDED_TOURNAMENT_DIR")
                         or (SANDBOX / "funded_tournament"))
HOLDOUT_START_ISO = "2026-12-21T00:00:00+00:00"
HOLDOUT_REQUIRED_DAYS = 31
FRESH_FREEZE = SANDBOX / "holdout_fresh_freeze.json"
RACER_CONFIG = SANDBOX / "racer_config.json"

MIN_RESOLVED_PATHS = 20
MIN_FORWARD_DAYS = 7.0
PROMOTION_EPS = 1e-6

# Tier sample-depth guard. $100k is paper/shadow calibration only until it
# has enough resolved chronological starts to trust a live promotion.
INSUFFICIENT_SAMPLE_TIERS = ("100k",)
TIER_SAMPLE_STATUS = {"1k": "OK", "10k": "OK", "25k": "OK",
                      "100k": "INSUFFICIENT_SAMPLE"}
MIN_RESOLVED_STARTS_100K = 100

# Live guardrails for a newly promoted Champion.
LIVE_DRAWDOWN_GUARDRAIL_PCT = 2.0      # drawdown from high/principal
CONSECUTIVE_LOSS_GUARDRAIL = 4
DEFENSIVE_SIZE_MULT = 0.50

# Challenger grid: per tier and per regime, funded slices tuned apart from
# contest sizing.  The $1k tier explicitly tests 35% / 50% / 65%.
FUNDED_1K_SLICE_TESTS = (0.35, 0.50, 0.65)
TIER_STARTS = {"1k": 1000.0, "10k": 10000.0, "25k": 25000.0, "100k": 100000.0}
REGIMES = ("TREND_UP", "CHOP_RANGE", "HIGH_VOL", "RISK_OFF")


def _iso(dt: datetime | None = None) -> str:
    return (dt or datetime.now(timezone.utc)).isoformat(timespec="seconds")


def _parse_ts(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), timezone.utc)
        except (OSError, ValueError):
            return None
    try:
        s = str(value).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def holdout_status(start_iso: str = HOLDOUT_START_ISO,
                   now: datetime | str | float | None = None,
                   required_days: int = HOLDOUT_REQUIRED_DAYS) -> dict:
    """Fresh forward holdout progress and READY / NOT READY label."""
    start = _parse_ts(start_iso) or _parse_ts(HOLDOUT_START_ISO)
    current = _parse_ts(now) if now is not None else datetime.now(timezone.utc)
    if current is None:
        current = datetime.now(timezone.utc)
    elapsed_days = max(0.0, (current - start).total_seconds() / 86400.0)
    days_elapsed = int(elapsed_days)
    ready = elapsed_days >= float(required_days)
    return {
        "holdout_start": start.isoformat(timespec="seconds"),
        "now": current.isoformat(timespec="seconds"),
        "days_elapsed": days_elapsed,
        "days_elapsed_exact": round(elapsed_days, 3),
        "days_required": int(required_days),
        "ready": bool(ready),
        "status": "READY" if ready else "NOT READY",
        "label": f"{days_elapsed} / {int(required_days)} days · "
                 f"{'READY' if ready else 'NOT READY'}",
    }


def _record_metrics(rows: list[dict], candidate_id: str | None = None) -> dict:
    """Chronological paper metrics for one candidate (no resampling)."""
    if candidate_id is not None:
        rows = [r for r in rows if str(r.get("candidate_id") or r.get("challenger_id")
                                      or r.get("id") or "") == candidate_id]
    rows = sorted(rows, key=lambda r: str(r.get("ts") or r.get("at")
                                          or r.get("settled_at") or ""))
    accounts: dict[str, dict] = {}
    passes = 0
    pass_accounts: set[str] = set()
    for r in rows:
        aid = str(r.get("funded_account_id") or r.get("account_id")
                  or r.get("path_id") or r.get("contest_id") or "account")
        acc = accounts.setdefault(aid, {
            "funded": False, "wins": 0, "failed": False,
            "first_pay_at": None, "start_at": r.get("start_at") or r.get("ts"),
            "principal": float(r.get("principal") or r.get("funded_principal")
                               or 0.0),
            "net_pay": 0.0, "buffers": [], "tier": r.get("tier"),
            "entry_fee": r.get("entry_fee_usd"),
            "resolved": False,
        })
        event = str(r.get("event") or r.get("kind") or "").lower()
        if r.get("principal"):
            acc["principal"] = float(r["principal"])
        if r.get("tier") is not None:
            acc["tier"] = r["tier"]
        if r.get("entry_fee_usd") is not None:
            acc["entry_fee"] = r["entry_fee_usd"]
        if event in ("contest_pass", "pass", "passed") or r.get("contest_passed"):
            passes += 1
            pass_accounts.add(aid)
        if event in ("contest_pass", "pass", "passed", "funded_start",
                     "funded_win", "funded_paycheck", "paycheck",
                     "floor_fail", "funded_floor_fail", "trade_close"):
            acc["funded"] = True
        if event in ("funded_win", "funded_paycheck", "paycheck"):
            acc["wins"] += 1
            pay = float(r.get("net_paycheck_usd")
                        or r.get("paycheck_net_usd")
                        or r.get("net_paycheck") or 0.0)
            acc["net_pay"] += pay
            if pay > 0 and acc["first_pay_at"] is None:
                acc["first_pay_at"] = r.get("ts") or r.get("at")
            buf = r.get("post_payout_buffer_pct_principal")
            if buf is None and r.get("buffer_pct_principal") is not None:
                buf = r["buffer_pct_principal"]
            if buf is None and r.get("buffer_after_usd") is not None \
                    and acc["principal"] > 0:
                buf = 100.0 * float(r["buffer_after_usd"]) / acc["principal"]
            if buf is not None:
                acc["buffers"].append(float(buf))
        if event in ("floor_fail", "funded_floor_fail", "failed"):
            acc["failed"] = True
            acc["resolved"] = True
        if event in ("paycheck", "funded_paycheck", "complete", "complete_path",
                     "account_end"):
            acc["resolved"] = True
    funded_accounts = [a for a in accounts.values() if a["funded"]] or list(accounts.values())
    n_acc = len(funded_accounts)
    wins_total = sum(a["wins"] for a in funded_accounts)
    streak_accounts = sum(1 for a in funded_accounts if a["wins"] >= 2)
    longest = max((a["wins"] for a in funded_accounts), default=0)
    streak_pairs = sum(max(0, a["wins"] - 1) for a in funded_accounts)
    failed = sum(1 for a in funded_accounts if a["failed"])
    survival = (1.0 - failed / n_acc) if n_acc else 0.0
    paychecks = sum(1 for r in rows
                    if str(r.get("event") or r.get("kind") or "").lower()
                    in ("paycheck", "funded_paycheck")
                    and float(r.get("net_paycheck_usd") or 0.0) > 0)
    net_paid = sum(a["net_pay"] for a in funded_accounts)
    if not net_paid:
        net_paid = sum(float(r.get("net_paycheck_usd") or 0.0) for r in rows)
    fees = 0.0
    for a in accounts.values():
        if a.get("entry_fee") is not None:
            fees += float(a.get("entry_fee") or 0.0)
        else:
            fees += fs.entry_fee_usd(a.get("tier"))
    net_after_fees = round(net_paid - fees, 2)
    buffers = [b for a in funded_accounts for b in a["buffers"]]
    buffer_pct = min(buffers) if buffers else 0.0
    days_list = []
    for a in funded_accounts:
        if a["first_pay_at"] and a["start_at"]:
            s = _parse_ts(a["start_at"])
            f = _parse_ts(a["first_pay_at"])
            if s and f:
                days_list.append(max(0.0, (f - s).total_seconds() / 86400.0))
    days_observed = 0.0
    stamps = [t for t in (_parse_ts(r.get("ts") or r.get("at")) for r in rows) if t]
    if len(stamps) >= 2:
        days_observed = (max(stamps) - min(stamps)).total_seconds() / 86400.0
    resolved_paths = sum(1 for a in funded_accounts
                         if a["resolved"] or a["wins"] > 0 or a["failed"])
    return {
        "candidate_id": candidate_id,
        "contest_passes": int(max(passes, len(pass_accounts))),
        "contest_pass_eligible": bool(passes > 0 or pass_accounts),
        "funded_accounts": int(n_acc),
        "funded_wins_total": int(wins_total),
        "paychecks": int(paychecks),
        "lifetime_net_paychecks_usd": net_after_fees,
        "net_paychecks_usd": round(net_paid, 2),
        "entry_fees_usd": round(fees, 2),
        "accounts_streak_ge2": int(streak_accounts),
        "streak_accounts": int(streak_accounts),
        "longest_streak": int(longest),
        "streak_pairs": int(streak_pairs),
        "floor_ended": int(failed),
        "floor_ended_pct_of_funded": round(100.0 * failed / n_acc, 2) if n_acc else 0.0,
        "floor_survival_rate": round(survival, 6),
        "post_payout_buffer_pct_principal": round(buffer_pct, 4),
        "post_payout_buffer_kept": round(buffer_pct / 100.0, 6),
        "resolved_paths": int(resolved_paths),
        "days_observed": round(days_observed, 3),
        "median_days_to_first_paycheck": (
            round(sorted(days_list)[len(days_list) // 2], 2)
            if days_list else None),
    }


def candidate_metrics(rows: list[dict], candidate_id: str) -> dict:
    return _record_metrics(rows, candidate_id)


def tier_sample_guard(tier: str | None, challenger_metrics: dict | None) -> dict:
    """Sample-depth guard; blocks live promotion for $100k until enough starts."""
    tier_key = str(tier or "").lower().lstrip("t")
    c = challenger_metrics or {}
    resolved = int(c.get("resolved_paths") or 0)
    if tier_key not in INSUFFICIENT_SAMPLE_TIERS:
        return {"blocked": False, "tier": tier_key, "status": "OK",
                "resolved_paths": resolved, "required_resolved_starts": 0}
    enough = resolved >= MIN_RESOLVED_STARTS_100K
    return {
        "blocked": not enough,
        "tier": tier_key,
        "status": "OK" if enough else "INSUFFICIENT_SAMPLE",
        "resolved_paths": resolved,
        "required_resolved_starts": MIN_RESOLVED_STARTS_100K,
        "reason": (None if enough else
                   ("$100k tier is INSUFFICIENT_SAMPLE: paper and shadow calibration "
                    f"only; live auto-promotion blocked until {MIN_RESOLVED_STARTS_100K} "
                    f"resolved chronological starts are available (currently {resolved})")),
    }


def can_promote(champion_metrics: dict, challenger_metrics: dict,
                min_resolved_paths: int = MIN_RESOLVED_PATHS,
                min_days: float = MIN_FORWARD_DAYS,
                tier: str | None = None) -> dict:
    """Safe promotion bar on fresh forward chronological paper data."""
    c = challenger_metrics or {}
    ch = champion_metrics or {}
    checks = {}
    checks["contest_pass_prerequisite"] = bool(fs.contest_pass_eligible(c))
    checks["min_resolved_paths"] = int(c.get("resolved_paths") or 0) >= int(min_resolved_paths)
    checks["min_forward_days"] = float(c.get("days_observed") or 0.0) >= float(min_days)
    cnet = fs.lifetime_net_paychecks_usd(c)
    chnet = fs.lifetime_net_paychecks_usd(ch)
    checks["more_net_paper_paychecks"] = bool(cnet > chnet + PROMOTION_EPS)
    cs = fs._floor_survival(c)
    chs = fs._floor_survival(ch)
    checks["equal_or_better_floor_survival"] = bool(cs >= chs - PROMOTION_EPS)
    sample = tier_sample_guard(tier, c)
    checks["tier_sample_sufficient"] = not sample["blocked"]
    ok = all(checks.values())
    failed = [k for k, v in checks.items() if not v]
    if ok:
        reason = "all guardrails passed"
    elif sample["blocked"]:
        reason = "blocked: " + sample["reason"]
        others = [k for k in failed if k != "tier_sample_sufficient"]
        if others:
            reason += "; also failed: " + ", ".join(others)
    else:
        reason = "blocked: " + ", ".join(failed)
    return {
        "promote": ok,
        "checks": checks,
        "failed": failed,
        "reason": reason,
        "tier": sample["tier"],
        "tier_sample_status": sample["status"],
        "tier_sample": sample,
        "challenger_net_paychecks_usd": cnet,
        "champion_net_paychecks_usd": chnet,
        "challenger_floor_survival": round(cs, 6),
        "champion_floor_survival": round(chs, 6),
        "min_resolved_paths": int(min_resolved_paths),
        "min_days": float(min_days),
    }


def check_guardrails(balance: float, principal: float, high: float | None = None,
                     consecutive_losses: int = 0,
                     floor: float | None = None,
                     drawdown_limit_pct: float = LIVE_DRAWDOWN_GUARDRAIL_PCT,
                     loss_limit: int = CONSECUTIVE_LOSS_GUARDRAIL) -> dict:
    """Live drawdown / consecutive-loss guardrails for a Champion."""
    p = float(principal or 0.0)
    bal = float(balance or 0.0)
    peak = max(float(high if high is not None else p), p)
    floor_v = float(floor) if floor is not None else round(0.97 * p, 2)
    dd_pct = (100.0 * max(0.0, peak - bal) / p) if p > 0 else 0.0
    loss_streak = int(consecutive_losses or 0)
    reasons = []
    if bal <= floor_v + 1e-9:
        reasons.append("floor_breached")
    if dd_pct >= float(drawdown_limit_pct) + 1e-9:
        reasons.append(f"drawdown_{dd_pct:.2f}pct")
    if loss_streak >= int(loss_limit):
        reasons.append(f"consecutive_losses_{loss_streak}")
    return {
        "rollback": bool(reasons),
        "reasons": reasons,
        "drawdown_pct": round(dd_pct, 4),
        "consecutive_losses": loss_streak,
        "floor": floor_v,
        "balance": bal,
        "principal": p,
        "high": peak,
    }


def challenger_specs(tiers: dict | None = None) -> list[dict]:
    """Challenger grid: every tier x regime x funded slice (35/50/65%)."""
    out = []
    for tier_key, principal in (tiers or TIER_STARTS).items():
        for regime in REGIMES:
            for slice_frac in FUNDED_1K_SLICE_TESTS:
                cid = f"{tier_key}_s{int(round(slice_frac * 100))}_{regime}"
                sample_status = TIER_SAMPLE_STATUS.get(tier_key, "OK")
                out.append({
                    "id": cid,
                    "tier": tier_key,
                    "principal": float(principal),
                    "regime": regime,
                    "slice_frac": float(slice_frac),
                    "policy": "A",
                    "policy_b_retained": True,
                    "contested_tier": True,
                    "sample_status": sample_status,
                    "paper_only": sample_status == "INSUFFICIENT_SAMPLE",
                    "live_promotion": ("BLOCKED_INSUFFICIENT_SAMPLE"
                                       if sample_status == "INSUFFICIENT_SAMPLE"
                                       else "ALLOWED"),
                })
    return out


def paper_funded_path(trades: list[dict], spec: dict,
                      policy: str | None = None) -> list[dict]:
    """Paper-trade a Challenger on a chronological live trade list.

    Each trade: {"ts": iso/epoch, "net_frac": return fraction after cost}
    or {"ts":..., "net_usd": pnl on a full-principal ticket}.  The Challenger
    uses its funded slice, fixed 0.97*P floor, +24%*P win target, and Policy B
    skip-first-paycheck math.  Returns chronological paper-paycheck records.
    """
    p = float(spec.get("principal") or 1000.0)
    slice_frac = float(spec.get("slice_frac") or 0.0)
    policy = str(policy or spec.get("policy") or "A").upper()
    tier = spec.get("tier")
    regime = str(spec.get("regime") or "UNKNOWN")
    cid = str(spec.get("id") or "challenger")
    floor = round(0.97 * p, 2)
    min_post = round((0.97 + 0.12) * p, 2)
    win_amount = 0.24 * p
    gross_pay = 0.12 * p
    rows = [{
        "ts": _iso(),
        "start_at": _iso(),
        "funded_account_id": f"{cid}:path",
        "candidate_id": cid,
        "tier": tier,
        "principal": p,
        "entry_fee_usd": fs.entry_fee_usd(tier),
        "regime": regime,
        "slice_frac": slice_frac,
        "policy": policy,
        "event": "contest_pass",
        "contest_passed": True,
    }]
    if slice_frac <= 0:
        return rows
    bal = p
    baseline = p
    target = baseline + win_amount
    wins = 0
    for tr in sorted(trades, key=lambda r: str(r.get("ts") or r.get("at") or "")):
        low = bal
        if "net_usd" in tr and tr.get("net_usd") is not None:
            pnl = float(tr["net_usd"]) * slice_frac
        else:
            pnl = bal * slice_frac * float(tr.get("net_frac") or 0.0)
        bal += pnl
        if bal <= floor + 1e-9:
            rows.append({
                "ts": tr.get("ts") or tr.get("at") or _iso(),
                "funded_account_id": f"{cid}:path",
                "candidate_id": cid, "tier": tier, "principal": p,
                "regime": regime, "slice_frac": slice_frac, "policy": policy,
                "event": "floor_fail", "balance_after": round(bal, 2),
                "floor": floor,
            })
            return rows
        while bal >= target - 1e-9:
            wins += 1
            if policy == "B" and wins == 1:
                gross = 0.0
            else:
                gross = min(gross_pay, max(0.0, bal - min_post))
            net = round(gross * 0.8, 2)
            bal -= gross
            baseline = bal
            target = baseline + win_amount
            rows.append({
                "ts": tr.get("ts") or tr.get("at") or _iso(),
                "funded_account_id": f"{cid}:path",
                "candidate_id": cid, "tier": tier, "principal": p,
                "regime": regime, "slice_frac": slice_frac, "policy": policy,
                "event": "funded_win" if gross <= 0 else "paycheck",
                "win_number": wins,
                "withdrawal_gross_usd": round(gross, 2),
                "net_paycheck_usd": net,
                "balance_after": round(bal, 2),
                "floor": floor,
                "buffer_after_usd": round(bal - floor, 2),
                "buffer_pct_principal": round(100.0 * (bal - floor) / p, 4),
                "post_payout_buffer_pct_principal": round(100.0 * (bal - floor) / p, 4),
            })
    return rows


class FundedTournament:
    """Persistent Champion/Challenger state with JSON + Markdown audits."""

    def __init__(self, state_dir: Path | str | None = None):
        self.dir = Path(state_dir) if state_dir else DEFAULT_STATE_DIR
        self.state_path = self.dir / "state.json"
        self.records_path = self.dir / "paper_records.jsonl"
        self.audit_json = self.dir / "audit.json"
        self.audit_md = self.dir / "audit.md"
        self.state = self._load_state()

    def _load_state(self) -> dict:
        try:
            doc = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                return doc
        except Exception:
            pass
        return {
            "created_at": _iso(),
            "champion": None,
            "prior_champion": None,
            "challengers": {},
            "defensive": False,
            "defensive_size_mult": DEFENSIVE_SIZE_MULT,
            "holdout": holdout_status(),
        }

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.state, indent=2, default=str) + "\n",
                       encoding="utf-8")
        os.replace(tmp, self.state_path)

    def records(self) -> list[dict]:
        if not self.records_path.exists():
            return []
        out = []
        for line in self.records_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                out.append(row)
        return out

    def add_records(self, rows: list[dict]) -> None:
        if not rows:
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.records_path, "a", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, default=str) + "\n")

    def audit(self, action: str, details: dict) -> dict:
        event = {"at": _iso(), "action": action, **details}
        self.dir.mkdir(parents=True, exist_ok=True)
        try:
            doc = json.loads(self.audit_json.read_text(encoding="utf-8"))
            if not isinstance(doc, list):
                doc = []
        except Exception:
            doc = []
        doc.append(event)
        self.audit_json.write_text(json.dumps(doc, indent=2, default=str) + "\n",
                                   encoding="utf-8")
        lines = ["# Funded Champion/Challenger Audit", ""]
        for e in doc:
            lines.append(f"## {e.get('at')} · {e.get('action')}")
            for key in ("champion_id", "challenger_id", "prior_champion_id",
                        "reason", "defensive", "defensive_size_mult",
                        "holdout_label", "metrics", "champion_metrics"):
                if key in e:
                    val = e[key]
                    if isinstance(val, dict):
                        val = json.dumps(val, sort_keys=True, default=str)
                    lines.append(f"- **{key}**: {val}")
            lines.append("")
        self.audit_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return event

    def set_champion(self, champion: dict, prior: dict | None = None,
                     action: str = "initial_champion") -> dict:
        self.state["champion"] = copy.deepcopy(champion)
        if prior is not None:
            self.state["prior_champion"] = copy.deepcopy(prior)
        self.state["defensive"] = False
        self.save()
        return self.audit(action, {
            "champion_id": (champion or {}).get("id"),
            "prior_champion_id": (prior or {}).get("id"),
            "metrics": (champion or {}).get("metrics"),
        })

    def update_holdout(self, now=None) -> dict:
        st = holdout_status(now=now)
        self.state["holdout"] = st
        self.save()
        return st

    def score_candidates(self, now=None, min_resolved_paths: int = MIN_RESOLVED_PATHS,
                         min_days: float = MIN_FORWARD_DAYS,
                         promote: bool = True) -> dict:
        """Score Champion and Challengers chronologically; promote if safe."""
        rows = self.records()
        champ = self.state.get("champion") or {"id": "champion", "metrics": {}}
        champ_metrics = candidate_metrics(rows, str(champ.get("id") or "champion"))
        # If no champion records exist but champion stores metrics, keep them.
        if not champ_metrics["funded_accounts"] and champ.get("metrics"):
            champ_metrics = dict(champ["metrics"])
        hstatus = self.update_holdout(now)
        decisions = []
        best = None
        blocked_sample = []
        for cid, spec in (self.state.get("challengers") or {}).items():
            met = candidate_metrics(rows, cid)
            spec["metrics"] = met
            tier = spec.get("tier")
            gate = can_promote(champ_metrics, met, min_resolved_paths, min_days,
                               tier=tier)
            decisions.append({"challenger_id": cid, "promote": gate["promote"],
                              "tier": tier, "gate": gate, "metrics": met})
            if gate.get("tier_sample_status") == "INSUFFICIENT_SAMPLE":
                blocked_sample.append({
                    "challenger_id": cid, "tier": tier,
                    "resolved_paths": met.get("resolved_paths"),
                    "reason": gate["reason"],
                })
            if gate["promote"]:
                key = fs.score_key(met)
                if best is None or key > best[0]:
                    best = (key, cid, met, gate)
        result = {"champion": champ.get("id"), "champion_metrics": champ_metrics,
                  "decisions": decisions, "promoted": None,
                  "holdout": hstatus}
        if blocked_sample:
            tier_key = str(blocked_sample[0].get("tier") or "100k")
            sample_reason = next(
                (b["reason"] for b in blocked_sample if b.get("reason")),
                "$100k tier is INSUFFICIENT_SAMPLE: paper/shadow calibration only")
            ev_block = self.audit("promotion_blocked", {
                "tier": tier_key,
                "sample_status": "INSUFFICIENT_SAMPLE",
                "reason": sample_reason,
                "blocked_challengers": [b["challenger_id"] for b in blocked_sample],
                "resolved_paths": {b["challenger_id"]: b["resolved_paths"]
                                   for b in blocked_sample},
                "holdout_label": hstatus["label"],
            })
            result["blocked_audit"] = ev_block
            result["blocked_sample"] = blocked_sample
            self.save()
        if promote and best is not None:
            _, cid, met, gate = best
            prior = copy.deepcopy(champ)
            new_champ = {
                "id": cid,
                "setting": copy.deepcopy((self.state["challengers"][cid]).get("setting")),
                "spec": copy.deepcopy(self.state["challengers"][cid]),
                "metrics": met,
                "promoted_at": _iso(_parse_ts(now) if now is not None else None),
                "promotion_gate": gate,
            }
            self.state["champion"] = new_champ
            self.state["prior_champion"] = prior
            self.state["defensive"] = False
            self.save()
            ev = self.audit("promote", {
                "champion_id": cid,
                "prior_champion_id": prior.get("id"),
                "reason": gate["reason"],
                "metrics": met,
                "champion_metrics": champ_metrics,
                "holdout_label": hstatus["label"],
                "gate": gate,
            })
            result["promoted"] = cid
            result["audit"] = ev
        return result

    def rollback_check(self, balance: float, principal: float | None = None,
                       high: float | None = None, consecutive_losses: int = 0,
                       floor: float | None = None, now=None,
                       auto: bool = True) -> dict:
        """Auto-rollback the newly promoted Champion on a guardrail breach."""
        champ = self.state.get("champion") or {}
        p = float(principal if principal is not None
                  else (champ.get("principal") or 0.0))
        g = check_guardrails(balance, p, high=high,
                             consecutive_losses=consecutive_losses, floor=floor)
        if not g["rollback"]:
            return {"rolled_back": False, "guardrail": g}
        prior = self.state.get("prior_champion")
        prior_id = (prior or {}).get("id")
        if auto:
            if prior:
                self.state["champion"] = copy.deepcopy(prior)
                self.state["prior_champion"] = None
                self.state["defensive"] = False
            else:
                self.state["defensive"] = True
                self.state["defensive_size_mult"] = DEFENSIVE_SIZE_MULT
            self.save()
            ev = self.audit("rollback", {
                "champion_id": champ.get("id"),
                "prior_champion_id": prior_id,
                "reason": ", ".join(g["reasons"]),
                "defensive": bool(self.state.get("defensive")),
                "defensive_size_mult": (self.state.get("defensive_size_mult")
                                        if self.state.get("defensive") else None),
                "metrics": champ.get("metrics"),
                "guardrail": g,
                "holdout_label": holdout_status(now=now)["label"],
            })
            return {"rolled_back": True, "to": prior_id,
                    "defensive": bool(self.state.get("defensive")),
                    "guardrail": g, "audit": ev}
        return {"rolled_back": False, "guardrail": g, "would_rollback": True}

    def add_challengers(self, specs: list[dict]) -> None:
        for spec in specs:
            cid = spec.get("id")
            if cid:
                cur = self.state.setdefault("challengers", {}).get(cid) or {}
                merged = copy.deepcopy(cur)
                merged.update(copy.deepcopy(spec))
                self.state["challengers"][cid] = merged
        self.save()

    def status(self, now=None) -> dict:
        return {
            "champion": (self.state.get("champion") or {}).get("id"),
            "prior_champion": (self.state.get("prior_champion") or {}).get("id"),
            "defensive": bool(self.state.get("defensive")),
            "challengers": sorted((self.state.get("challengers") or {}).keys()),
            "tier_sample_status": dict(TIER_SAMPLE_STATUS),
            "last_daily_at": self.state.get("last_daily_at"),
            "holdout": holdout_status(now=now),
        }


# ── Holdout file unfreeze ───────────────────────────────────────────────

def unfreeze_holdout(now=None, fresh_path: Path | str | None = None,
                     cfg_path: Path | str | None = None,
                     live_setting: dict | None = None,
                     setting_sha256: str | None = None) -> dict:
    """Retire the failed Dec 15 holdout and unfreeze the fresh Dec 21 one.

    Updates the fresh freeze metadata and the racer_config holdout block.
    Does NOT change active_setting, live_rule_lock, or any live state.
    """
    fp = Path(fresh_path) if fresh_path else FRESH_FREEZE
    cp = Path(cfg_path) if cfg_path else RACER_CONFIG
    st = holdout_status(now=now)
    freeze = {}
    try:
        freeze = json.loads(fp.read_text(encoding="utf-8"))
    except Exception:
        freeze = {}
    freeze["unfrozen_at"] = _iso(_parse_ts(now) if now is not None else None)
    freeze["unfrozen_from"] = "old Dec 15 holdout (days 92-122)"
    freeze["scored"] = False
    freeze["status"] = st["status"]
    freeze["holdout_status"] = st["label"]
    freeze["days_elapsed"] = st["days_elapsed"]
    freeze["days_required"] = st["days_required"]
    freeze["ready"] = st["ready"]
    if live_setting is not None:
        freeze["live_setting"] = copy.deepcopy(live_setting)
    if setting_sha256:
        freeze["live_setting_sha256"] = setting_sha256
        freeze["live_setting_matches"] = (
            freeze.get("setting_sha256") == setting_sha256)
    fp.write_text(json.dumps(freeze, indent=2) + "\n", encoding="utf-8")

    cfg = {}
    try:
        cfg = json.loads(cp.read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    holdout_block = {
        "frozen_at": freeze.get("frozen_at"),
        "holdout_start": freeze.get("holdout_start"),
        "holdout_t0": freeze.get("holdout_t0"),
        "holdout_t0_iso": freeze.get("holdout_t0_iso"),
        "setting_sha256": freeze.get("setting_sha256"),
        "live_setting_sha256": freeze.get("live_setting_sha256"),
        "live_setting_matches": bool(freeze.get("live_setting_matches", False)),
        "days_required": st["days_required"],
        "days_elapsed": st["days_elapsed"],
        "status": st["status"],
        "holdout_status": st["label"],
        "ready": st["ready"],
        "scored": False,
        "failed": False,
        "fresh_holdout_available": True,
        "retune_on_holdout": False,
        "unfrozen_at": freeze.get("unfrozen_at"),
        "note": ("Fresh Dec 21 forward holdout unfrozen; old Dec 15 holdout "
                 "is retired. Scored forward daily for Champion and "
                 "Challengers; do not tune on it."),
    }
    if cfg:
        cfg["holdout"] = holdout_block
        cp.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return {"fresh": freeze, "racer_holdout": holdout_block, "status": st}


# ── Live wiring: champion paycheck observation ──────────────────────────

def live_size_multiplier(state_dir: Path | str | None = None) -> float:
    """Live sizing decision from the tournament rollback state.

    Normal state returns 1.0.  After an auto-rollback with no prior Champion,
    the tournament sets `defensive=true`; the racer multiplies new size by
    `defensive_size_mult` (default 0.50).
    """
    try:
        t = FundedTournament(state_dir)
        if t.state.get("defensive"):
            return max(0.0, min(1.0, float(t.state.get("defensive_size_mult")
                                         or DEFENSIVE_SIZE_MULT)))
    except Exception:
        pass
    return 1.0


def observe_champion_paycheck(payout: dict, state_dir: Path | str | None = None) -> dict:
    """Append a live funded paycheck record (with regime) to the paper loop."""
    t = FundedTournament(state_dir)
    cid = str((t.state.get("champion") or {}).get("id") or "champion")
    rec = dict(payout)
    rec["candidate_id"] = cid
    rec["funded_account_id"] = str(payout.get("contest_id") or "live-funded")
    rec["event"] = "paycheck" if float(payout.get("paycheck_net") or 0.0) > 0 \
        else "funded_win"
    rec["net_paycheck_usd"] = float(payout.get("paycheck_net") or 0.0)
    rec["ts"] = payout.get("settled_at") or _iso()
    t.add_records([rec])
    return rec


def initial_champion(fresh_path: Path | str | None = None) -> dict:
    """Current live Champion taken from the fresh-holdout live setting."""
    fp = Path(fresh_path) if fresh_path else FRESH_FREEZE
    try:
        doc = json.loads(fp.read_text(encoding="utf-8"))
    except Exception:
        doc = {}
    setting = doc.get("live_setting") or doc.get("setting")
    sha = doc.get("live_setting_sha256") or doc.get("setting_sha256")
    cid = f"live_champion_{str(sha)[:8]}" if sha else "live_champion"
    return {
        "id": cid,
        "setting": copy.deepcopy(setting),
        "setting_sha256": sha,
        "source": "sandbox/holdout_fresh_freeze.json live_setting",
        "metrics": {},
        "holdout_start": doc.get("holdout_t0_iso"),
    }


def run_daily(state_dir: Path | str | None = None, now=None,
              min_paths: int = MIN_RESOLVED_PATHS,
              min_days: float = MIN_FORWARD_DAYS,
              init_champion_id: str | None = None) -> dict:
    """One daily loop step: holdout status, score, promote, audit."""
    t = FundedTournament(state_dir)
    champ = t.state.get("champion") or {}
    if not champ or not champ.get("setting"):
        init = initial_champion()
        if init_champion_id:
            init["id"] = init_champion_id
        t.state["champion"] = init
        t.save()
        t.audit("initial_champion", {
            "champion_id": init["id"],
            "reason": "initial Champion from live fresh-holdout setting",
            "metrics": init.get("metrics"),
            "setting_sha256": init.get("setting_sha256"),
            "holdout_label": holdout_status(now=now)["label"],
        })
    # Register/refresh the tier x regime x slice grid, preserving any existing
    # setting/metrics on a Challenger while updating sample-depth flags.
    for spec in challenger_specs():
        cid = spec.get("id")
        cur = (t.state.get("challengers") or {}).get(cid) or {}
        merged = copy.deepcopy(cur)
        merged.update(copy.deepcopy(spec))
        t.state.setdefault("challengers", {})[cid] = merged
    res = t.score_candidates(now=now, min_resolved_paths=min_paths,
                             min_days=min_days, promote=True)
    t.state["last_daily_at"] = _iso(_parse_ts(now) if now is not None else None)
    t.state["last_daily_holdout"] = res["holdout"]["label"]
    t.state["last_daily_promoted"] = res.get("promoted")
    t.state["last_daily_blocked_sample"] = len(res.get("blocked_sample") or [])
    t.save()
    return {"state": t.state, "result": res}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Funded Champion/Challenger paper loop")
    ap.add_argument("--state-dir", default=None)
    ap.add_argument("--daily", action="store_true",
                    help="run one daily score/promotion/audit step")
    ap.add_argument("--status", action="store_true",
                    help="print Champion, defensive state and holdout status")
    ap.add_argument("--unfreeze-holdout", action="store_true",
                    help="unfreeze fresh Dec 21 holdout metadata (no live rule change)")
    ap.add_argument("--now", default=None, help="ISO time for deterministic runs")
    args = ap.parse_args(argv)
    if args.unfreeze_holdout:
        out = unfreeze_holdout(now=args.now)
    elif args.daily:
        out = run_daily(state_dir=args.state_dir, now=args.now)["result"]
    else:
        t = FundedTournament(args.state_dir)
        out = t.status(now=args.now)
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
