"""The species university (BGA's blank "fac-generic" tile, a species chosen on taking it) comes back to the association board at every break while a species
is free, even when both players already have one (BGA does: 800966139 move 110). The other universities come back only while a player lacks that kind."""
from ark_nova.engine import association, breaks
from ark_nova.engine.game import start_game
from ark_nova.engine.state import GameConfig, SeedSpec, Token


def _game():
    st = start_game(GameConfig(marine_worlds=True, player_ids=["1", "2"], maps=["1", "1"], base_projects=["P101", "P102", "P103"]), SeedSpec(tail_seed=1))
    st.board_tokens = [t for t in st.board_tokens if t.location != "association_4"]          # (every university taken from the board)
    return st


def _on_board(st):
    return sorted(t.type for t in st.board_tokens if t.location == "association_4")


def test_the_species_university_comes_back_when_both_players_have_one():
    st = _game()
    st.players[0].tokens.append(Token(900, "fac-science-bird", "university_1"))
    st.players[1].tokens.append(Token(901, "fac-science-marine", "university_1"))
    breaks._replenish_board(st)
    assert "fac-generic" in _on_board(st)


def test_a_fixed_university_that_both_players_have_does_not_come_back():
    st = _game()
    for i, p in enumerate(st.players):
        p.tokens.append(Token(910 + i, "fac-rep-hand", "university_1"))
    breaks._replenish_board(st)
    assert "fac-rep-hand" not in _on_board(st) and {"fac-science-rep", "fac-science-science", "fac-generic"} <= set(_on_board(st))


def test_no_species_university_when_every_species_is_taken():
    st = _game()
    for i, c in enumerate(association.category_pool(st)):
        st.players[i % 2].tokens.append(Token(920 + i, f"fac-science-{c}", f"university_{i // 2 + 1}"))
    assert not association.category_pool(st)
    breaks._replenish_board(st)
    assert "fac-generic" not in _on_board(st)
