"""Chinese presentation for Slay 1.0.2; identifiers and persisted data stay unchanged."""
from __future__ import annotations

import ast
from functools import lru_cache
import importlib.abc
import importlib.machinery
import json
import os
import re
import sys
from pathlib import Path

RESOURCE = Path(__file__).with_name("slay_zhcn.json")
DATA = json.loads(RESOURCE.read_text(encoding="utf-8"))
TRANSLATIONS = DATA["translations"]
TRANSLATIONS.update({'Supplies':'物资','Support':'支援','Allows the next tier of armor and weapon upgrades to be purchased during a mission.':'允许在关卡中研究下一级武器和护甲升级。'})
TRANSLATIONS.update({'Potions':'消耗品','Potion':'消耗品','Consumables':'消耗品','Consumable':'消耗品','Relics':'遗物'})

LANGUAGE_FILE = Path(os.environ.get("SLAY_DATA_DIR") or os.environ.get("SLAY_PORTABLE_ROOT") or str(Path(__file__).parent)) / "Config/slay_language.json"
try:
    locale = str(json.loads(LANGUAGE_FILE.read_text(encoding="utf-8-sig")).get("language", "zhCN"))
    LANGUAGE = "enUS" if locale.strip().replace("-", "").replace("_", "").casefold() == "enus" else "zhCN"
except (OSError, ValueError, TypeError):
    LANGUAGE = "zhCN"
_ENGLISH = {v: k for k, v in TRANSLATIONS.items() if v and re.search(r"[\u4e00-\u9fff]", v)}
_ENGLISH.update({"冒险设置":"Adventure Settings", "关卡路线":"Mission Route", "运行日志":"Log", "冒险配置":"Adventure Configuration", "指挥官简报":"Commander Briefing", "玩家名称":"Player Name", "存档名称":"Save Name", "留空自动命名":"Leave blank for an automatic name", "语言":"Language", "重启启动器后生效":"Restart the launcher to apply", "星区航线":"Sector Route", "可选":"Available", "已完成":"Completed", "高危":"High Risk", "未解锁":"Locked", "不可达":"Unavailable", "读取中":"Loading", "当前任务":"Current Mission", "军需品":"Relics", "从下向上推进 · 选定关卡后路线锁定 · 悬停查看奖励":"Advance upwards · Selecting a mission locks the route · Hover for rewards", "选择星际2安装目录":"Select StarCraft II Folder", "游戏目录：":"Game Folder: ", "集结部队 · 规划路线 · 挑战星区":"Assemble forces · Plan your route · Conquer the sector", "左侧切换分类，卡牌下方查看价格或持有数量。":"Select a category on the left. Prices and quantities appear below each card.", "该军需品的效果已生效。":"This relic is active.", "转到路径":"Go to Path", "使用此目录":"Use This Folder", "取消":"Cancel"})
_ENGLISH.update({'详情': 'Details', '上一页': 'Previous', '下一页': 'Next', '选择卡牌查看详情': 'Select a card to view details', '限时折扣': 'Limited-time Discount', '持有 ×': 'Owned ×', '返回航线': 'Return to Route', '已收录 ': 'Catalogued ', ' 种军需品': ' supply types', '正在读取冒险': 'Loading Adventure', '军需补给': 'Supply Depot', '军需品档案': 'Supply Inventory', '查看已获得的军需品、单位、升级与永久效果': 'View acquired supplies, units, upgrades and permanent effects', '当前分类暂无军需品。': 'No supplies in this category.', '冒险数据正在载入，请稍后再试。': 'Adventure data is loading. Please try again shortly.', '地图或模组数据已过期，请输入 /download_data 更新。': 'Map or mod data is out of date. Run /download_data to update.', '请选择星际2安装文件夹，目录内应包含 Versions 文件夹。': 'Select the StarCraft II installation folder containing Versions.', '找不到实际运行文件 SC2_x64.exe。': 'SC2_x64.exe could not be found.', '主 Mod': 'Main Mod', '战役地图': 'Campaign Maps', '选择安装文件夹，或在上方输入路径；支持多个盘符。': 'Select an installation folder or enter its path above. Multiple drives are supported.', '目录不存在，请检查路径。': 'Folder not found. Please check the path.', '  ·  Mod 与地图齐全': '  ·  Mods and maps ready', '  ·  缺少：': '  ·  Missing: ', '军需品': 'Supplies', '感谢参与方': 'Acknowledgements', '缩小': 'Zoom Out', '放大': 'Zoom In', '全部楼层': 'Fit All Floors', '冒险 ': 'Adventure ', '购买 ': 'Purchased ', '已获得': 'Acquired', '王枫': 'Wangfeng'})
_ENGLISH.update({'随机命名':'Random Name','当前折扣':'Current Discounts'})
_ENGLISH_PATTERN = re.compile("|".join(re.escape(k) for k in sorted(_ENGLISH, key=len, reverse=True)))
def save_language(language):
    LANGUAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
    LANGUAGE_FILE.write_text(json.dumps({"language": language}, ensure_ascii=False), encoding="utf-8")

