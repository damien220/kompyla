#!/usr/bin/env python3
"""Populate the SQLite index for the python-packaging example KB.

Run this once after cloning to make the example immediately usable:

    cd examples/python-packaging
    python init_index.py

Then browse the KB:

    kompyla serve --kb .
    # or
    kompyla status --kb .
    kompyla query "How do I publish a package?" --kb .
"""

from pathlib import Path

EXAMPLE_DIR = Path(__file__).parent

# Add project root to sys.path so we can import kompyla even before pip install
import sys
sys.path.insert(0, str(EXAMPLE_DIR.parent.parent))

from kompyla.compiler.ingest import ingest_raw
from kompyla.compiler.linker import rebuild_master_index
from kompyla.storage.index import MetaIndex
from kompyla.storage.layout import KBLayout

PAGES = [
    {
        "slug": "pyproject_toml",
        "title": "pyproject.toml",
        "page_type": "article",
        "confidence": 0.95,
        "tags": ["configuration", "pep517", "pep518"],
    },
    {
        "slug": "virtual_environments",
        "title": "Virtual Environments",
        "page_type": "concept",
        "confidence": 0.92,
        "tags": ["virtualenv", "isolation"],
    },
    {
        "slug": "publishing_to_pypi",
        "title": "Publishing to PyPI",
        "page_type": "guide",
        "confidence": 0.93,
        "tags": ["pypi", "distribution"],
    },
    {
        "slug": "pip_and_dependencies",
        "title": "pip and Dependencies",
        "page_type": "article",
        "confidence": 0.90,
        "tags": ["pip", "dependencies"],
    },
]


def main() -> None:
    layout = KBLayout(EXAMPLE_DIR)
    layout.create()
    index = MetaIndex(layout.meta_db, layout.root)

    # Register the raw source document as compiled (pages are pre-built)
    ingest_raw(layout, index)
    raw_doc = layout.raw / "pypa_overview.md"
    if raw_doc.exists():
        index.mark_compiled(raw_doc)

    # Register the pre-compiled wiki pages
    for page in PAGES:
        wpath = layout.wiki / f"{page['slug']}.md"
        if wpath.exists():
            index.upsert_page(
                title=page["title"],
                wiki_path=wpath,
                page_type=page["page_type"],
                sources=["raw/pypa_overview.md"],
                confidence=page["confidence"],
                tags=page["tags"],
            )

    rebuild_master_index(layout, index)
    index.close()

    print(f"Index built at {layout.meta_db}")
    print(f"Master index at {layout.index_file}")
    print()
    print("Browse the KB:")
    print(f"  kompyla serve --kb {EXAMPLE_DIR}")
    print(f"  kompyla status --kb {EXAMPLE_DIR}")
    print(f'  kompyla query "How do I publish a package?" --kb {EXAMPLE_DIR}')


if __name__ == "__main__":
    main()
