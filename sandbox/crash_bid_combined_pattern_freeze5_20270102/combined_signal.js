'use strict';
// One combined support-reversal rule for twin-freeze-5 paper study.
//
// Signals (all filtered to a support level = confirmed 2-bar swing low with
// pivot in the last 240 one-minute bars known at the signal bar, price within
// 0.5% of the level):
//   1 volume reversal = PR #61 volume reversal (15m volume >=2x prior 4 bars,
//     lowest low of last 8 15m bars, hammer or 15m morning star; entry at the
//     first later 15m close above the 9-bar simple moving average)
//   2 sweep = PR #61 sweep bar (two confirmed swing lows within 0.2% and <=60
//     bars apart, bar sweeps both lows and closes above the higher low);
//     entry at the sweep bar close
//   3 engulfing = PR #61 bullish engulfing (red bar at support, next green bar
//     covers the red body); entry at the green bar close
//   4 morning star = PR #61 morning star (red >=0.5%, small body <=25%, green
//     close above red midpoint); entry at the third bar close
// Stop = pattern low * 0.997 (runner caps at 2% below fill).
// One position per coin; same coin minute keeps the highest priority signal
// (volume reversal > sweep > engulfing > morning star).
//
// Also writes a second stream with the resistance-rejection veto applied:
// a rally to resistance (bar low below a confirmed 2-bar swing high with pivot
// in the last 240 bars, bar high within 0.5% of the level) with upper wick >=
// 2x body (body > 0) blocks buys at that resistance for 30 minutes (entry bars
// t..t+30 inclusive) while the entry is within 0.5% of that resistance and the
// close is not above it. Support entries and closes above resistance are allowed.
//
// Binary record (48 bytes): int32 path, int32 coin, int32 entry_j, int32 priority,
// float64 entry_px, float64 target_px (NaN), float64 stop_px, float64 pattern_low.
const fs = require('fs');
const path = require('path');

const STOP_BUF = 0.003;
const SUPPORT_TOL = 0.005;
const RESIST_WINDOW = 30;

function valid(c, i) { return c[i] > 0; }

function swingArrays(o, h, l, c) {
  const n = c.length;
  const slT = [], slP = [], slL = [];
  const shT = [], shP = [], shH = [];
  for (let t = 4; t < n; t++) {
    if (!valid(c, t)) continue;
    const p = t - 2;
    if (!(valid(c, p) && valid(c, p - 2) && valid(c, p - 1) && valid(c, p + 1) && valid(c, p + 2))) continue;
    const lp = l[p], hp = h[p];
    if (lp > 0 && lp < l[p - 2] && lp < l[p - 1] && lp < l[p + 1] && lp < l[p + 2]) {
      slT.push(t); slP.push(p); slL.push(lp);
    }
    if (hp > 0 && hp > h[p - 2] && hp > h[p - 1] && hp > h[p + 1] && hp > h[p + 2]) {
      shT.push(t); shP.push(p); shH.push(hp);
    }
  }
  return { slT, slP, slL, shT, shP, shH };
}

function upperBound(arr, x) {
  let lo = 0, hi = arr.length;
  while (lo < hi) { const m = (lo + hi) >> 1; if (arr[m] <= x) lo = m + 1; else hi = m; }
  return lo;
}

function nearSwingLow(lv, t, sw) {
  const { slT, slP, slL } = sw;
  let si = upperBound(slT, t) - 1;
  for (; si >= 0 && slP[si] >= t - 240; si--) {
    const x = slL[si];
    if (x > 0 && Math.abs(lv - x) / x <= SUPPORT_TOL) return true;
  }
  return false;
}

function detectSweep(o, h, l, c, sw, n) {
  const out = [];
  const { slT, slP, slL } = sw;
  let addPtr = 0;
  const rp = [], rl = [];
  let head = 0;
  for (let S = 4; S < n; S++) {
    while (addPtr < slT.length && slT[addPtr] <= S) {
      if (slP[addPtr] >= S - 64) { rp.push(slP[addPtr]); rl.push(slL[addPtr]); }
      addPtr++;
    }
    while (head < rp.length && rp[head] < S - 64) head++;
    if (!valid(c, S)) continue;
    const lS = l[S], cS = c[S];
    if (!(lS > 0 && cS > 0)) continue;
    let found = false;
    for (let a = head; a < rp.length && !found; a++) {
      for (let b = a + 1; b < rp.length; b++) {
        if (Math.abs(rp[b] - rp[a]) > 60) continue;
        const l1 = rl[a], l2 = rl[b];
        const lo = Math.min(l1, l2), hi = Math.max(l1, l2);
        if (Math.abs(l1 - l2) / lo > 0.002) continue;
        if (lS < lo && cS > hi) { found = true; break; }
      }
    }
    if (!found) continue;
    if (!nearSwingLow(lS, S, sw)) continue;
    const stopPx = lS * (1.0 - STOP_BUF);
    if (!(stopPx > 0 && stopPx < cS)) continue;
    out.push([S, cS, stopPx, lS, 2]);
  }
  return out;
}

