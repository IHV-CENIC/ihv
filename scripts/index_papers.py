from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))


def main() -> int:
    from ihv.indexer import index_papers

    parser = argparse.ArgumentParser(
        description=(
            "Incrementally index PDFs into Qdrant "
            "(extract -> chunk -> embed -> upsert)."
        ),
    )
    parser.add_argument("--papers-dir", default="papers")
    parser.add_argument("--qdrant-url", default="http://localhost:6333")
    parser.add_argument("--collection", default="ihv_chunks")
    parser.add_argument("--state", default="data/index_state.json")
    parser.add_argument("--embedding-model", default="BAAI/bge-base-en-v1.5")
    parser.add_argument("--target-tokens", type=int, default=900)
    parser.add_argument("--overlap-tokens", type=int, default=150)
    parser.add_argument("--max-files", type=int, default=0)

    args = parser.parse_args()

    max_files = args.max_files if args.max_files > 0 else None

    result = index_papers(
        papers_dir=Path(args.papers_dir),
        qdrant_url=args.qdrant_url,
        collection=args.collection,
        embedding_model=args.embedding_model,
        target_tokens=args.target_tokens,
        overlap_tokens=args.overlap_tokens,
        state_path=Path(args.state),
        max_files=max_files,
    )

    message = (
        "Indexed PDFs: processed={processed}, skipped={skipped}, "
        "collection={collection}, state={state_path}"
    )
    print(message.format(**result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