_PHRASES = {k: v for k, v in TRANSLATIONS.items() if k and k != v}
def _phrase_pattern(phrases, depth=0):
    # Share prefixes to avoid scanning every full phrase at each display-word boundary.
    phrases = sorted(set(phrases), key=len, reverse=True)
    if depth >= 4:
        return '(?:' + '|'.join(re.escape(p) for p in phrases) + ')'
    groups = {}
    terminal = False
    for phrase in phrases:
        if not phrase:
            terminal = True
        else:
            groups.setdefault(phrase[0], []).append(phrase[1:])
    branches = [re.escape(first) + _phrase_pattern(rest, depth+1) for first, rest in groups.items()]
    if terminal:
        branches.append('')
    return '(?:' + '|'.join(branches) + ')'

_REPLACE = re.compile(r"(?<![A-Za-z0-9_])" + _phrase_pattern(k.casefold() for k in _PHRASES) + r"(?![A-Za-z0-9_])", re.IGNORECASE)
_FOLDED = {k.casefold(): v for k, v in _PHRASES.items()}
_TAGS = re.compile(r"(\[(?:/?(?:b|i|u|s|color|size|font|ref|sub|sup)|anchor)(?:=[^\]]*)?\])")
_PATTERNS = [(re.compile(p), v) for p, v in DATA.get("patterns", [])]
_DYNAMIC_TRANSLATIONS = {}
_DYNAMIC_REPLACE = None

# Apply complete authored paragraphs before composed labels are split into rows.
# Markup attribute values stay outside the matching surface.
_COMPLETE_BLOCKS = {}
_COMPLETE_BLOCK_PATTERN = None


def _refresh_complete_blocks():
    global _COMPLETE_BLOCKS, _COMPLETE_BLOCK_PATTERN
    _COMPLETE_BLOCKS = {key.casefold(): value for key, value in TRANSLATIONS.items()
                        if '\n' in key and len(key) > 40 and key != value}
    _COMPLETE_BLOCK_PATTERN = (re.compile(
        r'(?<![A-Za-z0-9_])' + _phrase_pattern(_COMPLETE_BLOCKS) + r'(?![A-Za-z0-9_])',
        re.IGNORECASE) if _COMPLETE_BLOCKS else None)


def _translate_complete_blocks(value):
    if '\n' not in value or _COMPLETE_BLOCK_PATTERN is None:
        return value
    parts = _TAGS.split(value)
    for index in range(0, len(parts), 2):
        parts[index] = _COMPLETE_BLOCK_PATTERN.sub(
            lambda match: _COMPLETE_BLOCKS[match.group(0).casefold()], parts[index])
    return ''.join(parts)


_refresh_complete_blocks()



def register_translations(rows):
    """Register whole runtime phrases before generic fragment replacements.

    Updating TRANSLATIONS alone only covered bare exact strings. Tooltips add
    names, punctuation and markup around descriptions, so they also need a
    matcher for phrases registered after this module was imported.
    """
    global _DYNAMIC_REPLACE, _ENGLISH_PATTERN
    TRANSLATIONS.update(rows)
    _refresh_complete_blocks()
    _DYNAMIC_TRANSLATIONS.update({key.casefold(): value for key, value in rows.items() if key and key != value})
    _DYNAMIC_REPLACE = re.compile(r'(?<![A-Za-z0-9_])(?:' +
        '|'.join(re.escape(key) for key in sorted(_DYNAMIC_TRANSLATIONS, key=len, reverse=True)) +
        r')(?![A-Za-z0-9_])', re.IGNORECASE) if _DYNAMIC_TRANSLATIONS else None
    _ENGLISH.update({value: key for key, value in rows.items() if value and re.search(r'[\u4e00-\u9fff]', value)})
    _ENGLISH_PATTERN = re.compile('|'.join(re.escape(key) for key in sorted(_ENGLISH, key=len, reverse=True)))
    _translate.cache_clear()



# Preserve exactly rendered player/cross-game nodes when a containing GUI label is localized.
# Keep the registry bounded like the translation cache; this stores display spans, never IDs.
_PROTECTED_DISPLAY = {}
_PROTECTED_PATTERN = None

