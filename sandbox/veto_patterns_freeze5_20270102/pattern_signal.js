'use strict';
// Pattern detectors for twin-freeze-5 paper study.  Fast Node scanner reading
// exported tape binaries; writes fixed 48-byte event records:
//   int32 path, int32 coin, int32 entry_j, int32 reserved,
//   float64 entry_px, float64 target_px, float64 stop_px, float64 block_lo
const fs = require('fs');
const path = require('path');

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

const STOP_BUF = 0.003;
const SW = 480; // setup wait cap in bars

function detectSweep(o, h, l, c, sw, limit) {
  const out = [];
  const n = Math.min(c.length, limit);
  const { slT, slP, slL, shT, shP, shH } = sw;
  // recent swing lows with confirmed time <= S and pivot within 64 bars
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
    // Quick reject: sweep must close above some recent low and trade below it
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
    // Last confirmed 2-bar swing high before S, within 240 bars.
    const si = upperBound(shT, S) - 1;
    if (si < 0) continue;
    if (S - shP[si] > 240) continue;
    const SH = shH[si];
    if (!(SH > 0)) continue;
    const sweepLow = lS;
    // Breakout: first later close above SH, max 480 bars; abort if sweep low breaks.
    let T = -1;
    const tEnd = Math.min(n - 1, S + SW);
    for (let t = S + 1; t <= tEnd; t++) {
      if (!valid(c, t)) continue;
      if (l[t] <= sweepLow) break;
      if (c[t] > SH + 1e-12 * Math.max(1, SH)) { T = t; break; }
    }
    if (T < 0) continue;
    let pushHigh = 0;
    for (let q = S; q <= T; q++) if (h[q] > pushHigh) pushHigh = h[q];
    // Pullback to SH: first later bar whose low touches SH.
    const pEnd = Math.min(n - 1, T + SW);
    for (let B = T + 1; B <= pEnd; B++) {
      if (!valid(c, B)) continue;
      if (l[B] <= sweepLow) break;
      if (l[B] <= SH + 1e-12 * Math.max(1, SH)) {
        const entryPx = Math.min(o[B], SH);
        const stopPx = sweepLow * (1.0 - STOP_BUF);
        if (entryPx > 0 && stopPx > 0 && stopPx < entryPx && B < limit) {
          const target = (pushHigh > entryPx + 1e-12) ? pushHigh : NaN;
          out.push([B, entryPx, target, stopPx, sweepLow]);
        }
        break;
      }
      if (h[B] > pushHigh) pushHigh = h[B];
    }
  }
  return out;
}

function detectMorningStar(o, h, l, c, sw, limit) {
  const out = [];
  const n = Math.min(c.length, limit);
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
    const pullbackHigh = h[i + 1];
    const stopPx = patLow * (1.0 - STOP_BUF);
    if (!(patLow > 0 && stopPx > 0)) continue;
    if (c[j] > pullbackHigh + 1e-12 * Math.max(1, pullbackHigh)) {
      const entryPx = c[j];
      if (stopPx < entryPx && j < limit) out.push([j, entryPx, NaN, stopPx, patLow]);
      continue;
    }
    const end = Math.min(n - 1, j + SW);
    for (let k = j + 1; k <= end; k++) {
      if (!valid(c, k)) continue;
      if (l[k] <= patLow) break;
      if (c[k] > o[k] && c[k] > pullbackHigh + 1e-12 * Math.max(1, pullbackHigh)) {
        const entryPx = c[k];
        if (stopPx < entryPx && k < limit) out.push([k, entryPx, NaN, stopPx, patLow]);
        break;
      }
    }
  }
  return out;
}

function detectEngulfing(o, h, l, c, sw, limit) {
  const out = [];
  const n = Math.min(c.length, limit);
  const { slT, slP, slL, shT, shP, shH } = sw;
  for (let t = 0; t + 1 < n; t++) {
    if (!(valid(c, t) && valid(c, t + 1))) continue;
    if (!(c[t] < o[t])) continue;
    // near a confirmed 2-bar swing low from the last 240 bars
    let si = upperBound(slT, t) - 1;
    let near = false;
    const lRed = l[t];
    if (!(lRed > 0)) continue;
    for (; si >= 0 && slP[si] >= t - 240; si--) {
      const lv = slL[si];
      if (lv > 0 && Math.abs(lRed - lv) / lv <= 0.005) { near = true; break; }
    }
    if (!near) continue;
    const g = t + 1;
    if (!(c[g] > o[g])) continue;
    if (!(o[g] <= c[t] + 1e-12 * Math.max(1, c[t]))) continue;
    if (!(c[g] > o[t] + 1e-12 * Math.max(1, o[t]))) continue;
    const bodyR = o[t] - c[t], bodyG = c[g] - o[g];
    if (!(bodyG > bodyR)) continue;
    const patLow = Math.min(l[t], l[g]);
    const stopPx = patLow * (1.0 - STOP_BUF);
    const entryPx = c[g];
    if (!(patLow > 0 && stopPx > 0 && stopPx < entryPx && g < limit)) continue;
    const hi = upperBound(shT, g) - 1;
    let target = NaN;
    if (hi >= 0 && g - shP[hi] <= 240 && shH[hi] > 0) target = shH[hi];
    out.push([g, entryPx, target, stopPx, patLow]);
  }
  return out;
}

