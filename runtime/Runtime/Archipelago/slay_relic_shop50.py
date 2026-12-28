"""Market relics. Persist the offer identity, never the quoted price or a UI token."""
import random

from slay_expedition import lang, records, transaction
from slay_performance import invalidate
from slay_relic_expansion import owned


def _data(s, c):
    return records(s, c).setdefault("spire_market", {})


def _read(s, c):
    return s.state(c).get("rooms", {}).get("expedition", {}).get("spire_market", {})


def _token(s, c):
    state = s.state(c)
    if c.slay_config.get("game_mode") == "endless":
        return len(state.get("endless", {}).get("history", ()))
    path = state.get("chosen", ())
    return path[-1] if path else 0


def _floor(s, c):
    token = _token(s, c)
    data = _data(s, c)
    if data.get("floor") != token:
        data.update(floor=token, counters={}, offers={})
    return data


def progress(s, c, key):
    data = _read(s, c)
    if key == "spire_10":
        return lamp_minerals(s, c)
    if key == "spire_45":
        return data.get("spent", 0)
    if data.get("floor") != _token(s, c):
        return 0
    return data.get("counters", {}).get(key, 0)


def acquired(s, c, key):
    if key == "spire_45":
        _data(s, c)["spent"] = 0


def gear_target(c):
    return 800 if c.slay_config.get("nightmare") else 1000


def _spend(s, c, cost):
    if cost <= 0 or not owned(s, c, "spire_45"):
        return
    data = _data(s, c)
    data["spent"] = min(gear_target(c), data.get("spent", 0) + cost)
    if data["spent"] >= gear_target(c):
        gear = records(s, c)["gear"]
        relics = gear["relics"]
        if "spire_45_plus" in relics:
            relics.remove("spire_45")
        else:
            relics[relics.index("spire_45")] = "spire_45_plus"
        sources = gear.setdefault("relic_effect_ownership", {})
        sources.setdefault("spire_45_plus", sources.pop("spire_45", []))
        invalidate(c)


def _credit(s, c, value):
    rooms = s.state(c).setdefault("rooms", {})
    rooms["credit_bonus"] = int(rooms.get("credit_bonus", 0)) + value
    invalidate(c)


def _limited(s, c, key, amount, limit):
    if not owned(s, c, key):
        return
    counts = _floor(s, c)["counters"]
    if counts.get(key, 0) < limit:
        counts[key] = counts.get(key, 0) + 1
        _credit(s, c, amount)


def enter(s, c):
    # A background warm-up or post-purchase frame is not a visit.
    if owned(s, c, "spire_03") and not progress(s, c, "spire_03") and s.credits(c) < 200:
        transaction(s, c, lambda: _limited(s, c, "spire_03", 80, 1))


def discarded_support(s, c):
    _limited(s, c, "spire_05", 100, 2)


def refreshed(s, c):
    # A free refresh can cost zero and leave the price counter at zero as well.
    return bool(_read(s, c).get("refreshed"))


def lamp_minerals(s, c):
    return 130 * _read(s, c).get("lamp", 0)


def settle_lamp(s, c):
    data = _data(s, c)
    data.pop("lamp", None)
    data.pop("refreshed", None)


def refresh(s, c, cost):
    data = _floor(s, c)
    data["refreshed"] = True
    data["offers"] = {}
    if owned(s, c, "spire_08"):
        nonce = s.state(c).get("shop_reroll_nonce", 0)
        seed = f"{c.slay_config.get('run_seed')}:wax:{data['floor']}:{nonce}"
        if random.Random(seed).random() < 0.5:
            data["offers"]["wax_roll"] = seed
    _spend(s, c, cost)


def _coupon(s, c, name):
    eco = records(s, c).get("shop_economy", {})
    return name in eco.get("coupon_items", ()) and owned(s, c, "discount_coupon")


