"""Jede eingebaute Karte zählt genau einmal, egal wie oft Windows sie nennt."""

from officorama.last.domain.cards import Card, borrowing, engine_of, luid_of, total_memory

GIB = 1024**3
RTX = Card(0x19240, "RTX", 16 * GIB)
AGAIN = Card(0x2195C, "RTX", 16 * GIB)
"""Sieht aus wie `RTX`: dieselbe Karte noch einmal oder eine zweite, je nach Indikatoren."""
PROCESSOR = Card(0x31000, "Karte im Prozessor", GIB // 2)


def test_the_same_card_with_two_ids_counts_once() -> None:
    assert total_memory([RTX, AGAIN], {RTX.luid}) == 16 * GIB
    assert total_memory([AGAIN, RTX], {RTX.luid}) == 16 * GIB


def test_the_same_card_named_twice_with_one_id_counts_once() -> None:
    assert total_memory([RTX, RTX], {RTX.luid}) == 16 * GIB
    assert total_memory([RTX, RTX], set()) == 16 * GIB


def test_two_equal_cards_both_count() -> None:
    assert total_memory([RTX, AGAIN], {RTX.luid, AGAIN.luid}) == 32 * GIB


def test_without_counters_every_id_counts() -> None:
    assert total_memory([RTX, AGAIN, PROCESSOR], set()) == 32 * GIB + GIB // 2


def test_the_card_in_the_processor_counts_even_without_a_counter() -> None:
    both = 16 * GIB + GIB // 2
    assert total_memory([RTX, AGAIN, PROCESSOR], {RTX.luid, PROCESSOR.luid}) == both
    assert total_memory([RTX, AGAIN, PROCESSOR], {RTX.luid}) == both


def test_counters_of_other_cards_change_nothing() -> None:
    assert total_memory([RTX, AGAIN], {0x999}) == 32 * GIB


def test_no_card_has_no_memory() -> None:
    assert total_memory([], set()) == 0
    assert total_memory([], {RTX.luid}) == 0


def test_graphics_that_only_borrow_memory_have_none_of_their_own() -> None:
    intel = Card(0x41000, "Intel UHD Graphics", 128 * 1024 * 1024)
    assert total_memory([intel], {intel.luid}) == 0
    assert total_memory([intel, RTX], {intel.luid, RTX.luid}) == 16 * GIB
    # Was darauf belegt ist, lässt die Messung ebenso weg.
    assert borrowing([intel, RTX, PROCESSOR]) == {intel.luid}


def test_the_same_kind_of_engine_on_two_cards_is_two_engines() -> None:
    first = engine_of("pid_24220_luid_0x00000000_0x00019240_phys_0_eng_0_engtype_3D")
    second = engine_of("pid_24220_luid_0x00000000_0x00031000_phys_0_eng_0_engtype_3D")
    elsewhere = engine_of("pid_7_luid_0x00000000_0x00019240_phys_0_eng_0_engtype_3D")
    assert first != second
    assert first == elsewhere == "luid_0x00000000_0x00019240_phys_0_eng_0_engtype_3D"
    assert engine_of("anders") == "anders"


def test_the_id_is_read_from_the_name_of_a_counter() -> None:
    assert luid_of("luid_0x00000000_0x00019240_phys_0") == RTX.luid
    assert luid_of("luid_0x00000001_0x0002195C_phys_0") == (1 << 32) + AGAIN.luid
    assert luid_of("_Total") is None
