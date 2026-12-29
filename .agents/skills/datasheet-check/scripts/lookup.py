"""Search physical PDF pages and verify page anchors. Requires PyMuPDF."""
import argparse
import json
from pathlib import Path
import sys
import unicodedata

import pymupdf

def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

def get_pages(path):
    with pymupdf.open(path) as pdf:
        if pdf.needs_pass:
            raise ValueError(f"{path.name} 需要密码")
        return [normalize(p.get_text()) for p in pdf]

def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    root = argparse.ArgumentParser(description=__doc__)
    mode = root.add_subparsers(dest="mode", required=True)
    search = mode.add_parser("search")
    search.add_argument("files", type=Path, nargs="+")
    search.add_argument("-k", "--keywords", nargs="+", required=True)
    search.add_argument("--any", action="store_true")
    check = mode.add_parser("check")
    check.add_argument("manifest", type=Path)
    args = root.parse_args()
    if args.mode == "search":
        terms = [normalize(k) for k in args.keywords]
        if not all(terms):
            root.error("关键词不能为空")
        found = 0
        for path in args.files:
            pages = get_pages(path)
            hits = 0
            for i, page in enumerate(pages, 1):
                keys = [k for k in terms if k in page]
                if not keys or (not args.any and len(keys) < len(terms)):
                    continue
                hits += 1
                pos = page.index(keys[0])
                print(f"{path.name}  p.{i}  [{', '.join(keys)}]  …{page[max(0,pos-48):pos+105]}…")
            if not hits:
                print(f"{path.name} 无命中，检查版次、同义词和图片型表格。")
            found += hits
        return 0 if found else 1
    items = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    if not isinstance(items, list) or not items:
        root.error("检查清单应为非空数组")
    cache = {}
    success = 0
    for check in items:
        path = (args.manifest.parent / check["file"]).resolve()
        if path not in cache:
            cache[path] = get_pages(path)
        pages = cache[path]
        num = check["page"]
        terms = check["terms"]
        if not isinstance(terms,list) or not terms or not all(isinstance(k,str) and normalize(k) for k in terms):
            root.error("需提供非空的 terms 字符串数组")
        if type(num) is not int or not 1 <= num <= len(pages):
            print(f"页码超界 {num} / {len(pages)}")
            continue
        missing = [k for k in terms if normalize(k) not in pages[num-1]]
        success += not missing
        mark = "缺少 " + ", ".join(missing) if missing else "命中"
        print(f'{mark}  {path.name} p.{num}  {check["label"]}')
    print(f"{success}/{len(items)} 项页内文本一致。表格列归属与适用条件需另行核对。")
    return int(success != len(items))

if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        sys.exit(f"检查失败，{exc}")
