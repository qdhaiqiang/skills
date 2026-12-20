#!/usr/bin/env python3
"""投标书 DOCX 基线保护：解包快照、WPS/Office 改动检测、XML 校验、备份与原子写回。"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile

MANIFEST = '.baseline.json'


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def find_locks(docx_path):
    parent = os.path.dirname(os.path.abspath(docx_path))
    base = os.path.basename(docx_path)
    locks = []
    for name in os.listdir(parent):
        if name.startswith(('.~', '~$')) and (base[2:] in name or name.endswith('.docx')):
            locks.append(os.path.join(parent, name))
    return locks


def doc_xml_sha(docx_path):
    with zipfile.ZipFile(docx_path) as zf:
        return sha256_bytes(zf.read('word/document.xml'))


def load_manifest(workdir):
    mpath = os.path.join(workdir, MANIFEST)
    if not os.path.isfile(mpath):
        fail(f'未找到基线清单 {mpath}，请先执行 snapshot。')
    with open(mpath, encoding='utf-8') as f:
        return json.load(f)


def fail(msg, code=1):
    print(f'[FAIL] {msg}')
    sys.exit(code)


def cmd_snapshot(args):
    docx = os.path.abspath(args.docx)
    workdir = os.path.abspath(args.workdir)
    if not os.path.isfile(docx):
        fail(f'文件不存在: {docx}')
    if os.path.exists(workdir) and os.listdir(workdir):
        fail(f'工作目录非空: {workdir}（请换新目录，避免混入旧版文件）')
    os.makedirs(workdir, exist_ok=True)
    with zipfile.ZipFile(docx) as zf:
        zf.extractall(workdir)
    st = os.stat(docx)
    manifest = {
        'docx': docx,
        'docx_size': st.st_size,
        'docx_mtime': st.st_mtime,
        'doc_xml_sha256': doc_xml_sha(docx),
        'snapshot_at': time.strftime('%Y-%m-%d %H:%M:%S'),
    }
    with open(os.path.join(workdir, MANIFEST), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f'[OK] 快照完成: {docx} -> {workdir}')
    print(f'     size={st.st_size} document.xml sha256={manifest["doc_xml_sha256"]}')


def check_baseline(docx, workdir, allow_locks=False):
    manifest = load_manifest(workdir)
    locks = find_locks(docx)
    if locks and not allow_locks:
        fail('检测到 Office/WPS 锁文件，请先关闭编辑器中的文档（勿保存旧窗口）:\n  ' + '\n  '.join(locks), code=3)
    if os.path.abspath(docx) != manifest['docx']:
        fail(f'目标路径与基线不一致: {docx} != {manifest["docx"]}')
    current_sha = doc_xml_sha(docx)
    if current_sha != manifest['doc_xml_sha256']:
        fail('磁盘上的 DOCX 自快照后已被重新保存（如 WPS 重存会重命名媒体、改变 paraId）。'
             '严禁直接覆盖！请重新 snapshot 并以最新内容 rebase 修改。', code=2)
    return manifest


def cmd_check(args):
    check_baseline(args.docx, args.workdir, allow_locks=args.allow_locks)
    print('[OK] 基线一致，无外部改动，可安全写回。')


def validate_xml_tree(workdir):
    count = 0
    for root, _, files in os.walk(workdir):
        for name in files:
            if name.endswith(('.xml', '.rels')):
                path = os.path.join(root, name)
                try:
                    ET.parse(path)
                except ET.ParseError as exc:
                    fail(f'XML 不良构: {os.path.relpath(path, workdir)} -> {exc}')
                count += 1
    return count


def pack_docx(workdir, out_path):
    xml_count = validate_xml_tree(workdir)
    with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        ct = os.path.join(workdir, '[Content_Types].xml')
        if os.path.isfile(ct):
            zf.write(ct, '[Content_Types].xml')
        for root, dirs, files in os.walk(workdir):
            dirs.sort()
            for name in sorted(files):
                full = os.path.join(root, name)
                rel = os.path.relpath(full, workdir)
                if rel == MANIFEST or rel == '[Content_Types].xml':
                    continue
                zf.write(full, rel)
    with zipfile.ZipFile(out_path) as zf:
        bad = zf.testzip()
        if bad:
            fail(f'压缩包损坏: {bad}')
    return xml_count


def cmd_pack(args):
    xml_count = pack_docx(args.workdir, os.path.abspath(args.out))
    print(f'[OK] 打包成功（校验 {xml_count} 个 XML）: {args.out} ({os.path.getsize(args.out)} bytes)')


def cmd_commit(args):
    docx = os.path.abspath(args.docx)
    workdir = os.path.abspath(args.workdir)
    manifest = check_baseline(docx, workdir, allow_locks=args.allow_locks)
    target_dir = os.path.dirname(docx)
    fd, tmp_path = tempfile.mkstemp(prefix='.bid_commit_', suffix='.docx', dir=target_dir)
    os.close(fd)
    try:
        xml_count = pack_docx(workdir, tmp_path)
        backup = os.path.join(workdir, f'backup_{time.strftime("%Y%m%d_%H%M%S")}.docx')
        shutil.copy2(docx, backup)
        os.replace(tmp_path, docx)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    new_sha = doc_xml_sha(docx)
    manifest['doc_xml_sha256'] = new_sha
    manifest['docx_size'] = os.path.getsize(docx)
    manifest['docx_mtime'] = os.stat(docx).st_mtime
    with open(os.path.join(workdir, MANIFEST), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f'[OK] 已原子写回: {docx}')
    print(f'     size={manifest["docx_size"]} document.xml sha256={new_sha}')
    print(f'     写回前备份: {backup}（校验 {xml_count} 个 XML）')


def main():
    parser = argparse.ArgumentParser(description='投标书 DOCX 基线保护与原子写回')
    sub = parser.add_subparsers(dest='cmd', required=True)
    for name in ('snapshot', 'check', 'commit'):
        p = sub.add_parser(name)
        p.add_argument('docx')
        p.add_argument('workdir')
        if name in ('check', 'commit'):
            p.add_argument('--allow-locks', action='store_true', help='仅确认编辑器未打开文件但残留锁文件时使用')
        p.set_defaults(func={'snapshot': cmd_snapshot, 'check': cmd_check, 'commit': cmd_commit}[name])
    p = sub.add_parser('pack')
    p.add_argument('workdir')
    p.add_argument('out')
    p.set_defaults(func=cmd_pack)
    args = parser.parse_args()
    try:
        args.func(args)
    except zipfile.BadZipFile as exc:
        fail(f'无效 DOCX/ZIP: {exc}')


if __name__ == '__main__':
    main()
