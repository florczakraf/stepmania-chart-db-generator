import argparse
import json
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

from sm_db_gen.db import Chart, LazyStorage


def _get_parser():
    parser = argparse.ArgumentParser(
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        description="Merge one StepMania chart database into another",
    )
    parser.add_argument(
        "--from",
        type=Path,
        required=True,
        dest="source_db",
        help="Path to the source database directory to merge from",
    )
    parser.add_argument(
        "--to",
        type=Path,
        required=True,
        dest="target_db",
        help="Path to the target database directory to merge into (will be overwritten)",
    )

    return parser


def iter_charts(db_path: Path) -> Iterator[Chart]:
    charts_dir = db_path / "charts"
    if not charts_dir.exists():
        return

    for chart_file in charts_dir.rglob("*.json"):
        yield Chart(**json.loads(chart_file.read_text()))


def iter_songs(db_path: Path) -> Iterator[list[Chart]]:
    songs = defaultdict(list)

    for chart in iter_charts(db_path):
        key = frozenset(getattr(chart, "diffs", ())) or frozenset((chart.hash,))
        songs[key].append(chart)

    yield from songs.values()


def merge_databases(source_db: Path, target_db: Path) -> None:
    if not source_db.exists():
        raise FileNotFoundError(f"Source database not found: {source_db}")

    if not target_db.exists():
        raise FileNotFoundError(f"Target database not found: {target_db}")

    print(f"Loading target database from: {target_db}")
    target_storage = LazyStorage.from_disk(target_db)
    print(f"  Target - Packs: {target_storage.num_packs}, Charts: {target_storage.num_charts}")

    print(f"\nMerging charts from: {source_db}")
    merged = 0
    for charts in iter_songs(source_db):
        target_storage.add_song(charts)
        merged += len(charts)
    print(f"  Merged {merged} charts")

    print(f"\nSaving merged database to: {target_db}")
    target_storage.to_disk(target_db)

    print("\nMerge complete!")


def main():
    parser = _get_parser()
    args = parser.parse_args()

    merge_databases(
        source_db=args.source_db,
        target_db=args.target_db,
    )


if __name__ == "__main__":
    main()
