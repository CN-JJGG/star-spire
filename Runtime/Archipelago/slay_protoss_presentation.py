"""Present local Protoss goods through the launcher's actual icon/detail paths."""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent


def icon_asset(name):
    """Return an existing local PNG, or None when this is not an expansion item.

    The theme and command cards resolve incoming icons by basename under
    ASSETS/icons. The packaged copies there retain the native DDS pixels.
    Reading the authored PNG directly also supports a custom SLAY_UI_ASSETS.
    """
    from slay_protoss_expansion import canonical_item, specs
    row = specs().get(canonical_item(name))
    if row is None:
        return None
    authored = ROOT / row['ui_icon']
    assets = Path(os.environ.get('SLAY_UI_ASSETS', str(ROOT / 'slay_assets')))
    common = assets / 'icons' / authored.name
    return str(authored if authored.is_file() else common) if authored.is_file() or common.is_file() else None


def related_items(s, ctx, unit, previous=()):
    """Merge authored local/shared research without requiring an AP item code.

    Local research intentionally uses ItemData.code=None: it must not consume
    an Archipelago bitfield. The AP parent index is built before these rows
    exist, so detail presentation reads the authoritative requires_any edges.
    """
    from slay_protoss_expansion import canonical_item, catalog
    unit = canonical_item(unit)
    data = catalog()
    children = [name for section in (data['items'], data.get('shared', {}))
                for name, row in section.items()
                if row.get('kind') != 'unit' and unit in row.get('requires_any', ())]
    if not children:
        return list(previous)
    counts = s._logic_owned_item_counts(ctx)
    table = s._item_table()
    result = list(previous)
    seen = {name for name, _ in result}
    for name in children:
        if name in table and name not in seen:
            result.append((name, int(counts.get(name, 0))))
            seen.add(name)
    return result


def install(s):
    """Install after slay_protoss_expansion has registered its metadata rows."""
    if getattr(s, '_protoss_presentation_installed', False):
        return
    s._protoss_presentation_installed = True
    from functools import wraps
    import slay_features
    from slay_protoss_expansion import specs
    previous_icon = s.shop_entry_icon

    @wraps(previous_icon)
    def icon(name):
        return icon_asset(name) or previous_icon(name)

    s.shop_entry_icon = icon
    for name in specs():
        asset = icon_asset(name)
        if asset:
            s._AP_ITEM_DOCS.setdefault(name, {})['icon'] = asset
    previous_related = slay_features._unit_tech_rows

    @wraps(previous_related)
    def related(ctx, unit):
        return related_items(s, ctx, unit, previous_related(ctx, unit))

    slay_features._unit_tech_rows = related


def install_ui(ui):
    """Install after slay_theme loads slay_command_ui; retain canonical paths.

    This also covers cards constructed without an incoming icon, and prevents
    custom asset-directory settings from hiding an authored local PNG.
    """
    if getattr(ui, '_protoss_presentation_installed', False):
        return
    ui._protoss_presentation_installed = True
    from functools import wraps
    from slay_protoss_expansion import specs
    previous = ui.local_icon

    @wraps(previous)
    def local_icon(item, source='', category=''):
        return icon_asset(item) or previous(item, source, category)

    ui.local_icon = local_icon
    ui.ICON_MAP.update({name: Path(row['ui_icon']).name for name, row in specs().items()})
