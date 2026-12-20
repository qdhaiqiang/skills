#!/usr/bin/env python3
"""将 DOCX 转为 PDF 并做版面体检（空白页/半空页/贴底），导出指定页 PNG 供模板对照验收。"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

WORD_RE = re.compile(r'<word\s+([^>]*)>(.*?)</word>')
YMIN_RE = re.compile(r'\byMin="([\d.]+)"')
YMAX_RE = re.compile(r'\byMax="([\d.]+)"')
PAGE_RE = re.compile(r'<page\s+width="([\d.]+)"\s+height="([\d.]+)"')


def run(cmd):
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f'[FAIL] 命令失败: {" ".join(cmd[:3])}\n{res.stderr[-600:]}')
        sys.exit(1)
    return res.stdout


def parse_pages(pdf_path):
    bbox = run(['pdftotext', '-bbox', pdf_path, '-'])
    img_out = run(['pdfimages', '-list', pdf_path])
    img_counts = {}
    for line in img_out.splitlines():
        m = re.match(r'\s*(\d+)\s+(\d+)\s+', line)
        if m:
            pg = int(m.group(1))
            img_counts[pg] = img_counts.get(pg, 0) + 1

    pages = []
    chunks = bbox.split('<page ')[1:]
    for idx, chunk in enumerate(chunks, start=1):
        m = PAGE_RE.search('<page ' + chunk)
        if not m:
            continue
        height = float(m.group(2))
        words = []
        for attrs, text in WORD_RE.findall(chunk):
            ymin, ymax = YMIN_RE.search(attrs), YMAX_RE.search(attrs)
            if ymin and ymax:
                words.append((float(ymin.group(1)), float(ymax.group(1)),
                              re.sub(r'<[^>]+>', '', text)))
        chars = sum(len(t.strip()) for _, _, t in words)
        body_words = [(a, b, t) for a, b, t in words if a < height - 60]
        max_y = max((b for _, b, _ in body_words), default=0.0)
        imgs = img_counts.get(idx, 0)
        fill = max_y / height if height else 0.0
        flags = []
        if chars < 15 and imgs == 0:
            flags.append('BLANK')
        elif fill < 0.45 and not (chars < 15 and imgs > 0):
            flags.append('SPARSE')
        if fill > 0.94:
            flags.append('BOTTOM_TIGHT')
        pages.append({'page': idx, 'chars': chars, 'imgs': imgs,
                      'fill': round(fill, 3), 'flags': flags})
    return pages


def parse_ranges(spec):
    pages = set()
    for part in spec.split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            pages.update(range(int(a), int(b) + 1))
        else:
            pages.add(int(part))
    return sorted(pages)


def main():
    ap = argparse.ArgumentParser(description='DOCX -> PDF -> PNG 渲染与版面体检')
    ap.add_argument('docx')
    ap.add_argument('outdir')
    ap.add_argument('--pages', default='', help='要渲染为 PNG 的页码，如 "1,2,34-36"；留空则自动选封面/前几页及异常页')
    ap.add_argument('--dpi', type=int, default=110)
    args = ap.parse_args()

    docx = os.path.abspath(args.docx)
    outdir = os.path.abspath(args.outdir)
    os.makedirs(outdir, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix='lo_profile_') as prof:
        run(['soffice', f'-env:UserInstallation=file://{prof}',
             '--headless', '--convert-to', 'pdf', '--outdir', outdir, docx])
    pdf_path = os.path.join(outdir, os.path.splitext(os.path.basename(docx))[0] + '.pdf')
    if not os.path.isfile(pdf_path):
        print(f'[FAIL] 未生成 PDF: {pdf_path}')
        sys.exit(1)

    pages = parse_pages(pdf_path)
    total = len(pages)
    flagged = [p for p in pages if p['flags']]
    print(f'[OK] PDF: {pdf_path}（共 {total} 页）')

    blanks = [p['page'] for p in pages if 'BLANK' in p['flags']]
    sparses = [p['page'] for p in pages if 'SPARSE' in p['flags']]
    tights = [p['page'] for p in pages if 'BOTTOM_TIGHT' in p['flags']]
    print(f'  空白页({len(blanks)}): {blanks or "无"}')
    print(f'  低填充页(<45%, 共{len(sparses)}): {sparses[:25]}{" ..." if len(sparses) > 25 else ""}')
    print(f'  贴底页(>94%, 共{len(tights)}): {tights[:25]}{" ..." if len(tights) > 25 else ""}')

    if args.pages:
        targets = [p for p in parse_ranges(args.pages) if 1 <= p <= total]
    else:
        auto = list(range(1, min(4, total) + 1))
        for p in flagged:
            if p['page'] not in auto:
                auto.append(p['page'])
        targets = sorted(auto)[:20]

    rendered = []
    for pg in targets:
        prefix = os.path.join(outdir, f'page_{pg:03d}')
        run(['pdftoppm', '-png', '-r', str(args.dpi), '-f', str(pg), '-l', str(pg),
             pdf_path, prefix])
        candidates = sorted(f for f in os.listdir(outdir)
                            if f.startswith(f'page_{pg:03d}') and f.endswith('.png'))
        for c in candidates:
            rendered.append(os.path.join(outdir, c))
    print(f'[OK] 已导出 {len(rendered)} 张 PNG（请用 Read 工具逐张目检）:')
    for r in rendered:
        print(f'  {r}')


if __name__ == '__main__':
    main()