def protect_display_text(value):
    global _PROTECTED_PATTERN
    if not value or value in _PROTECTED_DISPLAY:
        return value
    _PROTECTED_DISPLAY[value] = None
    while len(_PROTECTED_DISPLAY) > 256:
        _PROTECTED_DISPLAY.pop(next(iter(_PROTECTED_DISPLAY)))
    _PROTECTED_PATTERN = re.compile('(' + '|'.join(re.escape(s) for s in sorted(_PROTECTED_DISPLAY, key=len, reverse=True)) + ')')
    _translate.cache_clear()
    return value

def tr(value):
    if not isinstance(value, str):
        return value
    bilingual = {
        '语言 / Language': ('语言 / Language', 'Language / 语言'),
        'Language / 语言': ('语言 / Language', 'Language / 语言'),
        '重启启动器后生效 / Restart the launcher to apply.': ('重启启动器后生效 / Restart the launcher to apply.', 'Restart the launcher to apply. / 重启启动器后生效'),
        'Restart the launcher to apply. / 重启启动器后生效': ('重启启动器后生效 / Restart the launcher to apply.', 'Restart the launcher to apply. / 重启启动器后生效'),
    }
    if value in bilingual:
        return bilingual[value][1 if LANGUAGE == 'enUS' else 0]
    if value in _PROTECTED_DISPLAY:
        return value
    if LANGUAGE == "enUS":
        return "".join(part if _TAGS.fullmatch(part) else _ENGLISH_PATTERN.sub(lambda match: _ENGLISH[match.group()], part) for part in _TAGS.split(value))
    return _translate(value)


@lru_cache(maxsize=8192)
def _translate(value):
    """Translate visible text only; leave markup attributes and unknown text intact."""
    if not isinstance(value, str) or not value:
        return value
    if _PROTECTED_PATTERN is not None and _PROTECTED_PATTERN.search(value):
        parts = _PROTECTED_PATTERN.split(value)
        return "".join(part if part in _PROTECTED_DISPLAY else _translate(part) for part in parts)
    value=value.replace('奥兰','奥尔兰')
    if value in TRANSLATIONS:
        return TRANSLATIONS[value]
    value = _translate_complete_blocks(value)
    if '\n' in value and '[ref=' not in value:
        # Exact multi-paragraph translations were checked above. Cache individual composed rows.
        parts = re.split(r'(\r\n|\r|\n)', value)
        return ''.join(part if index % 2 else _translate(part) for index, part in enumerate(parts))
    parts = _TAGS.split(value)
    for index in range(0, len(parts), 2):
        part = parts[index]
        stripped = part.strip()
        if stripped in TRANSLATIONS:
            leading = len(part) - len(part.lstrip())
            trailing = len(part) - len(part.rstrip())
            parts[index] = part[:leading] + TRANSLATIONS[stripped] + (part[-trailing:] if trailing else "")
            continue
        if _DYNAMIC_REPLACE is not None:
            part = _DYNAMIC_REPLACE.sub(lambda match: _DYNAMIC_TRANSLATIONS[match.group(0).casefold()], part)
        for pattern, replacement in _PATTERNS:
            part = pattern.sub(replacement, part)
        parts[index] = _REPLACE.sub(lambda m: _FOLDED[m.group(0).casefold()], part)
    return "".join(parts)


def _wrap(node):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_slay_tr":
        return node
    return ast.copy_location(ast.Call(func=ast.Name(id="_slay_tr", ctx=ast.Load()), args=[node], keywords=[]), node)