function detectMorningStar(o, h, l, c, sw, n) {
  const out = [];
  for (let i = 0; i + 2 < n; i++) {
    if (!(valid(c, i) && valid(c, i + 1) && valid(c, i + 2))) continue;
    const oR = o[i], cR = c[i];
    if (!(cR < oR)) continue;
    const redBody = oR - cR;
    if (!(cR > 0 && redBody >= 0.005 * cR)) continue;
    const midBody = Math.abs(c[i + 1] - o[i + 1]);
    if (!(midBody <= 0.25 * redBody)) continue;
    const j = i + 2;
    if (!(c[j] > o[j] && c[j] > 0.5 * (oR + cR))) continue;
    const patLow = Math.min(l[i], l[i + 1], l[j]);
    if (!(patLow > 0)) continue;
    if (!nearSwingLow(patLow, j, sw)) continue;
    const stopPx = patLow * (1.0 - STOP_BUF);
    if (!(stopPx > 0 && stopPx < c[j])) continue;
    out.push([j, c[j], stopPx, patLow, 4]);
  }
  return out;
}

function detectEngulfing(o, h, l, c, sw, n) {
  const out = [];
  const { slT, slP, slL } = sw;
  for (let t = 0; t + 1 < n; t++) {
    if (!(valid(c, t) && valid(c, t + 1))) continue;
    if (!(c[t] < o[t])) continue;
    const lRed = l[t];
    if (!(lRed > 0)) continue;
    let si = upperBound(slT, t) - 1;
    let near = false;
    for (; si >= 0 && slP[si] >= t - 240; si--) {
      const lv = slL[si];
      if (lv > 0 && Math.abs(lRed - lv) / lv <= SUPPORT_TOL) { near = true; break; }
    }
    if (!near) continue;
    const g = t + 1;
    if (!(c[g] > o[g])) continue;
    if (!(o[g] <= c[t] + 1e-12 * Math.max(1, c[t]))) continue;
    if (!(c[g] > o[t] + 1e-12 * Math.max(1, o[t]))) continue;
    const bodyR = o[t] - c[t], bodyG = c[g] - o[g];
    if (!(bodyG > bodyR)) continue;
    const patLow = Math.min(l[t], l[g]);
    if (!(patLow > 0)) continue;
    const stopPx = patLow * (1.0 - STOP_BUF);
    if (!(stopPx > 0 && stopPx < c[g])) continue;
    out.push([g, c[g], stopPx, patLow, 3]);
  }
  return out;
}

