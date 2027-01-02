#!/usr/bin/env python3
"""Build and verify the portable Windows x64 ZIP under release/."""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "release"
EXE = "星际尖塔.exe"
NAME = "star-spire-win-x64"
WEB = "apps/web/dist"
AP = "runtime/Runtime/Archipelago"
ASSETS = f"{AP}/slay_assets"
PYTHON = "runtime/Runtime/Python/python.exe"
STUKOV_EXPERIMENTS = f"{AP}/slay_stukov_experiments"
CAST_GUIDES = ("docs/2.2-自动施法清单.md", "docs/2.2-保留手动清单.md")
FONT_SOURCE = "apps/web/src/fonts"
WEB_FONTS = (
    "SourceHanSansCN-Regular.otf",
    "SourceHanSansCN-Bold.otf",
    "Outfit-VariableFont_wght.ttf",
)
LOCAL_WEB_SOURCES = (
    "apps/web/src/ui/commander/Training.tsx", "apps/web/src/ui/commander/training.css",
    "apps/web/src/screens/facility/abathur.tsx",
    "apps/web/src/ui/assembly.tsx", "apps/web/src/ui/assembly.css",
    "apps/web/public/commander-stage/v1/abathur/scene.html",
    "apps/web/public/commander-stage/v1/abathur/scene.js",
    "apps/web/src/screens/facility/StukovLab.tsx",
    "apps/web/src/screens/facility/StukovCultivation.tsx",
    "apps/web/src/ui/OrbitPlanet.tsx",
    "apps/web/src/screens/setup/NightmareBriefing.tsx",
    "apps/web/src/ui/textHighlights.tsx",
    "apps/web/src/styles/fonts.css",
    *(f"{FONT_SOURCE}/{font}" for font in WEB_FONTS),
)
ABATHUR_BODIES = "roach hydralisk ravager mutalisk broodlord viper guardian devourer lurker leviathan brutalisk overlord drone swarmhost".split()
ABATHUR_FILES = (
    f"{AP}/slay_abathur.py", f"{AP}/slay_abathur_parts.py", f"{AP}/slay_assets/commanders/abathur_icon.png",
    f"{AP}/slay_assets/commanders/abathur.png",
    f"{ASSETS}/icons/btn-unit-zerg-brutalisk.png", f"{AP}/abathur_models/BrutaliskIcon.dds",
    *(f"{AP}/abathur_models/{body}-{mode}.{ext}" for body in ABATHUR_BODIES
      for mode in ("air", "land") for ext in ("json", "m3")),
    *(f"{AP}/abathur_models/{body}.dds" for body in [*ABATHUR_BODIES, "hooks", "tusks"] if body != "roach"),
)
EXPERIMENT_RUNTIME_MODULES = (*ABATHUR_FILES, f"{AP}/slay_stukov_lab.py", f"{AP}/slay_trigger_messages.py")
TACTICAL_FILES = (
    f"{AP}/slay_checkpoint_cards.py", f"{AP}/APRogue.galaxy",
    f"{AP}/APAdaptedCoop.galaxy", f"{AP}/slay_coop_four.py", f"{AP}/APRogueStukov.galaxy",
    f"{AP}/SpireBrood.xml", f"{AP}/SpireBrood.galaxy", "runtime/BattleUI/Imperial/APRogueMengsk.galaxy",
    f"{AP}/APRogueRelicExpansion.galaxy", f"{AP}/SlayBugfixes.xml", f"{AP}/SpireBuildVisuals.xml",
    f"{AP}/slay_hero_training.py", f"{AP}/hero_skills.json",
    *(f"{STUKOV_EXPERIMENTS}/Base.SC2Data/GameData/{name}.xml" for name in (
        "ZZZHeroTraining", "ZZZZCombatAutocast", "ZZCommandHotkeys", "HeroButtonData", "LarvaAdvancedMorphs",
        "GraftMatrixButtonData", "AscensionThreeSupportButtonData")),
    *(f"{STUKOV_EXPERIMENTS}/Base.SC2Data/Scripts/{name}" for name in (
        "HeroTraining.galaxy", "HeroTrainingIds.galaxy", "HeroTrainingCards.xml", "LarvaAdvancedCards.xml")),
    f"{AP}/slay_nova_campaign.py", f"{AP}/slay_nova_clocks.py", f"{AP}/slay_capture_objectives.py",
    f"{AP}/slay_campaign_dialogue.py", f"{AP}/slay_campaign_zh.json",
    f"{AP}/slay_native/CascLib.dll", f"{AP}/slay_native/CascLib-LICENSE.txt",
    *(p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "runtime/BattleUI/Imperial/Cards").glob("*.dds"))),
    f"{AP}/SlayImperial.xml", f"{AP}/SlayImperialSniper.xml",
    f"{AP}/slay_relic_catalog50.py", f"{AP}/slay_relic_shop50.py", f"{AP}/slay_relic_rewards50.py",
    f"{AP}/slay_relic_expansion.py", f"{AP}/SpireFieldRelics.galaxy", f"{AP}/SpireEconomyBehaviorData.xml",
    f"{AP}/slay_seven.py", f"{AP}/slay_seven_pickup.py", f"{AP}/SevenShell.xml", f"{AP}/SevenShell.galaxy",
    f"{AP}/SpireKerrigan.galaxy", f"{AP}/SpireKerriganTalents.galaxy", f"{AP}/SpireKerriganSwarm.galaxy",
    f"{AP}/SpireKerriganTalents.xml", f"{AP}/SpireKerriganSwarm.xml", f"{AP}/SpireKerriganZones.xml",
    f"{AP}/slay_kerrigan.py", f"{AP}/slay_kerrigan_catalog.py", f"{AP}/slay_kerrigan_combat.py", f"{AP}/slay_kerrigan_swarm.py", f"{AP}/slay_kerrigan_army.py", f"{AP}/slay_kerrigan_field.py", f"{AP}/slay_kerrigan_feedback.py",
    f"{AP}/SpireRaynor.galaxy", f"{AP}/slay_raynor_bar.py", f"{AP}/slay_raynor_bounty.py",
    *(f"{AP}/slay_tactical_icons/slay-consumable-button-{index}.dds" for index in (*range(2901,2944), *range(2960,2995))),
    f"{AP}/SpireTacticalSupplies.galaxy", f"{AP}/SpireTacticalSupplies.xml", f"{AP}/SpireCommandAndOdin.xml",
    f"{AP}/SpireSpearSupplies.galaxy",
    f"{AP}/SpireZergSupplies.galaxy", f"{AP}/SpireZergSupplies.xml",
    f"{AP}/SpireProtossSupplies.galaxy", f"{AP}/SpireProtossSupplies.xml",
    f"{AP}/slay_tactical_supplies.py", f"{AP}/slay_tactical_supplies.json",
    f"{AP}/slay_night_supplies.py", f"{AP}/SpireNightSupplies.galaxy",
    *(f"{AP}/slay_tactical_icons/slay-consumable-button-{index}.dds" for index in (*range(3001,3017),3019)),
    *(f"{AP}/slay_tactical_icons/slay-consumable-button-{index}.dds" for index in range(2801, 2821) if index != 2813),
    *(f"{AP}/slay_tactical_icons/slay-consumable-button-{index}.dds" for index in range(2821, 2837)),
    *(f"{AP}/slay_tactical_icons/slay-consumable-button-{index}.dds" for index in range(2851, 2863)),
    *(f"{AP}/slay_tactical_icons/slay-consumable-button-{index}.dds" for index in range(2871, 2880)),
)
STATE_PREFIXES = (
    "runtime/Config/", "runtime/Runs/", "runtime/Saves/", "runtime/Runtime/Logs/",
    f"{AP}/logs/", f"{AP}/SlayTheStarCraftPlayers/",
)
LICENSES = {
    "LICENSE": "LICENSE",
    "apps/host/Vendor/WebView2/LICENSE.txt": "licenses/WebView2-LICENSE.txt",
    "vendor/monohud/LICENSE": "licenses/monohud-LICENSE.txt",
    f"{FONT_SOURCE}/SourceHanSans-OFL.txt": "licenses/SourceHanSans-OFL.txt",
    f"{FONT_SOURCE}/Outfit-OFL.txt": "licenses/Outfit-OFL.txt",
}
REQUIRED = (
    *(f"{ASSETS}/wiki/{path}" for path in ("index.html", "styles.css", "app.js",
        "data/wiki-bundle.js", "data/wiki-data.json", "data/build-report.json")),
    f"{AP}/slay_launch.py", f"{AP}/slay_launch_api.py", f"{AP}/slay_launch_txn.py",
    f"{AP}/slay_mapcache.py", f"{AP}/slay_acquisitions.py", f"{AP}/slay_console_security.py",
    f"{AP}/SpireVoidCurse.galaxy", f"{AP}/SpireVoidCurse.xml", f"{AP}/SlayBugfixes.xml",
    f"{AP}/SpireHost.galaxy", f"{AP}/SpireBrood.galaxy",
    f"{AP}/slay_hotkey_profiles.py", f"{AP}/APRogueNovaRomance.galaxy",
    f"{AP}/APRogueMengskStatecraft.galaxy",
    f"{AP}/slay_stukov_heart/runtime/Base.SC2Data/Scripts/SlayStukovHeart.galaxy",
    f"{STUKOV_EXPERIMENTS}/Base.SC2Data/GameData/ZZCommandHotkeys.xml",
    *(f"{STUKOV_EXPERIMENTS}/{lang}.SC2Data/LocalizedData/GameHotkeys.txt" for lang in ("zhCN", "enUS")),
    "apps/web/src/data/run-names.json",
    EXE, "启动网页版.bat", "apps/host/Program.cs", "apps/web/src/App.tsx",
    f"{WEB}/index.html", f"{WEB}/VERSION.txt", "server/slay_web/__main__.py",
    "server/slay_web/fixtures/session.jsonl", PYTHON, "runtime/VERSION.txt",
    "runtime/session.py", "runtime/generate.py", "runtime/BattleUI/effects.py",
    f"{AP}/Generate.py", f"{AP}/SlayTheStarCraft.py", *TACTICAL_FILES,
    *EXPERIMENT_RUNTIME_MODULES, *LOCAL_WEB_SOURCES, *CAST_GUIDES,
    f"{WEB}/commander-stage/v1/contacts/player.js",
    *(f"{WEB}/commander-stage/v1/contacts/{name}.{ext}" for name in
      "horner swann stetmann hill tosh hanson valerian mira zeratul artanis kerrigan tychus stukov".split()
      for ext in ("bin","webp")),
    *(f"{WEB}/commander-stage/v1/Commanders/{name}" for name in (
        "abathur.json", "abathur.materials.json", "abathur.skin.gz", "bake/model-ao-abathur.bin",
        "portraits/abathur-avatar.webp", "portraits/abathur-bust.webp", "portraits/abathur-full.webp")),
    *(f"{STUKOV_EXPERIMENTS}/{family}_grafts.json" for family in ("wild", "combat", "worker")),
    f"{STUKOV_EXPERIMENTS}/Base.SC2Data/GameData/LabProduction.xml",
    f"{STUKOV_EXPERIMENTS}/Base.SC2Data/GameData/GoliathGrafts.xml",
    f"{STUKOV_EXPERIMENTS}/Base.SC2Data/Scripts/SpireGraftCombatCallbacks.galaxy",
)

