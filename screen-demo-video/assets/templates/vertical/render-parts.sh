#!/usr/bin/env bash
# 分段渲染（手机竖屏 9:16 版）：按镜头边界切段（每段=一段录屏的一个源窗口），最后无损拼接。
# 用法: build/render-parts.sh [起始段号]   （默认从 1 开始；已存在的段自动跳过）
# PREP=1 只生成 build/html/partN.html 与音频切片，不渲染，便于先跑量具与快照。
# Q=画质倍率（舞台 1080Q×1920Q，默认 2 即 2160×3840）；TAG=分段文件前缀，换画质时用新前缀，不复用旧段。
set -euo pipefail

cd "$(dirname "$0")/.."
FROM="${1:-1}"
Q="${Q:-2}"
TAG="${TAG:-$(basename "$PWD")-q$Q}"
OUT_DIR="../parts"
# npx 不加 -y：CLI 一发新版本就会在 "Ok to proceed? (y)" 上永久等待；stdin 不给 /dev/null：tmux 里 stdin 是 TTY，
# CLI 每 15 次成功渲染弹一次 NPS 问卷 → 两种都是整条流水线静默卡死。HF_BIN 固定在已验收版本，升级要显式改。
HF_BIN="${HF_BIN:-hyperframes@0.8.157}"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
mkdir -p "$OUT_DIR"

PIECES=()
while IFS= read -r line; do PIECES+=("$line"); done < <(node build/build.mjs --q=$Q --print-clips=1)
N=${#PIECES[@]}
echo "共 $N 段"

for i in $(seq "$FROM" "$N"); do
  piece="${PIECES[$((i - 1))]}"
  sid="${piece%%,*}"
  rest="${piece#*,}"
  a="${rest%,*}"
  b="${rest#*,}"
  dur=$(node -e "console.log(($b - $a).toFixed(2))")
  target="$OUT_DIR/$TAG-p$i.mp4"
  if [ -f "$target" ] && [ "${PREP:-0}" != "1" ]; then
    echo "== 第 $i 段已存在，跳过 ($piece)"
    continue
  fi
  echo "== 第 $i 段 源 $sid [$a,$b] (${dur}s)"
  # 人声：从该段录屏的整条音轨里按源秒切（音轨索引 0 = span.in）
  voice_from=$(node -e "import('./build/plan.mjs').then(({plan})=>console.log($a - plan.spans.find(s=>s.id==='$sid').in))")
  ffmpeg -v error -y -ss "$voice_from" -t "$dur" -i "assets/audio/$sid.wav" -ar 48000 -ac 2 "assets/audio/part$i.wav"
  # BGM：按成片时间切（第 1 段从 0 开始含片头）
  bgm_from=$(node -e "import('./build/plan.mjs').then(({plan})=>{const sp=plan.spans.find((x)=>x.id==='$sid');let off=0;for(const s of plan.spans){if(s.id==='$sid')break;off+=s.out-s.in}console.log($i==1?0:(plan.titleSeconds+off+($a-sp.in)).toFixed(2))})")
  bgm_dur=$(node -e "import('./build/plan.mjs').then(({plan})=>console.log((($i==1?plan.titleSeconds:0)+$dur+($i==$N?plan.tailSeconds:0)).toFixed(2)))")
  ffmpeg -v error -y -ss "$bgm_from" -t "$bgm_dur" -i assets/bgm/track.wav -ar 48000 -ac 1 "assets/bgm/part$i.wav"
  node build/build.mjs --q=$Q --clip="$piece" --out="build/html/part$i.html" --audio="assets/audio/part$i.wav" --bgm="assets/bgm/part$i.wav" | head -1
  if [ "${PREP:-0}" = "1" ]; then
    echo "   (仅准备，跳过渲染)"
    continue
  fi
  HF_DE_STALL_MS=900000 HF_DE_FRAME_TIMEOUT_MS=600000 \
  PRODUCER_STREAMING_ENCODE_DURATION_CAP_ENABLED=false \
  HYPERFRAMES_BROWSER_PATH="$CHROME" \
  npx -y "$HF_BIN" render . -c "build/html/part$i.html" --workers 1 --protocol-timeout 900000 \
    -o "$target" -f 30 < /dev/null > "/tmp/part$i.log" 2>&1; tail -3 "/tmp/part$i.log"
done

echo "== 拼接"
OUT_FILM="${OUT_FILM:-../$(basename "$PWD")-竖版.mp4}"   # 交付时改成 "第N集-<主题>-手机竖版.mp4"
: > "$OUT_DIR/list-$TAG.txt"
for i in $(seq 1 "$N"); do echo "file '$TAG-p$i.mp4'" >> "$OUT_DIR/list-$TAG.txt"; done

# 章节元数据：播放器支持章节时（B 站/YouTube/本地播放器）能跳章；画面上的章节进度条仍然是主口径，
# 元数据只是附加，不能用它替代顶部进度条。章边界与进度条同源（chapters.from/to 的镜头）。
node --input-type=module -e '
import { writeFileSync } from "node:fs";
import { plan } from "./build/plan.mjs";
const off = new Map();
let acc = 0;
for (const s of plan.spans) { off.set(s.id, acc); acc += s.out - s.in; }
const at = (id) => plan.shots.find((s) => s.id === id);
const esc = (v) => String(v).replace(/[\\=;#,]/g, (m) => "\\" + m);
const meta = [";FFMETADATA1", "title=" + esc(plan.titleMain ?? "")];
let n = 0;
for (const g of plan.chapters ?? []) {
  const a = at(g.from);
  const b = at(g.to ?? g.from);
  const s0 = a && plan.spans.find((s) => s.id === a.span);
  const s1 = b && plan.spans.find((s) => s.id === b.span);
  if (!a || !b || !s0 || !s1) continue;
  const t0 = plan.titleSeconds + off.get(a.span) + (a.in - s0.in);
  const t1 = plan.titleSeconds + off.get(b.span) + (b.out - s1.in);
  if (t1 <= t0) continue;
  n += 1;
  meta.push("[CHAPTER]", "TIMEBASE=1/1000", "START=" + Math.round(t0 * 1000), "END=" + Math.round(t1 * 1000), "title=" + esc(g.label));
}
writeFileSync("build/chapters.ffmeta", meta.join("\n") + "\n");
console.log(n + " 个章节 -> build/chapters.ffmeta");
'
# 有 chapters 就顺带写入章节元数据（-map_chapters 1）；没有就退回不带元数据的拼接。
if [ -s build/chapters.ffmeta ] && grep -q "^\[CHAPTER\]" build/chapters.ffmeta; then
  ffmpeg -v error -y -f concat -safe 0 -i "$OUT_DIR/list-$TAG.txt" -i build/chapters.ffmeta \
    -map 0:v -map 0:a -c:v copy -c:a aac -b:a 160k -map_metadata 1 -map_chapters 1 "$OUT_FILM"
  ffprobe -v error -show_chapters -of csv=p=0 "$OUT_FILM" | wc -l | xargs echo "章节数:"
else
  ffmpeg -v error -y -f concat -safe 0 -i "$OUT_DIR/list-$TAG.txt" -c:v copy -c:a aac -b:a 160k "$OUT_FILM"
fi
ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT_FILM"
