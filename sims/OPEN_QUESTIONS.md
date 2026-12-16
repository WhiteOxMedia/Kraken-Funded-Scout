# Open rule questions for Anthony

Date: 2026-12-16

Status: **open — Anthony decides.** No live setting or rule was changed. Buys stay paused and no live trades were placed. These questions are recorded here so they are not lost.

1. **Goal versus steps: should the goal stay +0.8% (full exit) or move to +1%?**
   - Current behaviour after the audit fix: stop-loss first, then goal full exit at +0.8%, then hold-limit full exit, then profit steps; if goal and profit steps hit the same bar, only the goal close is sent.
   - Question: keep the goal at **+0.8%** (100% exit) or move it to **+1%**? If it moves to +1%, what happens to the ladder step levels (do they stay at +1% steps or shift)?

2. **`push_usd`: should it be 0.1 or 0.2, and what amount should each tier use?**
   - Question: choose **0.1** or **0.2** for `push_usd`, and give the value for each tier (partial-1, ladder-1, ladder-2, ladder-3, goal).

3. **Scout pushes: should the bot follow Scout pushes or stay independent?**
   - Question: should the bot copy/follow Scout pushes, or stay independent of them?

4. **Weekly candidate: approve or reject the blocked promotion?**
   - The 2026-12-16 weekly run proposed a `thrust` candidate: params `mins=58`, `mv=0.012`, `push_usd=1.25`, `goal=8%`, `stop=3.6%`, `trail=none`, `hold=4320m`, `partial=half1`, `ladder=2step`, `risk_mode=percent`, `risk_value=1%`, `gate=none`, `floor_lock=none`.
   - The live write was refused by the unseen gate and the live rule lock (`unseen_gate_blocked_write`); `active_setting` stayed unchanged and the live lock stayed `true`.
   - Question: should Anthony **approve** this candidate for a live trial, **reject** it, or ask for a different test first?
