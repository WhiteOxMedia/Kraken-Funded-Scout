'use strict';
// Fast Node implementation of veto_signal.py. Reads binary tape arrays and
// path maps, writes int32 records [path, coin, start, end] to an output file.
const fs = require('fs');
const path = require('path');

function tol(v) { return 1e-12 * Math.max(1.0, Math.abs(v)); }

function vetoIntervals(o, h, l, c) {
  const n = c.length;
  const out = [];
  let prevLL = null;
  let lastHL = null;
  let lastHLP = -1000000000;
  let lastSH = null;
  let pending = false;
  let breakBar = -1;
  let veto = false;
  let vetoStart = -1;
  let confirmBar = -1;
  let vetoPrevLow = null;
  let vetoNewHL = false;
  let vetoNewHLLevel = null;
  let vetoNewHLP = -1000000000;
  for (let t = 4; t < n; t++) {
    const ct = c[t];
    if (!(ct > 0) || (o[t] <= 0 && h[t] <= 0 && l[t] <= 0 && !(ct > 0))) continue;
    // treat missing bar (all <=0) as invalid
    if (o[t] <= 0 && h[t] <= 0 && l[t] <= 0 && c[t] <= 0) continue;
    const p = t - 2;
    let slP = -1, slL = 0, shP = -1, shL = 0;
    if (p >= 2 && c[p] > 0 && c[p - 2] > 0 && c[p - 1] > 0 && c[p + 1] > 0 && c[p + 2] > 0) {
      const lp = l[p], hp = h[p];
      if (lp > 0 && lp < l[p - 2] && lp < l[p - 1] && lp < l[p + 1] && lp < l[p + 2]) {
        slP = p; slL = lp;
      }
      if (hp > 0 && hp > h[p - 2] && hp > h[p - 1] && hp > h[p + 1] && hp > h[p + 2]) {
        shP = p; shL = hp;
      }
    }
    if (shP >= 0) lastSH = shL;
    if (veto) {
      if (slP > confirmBar) {
        if (vetoPrevLow !== null && slL > vetoPrevLow + tol(vetoPrevLow)) {
          vetoNewHL = true;
          vetoNewHLLevel = slL;
          vetoNewHLP = slP;
        }
        vetoPrevLow = slL;
      }
      if (vetoNewHL && lastSH !== null && ct > lastSH + tol(lastSH)) {
        out.push([vetoStart, t + 1]);
        veto = false;
        pending = false;
        breakBar = -1;
        lastHL = vetoNewHLLevel;
        lastHLP = vetoNewHLP;
        prevLL = vetoPrevLow;
        vetoNewHL = false;
      }
    } else {
      if (slP >= 0) {
        if (prevLL !== null && slL > prevLL + tol(prevLL)) {
          lastHL = slL;
          lastHLP = slP;
        }
        prevLL = slL;
      }
      if (lastHL !== null && t - lastHLP > 240) {
        lastHL = null;
        pending = false;
      }
      if (pending) {
        if (lastHL !== null && ct > lastHL + tol(lastHL)) {
          pending = false;
        } else if (t > breakBar && ct < o[t]) {
          veto = true;
          vetoStart = t + 1;
          confirmBar = t;
          vetoPrevLow = lastHL;
          vetoNewHL = false;
          vetoNewHLLevel = null;
          vetoNewHLP = -1000000000;
        }
      }
      if (!veto && !pending && lastHL !== null && ct < lastHL - tol(lastHL)) {
        pending = true;
        breakBar = t;
      }
    }
  }
  if (veto && vetoStart < n) out.push([vetoStart, n]);
  return out;
}

function main() {
  const args = process.argv.slice(2);
  if (args.length < 4) {
    console.error('usage: veto_signal.js <tape_dir> <maps_dir> <out_bin> <paths_csv>');
    process.exit(2);
  }
  const tapeDir = args[0], mapsDir = args[1], outBin = args[2];
  const paths = args[3].split(',').map(x => parseInt(x, 10));
  const N0 = parseInt(fs.readFileSync(path.join(tapeDir, 'N0.txt'), 'utf8'), 10);
  const ncoin = parseInt(fs.readFileSync(path.join(tapeDir, 'ncoin.txt'), 'utf8'), 10);
  const Oall = new Float64Array(fs.readFileSync(path.join(tapeDir, 'O.bin')).buffer);
  const Hall = new Float64Array(fs.readFileSync(path.join(tapeDir, 'H.bin')).buffer);
  const Lall = new Float64Array(fs.readFileSync(path.join(tapeDir, 'L.bin')).buffer);
  const Call = new Float64Array(fs.readFileSync(path.join(tapeDir, 'C.bin')).buffer);
  const fd = fs.openSync(outBin, 'w');
  const buf = Buffer.allocUnsafe(16 * 65536);
  let off = 0;
  function writeRec(p, ci, a, b) {
    buf.writeInt32LE(p, off); buf.writeInt32LE(ci, off + 4);
    buf.writeInt32LE(a, off + 8); buf.writeInt32LE(b, off + 12);
    off += 16;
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
      let o, h, l, c;
      if (pid < 0) {
        const base = ci * N0;
        o = Oall.subarray(base, base + N0);
        h = Hall.subarray(base, base + N0);
        l = Lall.subarray(base, base + N0);
        c = Call.subarray(base, base + N0);
      } else {
        o = new Float64Array(allowed); h = new Float64Array(allowed);
        l = new Float64Array(allowed); c = new Float64Array(allowed);
        const base = ci * N0;
        for (let i = 0; i < allowed; i++) {
          const g = base + map[i];
          o[i] = Oall[g]; h[i] = Hall[g]; l[i] = Lall[g]; c[i] = Call[g];
        }
      }
      const iv = vetoIntervals(o, h, l, c);
      for (let k = 0; k < iv.length; k++) writeRec(pid, ci, iv[k][0], iv[k][1]);
      process.stderr.write(`path ${pid} coin ${ci} intervals ${iv.length} elapsed ${((Date.now()-t0)/1000).toFixed(1)}\n`);
    }
  }
  if (off > 0) fs.writeSync(fd, buf, 0, off);
  fs.closeSync(fd);
}

if (require.main === module) main();
module.exports = { vetoIntervals };