function detectVolume(o, h, l, c, vol, sw, n) {
  const out = [];
  const m = Math.floor(n / 15);
  if (m < 10) return out;
  const bo = new Float64Array(m), bh = new Float64Array(m), bl = new Float64Array(m),
        bc = new Float64Array(m), bv = new Float64Array(m);
  const bvalid = new Uint8Array(m);
  for (let k = 0; k < m; k++) {
    let ok = true;
    let oo = 0, hh = 0, ll = Infinity, cc = 0, vv = 0;
    for (let q = 0; q < 15; q++) {
      const i = k * 15 + q;
      if (!valid(c, i)) { ok = false; break; }
      const oi = o[i], hi = h[i], li = l[i], ci = c[i];
      if (q === 0) oo = oi;
      if (hi > hh) hh = hi;
      if (li < ll) ll = li;
      cc = ci;
      vv += vol[i];
    }
    if (ok) {
      bo[k] = oo; bh[k] = hh; bl[k] = ll; bc[k] = cc; bv[k] = vv; bvalid[k] = 1;
    }
  }
  for (let k = 0; k < m; k++) {
    if (!bvalid[k] || k < 7) continue;
    let okPrev = true;
    let vsum = 0;
    for (let q = 1; q <= 4; q++) {
      if (!bvalid[k - q]) { okPrev = false; break; }
      vsum += bv[k - q];
    }
    if (!okPrev) continue;
    const vavg = vsum / 4.0;
    if (!(vavg > 0 && bv[k] >= 2.0 * vavg)) continue;
    let isLow = true;
    for (let q = 1; q <= 7; q++) {
      if (!bvalid[k - q] || bl[k] > bl[k - q] + 1e-12 * Math.max(1, Math.abs(bl[k]))) { isLow = false; break; }
    }
    if (!isLow) continue;
    const body = Math.abs(bc[k] - bo[k]);
    const lowerWick = Math.min(bo[k], bc[k]) - bl[k];
    const hammer = body > 0 && lowerWick >= 2.0 * body;
    let mstar = false;
    if (k >= 2 && bvalid[k - 2] && bvalid[k - 1]) {
      const i2 = k - 2;
      const oR = bo[i2], cR = bc[i2];
      if (cR < oR && cR > 0) {
        const redBody = oR - cR;
        const midBody = Math.abs(bc[k - 1] - bo[k - 1]);
        if (redBody >= 0.005 * cR && midBody <= 0.25 * redBody &&
            bc[k] > bo[k] && bc[k] > 0.5 * (oR + cR)) {
          mstar = true;
        }
      }
    }
    if (!(hammer || mstar)) continue;
    const patLow = bl[k];
    if (!(patLow > 0)) continue;
    const stopPx = patLow * (1.0 - STOP_BUF);
    if (!(stopPx > 0)) continue;
    if (!nearSwingLow(patLow, k * 15 + 14, sw)) continue;
    const end = Math.min(m - 1, k + 32);
    for (let j = k + 1; j <= end; j++) {
      if (!bvalid[j] || j < 8) continue;
      let csum = 0;
      let ok = true;
      for (let q = 0; q < 9; q++) {
        if (!bvalid[j - q]) { ok = false; break; }
        csum += bc[j - q];
      }
      if (!ok) continue;
      const ma9 = csum / 9.0;
      if (bc[j] > ma9 + 1e-12 * Math.max(1, Math.abs(ma9))) {
        const entryPx = bc[j];
        const entryJ = j * 15 + 14;
        if (stopPx < entryPx && entryJ < n) out.push([entryJ, entryPx, stopPx, patLow, 1]);
        break;
      }
    }
  }
  return out;
}

function resistanceRejections(o, h, l, c, sw, n) {
  const { shT, shP, shH } = sw;
  const rt = [], rr = [];
  for (let t = 4; t < n; t++) {
    if (!valid(c, t)) continue;
    const body = Math.abs(c[t] - o[t]);
    if (!(body > 0)) continue;
    const up = h[t] - Math.max(o[t], c[t]);
    if (!(up >= 2.0 * body)) continue;
    let si = upperBound(shT, t) - 1;
    let best = -1, bestd = Infinity;
    for (; si >= 0 && shP[si] >= t - 240; si--) {
      const R = shH[si];
      if (!(R > 0)) continue;
      const d = Math.abs(h[t] - R) / R;
      if (d <= SUPPORT_TOL && d < bestd) { bestd = d; best = R; }
    }
    if (best < 0) continue;
    if (!(l[t] < best)) continue;
    rt.push(t); rr.push(best);
  }
  return { rt, rr };
}

function resistBlocked(j, entryPx, closeJ, rej) {
  const { rt, rr } = rej;
  let idx = upperBound(rt, j) - 1;
  for (; idx >= 0 && rt[idx] >= j - RESIST_WINDOW; idx--) {
    const R = rr[idx];
    if (Math.abs(entryPx - R) / R <= SUPPORT_TOL &&
        closeJ <= R + 1e-12 * Math.max(1, R)) return true;
  }
  return false;
}

