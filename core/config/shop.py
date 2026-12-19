"""Shop selection invariants shared by profile initialization and purchase tasks."""

SHOP_CONFIG_SPECS = (
    ("TacticalChallengeShopList", "TacticalChallengeShopCatalog", "tactical_challenge_shop_price_list"),
    ("CommonShopList", "CommonShopCatalog", "common_shop_price_list"),
)


def migrate_shop_selection(selection, previous, current):
    """Keep only selected offers that match by name, price and currency."""
    result = [0] * len(current)
    if previous == []:
        # Older profiles have no snapshot. Only an equal-sized list has a baseline.
        previous = current
    if not isinstance(selection, list) or not isinstance(previous, list) or len(selection) != len(previous):
        return result
    for index, bit in enumerate(selection):
        if type(bit) not in (int, float) or bit != 1:
            continue
        offer = previous[index]
        old = [i for i, row in enumerate(previous) if row == offer]
        new = [i for i, row in enumerate(current) if row == offer]
        if old == new:
            result[index] = 1
        elif len(old) == len(new) == 1:
            result[new[0]] = 1
    return result


def refresh_shop_settings(baas) -> bool:
    """Pick up a confirmation made after scheduler startup, only at a shop task boundary."""
    try:
        latest = baas.config_set.read_snapshot()
    except (OSError, ValueError, TypeError) as exc:
        baas.logger.warning(f"Skipping shop: could not read the saved purchase list ({exc}).")
        return False
    if latest.server != baas.config.server or baas.config_set.get_server_mode(latest.server) != baas.server:
        baas.logger.warning("Skipping shop: the profile server changed. Restart the scheduler first.")
        return False
    for list_key, catalog_key, _ in SHOP_CONFIG_SPECS:
        setattr(baas.config, list_key, getattr(latest, list_key))
        setattr(baas.config, catalog_key, getattr(latest, catalog_key))
    baas.config.CommonShopRefreshTime = latest.CommonShopRefreshTime
    baas.config.TacticalChallengeShopRefreshTime = latest.TacticalChallengeShopRefreshTime
    return True


def shop_needs_review(selection, snapshot, current) -> bool:
    """An empty selection is safe to resize. Never guess a selected item's new index."""
    if not isinstance(selection, list) or all(value == 0 for value in selection):
        return False
    return (
        not current
        or len(selection) != len(current)
        or any(type(value) not in (int, float) or value not in (0, 1) for value in selection)
        or (isinstance(snapshot, list) and len(snapshot) > 0 and snapshot != current)
    )
