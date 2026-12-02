#!/usr/bin/env python3
"""审计仓库文档约定：编号格式、路由登记、README 链接、HTML 同步、cache 命名。

只读脚本，不修改任何文件。

用法:
  python3 audit_docs.py <repo-root> [选项]

选项:
  --require-html      每篇编号文档都必须有同名 HTML 副本
  --no-html           跳过 HTML 同步检查
  --no-route          跳过路由登记与 README 链接检查
  --numbering MODE    编号检查级别: strict(默认,error) | warn | off
  --exclude A,B       额外跳过的目录名（逗号分隔）
  --exempt A,B        额外豁免编号的文件名（逗号分隔）
  --json              以 JSON 输出

退出码: 0 无 error；1 存在 error；2 用法错误。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from urllib.parse import unquote

SKIP_DIRS = {
    ".git", ".github", ".idea", ".vscode", "node_modules", "__pycache__",
    ".venv", "venv", "dist", "build", "cache", "assets", "artifacts",
}
ROUTE_EXEMPT_DIRS = {"templates"}
DEFAULT_EXEMPT_FILES = {
    "AGENTS.md", "README.md", "ORCA.md", "BOARD_DEV.md", "CLAUDE.md",
    "CONTRIBUTING.md", "CHANGELOG.md", "LICENSE.md",
}
NUMBERED_RE = re.compile(
    r"^(\d{2,})_([A-Za-z0-9][A-Za-z0-9.-]*)_([A-Za-z0-9][A-Za-z0-9.-]*)\.md$"
)
SHA_TAG_RE = re.compile(r"<meta[^>]*source-sha256[^>]*>", re.IGNORECASE)
SHA_HEX_RE = re.compile(r"([0-9a-fA-F]{64})")
LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*([^)\s]+?)\s*\)")
CHECKED_EXTS = {
    ".md", ".html", ".htm", ".svg", ".png", ".jpg", ".jpeg", ".pdf",
    ".txt", ".sh", ".py", ".json", ".yaml", ".yml", ".dot",
}
CACHE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*_\d{8}$")
COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
MARKS = {"error": "E", "warning": "W", "info": "I"}


class Report(object):
    def __init__(self):
        self.items = []

    def add(self, severity, code, path, message):
        self.items.append(
            {"severity": severity, "code": code, "path": path, "message": message}
        )

    def count(self, severity):
        return sum(1 for item in self.items if item["severity"] == severity)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_text(path, limit=None):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read() if limit is None else handle.read(limit)
    except OSError:
        return ""


def iter_tree(root, skip_dirs):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in skip_dirs and not name.startswith(".")
        )
        yield dirpath, sorted(filenames)


def ancestor_dirs(dirpath, root):
    current = os.path.normpath(dirpath)
    stop = os.path.normpath(root)
    while True:
        yield current
        if current == stop:
            return
        parent = os.path.dirname(current)
        if parent == current:
            return
        current = parent


def rel_of(path, root):
    rel = os.path.relpath(path, root)
    return "." if rel == "." else rel.replace(os.sep, "/")


def strip_comments(text):
    # 注释里的示例链接与“计划中”的行不算登记，也不算失效链接
    return COMMENT_RE.sub("", text)


def has_route_exempt_dir(rel):
    return any(part in ROUTE_EXEMPT_DIRS for part in rel.split("/")[:-1])


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="审计仓库文档约定：编号、路由登记、链接与 HTML 同步（只读）。"
    )
    parser.add_argument("root", nargs="?", default=".", help="仓库根目录")
    parser.add_argument("--require-html", action="store_true", help="每篇编号文档都必须有 HTML")
    parser.add_argument("--no-html", action="store_true", help="跳过 HTML 检查")
    parser.add_argument("--no-route", action="store_true", help="跳过路由与链接检查")
    parser.add_argument(
        "--numbering",
        choices=("strict", "warn", "off"),
        default="strict",
        help="编号问题级别：strict 报 error，warn 报 warning，off 不检查",
    )
    parser.add_argument("--exclude", default="", help="额外跳过的目录名，逗号分隔")
    parser.add_argument("--exempt", default="", help="额外豁免编号的文件名，逗号分隔")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print("错误: 不是目录: %s" % root, file=sys.stderr)
        return 2

    skip_dirs = set(SKIP_DIRS)
    skip_dirs.update(name.strip() for name in args.exclude.split(",") if name.strip())
    exempt = set(DEFAULT_EXEMPT_FILES)
    exempt.update(name.strip() for name in args.exempt.split(",") if name.strip())

    report = Report()
    md_files, html_files, readme_texts = [], [], {}
    for dirpath, filenames in iter_tree(root, skip_dirs):
        for name in filenames:
            full = os.path.join(dirpath, name)
            if name.endswith(".md"):
                md_files.append(full)
                if name == "README.md":
                    readme_texts[dirpath] = strip_comments(read_text(full))
            elif name.endswith((".html", ".htm")):
                html_files.append(full)

    if not os.path.exists(os.path.join(root, "AGENTS.md")):
        report.add("info", "agents-missing", "AGENTS.md",
                   "未发现 AGENTS.md：新仓库请先建立约定（templates/AGENTS.md.tmpl）")
    if md_files and not os.path.exists(os.path.join(root, "README.md")):
        report.add("error", "root-readme-missing", "README.md",
                   "缺少根 README 总路由：编号文档无法从唯一入口到达")

    # 编号格式、重复与空档
    severity = {"strict": "error", "warn": "warning", "off": None}[args.numbering]
    numbered = []                       # (dirpath, filename, number, rel)
    numbered_by_dir = {}
    for full in md_files:
        name = os.path.basename(full)
        dirpath = os.path.dirname(full)
        rel = rel_of(full, root)
        if name in exempt:
            continue
        match = NUMBERED_RE.match(name)
        if not match:
            if severity:
                report.add(
                    severity, "numbering-format", rel,
                    "文件名不符合 NN_topic_subtopic.md（%s）；不是文档请加入 --exempt" % name,
                )
            continue
        numbered.append((dirpath, name, match.group(1), rel))
        numbered_by_dir.setdefault(dirpath, []).append((match.group(1), name, rel))

    if args.numbering != "off":
        for dirpath, items in sorted(numbered_by_dir.items()):
            rel_dir = rel_of(dirpath, root)
            seen = {}
            for number, name, _rel in items:
                seen.setdefault(number, []).append(name)
            for number, names in sorted(seen.items()):
                if len(names) > 1:
                    report.add("error", "numbering-duplicate", rel_dir,
                               "编号 %s 重复: %s" % (number, "、".join(sorted(names))))
            numbers = sorted({int(number) for number, _name, _rel in items})
            present = set(numbers)
            missing = [n for n in range(numbers[0], numbers[-1] + 1) if n not in present]
            if missing:
                report.add("info", "numbering-gap", rel_dir,
                           "编号空档: %s（删除后保留空档是允许的）"
                           % "、".join("%02d" % n for n in missing))

    # 路由登记与 HTML 链接
    if not args.no_route:
        for dirpath, name, _number, rel in numbered:
            if has_route_exempt_dir(rel):
                continue
            owner = None
            for ancestor in ancestor_dirs(dirpath, root):
                text = readme_texts.get(ancestor)
                if text is not None and name in text:
                    owner = ancestor
                    break
            if owner is None:
                cross = [d for d, text in readme_texts.items() if name in text]
                if cross:
                    report.add("warning", "route-cross", rel,
                               "只在其它主题的路由中登记（%s）：应登记在本主题 README 或根 README"
                               % rel_of(os.path.join(cross[0], "README.md"), root))
                else:
                    report.add("error", "route-unregistered", rel,
                               "未在任何祖先 README 或根 README 中登记；路由表补一行")
                continue
            if args.no_html:
                continue
            html_name = name[:-3] + ".html"
            html_path = os.path.join(dirpath, html_name)
            if os.path.exists(html_path) and html_name not in readme_texts[owner]:
                report.add("warning", "route-html-unlinked", rel,
                           "已有 HTML 但路由未给链接：%s（登记在 %s）"
                           % (html_name, rel_of(os.path.join(owner, "README.md"), root)))

    # README 相对链接可达性
    if not args.no_route:
        for readme_dir, text in sorted(readme_texts.items()):
            readme_rel = rel_of(os.path.join(readme_dir, "README.md"), root)
            for lineno, line in enumerate(text.splitlines(), 1):
                for target in LINK_RE.findall(line):
                    if not target or "://" in target or target.startswith("#"):
                        continue
                    if target.startswith(("mailto:", "/")):
                        continue
                    clean = unquote(target.split("#")[0].split("?")[0]).strip()
                    if not clean:
                        continue
                    if os.path.splitext(clean)[1].lower() not in CHECKED_EXTS:
                        continue
                    resolved = os.path.normpath(os.path.join(readme_dir, clean))
                    if not os.path.exists(resolved):
                        report.add("error", "route-link-broken",
                                   "%s:%d" % (readme_rel, lineno),
                                   "链接目标不存在: %s" % target)

    # HTML 与 Markdown 的 SHA 同步
    if not args.no_html:
        missing_html = 0
        for dirpath, name, _number, rel in numbered:
            html_path = os.path.join(dirpath, name[:-3] + ".html")
            if not os.path.exists(html_path):
                if args.require_html:
                    report.add("error", "html-missing", rel,
                               "缺少同名 HTML（已启用 --require-html）")
                else:
                    missing_html += 1
                continue
            head = read_text(html_path, limit=8192)
            tag = SHA_TAG_RE.search(head)
            recorded = SHA_HEX_RE.search(tag.group(0)) if tag else None
            actual = sha256_file(os.path.join(dirpath, name))
            if recorded is None:
                report.add("warning", "html-no-marker", rel,
                           "HTML 缺少 source-sha256 标记：可能不是既有渲染工具生成，无法核对版本")
            elif recorded.group(1).lower() != actual:
                report.add("error", "html-stale", rel,
                           "HTML 与 Markdown 不同步（SHA 不一致），需重新渲染")
        if missing_html and not args.require_html:
            report.add("info", "html-optional", ".",
                       "%d 篇编号文档没有 HTML（未启用 --require-html，仅提示）" % missing_html)

        exempt_html = {name[:-3] + ".html" for name in exempt if name.endswith(".md")}
        for html_path in html_files:
            name = os.path.basename(html_path)
            stem = os.path.splitext(name)[0]
            if os.path.exists(os.path.join(os.path.dirname(html_path), stem + ".md")):
                continue
            rel = rel_of(html_path, root)
            if name in exempt_html:
                report.add("warning", "html-for-convention-file", rel,
                           "约定文件只维护 Markdown，不应有 HTML 副本")
            else:
                report.add("warning", "html-orphan", rel,
                           "没有同名 Markdown：HTML 已失去来源")

    # cache 目录命名
    cache_dir = os.path.join(root, "cache")
    if os.path.isdir(cache_dir):
        legacy = [
            entry
            for entry in sorted(os.listdir(cache_dir))
            if not entry.startswith(".")
            and os.path.isdir(os.path.join(cache_dir, entry))
            and not CACHE_NAME_RE.match(entry)
        ]
        if legacy:
            shown = "、".join(legacy[:8]) + (" 等" if len(legacy) > 8 else "")
            report.add("info", "cache-name", "cache/",
                       "%d 个子目录不符合 cache/<topic>_<YYYYMMDD>/（既有目录可保持原名）: %s"
                       % (len(legacy), shown))

    items = sorted(
        report.items,
        key=lambda item: (SEVERITY_ORDER[item["severity"]], item["path"], item["code"]),
    )
    errors = report.count("error")
    warnings = report.count("warning")
    infos = report.count("info")

    if args.json:
        print(json.dumps(
            {
                "root": root,
                "stats": {
                    "numbered_docs": len(numbered),
                    "doc_dirs": len(numbered_by_dir),
                    "errors": errors,
                    "warnings": warnings,
                    "infos": infos,
                },
                "findings": items,
            },
            ensure_ascii=False,
            indent=2,
        ))
        return 1 if errors else 0

    print("仓库: %s" % root)
    print("编号文档: %d 篇 / %d 个目录；error %d，warning %d，info %d"
          % (len(numbered), len(numbered_by_dir), errors, warnings, infos))
    for item in items:
        print("[%s] %s: %s: %s"
              % (MARKS[item["severity"]], item["code"], item["path"], item["message"]))
    print("→ %s" % ("有 %d 个 error 需要修正。" % errors if errors else "通过，无 error。"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