function main() {
  const args = process.argv.slice(2);
  if (args.length < 6) {
    console.error('usage: combined_signal.js <tape_dir> <maps_dir> <out_bin> <out_resist_bin> <paths_csv> <tag>');
    process.exit(2);
  }
  const tapeDir = args[0], mapsDir = args[1], outBin = args[2], outResist = args[3];
  const paths = args[4].split(',').map(x => parseInt(x, 10));
  const tag = args[5] || '0';
  const N0 = parseInt(fs.readFileSync(path.join(tapeDir, 'N0.txt'), 'utf8'), 10);
  const ncoin = parseInt(fs.readFileSync(path.join(tapeDir, 'ncoin.txt'), 'utf8'), 10);
  const Oall = new Float64Array(fs.readFileSync(path.join(tapeDir, 'O.bin')).buffer);
  const Hall = new Float64Array(fs.readFileSync(path.join(tapeDir, 'H.bin')).buffer);
  const Lall = new Float64Array(fs.readFileSync(path.join(tapeDir, 'L.bin')).buffer);
  const Call = new Float64Array(fs.readFileSync(path.join(tapeDir, 'C.bin')).buffer);
  const Vall = new Float64Array(fs.readFileSync(path.join(tapeDir, 'V.bin')).buffer);
  const fdA = fs.openSync(outBin, 'w');
  const fdB = fs.openSync(outResist, 'w');
  const REC = 48;
  const CAP_REC = 65536;
  const bufA = Buffer.allocUnsafe(REC * CAP_REC);
  const bufB = Buffer.allocUnsafe(REC * CAP_REC);
  let offA = 0, offB = 0;
  function writeRec(buf, off, p, ci, e, pr) {
    buf.writeInt32LE(p, off); buf.writeInt32LE(ci, off + 4);
    buf.writeInt32LE(e[0], off + 8); buf.writeInt32LE(pr, off + 12);
    buf.writeDoubleLE(e[1], off + 16); buf.writeDoubleLE(NaN, off + 24);
    buf.writeDoubleLE(e[2], off + 32); buf.writeDoubleLE(e[3], off + 40);
    return off + REC;
  }
  function emit(fd, buf, off, p, ci, e, pr) {
    off = writeRec(buf, off, p, ci, e, pr);
    if (off === buf.length) { fs.writeSync(fd, buf, 0, off); off = 0; }
    return off;
  }
  const t0 = Date.now();
  let totalEv = 0, totalRes = 0;
  for (const pid of paths) {
    let map = null, allowed = N0;
    if (pid >= 0) {
      const mb = fs.readFileSync(path.join(mapsDir, `map_${pid}.bin`));
      map = new Int32Array(mb.buffer, mb.byteOffset, mb.byteLength / 4);
      allowed = map.length;
    }
    for (let ci = 0; ci < ncoin; ci++) {
      const base = ci * N0;
      let o, h, l, c, v;
      if (pid < 0) {
        o = Oall.subarray(base, base + N0); h = Hall.subarray(base, base + N0);
        l = Lall.subarray(base, base + N0); c = Call.subarray(base, base + N0);
        v = new Float64Array(N0);
        for (let i = 0; i < N0; i++) v[i] = Call[base + i] * Vall[base + i];
      } else {
        o = new Float64Array(allowed); h = new Float64Array(allowed);
        l = new Float64Array(allowed); c = new Float64Array(allowed);
        v = new Float64Array(allowed);
        for (let i = 0; i < allowed; i++) {
          const g = base + map[i];
          o[i] = Oall[g]; h[i] = Hall[g]; l[i] = Lall[g]; c[i] = Call[g];
          v[i] = Vall[g] * Call[g];
        }
      }
      const n = allowed;
      const sw = swingArrays(o, h, l, c);
      let evs = [];
      evs = evs.concat(detectVolume(o, h, l, c, v, sw, n));
      evs = evs.concat(detectSweep(o, h, l, c, sw, n));
      evs = evs.concat(detectEngulfing(o, h, l, c, sw, n));
      evs = evs.concat(detectMorningStar(o, h, l, c, sw, n));
      evs.sort((a, b) => (a[0] - b[0]) || (a[4] - b[4]));
      const ded = [];
      for (let i = 0; i < evs.length; i++) {
        if (i === 0 || evs[i][0] !== evs[i - 1][0]) ded.push(evs[i]);
      }
      const rej = resistanceRejections(o, h, l, c, sw, n);
      let nres = 0;
      for (const e of ded) {
        const j = e[0];
        const closeJ = (j >= 0 && j < n) ? c[j] : e[1];
        offA = emit(fdA, bufA, offA, pid, ci, e, e[4]);
        if (!resistBlocked(j, e[1], closeJ, rej)) {
          offB = emit(fdB, bufB, offB, pid, ci, e, e[4]);
          nres++;
        }
      }
      totalEv += ded.length;
      totalRes += nres;
      process.stderr.write(`[${tag}] path ${pid} coin ${ci} events ${ded.length} resist_ok ${nres} rej ${rej.rt.length} elapsed ${((Date.now() - t0) / 1000).toFixed(1)}\n`);
    }
  }
  if (offA > 0) fs.writeSync(fdA, bufA, 0, offA);
  if (offB > 0) fs.writeSync(fdB, bufB, 0, offB);
  fs.closeSync(fdA); fs.closeSync(fdB);
  process.stderr.write(`[${tag}] DONE events ${totalEv} resist_ok ${totalRes} elapsed ${((Date.now() - t0) / 1000).toFixed(1)}\n`);
}

if (require.main === module) main();
module.exports = { swingArrays, detectSweep, detectMorningStar, detectEngulfing, detectVolume,
                   resistanceRejections, resistBlocked, nearSwingLow };