SMOKE = '''
import asyncio, json, struct, sys, win32api
from pathlib import Path
from urllib.parse import quote

server = Path(sys.argv[1])
sys.path.insert(0, str(server))
sys.path.insert(1, str(server.parent / 'runtime'))
from aiohttp.test_utils import TestClient, TestServer
from slay_web.app import make_app
from slay_web import layout, process
import primal_chamber, slay_stukov_lab, slay_abathur_parts
import slay_nova_campaign, slay_nova_clocks, slay_hero_training
assert all(len(slay_hero_training.skills()[h]) == 18 for h in ("kerrigan", "stukov"))
import slay_relic_catalog50, slay_relic_rewards50, slay_relic_shop50
from xml.etree import ElementTree
relics = slay_relic_catalog50.relic_entries()
assert len(relics) == 52 and sum(not row.get('event_only') for row in relics.values()) == 50
ap = Path(slay_relic_catalog50.__file__).parent
import slay_mapcache, slay_checkpoint_cards
import slay_acquisitions, slay_console_security, slay_launch_txn
for module in (slay_acquisitions, slay_console_security, slay_launch_txn):
    assert Path(module.__file__).resolve().parent == ap.resolve()
for hook in ("_dark_skies_fleet", "_crucible_holdout", "_waking_ancient_victory"):
    assert callable(getattr(slay_mapcache, hook))
from types import SimpleNamespace
assert slay_checkpoint_cards._selection(SimpleNamespace(energy_max=4108, shield_max=19)) == (12, 3)
assert hasattr(slay_mapcache, '_purification_circuits')
assert 'void ST_Signal(' in (ap / 'APRogue.galaxy').read_text('utf8')
cast_path = slay_mapcache._STUKOV_EXPERIMENTS / 'Base.SC2Data/GameData' / slay_mapcache._AUTOCAST_FILE
casts = ElementTree.parse(cast_path)
links = {x.get('id') for x in casts.getroot() if x.tag.startswith('CAbil') and
         x.find("Flags[@index='AutoCast'][@value='1']") is not None}
assert len(links) >= 203 and {'AP_SpawnLarva', 'AP_Obliterate', 'AP_EMP', 'AP_Yamato'} <= links
assert all(set(ids) <= links for ids in slay_mapcache._AUTOCAST_OWNERS.values())
assert 'include "Scripts/SpireFieldRelics"' in (ap / 'APRogueRelicExpansion.galaxy').read_text('utf8')
assert 'bool SFConfig(' in (ap / 'SpireFieldRelics.galaxy').read_text('utf8')
buffs = ElementTree.parse(ap / 'SpireEconomyBehaviorData.xml')
for locale in ('zhCN', 'enUS'):
    strings = slay_relic_catalog50.native_strings(locale)
    for buff in buffs.findall('CBehaviorBuff'):
        if buff.get('id', '').startswith('SpireField') and buff.find("InfoFlags[@index='Hidden']") is None:
            assert buff.find('InfoIcon').get('value')
            assert all(strings[buff.find(k).get('value')] for k in ('Name', 'Tooltip'))
import slay_capture_objectives
assert "gt_NorthCC" in slay_capture_objectives._HANDLERS["ap_cutthroat"]
assert len(slay_nova_campaign.HANDOFF) == 6
assert slay_nova_campaign.ROSTER["Marine"][1] == "StalkerShakuras"

assert layout.is_complete(layout.portable_root())
release = (server.parent / 'runtime/VERSION.txt').read_text("utf-8-sig").strip()
info = win32api.GetFileVersionInfo(str(server.parent / "星际尖塔.exe"), chr(92))
assert info['FileVersionMS'] == sum(int(v) << shift for v, shift in zip(release.split("."), (16, 0))), '旧版 Windows 启动器'
assert info['FileVersionLS'] == 0 and layout.__version__ == release + '.0', '启动器与服务端版本不一致'
for script in ('session.py', 'generate.py'):
    assert process.resolve_script(script)[1] == layout.portable_root() / script
assert "goliath_mutalisk" in slay_stukov_lab.graft_recipes()

async def main():
    async with TestClient(TestServer(make_app(True))) as client:
        paths = ['/', '/VERSION.txt', '/api/health', '/theme/Blizzard/mainmenustars.png',
                 '/assets/commanders/raynor_icon.png', '/assets/wiki/index.html',
                 '/Runtime/Archipelago/slay_stukov_experiments/icons/btn-icon-infested-marine_zealot.png',
                 '/Runtime/Archipelago/slay_stukov_heart/icons/infestedgoliathicon.png']
        preview = '/Runtime/Archipelago/slay_dehaka_preview/model-preview/'
        paths.extend('/assets/icons/btn-unit-zerg-' + icon + '.png' for icon in
                     'brutalisk overlord@scbw drone swarmhost zergling ultralisk'.split())
        paths.extend('/commander-stage/v1/abathur/bodies/' + name + '.glb'
                     for name in 'hydralisk ravager mutalisk broodlord viper guardian devourer lurker leviathan brutalisk overlord drone swarmhost claws optic hooks tusks'.split())
        paths.extend('/assets/icons/btn-'+row['icon']+'.png' for row in slay_abathur_parts.PARTS.values())
        commander = '/commander-stage/v1/Commanders/'
        paths.extend(commander + name for name in ('abathur.skin.gz', 'abathur.materials.json', 'abathur.json', 'bake/model-ao-abathur.bin'))
        paths.extend(commander + 'portraits/abathur-' + crop + '.webp' for crop in ('full', 'avatar', 'bust'))
        import slay_abathur
        table = json.loads((slay_abathur.MODELS / 'roach-land.json').read_bytes())
        mounts = [key.replace(':', '-') for key in table['donors']]
        paths.extend('/commander-stage/v1/abathur/bodies/part-'+name+'.glb' for name in mounts)
        paths.extend(preview + name + '.json' for name in ('asset-manifest', 'anatomy-map', 'external-organ-manifest'))
        paths.extend('/commander-stage/v1/abathur/' + file for file in ('scene.html', 'scene.js', 'roach.glb', 'hydralisk.glb', 'mutalisk.glb'))
        paths.extend(preview + 'assets/' + model + '.glb' for model in
                     ('organ-brood_sac',))
        async with client.get('/api/experiments/abathur') as response:
            assert response.status == 200 and await response.json() == {"unlocked": False, "plan": None}
        paths.extend(sys.argv[2:])
        for path in paths:
            async with client.get(path) as response:
                assert response.status == 200, (path, response.status)
                if path == '/VERSION.txt':
                    assert (await response.text()).strip() == release
                if path == '/api/health':
                    assert (await response.json())["version"] == layout.__version__
        async with client.get('/api/experiments/stukov') as response:
            assert response.status == 200 and await response.json() == {"unlocked": False}
        async with client.get(preview + 'assets/glevig.glb') as response:
            assert response.status == 200 and response.content_type == 'model/gltf-binary'
            data = await response.read()
            magic, version, size, json_length = struct.unpack_from('<4sIII', data)
            assert (magic, version, size) == (b'glTF', 2, len(data))
            model = json.loads(data[20:20 + json_length])
            assert 'EXT_texture_webp' in model['extensionsRequired']
        pairs = [
            ('/commander-stage/v1/Commanders/vendor/three.module.js',
             '/Theme/Commanders/vendor/three.module.js', 'text/javascript'),
            ('/commander-stage/v1/Commanders/materials/sm_marine_emissive-emis1-0.png',
             '/theme/Commanders/materials/sm_marine_emissive-emis1-0.png', 'image/webp'),
            ('/Theme/Blizzard/mainmenustars.png', '/theme/Blizzard/mainmenustars.png.webp', 'image/webp'),
            ('/Runtime/Archipelago/slay_assets/events/snake.png', '/assets/events/snake.png.webp', 'image/webp'),
            ('/assets/events/war3_btnhornofcenarius.png',
             '/assets/events/war3_btnhornofcenarius.png.webp', 'image/webp'),
            ('/audio/terran.mp3', '/theme/Music/terran.mp3', 'audio/mpeg'),
            ('/assets/wiki/assets/icons/btn-unit-terran-battlecruiser.png',
             '/assets/icons/btn-unit-terran-battlecruiser.png', 'image/png'),
            ('/Runtime/Archipelago/slay_assets/wiki/assets/icons/btn-unit-terran-battlecruiser.png',
             '/assets/icons/btn-unit-terran-battlecruiser.png', 'image/png'),
        ]
        for alias, original, mime in pairs:
            alias, original = quote(alias), quote(original)
            async with client.get(alias, allow_redirects=False) as left, client.get(original) as right:
                assert left.status == right.status == 200, (alias, left.status, original, right.status)
                assert left.content_type == right.content_type == mime, (alias, left.content_type)
                assert await left.read() == await right.read(), alias
        async with client.post('/api/sessions', json={'run': '', 'fixtures': True}) as response:
            assert response.status == 200, response.status
            sid = (await response.json())['sid']
        async with client.get(f'/api/sessions/{sid}/frames?after=0&timeout=500') as response:
            frames = (await response.json())['frames']
            assert frames[0]['event'] == 'ready' and any(f['event'] == 'route' for f in frames)
        async with client.delete(f'/api/sessions/{sid}') as response:
            assert response.status == 200, response.status

asyncio.run(main())
'''


