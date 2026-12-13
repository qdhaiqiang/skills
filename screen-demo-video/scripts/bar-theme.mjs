// 量"进度条该放哪、用什么底色"：抽帧量录屏顶部几条候选带子的墨迹密度与亮度，
// 给出 placement / tone / 高度，写 build/bar-theme.json 供 build.mjs 直接读（plan.progressBar 可覆盖）。
// 用法: node scripts/bar-theme.mjs <工程目录> [--samples=24] [--allow-overlay]
//   --samples=N       抽多少帧（默认 24，按 span 时长分配，单 span 至少 3 帧）
//   --allow-overlay   顶部确实没有内容时，推荐改成压画面的 overlay（要用户同意再看）
// 判定口径（实测）：
//   墨迹 ink = 水平相邻像素 |Δ| > 18 的比例（文字/图标/边框都算内容），整条带子均值
//   ink <= 0.02 视为"这条带子上没内容"，才可能推荐 overlay；否则一律用专用带（band），绝不压画面
//   tone：带子底下是浅色界面用 light（白带+深字），深色界面用 dark（深带+浅字），两种都不刺眼
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';

const root = (process.argv[2] ?? '.').replace(/\/$/, '');
const argOf = (name) => {
  const hit = process.argv.find((a) => a.startsWith(`--${name}=`));
  return hit ? hit.slice(name.length + 3) : undefined;
};
const SAMPLES = Math.max(6, Number(argOf('samples') ?? 24));
const ALLOW_OVERLAY = process.argv.includes('--allow-overlay');

const { plan } = await import(new URL(`file://${resolve(root)}/build/plan.mjs`).href);
const STAGE_W = Number(process.env.STAGE_W ?? 2560);
const STAGE_H = Number(process.env.STAGE_H ?? 1440);
const U = STAGE_W / 1920; // 版式基准 1920 -> 舞台像素
const px = (n) => Math.round(n * U);

// 候选带子：顶部 overlay 时的三档高度（基准 1920×1080 设计尺度，px() 换算成舞台像素）
const CANDIDATES = [
  { name: 'top-14', baseTop: 0, baseH: 14 },
  { name: 'top-22', baseTop: 0, baseH: 22 },
  { name: 'top-30', baseTop: 0, baseH: 30 },
];

const W = 480; // 抽帧缩到这个宽度再算墨迹，够分辨文字块
// 基准高度 -> 抽帧图里占多少行（源录屏按比例铺满舞台，所以按舞台高度折算）
const rowsOf = (baseH, frameH) => Math.max(2, Math.round(((baseH * U) / STAGE_H) * frameH));

