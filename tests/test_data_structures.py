import pytest

from core.data_structures import PlayQueue, SongCache, Stack
from core.models import Song, make_key, normalize_key
from core.playlist import FavoriteList, Player, Playlist


def test_make_key_normalization():
    assert make_key("  Bon   Iver ", "HOLOCENE ") == "bon iver | holocene"
    assert normalize_key("Bon Iver|Holocene") == "bon iver | holocene"
    assert normalize_key(" bon iver  |  holocene ") == "bon iver | holocene"
    assert Song(title="Holocene", artist="Bon Iver").key == "bon iver | holocene"


def test_song_cache_get_put_has_and_stats():
    cache = SongCache()
    assert cache.get("Bon Iver | Holocene") is None
    cache.put("Bon Iver | Holocene", {"title": "Holocene"})
    assert cache.has("bon iver|holocene")
    assert "BON IVER | HOLOCENE" in cache
    assert cache.get(" bon  iver | holocene")["title"] == "Holocene"
    stats = cache.stats()
    assert stats["hits"] == 1 and stats["misses"] == 1 and stats["size"] == 1


def test_song_cache_fields():
    cache = SongCache()
    assert cache.get_field("a | b", "similar") is None
    cache.set_field("a | b", "similar", [1, 2], title="b", artist="a")
    assert cache.get_field("A | B", "similar") == [1, 2]
    assert cache.get("a | b")["title"] == "b"
    assert cache.get_field("a | b", "tags") is None  # field belum diisi -> miss


def test_stack_lifo_and_empty():
    stack = Stack()
    assert stack.is_empty() and stack.size() == 0
    with pytest.raises(IndexError):
        stack.pop()
    with pytest.raises(IndexError):
        stack.peek()
    for x in (1, 2, 3):
        stack.push(x)
    assert stack.peek() == 3
    assert [stack.pop(), stack.pop(), stack.pop()] == [3, 2, 1]
    assert stack.is_empty()


def test_stack_maxsize_keeps_latest():
    stack = Stack(maxsize=5)
    for i in range(8):
        stack.push(i)
    assert stack.size() == 5
    assert stack.to_list() == [7, 6, 5, 4, 3]


def test_queue_fifo_and_empty():
    queue = PlayQueue()
    with pytest.raises(IndexError):
        queue.dequeue()
    with pytest.raises(IndexError):
        queue.peek()
    for x in "abc":
        queue.enqueue(x)
    assert queue.peek() == "a" and queue.size() == 3
    assert [queue.dequeue(), queue.dequeue()] == ["a", "b"]
    assert queue.to_list() == ["c"]
    queue.clear()
    assert queue.is_empty()


def _song(title, artist="X"):
    return {"title": title, "artist": artist}


def test_playlist_duplicate_remove_undo_position():
    pl = Playlist()
    assert pl.add(_song("A"))[0]
    assert pl.add(_song("B"))[0]
    assert pl.add(_song("C"))[0]
    assert not pl.add(_song("a"))[0], "duplikat (case-insensitive) harus ditolak"
    removed = pl.remove(1)
    assert removed["title"] == "B" and [s["title"] for s in pl.items] == ["A", "C"]
    pl.remove(0)
    assert [s["title"] for s in pl.items] == ["C"]
    assert pl.undo()["title"] == "A"          # LIFO: yang terakhir dihapus kembali dulu
    assert pl.undo()["title"] == "B"
    assert [s["title"] for s in pl.items] == ["A", "B", "C"]
    assert pl.undo() is None and not pl.can_undo()
    assert pl.remove(99) is None


def test_playlist_search_binary():
    pl = Playlist()
    for t in ["Happy", "Holocene", "Numb", "Hati-Hati di Jalan"]:
        pl.add(_song(t))
    assert [s["title"] for s in pl.search("h")] == ["Happy", "Hati-Hati di Jalan", "Holocene"]
    assert [s["title"] for s in pl.search("numb", prefix=False)] == ["Numb"]
    assert pl.search("nu", prefix=False) == []


def test_favorite_list_limit_and_dedup():
    favs = FavoriteList(max_size=2)
    assert favs.add(_song("A"))[0]
    assert not favs.add(_song(" a "))[0]
    assert favs.add(_song("B"))[0]
    assert not favs.add(_song("C"))[0]
    assert favs.remove(0)["title"] == "A"
    assert favs.add(_song("A"))[0]


def test_player_queue_flow():
    player = Player()
    assert player.play_next() is None
    player.enqueue_many([_song("A"), _song("B")])
    assert player.play_next()["title"] == "A"
    assert player.now_playing["title"] == "A"
    assert player.queue.size() == 1