def runtime_file(path: str) -> bool:
    return (
        not path.startswith(STATE_PREFIXES)
        and path != f"{AP}/slay_the_starcraft_run.json"
        and not path.startswith(f"{AP}/slay_the_starcraft_state_")
        and path not in {f"{AP}/_persistent_storage.yaml", f"{AP}/host.yaml"}
        and not {"__pycache__", ".pytest_cache", ".mypy_cache"}.intersection(path.split("/"))
        and not path.endswith((".pyc", ".pyo", ".log"))
    )


def tracked_files(root: Path, *paths: str, include_local: bool = False) -> list[str]:
    flags = ["--cached", "--others", "--exclude-standard"] if include_local else []
    raw = subprocess.check_output(["git", "ls-files", "-z", *flags, "--", *paths], cwd=root)
    return sorted({path for path in raw.decode("utf-8").split("\0") if path})


def copy_sources(stage: Path) -> None:
    paths = tracked_files(ROOT, "apps", "server", "scripts", "docs", ".github", ".gitignore",
                          "AGENTS.md", "SOURCE-GUIDE.md", "README.md", "build-launcher.cmd")
    paths.extend(p for p in tracked_files(ROOT, "apps/web/src", "server", include_local=True)
                 if p.endswith((".ts", ".tsx", ".css", ".py", ".json")) and runtime_file(p))
    font_licenses = (path for path in LICENSES if path.startswith(f"{FONT_SOURCE}/"))
    for path in sorted({*paths, *LOCAL_WEB_SOURCES, *font_licenses, *CAST_GUIDES}):
        if path.startswith(("apps/web/public/assets/", "apps/web/public/theme/")):
            continue
        if path.startswith(("apps/web/public/audio/", "apps/web/public/commander-stage/")):
            # 大体积资源已有 dist 副本，源目录保留脚本及页面。
            if Path(path).suffix.lower() not in {".js", ".mjs", ".html", ".css"}:
                continue
        copy(ROOT / path, stage / path)
    for name in ("package-release.py", "build_wiki.py", "build_hero_training.py", "compress-release-models.mjs", "audit_nova_maps.py"):
        copy(ROOT / "scripts" / name, stage / "scripts" / name)
    copy(ROOT / "启动网页版.bat", stage / "启动网页版.bat")
    monohud = ROOT / "vendor/monohud"
    sources = tracked_files(monohud, "packages", "LICENSE")
    if not sources:
        sources = ["LICENSE", *(p.relative_to(monohud).as_posix() for p in (monohud / "packages").rglob("*")
                                if p.is_file() and not {"node_modules", ".git", ".cache"}.intersection(p.parts))]
    for path in sources:
        copy(monohud / path, stage / "vendor/monohud" / path)


