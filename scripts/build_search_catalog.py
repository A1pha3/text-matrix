"""Collect only title and tag metadata, keyed by Pagefind's result id."""
import gzip
import json
import sys
from pathlib import Path


def build(directory):
    catalog = {}
    for path in sorted((directory / "fragment").glob("*.pf_fragment")):
        # Pagefind 1.4 and 1.6 prefix compressed JSON with pagefind_dcd.
        data = gzip.decompress(path.read_bytes())
        meta = json.loads(data[data.index(b"{"):]).get("meta", {})
        if meta.get("title"):
            catalog[path.stem] = [meta["title"], meta.get("tags", "")]
    if not catalog:
        raise ValueError("No Pagefind titles found")
    (directory / "catalog.json").write_text(
        json.dumps(catalog, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Search catalog: {len(catalog)} titles")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
