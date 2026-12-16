// Stage flag-face lighting derived from the full set of Qure originals.
// Dependencies: Node.js 18+, Git and ImageMagick (convert).
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');

const root = path.resolve(__dirname, '..');
const area = 'IconSet/Qure-Color-Area-Extended';
const profilePath = area + '/Qure-Flag-Profile.json';
const output = area + '/Flags/QureStyle/QureCommonLight';
const local = p => path.join(root, p);
const json = p => JSON.parse(fs.readFileSync(local(p), 'utf8'));
const raw = p => execFileSync('convert', [local(p), '-depth', '8', 'rgba:-']);

function pinnedArtwork(url) {
  const {hostname, protocol, pathname, search, hash} = new URL(url);
  const [, owner, repo, pin, ...segments] = decodeURIComponent(pathname).split('/');
  if (hostname !== 'raw.githubusercontent.com' || protocol !== 'https:' || search || hash ||
      owner !== 'CGC0526' || repo !== 'CGC-Icons' || !/^[a-f0-9]{40}$/.test(pin) ||
      !segments.join('/').startsWith(area + '/Flags/') ||
      segments.some(s => !s || s === '.' || s === '..')) {
    throw Error('Expected a fixed repository flag URL');
  }
  return execFileSync('git', ['show', pin + ':' + segments.join('/')], {cwd: root});
}

function rawPinned(url) {
  return execFileSync('convert', ['png:-', '-depth', '8', 'rgba:-'], {
    input: pinnedArtwork(url)
  });
}

function spans(pixels, width, height, threshold = 128) {
  let left = width, right = -1, top = height, bottom = -1;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      if (pixels[(y * width + x) * 4 + 3] >= threshold) {
        left = Math.min(left, x);
        right = Math.max(right, x);
        top = Math.min(top, y);
        bottom = y;
      }
    }
  }
  if (bottom <= top) throw Error('No measurable flag face');
  return {l: left, r: right, t: top, b: bottom};
}

function reference() {
  const {version, samples, lighting} = json(profilePath);
  if (version !== 1 || !samples?.length || !lighting?.positions?.length) {
    throw Error('Missing all-originals lighting profile');
  }
  return lighting;
}

function interpolate(heights, values, height) {
  if (height <= heights[0]) return values[0];
  const bound = heights.findIndex(v => v >= height);
  if (bound < 0) return values.at(-1);
  const fraction = (height - heights[bound - 1]) / (heights[bound] - heights[bound - 1]);
  return values[bound - 1] * (1 - fraction) + values[bound] * fraction;
}

function filtered(pixels, lighting) {
  const side = 288;
  if (pixels.length !== side * side * 4) throw Error('Expected 288 px artwork');
  const {t: top, b: bottom} = spans(pixels, side, side);
  const {positions, neutral_white_srgb: neutralWhite, chromatic_gain: chromaticGain} = lighting;
  const brightest = Math.max(...chromaticGain);
  const out = Buffer.from(pixels);
  for (let y = Math.max(0, top - 3); y <= Math.min(side - 1, bottom + 3); y++) {
    const height = (y - top) / (bottom - top);
    const white = interpolate(positions, neutralWhite, height);
    const colored = interpolate(positions, chromaticGain, height);
    for (let x = 0; x < side; x++) {
      const i = (y * side + x) * 4;
      if (!pixels[i + 3]) continue;
      const lo = Math.min(pixels[i], pixels[i + 1], pixels[i + 2]);
      const hi = Math.max(pixels[i], pixels[i + 1], pixels[i + 2]);
      if (!hi) continue;
      const chroma = (hi - lo) / hi;
      const neutral = Math.max(0, 1 - chroma / 0.46) ** 2;
      const zone = Math.min(1, Math.max(0, (hi - 206) / 38));
      const shoulder = neutral * zone * zone * (3 - 2 * zone);
      // Reserve headroom before applying the measured gradient. The gain
      // is common to all channels, including the blend for bright whites.
      const colorGain = Math.min(1, 255 / (hi * brightest)) * colored;
      const gain = colorGain * (1 - shoulder) + (white / 255) * shoulder;
      for (let c = 0; c < 3; c++) {
        out[i + c] = Math.min(255, Math.max(0, Math.round(pixels[i + c] * gain)));
      }
    }
  }
  return out;
}

if (require.main === module) {
  const planPath = process.argv[2];
  if (!planPath) throw Error('Usage: node scripts/style_flag_faces.cjs /path/to/plan.json');
  const coverage = json(area + '/coverage.json').qure_style_references;
  const rows = json('Flags.json').icons.filter(r => r.style === 'qure-style-flag');
  const lighting = reference();
  const borderRefined = [];
  const seen = new Set();
  fs.mkdirSync(local(output), {recursive: true});
  const plan = rows.flatMap(r => {
    const old = decodeURIComponent(new URL(r.url).pathname.split('/').slice(4).join('/'));
    const file = path.basename(old);
    const code = file.slice(0, -4);
    if (coverage[code]?.image !== old || seen.has(code)) throw Error('Unexpected flag: ' + old);
    seen.add(code);
    // These approved borders postdate the unlit input. Keep them out of
    // the batch so re-lighting cannot erase the later repairs.
    if (coverage[code].pre_border_refinement_image) {
      borderRefined.push(code);
      return [];
    }
    // Reuse the pinned pre-lighting artwork when it exists. Applying the new
    // curve to an already-finished flag would darken the flag a second time.
    const base = coverage[code].pre_lighting_image || r.url;
    const next = output + '/' + file;
    const from = rawPinned(base);
    const to = filtered(from, lighting);
    if (!fs.existsSync(local(next))) {
      execFileSync('convert', ['-size', '288x288', '-depth', '8', 'rgba:-', '-strip', '-define',
        'png:compression-level=6', 'PNG32:' + local(next)], {input: to});
    }
    const check = raw(next);
    for (let i = 3; i < check.length; i += 4) {
      if (check[i] !== from[i]) throw Error('Alpha differs: ' + code);
    }
    if (!check.equals(to)) throw Error('Raster round trip differs: ' + code);
    return [{code, old, next, url: r.url, name: r.name, base, lighting_profile: profilePath}];
  });
  if (seen.size !== Object.keys(coverage).length) throw Error('Scope mismatch');
  fs.writeFileSync(planPath, JSON.stringify(plan, null, 2) + '\n');
  console.log(JSON.stringify({profile: profilePath, staged: plan.length, separateBorderReview: borderRefined}));
}
module.exports = {filtered, reference, spans};
