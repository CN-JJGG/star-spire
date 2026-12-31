"""Supply-cache commands shared by the desktop session's room dispatcher."""
import slay_adventure_gear as gear
import slay_expedition as expedition
import slay_features as features

def cards(rules, ctx, mid, preview=False):
    from rewards import card_fields
    from inventory import item_visuals
    from slay_zhcn import tr

    cache = gear.supply_offers(rules, ctx, mid, preview=preview)
    choices = []
    for name in cache["offers"]:
        fields = card_fields(rules, ctx, name)
        kind, _ = gear.split(name)
        if kind:
            fields.update(item_visuals(rules, name))
            fields["group"] = "遗物" if name.startswith(gear.RELIC) else "消耗品"
        choices.append(dict(id=name, title=tr(rules.shop_entry_display_name(name)),
                            description=tr(rules.shop_entry_description(name)), **fields))
    return dict(mission=mid, title="军需补给点", layout="cards", preview=preview, unit=False, options=choices,
                navigation=[] if choices or preview else [dict(id="", title="完成补给")],
                refresh=dict(id="@reroll", count=int(not cache["rerolls"])) if not preview and gear.enabled(ctx) else None)

def claim(rules,ctx,mid,key):
    if not rules.can_launch(ctx,mid) or (rules.node(ctx,mid) or {}).get("room_type")!="chest":
        return False
    if key=="@reroll":
        return gear.reroll_supply(ctx,mid)
    offers=gear.supply_offers(rules,ctx,mid)["offers"]
    if key not in offers and not (key=="" and not offers):
        return False
    if not expedition.enabled(ctx):
        return features.claim_chest(ctx,mid,key or None)
    def apply():
        if key:
            if gear.split(key)[0]:
                from slay_relic_expansion import grant_cache_item
                if not grant_cache_item(rules,ctx,key):
                    return False
            else:
                expedition.grant(rules,ctx,[key])
        expedition.complete_room(rules,ctx,mid)
        return True
    return expedition.transaction(rules,ctx,apply)
