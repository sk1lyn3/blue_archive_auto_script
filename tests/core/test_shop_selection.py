"""Selection invariants when a profile sees a different shop catalog."""

import json
from types import SimpleNamespace

from core.config.config_set import ConfigSet
from core.config.shop import migrate_shop_selection


def test_move_only_the_unambiguous_selected_offers():
    ap, book, lost = ["30AP", 15], ["Book", 5, "creditpoints"], ["Removed", 20]
    old = [ap, book, lost]
    assert migrate_shop_selection([1, 1, 1], old, [book, ["New", 1], ap]) == [1, 0, 1]
    for other in (["Book", 6, "creditpoints"], ["Book", 5, "pyroxene"], ["New", 5, "creditpoints"]):
        assert migrate_shop_selection([1, 1, 0], old, [other, ap]) == [0, 1]


def test_duplicate_slots_are_not_exchanged():
    a, b = ["A", 1], ["B", 2]
    assert migrate_shop_selection([0, 1, 1], [a, a, b], [a, a, b]) == [0, 1, 1]
    assert migrate_shop_selection([0, 1, 1], [a, a, b], [a, b, a]) == [0, 1, 0]
    assert migrate_shop_selection([0, 1, 1], [a, a, b], [b, a]) == [1, 0]
    assert migrate_shop_selection([1, 1], [b, a], [a, b, a]) == [0, 1, 0]


def test_legacy_and_malformed_slots():
    current = [["A", 1], ["B", 2]]
    assert migrate_shop_selection([1, 0], [], current) == [1, 0]
    assert migrate_shop_selection([1, 2], [], current) == [1, 0]
    assert migrate_shop_selection([1, 0, 1], [], current) == [0, 0]
    assert migrate_shop_selection([1], current, current) == [0, 0]
    assert migrate_shop_selection([1, 1], None, current) == [0, 0]
    assert migrate_shop_selection(None, [], current) == [0, 0]


def test_migration_is_persisted_once_and_preserves_unrelated_settings(tmp_path, monkeypatch):
    a, b = ["A", 1], ["B", 2]
    current = [b, ["New", 3], a]
    monkeypatch.setattr(ConfigSet, "static_config", SimpleNamespace(
        common_shop_price_list={"CN": current}, tactical_challenge_shop_price_list={"CN": [a, b]}))
    (tmp_path / "profile.json").write_text('{"name": "AIO"}', encoding="utf-8")
    path = tmp_path / "config.json"
    raw = {"server": "官服", "CommonShopList": [1, 1], "CommonShopCatalog": [a, b],
           "TacticalChallengeShopList": [0, 1], "custom": {"key": [7]}}
    path.write_text(json.dumps(raw), encoding="utf-8")
    first = ConfigSet(str(tmp_path))
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved == {**raw, "CommonShopCatalog": current, "CommonShopList": [1, 0, 1],
                     "TacticalChallengeShopCatalog": [a, b]}
    assert first.config.CommonShopList == [1, 0, 1]
    assert ConfigSet(str(tmp_path)).config == first.config
    assert json.loads((tmp_path / "config.json.bak").read_text(encoding="utf-8")) == raw
