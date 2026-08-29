"""Casca CLI sobre a core-lib — o fallback universal (qualquer agente roda via shell)."""
from __future__ import annotations

import argparse
import json

from . import slugify, word_count
from .indexer import index_memory


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="core", description="ferramentas do núcleo")
    sub = ap.add_subparsers(dest="cmd", required=True)
    wc = sub.add_parser("word-count")
    wc.add_argument("text")
    sg = sub.add_parser("slugify")
    sg.add_argument("text")
    mi = sub.add_parser("memory-index")
    mi.add_argument("root", nargs="?", default=".")
    mi.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "word-count":
        print(word_count(a.text))
    elif a.cmd == "slugify":
        print(slugify(a.text))
    elif a.cmd == "memory-index":
        print(json.dumps(index_memory(a.root, a.force), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