def copy(source: Path, target: Path) -> None:
    if not source.is_file() or source.is_symlink():
        raise ValueError(f"缺少普通文件：{source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def build(work: Path) -> Path:
    if not shutil.which("npm.cmd"):
        raise ValueError("找不到 npm，请先安装 Node.js 和前端构建依赖")
    print("构建 Web 前端与 Windows x64 启动器", flush=True)
    subprocess.run(["cmd.exe", "/d", "/c", "npm.cmd", "run", "build"], cwd=ROOT / "apps/web", check=True)
    publish = work / "publish"
    sdk = Path(os.environ.get("DOTNET_ROOT", "")) / "dotnet.exe"
    dotnet = str(sdk.resolve()) if sdk.is_absolute() and sdk.is_file() else "dotnet"
    if int(subprocess.check_output([dotnet, "--version"], cwd=ROOT).split(b".")[0]) < 8:
        raise ValueError("请设置 DOTNET_ROOT 指向 .NET 8 或更高版本的 SDK")
    subprocess.run([
        dotnet, "publish", "apps/host/Launcher.csproj", "-c", "Release", "-r", "win-x64",
        "--self-contained", "false", "-p:RepositoryLauncher=true", "-p:CopyLauncherToRepository=false",
        "--artifacts-path", str(work / "dotnet"), "-o", str(publish),
    ], cwd=ROOT, check=True)
    return publish / EXE


def write_aliases(root: Path, aliases: dict[str, str]) -> None:
    if aliases:
        (root / ".asset-aliases.json").write_text(json.dumps(aliases, sort_keys=True), encoding="utf-8")


def deduplicate_dist(web: Path, theme: Path, folder: str, prefix: str, canonical: str) -> None:
    root = web / folder
    aliases = {}
    for file in sorted((root / prefix).rglob("*")):
        if not file.is_file():
            continue
        relative = file.relative_to(root / prefix)
        original = theme / canonical / relative
        if original.is_file() and original.read_bytes() == file.read_bytes():
            aliases[file.relative_to(root).as_posix()] = relative.as_posix()
            file.unlink()
    write_aliases(root, aliases)


def deduplicate_wiki(assets: Path) -> None:
    # Retain the game atlas for filesystem consumers. Only alias Wiki images with equal bytes.
    images = sorted(file for file in (assets / "wiki/assets").rglob("*")
                    if file.is_file() and file.suffix.lower() in {".png", ".jpg", ".jpeg"})
    sizes = {file.stat().st_size for file in images}
    candidates = defaultdict(list)

    def fingerprint(file: Path) -> tuple[str, bytes]:
        with file.open("rb") as stream:
            return file.suffix.lower(), file_digest(stream, "sha256").digest()

    for file in sorted(assets.rglob("*")):
        if (not file.is_relative_to(assets / "wiki") and file.is_file()
                and file.suffix.lower() in {".png", ".jpg", ".jpeg"} and file.stat().st_size in sizes):
            candidates[fingerprint(file)].append(file)

    aliases = {}
    for file in images:
        for original in candidates.get(fingerprint(file), ()):
            if original.read_bytes() == file.read_bytes():
                aliases[file.relative_to(assets).as_posix()] = original.relative_to(assets).as_posix()
                file.unlink()
                break
    write_aliases(assets, aliases)


def read_aliases(root: Path) -> dict[str, str]:
    file = root / ".asset-aliases.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
DATA_TEXTURE = re.compile(
    r"(?:^|[_-])(?:norm(?:al)?|nm|alpha\d*|masks?|ao|occlusion|roughness|metallic|height|cavity|noise)(?:[_-]|$)",
    re.IGNORECASE,
)


def encode_art(file: Path) -> tuple[str, str] | None:
    from PIL import Image

    # Append the new suffix to avoid collisions between foo.png and foo.jpg.
    target = file.with_name(file.name + ".webp")
    if target.exists():
        raise ValueError(f"WebP 目标已存在：{target}")
    with Image.open(file) as image:
        if getattr(image, "n_frames", 1) != 1 or image.mode not in {"1", "L", "LA", "P", "RGB", "RGBA"}:
            return None
        # Preserve data channels and 76 px high-frequency icons from the comparison.
        lossless = bool(DATA_TEXTURE.search(file.stem)) or image.size == (76, 76)
        if lossless and file.suffix.lower() in {".jpg", ".jpeg"}:
            return None
        has_alpha = "A" in image.getbands() or "transparency" in image.info
        pixels = image.convert("RGBA" if has_alpha else "RGB")
        with BytesIO() as stream:
            pixels.save(stream, format="WEBP", quality=100 if lossless else 90, method=6,
                        lossless=lossless, alpha_quality=100, exact=lossless,
                        icc_profile=image.info.get("icc_profile") or b"", exif=image.info.get("exif") or b"")
            if stream.tell() >= file.stat().st_size:
                return None
            target.write_bytes(stream.getvalue())
    file.unlink()
    return ("lossless" if lossless else "q90", target.name)


def compress_art(root: Path, include) -> dict[str, str]:
    files = sorted(file for file in root.rglob("*") if file.is_file()
                   and file.suffix.lower() in IMAGE_SUFFIXES and include(file.relative_to(root)))
    compressed = {}
    modes = defaultdict(int)
    with ThreadPoolExecutor(max_workers=min(os.cpu_count() or 1, 4)) as pool:
        for file, result in zip(files, pool.map(encode_art, files)):
            if result is not None:
                mode, name = result
                compressed[file.relative_to(root).as_posix()] = file.with_name(name).relative_to(root).as_posix()
                modes[mode] += 1
    print(f"{root.name} WebP: {dict(sorted(modes.items()))}, 保留 {len(files) - len(compressed)}", flush=True)
    return compressed


def compress_models(stage: Path, work: Path) -> None:
    tool = work / "model-tools"
    tool.mkdir()
    script = "compress-release-models.mjs"
    copy(ROOT / "scripts" / script, tool / script)
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        raise ValueError("找不到 npm，请安装 Node.js 22+ 后重新打包")
    subprocess.run([
        npm, "install", "--prefer-offline", "--fetch-retries=1", "--no-audit", "--no-fund", "--no-save", "--no-package-lock",
        "@gltf-transform/core@4.5.1", "@gltf-transform/extensions@4.5.1",
        "@gltf-transform/functions@4.5.1", "sharp@0.35.6",
    ], cwd=tool, check=True)
    subprocess.run(["node", str(tool / script), str(stage / AP / "slay_dehaka_preview/model-preview/assets")],
                   check=True)


def compress_release(stage: Path, work: Path) -> None:
    from PIL import features

    if not features.check("webp"):
        raise ValueError("打包机需要支持 WebP 的 Pillow（python -m pip install Pillow==11.3.0）")
    print("压缩发行暂存区的 GLB 和 Web 图像", flush=True)
    theme, assets = stage / "runtime/Theme", stage / ASSETS
    dist_stage = stage / WEB / "commander-stage"
    with ThreadPoolExecutor(max_workers=1) as pool:
        models = pool.submit(compress_models, stage, work)
        theme_images = compress_art(theme, lambda _: True)
        stage_images = compress_art(dist_stage, lambda _: True)
        # The game and Python use the native icon/effect paths. Expansion, BattleUI,
        # package and other runtime trees are outside the browser image allowlist.
        asset_images = compress_art(assets, lambda path: len(path.parts) == 1 or path.parts[0] in {
            "commanders", "events", "planets", "wiki",
        })
        models.result()

    write_aliases(theme, theme_images)
    dist_aliases = read_aliases(dist_stage)
    write_aliases(dist_stage, {
        key: theme_images.get(f"Commanders/{value}", f"Commanders/{value}").removeprefix("Commanders/")
        for key, value in dist_aliases.items()
    })
    # Keep distinct manifests for dist-local and Theme-backed targets.
    write_aliases(dist_stage / "v1", {key.removeprefix("v1/"): value.removeprefix("v1/")
                                      for key, value in stage_images.items()})

    asset_aliases = {key: asset_images.get(value, value) for key, value in read_aliases(assets).items()}
    asset_aliases.update(asset_images)
    write_aliases(assets, asset_aliases)
    # A classic script provides final, relative file URLs without fetch or an HTTP server.
    offline = {key.removeprefix("wiki/"): quote(posixpath.relpath(value, "wiki"))
               for key, value in asset_aliases.items() if key.startswith("wiki/")}
    if offline:
        script = assets / "wiki/app.js"
        script.write_bytes(f"window.__WIKI_ASSET_ALIASES__ = {json.dumps(offline, sort_keys=True)};\n"
                           .encode("utf-8") + script.read_bytes())


def wiki_files() -> list[str]:
    """Only ship the current standalone pages, data exports and referenced artwork."""
    base = f"{ASSETS}/wiki"
    data = json.loads((ROOT / base / "data/wiki-data.json").read_text("utf8"))
    files = {"index.html", "app.js", "styles.css", "打开Wiki.cmd", "README.txt",
             "units.html", "tech.html", "blessings.html", "mutations.html", "mechanics.html",
             "data/wiki-data.json", "data/wiki-bundle.js", "data/item-quality.json", "data/build-report.json",
             "assets/FONT-LICENSE.txt", "assets/NotoSansCJKsc-Regular.otf", data["cover"], data["planet"]}
    files.update(row["icon"] for row in data["rows"] if row.get("icon"))
    files.update(f"data/{'consumables' if k == 'supports' else k}.csv" for k in data["sections"])
    for name in files:
        if not (ROOT / base / name).resolve().is_relative_to((ROOT / base).resolve()):
            raise ValueError(f"无效 Wiki 路径 {name}")
    return [f"{base}/{name}" for name in sorted(files)]


def stage_release(stage: Path, launcher: Path) -> None:
    # Generate from this checkout. The Wiki also needs the new, not-yet-tracked icons and CSV files.
    subprocess.run([str(ROOT / PYTHON), "-B", "-X", "utf8", "scripts/build_wiki.py"], cwd=ROOT, check=True)
    print("复制运行时、HTTP 服务和前端产物", flush=True)
    experiment_files = tracked_files(ROOT, STUKOV_EXPERIMENTS, include_local=True)
    experiment_files.extend(p for p in tracked_files(ROOT, "runtime", include_local=True)
                            if p.endswith((".py", ".galaxy", ".xml", ".SC2Layout", ".SC2Style")))
    for path in sorted({*tracked_files(ROOT, "runtime"), *TACTICAL_FILES, *EXPERIMENT_RUNTIME_MODULES, *experiment_files}):
        if runtime_file(path) and not path.startswith(f"{ASSETS}/wiki/"):
            copy(ROOT / path, stage / path)
    for path in wiki_files():
        copy(ROOT / path, stage / path)
    copy_sources(stage)
    for source, destination in LICENSES.items():
        copy(ROOT / source, stage / destination)
    copy(launcher, stage / EXE)
    dist = ROOT / WEB
    for path in ("index.html", "VERSION.txt"):
        copy(dist / path, stage / WEB / path)
    for folder in ("static", "audio", "commander-stage"):
        shutil.copytree(dist / folder, stage / WEB / folder)
    theme = stage / "runtime/Theme"
    for path in REQUIRED:
        if not (stage / path).is_file():
            raise ValueError(f"发行物缺少 {path}")
    # Check built assets before duplicate files are replaced by Theme aliases.
    deduplicate_dist(stage / WEB, theme, "commander-stage", "v1/Commanders", "Commanders")
    deduplicate_dist(stage / WEB, theme, "audio", "", "Music")
    deduplicate_wiki(stage / ASSETS)
    version = (stage / "runtime/VERSION.txt").read_text("utf-8-sig").strip()
    if not re.fullmatch(r"[0-9]+[.][0-9]+", version):
        raise ValueError(f"无效的发行版本号 {version!r}")
    for path in (f"{WEB}/VERSION.txt", "apps/web/public/VERSION.txt"):
        if (stage / path).read_text("utf-8-sig").strip() != version:
            raise ValueError(f"{path} 与运行时版本不一致，请重新构建前端")
    if json.loads((stage / "apps/web/package.json").read_bytes())["version"] != version + ".0":
        raise ValueError("前端项目版本与运行时不一致")
    for path in ("SlayTheStarCraft.py", "worlds/sc2/slay_launcher.py", "worlds/sc2/slay_the_starcraft.py"):
        if f'PACKAGE_VERSION = "{version}"' not in (stage / AP / path).read_text("utf-8-sig").splitlines():
            raise ValueError(f"旅程版本不一致 {path}")


def built_fonts(dist: Path) -> list[Path]:
    html = (dist / "index.html").read_text(encoding="utf-8")
    styles = re.findall(r"/static/[\w.-]+\.css", html)
    css = "\n".join((dist / path.lstrip("/")).read_text(encoding="utf-8") for path in styles)
    assets = {Path(path.lstrip("/")) for path in re.findall(r"/static/[\w.-]+\.(?:otf|ttf)", css)}
    fonts = []
    for source in map(Path, WEB_FONTS):
        matches = [dist / asset for asset in assets
                   if asset.stem.startswith(source.stem + "-") and asset.suffix == source.suffix]
        if len(matches) != 1 or not matches[0].is_file():
            raise ValueError(f"前端产物缺少字体 {source.name}，请重新构建前端")
        fonts.extend(matches)
    return fonts


def web_entry(dist: Path) -> Path:
    # Vite can emit several index-*.js files. Verify the module the browser opens.
    html = (dist / "index.html").read_text(encoding="utf-8")
    match = re.search(r'<script\b[^>]*\bsrc="(/static/[\w.-]+\.js)"', html)
    if not match:
        raise ValueError("发行版缺少前端入口脚本")
    entry = dist / match[1].lstrip("/")
    bundle = entry.read_text(encoding="utf-8")
    if not all(key in bundle for key in ("facility/leviathan", "launch_status", "journeyName")):
        raise ValueError("发行版前端缺少利维坦导航、旅程名称或启动状态，请重新构建前端")
    # Vite can split the shared map and story chart into a separate module.
    chunks = re.findall(r'"(?:/?static/|\./)([\w.-]+\.js)"', bundle)
    if "cancel_launch" not in bundle and not any(
        "cancel_launch" in (entry.parent / chunk).read_text(encoding="utf-8")
        for chunk in dict.fromkeys(chunks)
    ):
        raise ValueError("发行版前端缺少取消启动操作，请重新构建前端")
    return entry


def verify(stage: Path) -> None:
    for name in tracked_files(ROOT, "runtime", "server", "apps/web/src", include_local=True):
        if runtime_file(name) and name.endswith((".py", ".galaxy", ".xml", ".SC2Layout", ".SC2Style", ".tsx", ".ts")):
            if (stage / name).read_bytes() != (ROOT / name).read_bytes():
                raise ValueError(f"发行文件与源码不一致 {name}")
    for path in (stage / "runtime").rglob("*"):
        if path.is_file() and not runtime_file(path.relative_to(stage).as_posix()):
            raise ValueError(f"发行物包含本地状态 {path}")
    # Incremental packages can inherit stale XML even if the launcher starts.
    for name in REQUIRED:
        if not (stage / name).is_file() and not name.startswith(ASSETS + "/"):
            raise ValueError(f"发行物缺少 {name}")
    for source in (ROOT / STUKOV_EXPERIMENTS).rglob("*.xml"):
        relative = source.relative_to(ROOT)
        if (stage / relative).read_bytes().replace(b"\r\n", b"\n") != source.read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError(f"发行物游戏数据版本不一致 {relative}")
    dist = stage / WEB
    files = [web_entry(dist), next((dist / "audio").glob("*.wav")),
             dist / "commander-stage/v1/Commanders/stage.js", *built_fonts(dist)]
    env = {key: value for key, value in os.environ.items() if key.upper() not in {
        "SLAY_PORTABLE_ROOT", "SLAY_DIST", "SLAY_PYTHON", "PYTHONPATH", "PYTHONHOME",
    }}
    print("用包内 Python 验证 HTTP、离线回放及静态资源", flush=True)
    subprocess.run([
        str(stage / PYTHON), "-B", "-X", "utf8", "-c", SMOKE, str(stage / "server"),
        *("/" + file.relative_to(dist).as_posix() for file in files),
    ], cwd=stage, env=env, timeout=60, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-build", action="store_true", help="用现有 apps/web/dist 与仓库根启动器")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("请在 Windows 上运行，以验证包内解释器")
    OUTPUT.mkdir(exist_ok=True)
    try:
        with TemporaryDirectory(prefix=".package-", dir=OUTPUT) as tmp:
            work = Path(tmp)
            stage = work / NAME
            launcher = ROOT / EXE if args.no_build else build(work)
            stage_release(stage, launcher)
            compress_release(stage, work)
            verify(stage)
            print("生成 ZIP", flush=True)
            pending = work / f"{NAME}.zip"
            with ZipFile(pending, "w", compression=ZIP_DEFLATED, compresslevel=3) as archive:
                for path in sorted(stage.rglob("*")):
                    if path.is_file():
                        archive.write(path, PurePosixPath(NAME, *path.relative_to(stage).parts).as_posix())
            with ZipFile(pending) as archive:
                bad = archive.testzip()
                if bad:
                    raise ValueError(f"ZIP 校验失败 {bad}")
            target = OUTPUT / pending.name
            pending.replace(target)
            with target.open("rb") as stream:
                digest = file_digest(stream, "sha256").hexdigest()
            # These two established download names must never point at different builds.
            version = (stage / "runtime/VERSION.txt").read_text("utf-8-sig").strip()
            for filename in (target.name, f"星际尖塔{version}-最新版整包.zip", f"星际尖塔{version}-最新版启动器.zip"):
                archive_path = OUTPUT / filename
                if archive_path != target:
                    copy_path = work / filename
                    shutil.copyfile(target, copy_path)
                    with copy_path.open("rb") as stream:
                        if file_digest(stream, "sha256").hexdigest() != digest:
                            raise ValueError(f"发行包复制校验失败 {filename}")
                    copy_path.replace(archive_path)
                checksum = work / (filename + ".sha256")
                checksum.write_text(f"{digest}  {filename}\n", encoding="utf-8")
                checksum.replace(OUTPUT / checksum.name)
        print(f"{target} ({target.stat().st_size / 2**20:.1f} MiB)")
    except (OSError, ValueError, StopIteration, subprocess.SubprocessError) as error:
        print(f"打包失败：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
