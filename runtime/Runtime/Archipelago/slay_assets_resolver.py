"""Semantic fallback for future supplies, using offline SC2 btn textures only."""
from functools import lru_cache
from pathlib import Path
import json

@lru_cache(maxsize=1)
def item_icon_index():
    return json.loads((Path(__file__).with_name("slay_assets")/"item_btn_icons.json").read_text("utf-8-sig"))

from urllib.parse import urlsplit, unquote
from hashlib import sha256

ASSETS = Path(__file__).with_name("slay_assets")


def asset_file(path: Path) -> Path | None:
    """Resolve an original image path to itself or its WebP replacement."""
    if path.is_file():
        return path
    resolved = path.resolve()
    if (resolved.is_relative_to(ASSETS.resolve())
            and resolved.suffix.lower() in {".png", ".jpg", ".jpeg"}):
        compressed = resolved.with_name(resolved.name + ".webp")
        if compressed.is_file():
            return compressed
    return None


def asset_file_exists(path: Path) -> bool:
    """Check logical image paths used in frames and SC2 texture keys."""
    return asset_file(path) is not None


def card_texture_key(path):
    path=Path(path).resolve()
    # Release images can be name.png.webp, while the SC2 DDS uses name.
    if path.suffix.lower() == ".webp" and path.with_suffix("").suffix.lower() in {".png", ".jpg", ".jpeg"}:
        path = path.with_suffix("")
    if path.parent==(ASSETS/"icons").resolve():return path.stem
    relative=path.relative_to(ASSETS.parent.resolve()).as_posix().casefold()
    return "local_"+sha256(relative.encode("utf-8")).hexdigest()[:24]

@lru_cache(maxsize=8192)
def local_item_icon(name, source):
    # Item documentation can point to a web asset or omit custom progression IDs.
    path = unquote(urlsplit(source).path) if source.startswith(("https://","http://")) else source
    if path:
        p = Path(path)
        for candidate in (ASSETS / p, ASSETS.parent / p, ASSETS / "icons" / p.name, ASSETS / "effects" / p.name):
            resolved = asset_file(candidate)
            if resolved is not None:
                return str(resolved)
    mapping = item_icon_index()
    mapped = mapping.get(name)
    if mapped and (ASSETS / "icons" / mapped).is_file():
        return str(ASSETS / "icons" / mapped)
    return str(ASSETS / "icons" / fallback_btn(name, "", mapping))

RULES=(
    (('mineral','credit','interest','bounty'), 'btn-ability-terran-mulesummon.png'),
    (('gas','vespene','fuel'), 'btn-building-terran-refinery.png'),
    (('kerrigan',),'btn-ability-kerrigan-revive.png'),
    (('research','evolution','upgrade'),'btn-building-zerg-evolutionchamber.png'),
    (('worker','drone'),'btn-unit-zerg-drone.png'),
    (('nuke','nuclear'),'btn-ability-terran-armnuke.png'),
    (('baneling',),'btn-unit-zerg-baneling.png'),
    (('heal','regenerat','repair'),'btn-ability-terran-repair.png'),
    (('energy',),'btn-ability-protoss-energyrecharge.png'),
    (('supply','logistic'),'btn-building-terran-supplydepot.png'),
    (('reroll','refresh'),'btn-ability-terran-scannersweep.png'),
    (('shield',),'btn-upgrade-protoss-shieldslevel1.png'),
    (('armor',),'btn-upgrade-terran-infantryarmorlevel1.png'),
    (('damage','weapon','attack'),'btn-upgrade-terran-infantryweaponslevel1.png'),
)
def fallback_btn(item,category,mapping):
    from pathlib import Path
    icons=Path(__file__).with_name('slay_assets')/'icons'
    text=(item+' '+category).casefold()
    for words,filename in RULES:
        if any(word in text for word in words) and (icons/filename).is_file():return filename
    # Use an actual race-appropriate supply/technology command button for unknown
    # future extension entries; today's complete catalog has explicit mappings.
    filename='btn-building-zerg-evolutionchamber.png' if 'zerg' in text else 'btn-building-protoss-cyberneticscore.png' if 'protoss' in text else 'btn-building-terran-armory.png'
    return filename


def effect_icon(effect_id):
    """Explicit offline icon for every registered mutation and blessing."""
    from functools import lru_cache
    return str(_effect_root() / _effect_icons().get(effect_id, 'effects/coop_mutators_randomicon.png'))


def _effect_root():
    from pathlib import Path
    return Path(__file__).with_name('slay_assets')


@lru_cache(maxsize=1)
def _effect_icons():
    import json
    return json.loads((_effect_root() / 'effect-icons.json').read_text('utf-8'))