function grayFrame(src, at) {
  const out = execFileSync(
    'ffmpeg',
    ['-v', 'error', '-ss', String(at), '-i', src, '-frames:v', '1', '-vf', `scale=${W}:-1`, '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
    { maxBuffer: 64 * 1024 * 1024 },
  );
  const h = Math.round(out.length / W);
  return { data: out, w: W, h };
}

function stats(frame, rows) {
  const { data, w } = frame;
  let edge = 0;
  let pairs = 0;
  let sum = 0;
  let n = 0;
  for (let y = 0; y < rows; y += 1) {
    for (let x = 0; x < w - 1; x += 1) {
      const a = data[y * w + x];
      const b = data[y * w + x + 1];
      if (Math.abs(a - b) > 18) edge += 1;
      pairs += 1;
    }
    for (let x = 0; x < w; x += 1) {
      sum += data[y * w + x];
      n += 1;
    }
  }
  return { ink: pairs ? edge / pairs : 0, luma: n ? sum / n / 255 : 0 };
}

// 抽样时间点：每个 span 内均匀取点，避开首尾 1.5s（转场/加载页）
const times = [];
for (const span of plan.spans) {
  const dur = span.out - span.in;
  const k = Math.max(3, Math.round((SAMPLES * dur) / plan.spans.reduce((s, x) => s + (x.out - x.in), 0)));
  for (let i = 0; i < k; i += 1) {
    const t = span.in + 1.5 + ((dur - 3) * (i + 0.5)) / k;
    if (t > span.in && t < span.out) times.push({ src: span.src, t: Number(t.toFixed(2)) });
  }
}

const acc = CANDIDATES.map(() => ({ ink: 0, luma: 0, n: 0 }));
let scanned = 0;
for (const { src, t } of times) {
  if (!existsSync(join(root, src))) continue;
  let frame;
  try {
    frame = grayFrame(join(root, src), t);
  } catch {
    continue;
  }
  if (!frame.h) continue;
  scanned += 1;
  CANDIDATES.forEach((cand, i) => {
    const rows = Math.min(frame.h, rowsOf(cand.baseH, frame.h));
    const s = stats(frame, rows);
    acc[i].ink += s.ink;
    acc[i].luma += s.luma;
    acc[i].n += 1;
  });
}
if (!scanned) {
  console.error('没有抽到任何帧：检查 plan.spans[].src 是否存在');
  process.exit(1);
}
const measured = CANDIDATES.map((cand, i) => ({
  name: cand.name,
  bandHeight: cand.baseH,
  ink: Number((acc[i].ink / acc[i].n).toFixed(4)),
  luma: Number((acc[i].luma / acc[i].n).toFixed(3)),
}));

// 默认专用带（band）：一条 30（基准）高的带子，画面等比缩到带子下方，绝不压画面
const FREE = STAGE_H - px(30);
const VIEW_W = Math.min(STAGE_W, Math.round(FREE * (16 / 9)));
const VIEW_H = Math.round(VIEW_W / (16 / 9));
const VIEW_X = Math.round((STAGE_W - VIEW_W) / 2);
const VIEW_Y = px(30) + Math.round((FREE - VIEW_H) / 2);

const emptiest = measured.reduce((a, b) => (b.ink < a.ink ? b : a));
// 带子（band）跟画面同极性：浅色界面用浅带，深色界面用深带；overlay 反过来（浅色界面上压深带才看得见）
const wantLight = emptiest.luma > 0.6;
const overlay = ALLOW_OVERLAY && emptiest.ink <= 0.02;
const tone = overlay ? (wantLight ? 'dark' : 'light') : wantLight ? 'light' : 'dark';

const theme = {
  placement: overlay ? 'overlay' : 'band',
  tone,
  top: 0,
  bandHeight: overlay ? emptiest.bandHeight : 30,
  measured: { frames: scanned, strips: measured, emptiest: emptiest.name, overlayEligible: emptiest.ink <= 0.02 },
};
mkdirSync(join(root, 'build'), { recursive: true });
writeFileSync(join(root, 'build/bar-theme.json'), `${JSON.stringify(theme, null, 2)}\n`);

console.log(`抽帧 ${scanned} 张，量顶部候选带子（墨迹 = 文字/图标密度，越小越空）：`);
for (const s of measured) console.log(`  ${s.name}  高 ${s.bandHeight}  墨迹 ${s.ink.toFixed(4)}  亮度 ${s.luma.toFixed(3)}`);
console.log(`→ 最空的一条：${emptiest.name}（墨迹 ${emptiest.ink.toFixed(4)}${emptiest.ink <= 0.02 ? '，可按需 overlay' : '，有内容，不能压'}）`);
console.log(`→ 写入 build/bar-theme.json：placement=${theme.placement} tone=${theme.tone} bandHeight=${theme.bandHeight}`);
if (!overlay) console.log(`   录制视口 ${VIEW_X},${VIEW_Y},${VIEW_W},${VIEW_H}（量具用 BAND=${VIEW_X},${VIEW_Y},${VIEW_W},${VIEW_H}）`);
else console.log(`   overlay 时录制仍是整幅舞台；不随 bar-theme 变化，量具不用带 BAND`);
console.log('   plan.progressBar 里的同名字段优先级更高，可以按集覆盖');