def _wax_price(price):
    return max(1, (price * 7 + 19) // 20)


def discounted(s, c, name, price):
    if not price:
        return price
    if name.startswith("relic::") and owned(s, c, "spire_11"):
        price = max(1, price * 3 // 4)
    market = _read(s, c)
    offers = market.get("offers", {})
    if name in (offers.get("wax"), offers.get("tag")) and market.get("floor") == _token(s, c):
        # A floor change can carry locked merchandise but not an old discount.
        if name == offers.get("wax") and owned(s, c, "spire_08"):
            price = _wax_price(price)
        if name == offers.get("tag") and owned(s, c, "spire_04"):
            price = max(1, price // 2)
    return price


def install(s):
    # Late binding covers specialist commanders and add-on technologies too.
    if getattr(s, "_spire_market_installed", False):
        return
    original = s.price_for_item

    def price(name, ctx=None, **kwargs):
        amount = original(name, ctx, **kwargs)
        if ctx is None or not s.state_ready(ctx):
            return amount
        return discounted(s, ctx, name, amount)

    s.price_for_item = price
    s._spire_market_installed = True


def apply_promotions(s, c, rows, quotes):
    """Pick only from real, unsold UI rows after race/commander filtering."""
    coin = owned(s, c, "counterfeit_coin")
    coupon = owned(s, c, "discount_coupon")
    if not (coin or coupon or owned(s, c, "spire_04") or owned(s, c, "spire_08")):
        return
    data = _floor(s, c)
    offers = data["offers"]
    prices = {r["itemId"]: r["price"] for r in rows
              if r["eligible"] and not r["bought"] and r["price"] > 0}
    if not prices:
        return
    if coin or coupon:
        from slay_adventure_shop import economy
        eco = economy(s, c)
        pending = eco.get("coupon_pending") if coupon else None
        missing = coin and eco.get("coin_top") not in {r["itemId"] for r in rows if r["eligible"] or r["bought"]}
        if pending or missing:
            def assign():
                if pending:
                    eco["coupon_items"] = random.Random(pending).sample(sorted(prices), min(2,len(prices)))
                    eco.pop("coupon_pending", None)
                if missing:
                    eco["coin_top"] = max(prices, key=prices.get)
                invalidate(c)
            transaction(s, c, assign)
            for row in rows:
                name = row["itemId"]
                if name in prices:
                    prices[name] = row["price"] = s.price_for_item(name,c)
                    token = row["token"]
                    quotes[token] = (name, row["price"], *quotes[token][2:])
    specials = {}
    if "wax_roll" in offers and owned(s, c, "spire_08"):
        names = sorted(n for n in prices if not _coupon(s, c, n))
        if names:
            wax = random.Random(offers["wax_roll"] + ":offer").choice(names)
            specials["wax"] = wax
            prices[wax] = _wax_price(prices[wax])
    if not data["counters"].get("spire_04") and not offers.get("tag") and owned(s, c, "spire_04"):
        specials["tag"] = min(prices, key=lambda n: (prices[n], n))
    if specials:
        def commit():
            offers.update(specials)
            offers.pop("wax_roll", None)
            invalidate(c)
        transaction(s, c, commit)
    for row in rows:
        name = row["itemId"]
        labels = []
        if coupon and name in eco.get("coupon_items", ()):
            labels.append(lang("Coupon · 50% off", "折扣券 · 半价"))
        if coin and name == eco.get("coin_top"):
            labels.append(lang("Counterfeit Coin · 30% off", "假币 · 七折"))
        if offers.get("wax") == name and owned(s, c, "spire_08"):
            labels.append(lang("Wax Seal · 65% off", "封蜡印 · 三五折"))
        if offers.get("tag") == name and owned(s, c, "spire_04"):
            labels.append(lang("Price Gun · 50% off", "价签枪 · 半价"))
        if labels and not row["bought"]:
            row["description"] = " / ".join(labels) + "\n" + row.get("description", "")
            if name in specials.values():
                price = row["price"] = s.price_for_item(name, c)
                token = row["token"]
                quotes[token] = (name, price, *quotes[token][2:])


def checkout(s, c, name, price, purchase):
    """Run inside the original transaction. Snapshot eligibility before granting the item."""
    bag = owned(s, c, "spire_01") and s.credits(c) - price < 100
    spending = owned(s, c, "spire_45")
    data = _read(s, c)
    offers = data.get("offers", {}) if data.get("floor") == _token(s, c) else {}
    tag = name == offers.get("tag") and owned(s, c, "spire_04")
    wax = name == offers.get("wax") and owned(s, c, "spire_08")
    lamp = (tag or wax or _coupon(s, c, name)) and owned(s, c, "spire_10")
    result = purchase()
    if result[0]:
        if tag:
            _floor(s, c)["counters"]["spire_04"] = 1
            offers.pop("tag", None)
        if wax:
            offers.pop("wax", None)
        if lamp:
            data = _data(s, c)
            data["lamp"] = data.get("lamp", 0) + 1
            _credit(s, c, 50)
        if bag:
            _limited(s, c, "spire_01", 45, 2)
        if spending:
            _spend(s, c, price)
    return result