class Presentation(ast.NodeTransformer):
    """Transform only widget presentation and explicit UI sinks at import time."""
    def visit_Call(self, node):
        self.generic_visit(node)
        name = getattr(node.func, "id", getattr(node.func, "attr", ""))
        if name in {"Label", "Button", "Spinner", "SpinnerOption", "MDLabel", "MDButtonText", "MDTextField", "Popup", "TextInput", "compact_text_input", "MissionButton", "HoverableButton", "MessageBoxLabel", "TooltipLabel", "ToolTip", "ServerToolTip", "MDDropDownItemText"}:
            for kw in node.keywords:
                if kw.arg in {"text", "title", "hint_text"} and not (name in {"TextInput", "compact_text_input"} and kw.arg == "text"):
                    kw.value = _wrap(kw.value)
        if name in {"field_label", "add_field", "show_error"} and node.args:
            node.args[0] = _wrap(node.args[0])
        if name == "gui_error" and len(node.args) > 1:
            node.args[0] = _wrap(node.args[0])
            node.args[1] = _wrap(node.args[1])
        if name == "set_busy" and len(node.args) > 1:
            node.args[1] = _wrap(node.args[1])
        if name == "load_file" and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "Builder":
            node = ast.copy_location(ast.Call(func=ast.Name(id="_slay_load_kv", ctx=ast.Load()), args=[ast.Name(id="Builder", ctx=ast.Load()), *node.args], keywords=node.keywords), node)
        return node

    def visit_Assign(self, node):
        self.generic_visit(node)
        if any(isinstance(t, ast.Name) and t.id == "purchase_widget" for t in node.targets) and isinstance(node.value, ast.Call):
            # Chinese price captions need wrapping at the existing button width.
            node.value.keywords.extend([
                ast.keyword(arg="text_size", value=ast.parse("(dp(92), None)", mode="eval").body),
                ast.keyword(arg="halign", value=ast.Constant(value="center")),
                ast.keyword(arg="font_size", value=ast.parse("dp(13)", mode="eval").body),
            ])
        def display_target(t):
            if not isinstance(t, ast.Attribute) or t.attr not in {"text", "title", "tooltip_text", "hint_text"}:
                return False
            # Text boxes carry server addresses, commands, saved seeds and numeric values.
            # They must never pass through a language dictionary.
            owner = ast.unparse(t.value)
            if t.attr == "text" and (owner in {"self", "cmdinput", "textinput"} or owner.endswith("_input") or "server_connect_bar" in owner):
                return False
            return True
        if any(display_target(t) for t in node.targets):
            node.value = _wrap(node.value)
        return node

    def visit_FunctionDef(self, node):
        self.generic_visit(node)
        if node.name == "make_spinner":
            # Both displayed choices and the reverse map must use the same labels.
            node.body.insert(0, ast.parse("labels = {key: _slay_tr(label) for key, label in labels.items()}").body[0])
        return node


def localized_tree(source, filename):
    tree = Presentation().visit(ast.parse(source, filename))
    # The module contains no GUI imports, preserving kvui's strict import order.
    imports = ast.parse("from slay_zhcn import tr as _slay_tr, load_kv as _slay_load_kv").body
    position = 0
    while position < len(tree.body) and (isinstance(tree.body[position], ast.ImportFrom) and tree.body[position].module == "__future__" or position == 0 and isinstance(tree.body[position], ast.Expr) and isinstance(tree.body[position].value, ast.Constant) and isinstance(tree.body[position].value.value, str)):
        position += 1
    tree.body[position:position] = imports
    return ast.fix_missing_locations(tree)


class _Loader(importlib.machinery.SourceFileLoader):
    def get_code(self, fullname):
        source = self.get_data(self.path).decode("utf-8-sig")
        return compile(localized_tree(source, self.path), self.path, "exec")

    def exec_module(self, module):
        super().exec_module(module)
        if module.__name__ == "kvui":
            import slay_messages
            slay_messages.install_kvui(module)
        if module.__name__ == "worlds.sc2.client":
            import slay_messages
            slay_messages.install_client(module)
        if module.__name__ == "worlds.sc2.client_gui":
            import slay_theme
            slay_theme.install(module)
            import slay_messages
            slay_messages.install_parser(module.SC2JSONtoKivyParser)


class _Finder(importlib.abc.MetaPathFinder):
    targets = {"kvui", "worlds.sc2.client", "worlds.sc2.client_gui", "worlds.sc2.slay_launcher", "slay_theme", "slay_command_ui"}

    def find_spec(self, fullname, path=None, target=None):
        if fullname not in self.targets:
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec and spec.origin and spec.origin.endswith(".py"):
            spec.loader = _Loader(fullname, spec.origin)
        return spec


def activate():
    if not any(isinstance(finder, _Finder) for finder in sys.meta_path):
        sys.meta_path.insert(0, _Finder())


def apply_runtime_updates(payload, ap_root):
    import hashlib
    import shutil
    payload, ap_root = Path(payload), Path(ap_root)
    updates = json.loads((payload / 'slay_runtime_updates.json').read_text(encoding='utf-8'))
    pending = []
    for update in updates:
        target = (ap_root / update['path']).resolve()
        if not target.is_relative_to(ap_root.resolve()):
            raise RuntimeError('Invalid runtime update path')
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        if digest == update['updated']:
            continue
        if digest not in update.get('originals', [update['original']]):
            raise RuntimeError('Runtime revision differs; preserving existing file: ' + update['path'])
        pending.append((target, update))
    for target, update in pending:
        backup = ap_root / 'SlayRuntimeOriginals' / update['path']
        if not backup.exists():
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup)
        target.write_bytes(update['source'].encode('utf-8'))

# Keep full factor sentences ahead of later dynamic proper-name replacements.
register_translations({key: value for key, value in TRANSLATIONS.items()
                       if key.startswith(('Dehaka and swarms of primal ', 'Dehaka leads waves of primal ')) or key == "Dehaka's Pack"})
