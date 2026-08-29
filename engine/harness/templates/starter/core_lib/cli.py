from __future__ import annotations

import argparse
import json

from . import slugify, word_count
from .indexer import index_memory


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="core")
    commands = parser.add_subparsers(dest="command", required=True)
    count = commands.add_parser("word-count")
    count.add_argument("text")
    slug = commands.add_parser("slugify")
    slug.add_argument("text")
    index = commands.add_parser("memory-index")
    index.add_argument("root", nargs="?", default=".")
    index.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "word-count":
        print(word_count(args.text))
    elif args.command == "slugify":
        print(slugify(args.text))
    else:
        print(json.dumps(index_memory(args.root, args.force), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
