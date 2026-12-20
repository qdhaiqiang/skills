#!/usr/bin/env python3
"""同步 DOCX 目录（TOC）中 PAGEREF 域的缓存页码，使其与 LibreOffice/WPS 导出的 PDF 一致。"""
import argparse
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

PAGEREF_RE = re.compile(
    r'(PAGEREF\s+(_Toc\d+)\s*\\h\s*</w:instrText>\s*</w:r>'
    r'.*?<w:fldChar\s+w:fldCharType="separate"\s*/?>\s*</w:r>'
    r'.*?<w:t(?:\s[^>]*)?>)(\d+)(</w:t>)',
    re.S,
)


def ptext(p):
    return ''.join(re.findall(r'<w:t(?:\s[^>]*)?>([^<]*)</w:t>', p)).strip()


def norm(s):
    s = re.sub(r'【[^】]*】', '', s)
    s = re.sub(r'\.{3,}', '', s)
    return re.sub(r'\s+', '', s)


def read_pdf_pages(pdf_path):
    if pdf_path.endswith('.txt'):
        with open(pdf_path, encoding='utf-8') as f:
            txt = f.read()
    else:
        res = subprocess.run(
            ['pdftotext', '-layout', pdf_path, '-'],
            capture_output=True, text=True, check=True,
        )
        txt = res.stdout
    pages = txt.split('\f')
    if pages and not pages[-1].strip():
        pages.pop()
    return pages


def detect_body_start(pages, probe_titles):
    toc_last = -1
    for i, page in enumerate(pages):
        if len(re.findall(r'\.{4,}', page)) >= 3:
            toc_last = i
    keys = [norm(t) for t in probe_titles if norm(t)]
    limit = min(toc_last + 2, len(pages))
    for i in range(toc_last + 1, limit):
        np = norm(pages[i])
        if any(k in np for k in keys[:3]):
            return i
    return toc_last + 1


def main():
    ap = argparse.ArgumentParser(description='同步 DOCX 目录缓存页码')
    ap.add_argument('workdir', help='已解包的 DOCX 目录（含 word/document.xml）')
    ap.add_argument('pdf', help='导出的 PDF 文件，或 pdftotext -layout 生成的 .txt')
    ap.add_argument('--body-start', type=int, default=0, help='正文起始页（1 起始）；0 表示自动探测')
    ap.add_argument('--apply', action='store_true', help='实际写回 document.xml（默认仅预览）')
    args = ap.parse_args()

    doc_path = os.path.join(args.workdir, 'word', 'document.xml')
    with open(doc_path, encoding='utf-8') as f:
        doc = f.read()
    pages = read_pdf_pages(args.pdf)
    norm_pages = [norm(p) for p in pages]

    paras = [(m.start(), m.end(), m.group(0))
             for m in re.finditer(r'<w:p(?:\s[^>]*[^/])?>.*?</w:p>|<w:p(?:\s[^>]*)?/>', doc, re.S)]
    try:
        toc_start = next(i for i, (_, _, p) in enumerate(paras) if re.search(r'TOC\s+\\', p))
    except StopIteration:
        print('[FAIL] 未找到 TOC 域（TOC \\o ...）。')
        sys.exit(1)

    depth, toc_end = 0, None
    for i in range(toc_start, len(paras)):
        p = paras[i][2]
        depth += len(re.findall(r'<w:fldChar\s+w:fldCharType="begin"\s*/>', p))
        depth -= len(re.findall(r'<w:fldChar\s+w:fldCharType="end"\s*/>', p))
        if depth == 0:
            toc_end = i
            break
    if toc_end is None:
        print('[FAIL] 未找到 TOC 域结束标记。')
        sys.exit(1)

    bm_title = {}
    for _, _, p in paras[toc_end:]:
        for bm in re.findall(r'<w:bookmarkStart[^>]*w:name="(_Toc\d+)"', p):
            bm_title[bm] = ptext(p)

    entries = []
    for i in range(toc_start + 1, toc_end):
        s, e, p = paras[i]
        m = PAGEREF_RE.search(p)
        if m:
            entries.append((i, s, e, p, m))
    if not entries:
        print('[OK] TOC 中无 PAGEREF 缓存页码需要同步。')
        return

    for _, _, _, _, m in entries:
        bm = m.group(2)
        if bm not in bm_title:
            pos = doc.find(f'w:name="{bm}"')
            if pos >= 0:
                nxt = next((p for s, _, p in paras if s >= pos and s > toc_end), None)
                if nxt:
                    bm_title[bm] = ptext(nxt)

    probes = [bm_title.get(m.group(2)) or re.sub(r'\d+$', '', ptext(p))
              for _, _, _, p, m in entries[:5]]
    body_start = (args.body_start - 1) if args.body_start > 0 else detect_body_start(pages, probes)
    if body_start >= len(pages):
        print(f'[FAIL] 正文起始页 {body_start + 1} 超出 PDF 总页数 {len(pages)}。')
        sys.exit(1)

    cursor = body_start
    edits, changes, misses = [], [], []
    for i, s, e, p, m in entries:
        bm = m.group(2)
        old_page = int(m.group(3))
        title = bm_title.get(bm) or re.sub(r'\d+$', '', ptext(p))
        key = norm(title)
        found = None
        for pi in range(cursor, len(norm_pages)):
            if key and key in norm_pages[pi]:
                found = pi
                break
        if found is None:
            for pi in range(body_start, len(norm_pages)):
                if key[:16] and key[:16] in norm_pages[pi]:
                    found = pi
                    break
        if found is None:
            misses.append(title[:40])
            continue
        cursor = found
        actual = found + 1
        if actual != old_page:
            np = p[:m.start(3)] + str(actual) + p[m.end(3):]
            edits.append((s, e, np))
            changes.append((title[:36], old_page, actual))

    print(f'PDF 共 {len(pages)} 页，正文起始第 {body_start + 1} 页；'
          f'匹配 {len(entries) - len(misses)}/{len(entries)} 条，{len(changes)} 条页码需更新，{len(misses)} 条未匹配。')
    for t, o, n in changes[:15]:
        print(f'  {t}: {o} -> {n}')
    if len(changes) > 15:
        print(f'  ... 其余 {len(changes) - 15} 条省略')
    for t in misses[:10]:
        print(f'  [MISS] {t}')
    if misses:
        print('  提示：未匹配项通常是整页签字盖章扫描件（无文本层），脚本不会改动其缓存页码，请对照前后条目人工确认。')

    if args.apply and edits:
        for s, e, np in sorted(edits, key=lambda x: x[0], reverse=True):
            doc = doc[:s] + np + doc[e:]
        ET.fromstring(doc)
        with open(doc_path, 'w', encoding='utf-8') as f:
            f.write(doc)
        print(f'[OK] 已写回 {len(edits)} 条目录页码，XML 校验通过。请重新导出 PDF 复核至 0 误差。')
    elif changes and not args.apply:
        print('[DRY-RUN] 未写回；确认无误后加 --apply 执行。')


if __name__ == '__main__':
    main()
