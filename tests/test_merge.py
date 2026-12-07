import json
from pathlib import Path

import pytest

from sm_db_gen.db import Chart, InMemStorage
from sm_db_gen.merge import iter_songs, merge_databases

HASH_A = "aa" * 8
HASH_B = "bb" * 8
HASH_C = "cc" * 8


def make_chart(
    hash_v3: str,
    pack_name: str,
    *,
    title: str = "Song",
    artist: str = "Artist",
    packs: set[str] | None = None,
    diffs: set[str] | None = None,
    diff: str = "Easy",
    diff_number: int = 1,
) -> Chart:
    return Chart(
        title=title,
        titletranslit="",
        artist=artist,
        artisttranslit="",
        subtitle="",
        subtitletranslit="",
        steps_type="dance-single",
        diff=diff,
        diff_number=diff_number,
        pack_name=pack_name,
        hash=hash_v3,
        packs=packs or {pack_name},
        diffs=diffs or {hash_v3},
    )


def write_db(path: Path, songs: list[list[Chart]]) -> None:
    storage = InMemStorage()
    for song in songs:
        storage.add_song(song)
    storage.to_disk(path)


def read_pack(path: Path, pack_name: str) -> set[str]:
    return set(json.loads((path / "packs" / f"{pack_name}.json").read_text()))


def test_iter_songs_groups_charts_by_simfile(tmp_path):
    source_db = tmp_path / "source"
    song_a = [
        make_chart(HASH_A, "pack", diffs={HASH_A, HASH_B}),
        make_chart(HASH_B, "pack", diffs={HASH_A, HASH_B}),
    ]
    song_b = [make_chart(HASH_C, "pack")]
    write_db(source_db, [song_a, song_b])

    songs = list(iter_songs(source_db))

    assert sorted(sorted(chart.hash for chart in song) for song in songs) == sorted([[HASH_A, HASH_B], [HASH_C]])


def test_merge_adds_source_charts_and_packs(tmp_path):
    source_db = tmp_path / "source"
    target_db = tmp_path / "target"

    source_song = [
        make_chart(HASH_A, "Source Pack", title="Source A", packs={"Source Pack", "Shared Pack"}),
        make_chart(HASH_B, "Source Pack", title="Source B"),
    ]
    source_song[0].diffs = {HASH_A, HASH_B}
    source_song[1].diffs = {HASH_A, HASH_B}
    write_db(source_db, [source_song])

    target_chart = make_chart(HASH_A, "Target Pack", title="Target A")
    target_only_chart = make_chart(HASH_C, "Target Pack", title="Target C")
    write_db(target_db, [[target_chart], [target_only_chart]])

    merge_databases(source_db, target_db)

    merged = InMemStorage.from_disk(target_db)

    assert merged.num_charts == 3
    assert merged.num_packs == 3

    chart_a = merged.get_chart(HASH_A)
    assert chart_a.title == "Target A"
    assert chart_a.packs == {"Target Pack", "Source Pack", "Shared Pack"}
    assert chart_a.diffs == {HASH_A, HASH_B}

    chart_b = merged.get_chart(HASH_B)
    assert chart_b.title == "Source B"
    assert chart_b.packs == {"Source Pack"}
    assert chart_b.diffs == {HASH_A, HASH_B}

    assert merged.get_chart(HASH_C).title == "Target C"

    assert read_pack(target_db, "Target Pack") == {HASH_A, HASH_C}
    assert read_pack(target_db, "Source Pack") == {HASH_A, HASH_B}
    assert read_pack(target_db, "Shared Pack") == {HASH_A}


def test_merge_is_idempotent(tmp_path):
    source_db = tmp_path / "source"
    target_db = tmp_path / "target"

    source_song = [
        make_chart(HASH_A, "Source Pack", title="Source A"),
        make_chart(HASH_B, "Source Pack", title="Source B"),
    ]
    write_db(source_db, [source_song])
    write_db(target_db, [[make_chart(HASH_A, "Target Pack", title="Target A")]])

    merge_databases(source_db, target_db)
    first = InMemStorage.from_disk(target_db)

    merge_databases(source_db, target_db)
    second = InMemStorage.from_disk(target_db)

    assert second.num_charts == first.num_charts == 2
    assert second.num_packs == first.num_packs == 2
    assert second.get_chart(HASH_A).packs == first.get_chart(HASH_A).packs
    assert second.get_chart(HASH_A).diffs == first.get_chart(HASH_A).diffs
    assert read_pack(target_db, "Target Pack") == {HASH_A}
    assert read_pack(target_db, "Source Pack") == {HASH_A, HASH_B}


@pytest.mark.parametrize(
    ("source_exists", "target_exists"),
    [(False, True), (True, False)],
)
def test_merge_requires_both_databases(tmp_path, source_exists, target_exists):
    source_db = tmp_path / "source"
    target_db = tmp_path / "target"

    if source_exists:
        write_db(source_db, [[make_chart(HASH_A, "pack")]])
    if target_exists:
        write_db(target_db, [[make_chart(HASH_B, "pack")]])

    with pytest.raises(FileNotFoundError):
        merge_databases(source_db, target_db)