function detectVolume(o, h, l, c, vol, limit) {
  const out = [];
  const n = c.length;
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
  // rolling sums for MA9 and volume prior4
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
    // low must be the lowest of the last 8 15m bars (including this one)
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
    const stopPx = patLow * (1.0 - STOP_BUF);
    if (!(patLow > 0 && stopPx > 0)) continue;
    const end = Math.min(m - 1, k + 32); // 480 minutes = 32 x 15m bars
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
        if (stopPx < entryPx && entryJ < limit) out.push([entryJ, entryPx, NaN, stopPx, patLow]);
        break;
      }
    }
  }
  return out;
}

function main() {
  const args = process.argv.slice(2);
  if (args.length < 5) {
    console.error('usage: pattern_signal.js <tape_dir> <maps_dir> <out_bin> <patterns_csv> <paths_csv>');
    process.exit(2);
  }
  const tapeDir = args[0], mapsDir = args[1], outBin = args[2];
  const pats = args[3].split(',').filter(x => x.length);
  const paths = args[4].split(',').map(x => parseInt(x, 10));
  const N0 = parseInt(fs.readFileSync(path.join(tapeDir, 'N0.txt'), 'utf8'), 10);
  const ncoin = parseInt(fs.readFileSync(path.join(tapeDir, 'ncoin.txt'), 'utf8'), 10);
  const Oall = new Float64Array(fs.readFileSync(path.join(tapeDir, 'O.bin')).buffer);
  const Hall = new Float64Array(fs.readFileSync(path.join(tapeDir, 'H.bin')).buffer);
  const Lall = new Float64Array(fs.readFileSync(path.join(tapeDir, 'L.bin')).buffer);
  const Call = new Float64Array(fs.readFileSync(path.join(tapeDir, 'C.bin')).buffer);
  const Vall = new Float64Array(fs.readFileSync(path.join(tapeDir, 'V.bin')).buffer);
  const fd = fs.openSync(outBin, 'w');
  const REC = 48;
  const buf = Buffer.allocUnsafe(REC * 65536);
  let off = 0;
  function writeRec(p, ci, e, patId) {
    buf.writeInt32LE(p, off); buf.writeInt32LE(ci, off + 4);
    buf.writeInt32LE(e[0], off + 8); buf.writeInt32LE(patId, off + 12);
    buf.writeDoubleLE(e[1], off + 16); buf.writeDoubleLE(e[2], off + 24);
    buf.writeDoubleLE(e[3], off + 32); buf.writeDoubleLE(e[4], off + 40);
    off += REC;
    if (off === buf.length) { fs.writeSync(fd, buf, 0, off); off = 0; }
  }
  const t0 = Date.now();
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
        v = Vall.subarray(base, base + N0);
      } else {
        o = new Float64Array(allowed); h = new Float64Array(allowed);
        l = new Float64Array(allowed); c = new Float64Array(allowed);
        v = new Float64Array(allowed);
        for (let i = 0; i < allowed; i++) {
          const g = base + map[i];
          o[i] = Oall[g]; h[i] = Hall[g]; l[i] = Lall[g]; c[i] = Call[g];
          v[i] = Vall[g] * Call[g]; // fallback tape USD turnover
        }
      }
      let vol = v;
      if (pid < 0) {
        vol = new Float64Array(N0);
        for (let i = 0; i < N0; i++) vol[i] = Call[base + i] * Vall[base + i];
      }
      const sw = swingArrays(o, h, l, c);
      for (const pat of pats) {
        let evs;
        if (pat === 'sweep') evs = detectSweep(o, h, l, c, sw, allowed);
        else if (pat === 'morning_star') evs = detectMorningStar(o, h, l, c, sw, allowed);
        else if (pat === 'engulfing') evs = detectEngulfing(o, h, l, c, sw, allowed);
        else if (pat === 'volume') evs = detectVolume(o, h, l, c, vol, allowed);
        else throw new Error('unknown pattern ' + pat);
        const patId = pats.indexOf(pat) + 1;
        for (let k = 0; k < evs.length; k++) writeRec(pid, ci, evs[k], patId);
        process.stderr.write(`path ${pid} coin ${ci} ${pat} events ${evs.length} elapsed ${((Date.now()-t0)/1000).toFixed(1)}\n`);
      }
    }
  }
  if (off > 0) fs.writeSync(fd, buf, 0, off);
  fs.closeSync(fd);
}

if (require.main === module) main();
module.exports = { swingArrays, detectSweep, detectMorningStar, detectEngulfing, detectVolume };
