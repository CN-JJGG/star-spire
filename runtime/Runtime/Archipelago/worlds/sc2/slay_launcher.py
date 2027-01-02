

















from __future__ import annotations



import datetime as _dt

import json

import logging
import math

import os

import shutil

import socket

import subprocess

import sys

import threading

import time

from pathlib import Path

from typing import Any



PACKAGE_VERSION = "2.2"

LAUNCHER_ENV = "SLAY_LAUNCHER_MODE"

RUN_DIR_ENV = "SLAY_RUN_DIR"

PORTABLE_ROOT_ENV = "SLAY_PORTABLE_ROOT"

DATA_ROOT_ENV = "SLAY_DATA_DIR"

RUNS_DIR_NAME = "Saves"

DEFAULT_STARTING_CREDITS = 800

DEFAULT_DIFFICULTY = "brutal"

DIFFICULTIES = ("brutal", "hard", "medium", "easy")

DEFAULT_GAME_SPEED = "faster"

GAME_SPEEDS = ("default", "slower", "slow", "normal", "fast", "faster")

DEFAULT_MUTATION_FREQUENCY = 1.0
DEFAULT_MUTATION_FREQUENCY_MULTIPLIER = 1.0

DEFAULT_BLESSING_FREQUENCY = 1.0
DEFAULT_BLESSING_FREQUENCY_MULTIPLIER = 1.0
DEFAULT_CAMPAIGN_LENGTH = 12
MIN_CAMPAIGN_LENGTH = 2
MAX_CAMPAIGN_LENGTH = 31
DEFAULT_EXTRA_SHOP_SLOTS = 0
DEFAULT_START_WITH_SPEAR = False
DEFAULT_START_WITH_KERRIGAN = False

FREQUENCIES = ("normal", "more", "less")

DEFAULT_VICTORY_CREDIT_REWARD_MULTIPLIER = 1.00

DEFAULT_ITEM_CREDIT_REWARD = 50

DEFAULT_PLAYER_NAME = "Player"

SERVER_START_IDLE_TIMEOUT_SECONDS = 60.0

SERVER_START_TIMEOUT_SECONDS = 240.0



logger = logging.getLogger("Client")

_server_logger = logging.getLogger("Client")





def launcher_mode() -> bool:

    return os.environ.get(LAUNCHER_ENV, "").strip().lower() in {"1", "true", "yes", "on"}





def archipelago_root() -> Path:



    return Path(__file__).resolve().parents[2]





def portable_root() -> Path:

    raw = os.environ.get(PORTABLE_ROOT_ENV, "").strip()

    if raw:

        return Path(raw).expanduser().resolve()



    return (archipelago_root() / "SlayTheStarCraftPortable").resolve()





def data_root() -> Path:

    raw = os.environ.get(DATA_ROOT_ENV, "").strip()

    if raw:

        return Path(raw).expanduser().resolve()

    return portable_root()




def runs_root() -> Path:

    root = data_root() / RUNS_DIR_NAME

    root.mkdir(parents=True, exist_ok=True)

    return root





def _safe_int(value: Any, default: int = 0) -> int:

    try:

        return int(value)

    except (TypeError, ValueError):

        return default





def load_manifest(run_dir: Path) -> dict[str, Any]:

    path = run_dir / "manifest.json"

    if not path.is_file():

        return {}

    try:

        data = json.loads(path.read_text(encoding="utf-8"))

    except Exception:

        return {}

    return dict(data) if isinstance(data, dict) else {}





def list_runs() -> list[tuple[Path, dict[str, Any]]]:

    found: list[tuple[Path, dict[str, Any]]] = []

    root = runs_root()

    for child in root.iterdir():

        if not child.is_dir():

            continue

        if not (child / "run.json").is_file() or not (child / "seed.zip").is_file():

            continue

        manifest = load_manifest(child)

        if not manifest:

            try:

                run_data = json.loads((child / "run.json").read_text(encoding="utf-8"))

            except Exception:

                run_data = {}

            manifest = {

                "run_id": str(run_data.get("run_id", child.name)),

                "run_seed": _safe_int(run_data.get("run_seed", 0)),

                "difficulty": str(run_data.get("difficulty", "unknown")),

                "starting_credits": _safe_int(run_data.get("starting_credits", 0)),

                "player_name": str(run_data.get("player_name", DEFAULT_PLAYER_NAME)),

                "created_utc": "",

            }

        found.append((child, manifest))

    found.sort(

        key=lambda item: (

            str(item[1].get("last_played_utc", "")),

            str(item[1].get("created_utc", "")),

            item[0].name,

        ),

        reverse=True,

    )

    return found





def _port_available(port: int) -> bool:

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    try:

        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        sock.bind(("127.0.0.1", port))

        return True

    except OSError:

        return False

    finally:

        sock.close()





def choose_local_port() -> int:





    if _port_available(38281):

        return 38281

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    try:

        sock.bind(("127.0.0.1", 0))

        return int(sock.getsockname()[1])

    finally:

        sock.close()





def _hidden_process_kwargs() -> dict[str, Any]:

    kwargs: dict[str, Any] = {}

    if os.name == "nt":

        kwargs["creationflags"] = int(getattr(subprocess, "CREATE_NO_WINDOW", 0))

    return kwargs





def _run_streamed(command: list[str], cwd: Path, prefix: str) -> None:

    _server_logger.info("%s %s", prefix, " ".join(command))

    proc = subprocess.Popen(

        command,

        cwd=str(cwd),

        stdout=subprocess.PIPE,

        stderr=subprocess.STDOUT,

        text=True,

        encoding="utf-8",

        errors="replace",

        bufsize=1,

        **_hidden_process_kwargs(),

    )

    assert proc.stdout is not None

    for raw in proc.stdout:

        line = raw.rstrip()

        if line:

            _server_logger.info("%s %s", prefix, line)

    code = proc.wait()

    if code != 0:

        raise RuntimeError(f"{' '.join(command[:2])} exited with code {code}")





def _single_generated_zip(output_dir: Path) -> Path:

    zips = sorted(output_dir.glob("*.zip"), key=lambda p: p.stat().st_mtime_ns, reverse=True)

    if len(zips) != 1:

        names = ", ".join(path.name for path in zips) or "none"

        raise RuntimeError(f"Expected exactly one generated Archipelago seed ZIP; found: {names}")

    return zips[0]





def generate_run(

    starting_credits: int, difficulty: str, *, seed: int | None = None,

    mutation_frequency: float = DEFAULT_MUTATION_FREQUENCY,

    blessing_frequency: float = DEFAULT_BLESSING_FREQUENCY,

    victory_credit_reward_multiplier: float = DEFAULT_VICTORY_CREDIT_REWARD_MULTIPLIER,

    item_credit_reward: int = DEFAULT_ITEM_CREDIT_REWARD,

    game_speed: str = DEFAULT_GAME_SPEED,
    player_name: str = DEFAULT_PLAYER_NAME,
    player_avatar: str | None = None,
    save_name: str = "",
    game_mode: str = "adventure",
    selected_races: tuple[str, ...] = ("terran", "zerg", "protoss"),
    always_multi_class: bool = False,
    fog_of_war: bool | None = None,
    standard_supply: bool = True, standard_signals: bool = True,
    endless_max_choices: int = 4, difficulty_preset: int | None = 2,
    minimum_mutators: int | None = None, minimum_blessings: int | None = None,
    content_options: dict | None = None,
    campaign_length: int = DEFAULT_CAMPAIGN_LENGTH,
    extra_shop_slots: int = DEFAULT_EXTRA_SHOP_SLOTS,
    start_with_spear: bool = DEFAULT_START_WITH_SPEAR,
    start_with_kerrigan: bool = DEFAULT_START_WITH_KERRIGAN,

) -> tuple[Path, dict[str, Any]]:

    from slay_run_options import validate_new_commander
    validate_new_commander((content_options or {}).get("commander_id"))
    minimum_mutators = (2 if game_mode == "expedition" else 0) if minimum_mutators is None else int(minimum_mutators)
    minimum_blessings = (2 if game_mode == "expedition" else 0) if minimum_blessings is None else int(minimum_blessings)
    if not (0 <= minimum_mutators <= 20 and 0 <= minimum_blessings <= 20):
        raise ValueError("Minimum effect counts must be between 0 and 20.")
    if game_mode=='adventure' and (content_options or {}).get('commander_mode'):
        campaign_length = 30
    if game_mode in ('adventure','expedition') and (content_options or {}).get('commander_mode'):
        from slay_commanders import COMMANDERS
        commander=COMMANDERS.get(content_options.get('commander_id'))
        if not commander:raise ValueError('Select a supported commander.')
        selected_races=commander.get('races',(commander['race'],))
        start_with_spear=start_with_kerrigan=always_multi_class=False
        content_options=dict(content_options,adventure_start_three_units=False)
    selected_races = tuple(dict.fromkeys(selected_races))
    if not selected_races or any(race not in {"terran", "zerg", "protoss"} for race in selected_races):
        raise ValueError("Select at least one supported race.")
    if game_mode not in {"adventure", "endless", "expedition"}:
        raise ValueError("Unsupported game mode")
    if difficulty not in DIFFICULTIES:

        raise ValueError(f"Unsupported difficulty: {difficulty}")

    if game_speed not in GAME_SPEEDS:

        raise ValueError(f"Unsupported game speed: {game_speed}")

    if not math.isfinite(float(mutation_frequency)) or float(mutation_frequency) < 0:
        raise ValueError("Mutation Frequency Multiplier must be a finite non-negative number.")
    if not math.isfinite(float(blessing_frequency)) or float(blessing_frequency) < 0:
        raise ValueError("Blessing Frequency Multiplier must be a finite non-negative number.")
    if not MIN_CAMPAIGN_LENGTH <= int(campaign_length) <= MAX_CAMPAIGN_LENGTH:
        raise ValueError(f"Campaign Length must be between {MIN_CAMPAIGN_LENGTH} and {MAX_CAMPAIGN_LENGTH}.")
    if int(extra_shop_slots) not in {0, 1, 2, 3}:
        raise ValueError("Extra Shop Slots must be 0, 1, 2, or 3.")

    if starting_credits < 0:

        raise ValueError("Starting credits cannot be negative.")

    if victory_credit_reward_multiplier < 0:

        raise ValueError("Victory Credit Reward Multiplier cannot be negative.")

    if item_credit_reward < 0:

        raise ValueError("Item Credit Reward cannot be negative.")



    ap_root = archipelago_root()

    generator = ap_root / "SlayTheStarCraft.py"

    generate_py = ap_root / "Generate.py"

    if not generator.is_file() or not generate_py.is_file():

        raise RuntimeError(f"Slay/Archipelago generator files are missing from {ap_root}")









    command = [

        sys.executable,

        str(generator),

        "--archipelago", str(ap_root),

        "--name", player_name.strip() or DEFAULT_PLAYER_NAME,

        "--difficulty", difficulty,

        "--game-speed", game_speed,

        "--starting-credits", str(starting_credits),

        "--mutation-frequency-multiplier", str(float(mutation_frequency)),

        "--blessing-frequency-multiplier", str(float(blessing_frequency)),

        "--victory-credit-reward-multiplier", str(victory_credit_reward_multiplier),

        "--item-credit-reward", str(item_credit_reward),

    ]

    command.extend(["--content-settings-json",json.dumps({**(content_options or {}), "generation_mode": game_mode})])
    command.extend(["--minimum-mutators", str(minimum_mutators), "--minimum-blessings", str(minimum_blessings)])
    # Endless needs a sufficiently large persistent mission/location pool.
    command.extend(["--layers", str((DEFAULT_CAMPAIGN_LENGTH if game_mode == "endless" else campaign_length) - 1),
                    "--extra-shop-slots", str(extra_shop_slots)])
    if start_with_spear: command.append("--start-with-spear")
    if start_with_kerrigan: command.append("--start-with-kerrigan")
    if game_mode == 'expedition':
        command.append('--expedition')
        if difficulty_preset is not None:command.extend(['--difficulty-preset',str(int(difficulty_preset))])
    command.extend(["--races", *selected_races])
    if seed is not None:

        command.extend(["--seed", str(seed)])

    _run_streamed(command, ap_root, "[Generator]")



    transient_run = ap_root / "slay_the_starcraft_run.json"

    player_yaml = ap_root / "SlayTheStarCraftPlayers" / "SlayTheStarCraft.yaml"

    if not transient_run.is_file() or not player_yaml.is_file():

        raise RuntimeError("Generator completed but did not create the expected Slay run/YAML files.")

    run_data = json.loads(transient_run.read_text(encoding="utf-8"))

    run_data["game_mode"] = game_mode
    run_data.update(minimum_mutators=minimum_mutators, minimum_blessings=minimum_blessings)
    run_data.update(standard_supply=(bool(standard_supply) or bool(run_data.get("standard_commander_route"))) if game_mode=="adventure" else False,
                    standard_signals=False if run_data.get("standard_commander_route") else bool(standard_signals) and game_mode=="adventure",
                    endless_max_choices=max(1,min(6,int(endless_max_choices))),difficulty_preset=difficulty_preset)
    run_data.update(content_options or {})
    from slay_commanders import apply_starting_credits
    apply_starting_credits(run_data)
    run_data["always_multi_class"] = bool(always_multi_class)
    run_data['fog_of_war'] = (game_mode=='expedition' if fog_of_war is None else bool(fog_of_war)) and game_mode in ('expedition','adventure')
    run_data['show_future_acts'] = game_mode=='expedition' and not run_data['fog_of_war'] and bool(run_data.get('show_future_acts',False))
    if game_mode == "endless":
        from SlayTheStarCraft import endless_map_key
        if len({endless_map_key(n) for n in run_data["nodes"].values()}) < 15:
            raise ValueError("Endless mode requires 15 distinct maps. Generate a different seed.")
    run_id = str(run_data.get("run_id", "")).strip()

    if not run_id:

        raise RuntimeError("Generated run has no run_id.")



    run_dir = runs_root() / run_id

    if run_dir.exists():





        raise RuntimeError(

            f"Run {run_id} already exists. Load that run instead of overwriting it."

        )

    run_dir.mkdir(parents=True)

    generated_dir = run_dir / "_generated"

    generated_dir.mkdir()



    try:

        (run_dir / "run.json").write_text(json.dumps(run_data, ensure_ascii=False, indent=2), encoding="utf-8")

        shutil.copy2(player_yaml, run_dir / "player.yaml")



        ap_command = [

            sys.executable,

            str(generate_py),

            "--player_files_path", str(player_yaml.parent),

            "--multi", "1",

            "--seed", str(int(run_data["run_seed"])),

            "--outputpath", str(generated_dir),

        ]

        _run_streamed(ap_command, ap_root, "[Archipelago Generator]")

        generated_zip = _single_generated_zip(generated_dir)

        shutil.move(str(generated_zip), str(run_dir / "seed.zip"))







        for extra in generated_dir.iterdir():

            if extra.is_file():

                shutil.move(str(extra), str(run_dir / extra.name))

        generated_dir.rmdir()



        now = _dt.datetime.now(_dt.timezone.utc).isoformat()

        manifest = {

            "format_version": 1,

            "slay_version": PACKAGE_VERSION,
            "game_mode": game_mode,
            "races": list(selected_races),

            "run_id": run_id,
            "save_name": save_name.strip() or __import__("slay_run_names").random_name(),

            "run_seed": int(run_data.get("run_seed", 0)),

            "player_name": str(run_data.get("player_name", DEFAULT_PLAYER_NAME)),
            "player_avatar": player_avatar or run_data.get("commander_id"),

            "difficulty": str(run_data.get("difficulty", difficulty)),

            "game_speed": str(run_data.get("game_speed", game_speed)),

            "starting_credits": int(run_data.get("starting_credits", starting_credits)),

            "current_credits": int(run_data.get("starting_credits", starting_credits)),

            "mutation_frequency": float(run_data.get("mutation_frequency", mutation_frequency)),

            "blessing_frequency": float(run_data.get("blessing_frequency", blessing_frequency)),

            "victory_credit_reward_multiplier": float(run_data.get("victory_credit_reward_multiplier", victory_credit_reward_multiplier)),

            "item_credit_reward": int(run_data.get("item_credit_reward", item_credit_reward)),

            "created_utc": now,

            "last_played_utc": "",

        }

        (run_dir / "manifest.json").write_text(

            json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8"

        )

        return run_dir, manifest

    except Exception:

        shutil.rmtree(run_dir, ignore_errors=True)

        raise





def _touch_last_played(run_dir: Path) -> dict[str, Any]:

    manifest = load_manifest(run_dir)

    manifest["last_played_utc"] = _dt.datetime.now(_dt.timezone.utc).isoformat()

    (run_dir / "manifest.json").write_text(

        json.dumps(manifest, indent=2, sort_keys=False) + "\n", encoding="utf-8"

    )

    return manifest





class ServerProcess:

    def __init__(self) -> None:

        self.process: subprocess.Popen[str] | None = None

        self.port: int | None = None

        self.run_dir: Path | None = None
        self.output_seq = 0
        from collections import deque
        self.output_tail=deque(maxlen=12)



    def stop(self) -> None:

        proc = self.process

        self.process = None

        self.port = None

        self.run_dir = None

        if proc is None or proc.poll() is not None:

            return







        try:

            if proc.stdin is not None:

                proc.stdin.write("/save\n/exit\n")

                proc.stdin.flush()

            proc.wait(timeout=6)

            return

        except Exception:

            pass

        try:

            proc.terminate()

            proc.wait(timeout=3)

        except Exception:

            try:

                proc.kill()
                proc.wait(timeout=3)

            except Exception:

                pass



    def _pump(self, pipe: Any, tail) -> None:

        try:

            for raw in iter(pipe.readline, ""):

                line = raw.rstrip()

                if line:

                    self.output_seq += 1
                    tail.append(line)
                    _server_logger.info("[Server] %s", line)

        finally:

            try:

                pipe.close()

            except Exception:

                pass



    def start(self, run_dir: Path) -> int:

        self.stop()
        self.output_seq = 0
        self.output_tail.clear()

        seed = run_dir / "seed.zip"

        if not seed.is_file():

            raise RuntimeError(f"Missing seed.zip in {run_dir}")

        ap_root = archipelago_root()

        savefile = run_dir / "server.apsave"

        command = [

            sys.executable,

            str(ap_root / "MultiServer.py"),

            str(seed),

            "--host", "127.0.0.1",

            "--port", "0",

            "--savefile", str(savefile),

        ]

        _server_logger.info("[Server] Starting private Slay server on loopback")

        proc = subprocess.Popen(

            command,

            cwd=str(ap_root),

            stdin=subprocess.PIPE,

            stdout=subprocess.PIPE,

            stderr=subprocess.STDOUT,

            text=True,

            encoding="utf-8",

            errors="replace",

            bufsize=1,

            **_hidden_process_kwargs(),

        )

        self.process = proc

        self.run_dir = run_dir

        if proc.stdout is not None:

            threading.Thread(target=self._pump, args=(proc.stdout,self.output_tail), daemon=True).start()



        started = time.monotonic()
        seen_output = 0
        saw_output = False

        while True:

            if proc.poll() is not None:

                detail='\n'.join(self.output_tail)
                raise RuntimeError(f"Archipelago server exited with code {proc.returncode} while starting.\n{detail}")

            for line in self.output_tail.copy():
                prefix, _, value = line.partition(" ")
                if prefix == "SLAY_AP_READY" and value.isascii() and value.isdecimal():
                    port = int(value)
                    if 1 <= port <= 65535:
                        self.port = port
                        return port

            if self.output_seq != seen_output:
                seen_output = self.output_seq
                saw_output = True

            elapsed = time.monotonic() - started
            if not saw_output:
                if elapsed >= SERVER_START_IDLE_TIMEOUT_SECONDS:
                    self.stop()
                    raise RuntimeError(
                        f"群岛服务启动超时：{int(SERVER_START_IDLE_TIMEOUT_SECONDS)} 秒内没有任何输出。"
                    )
            elif elapsed >= SERVER_START_TIMEOUT_SECONDS:
                self.stop()
                raise RuntimeError(
                    f"群岛服务启动超时：已运行 {int(SERVER_START_TIMEOUT_SECONDS)} 秒仍未就绪。"
                )

            time.sleep(0.10)





def _display_run_name(run_dir: Path, manifest: dict[str, Any]) -> str:

    created_raw = str(manifest.get("created_utc", "")).strip()

    created = created_raw[:10] or "Unknown date"

    if created_raw:

        try:





            parsed = _dt.datetime.fromisoformat(created_raw.replace("Z", "+00:00"))

            if parsed.tzinfo is not None:

                parsed = parsed.astimezone()

            created = parsed.date().isoformat()

        except (TypeError, ValueError):

            pass

    credits = _safe_int(manifest.get("current_credits", manifest.get("starting_credits", 0)))

    seed = _safe_int(manifest.get("run_seed", 0))

    from slay_zhcn import LANGUAGE
    name = str(manifest.get("save_name") or run_dir.name)
    if LANGUAGE == "enUS" and name == f"冒险 {run_dir.name}":
        name = f"Adventure {run_dir.name}"
    try:
        run_config = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        run_config = {}
    mode = run_config.get("game_mode", manifest.get("game_mode", "adventure"))
    races = run_config.get("races", manifest.get("races", ["terran", "zerg", "protoss"]))
    if not isinstance(races, (list, tuple)):
        races = ["terran", "zerg", "protoss"]
    if LANGUAGE == "zhCN":
        mode_name = {'endless': '无尽模式', 'expedition': '冒险模式'}.get(mode, '标准模式')
        race_names = {"terran": "人类", "zerg": "异虫", "protoss": "星灵"}
        suffix = "、".join(race_names[r] for r in dict.fromkeys(str(r).lower() for r in races) if r in race_names)
        return f"{name}  |  {created}  |  {credits} 军费\n种子 {seed}  |  {mode_name}  |  {suffix}"
    mode_name = {'endless': 'Endless Mode', 'expedition': 'Adventure Mode'}.get(mode, 'Standard Mode')
    suffix = ", ".join(r.title() for r in dict.fromkeys(str(r).lower() for r in races) if r in {"terran", "zerg", "protoss"})
    return f"{name}  |  {created}  |  {credits} credits\nSeed {seed}  |  {mode_name}  |  {suffix}"





def install_launcher_tab(manager: Any) -> None:



    if not launcher_mode():

        return





    from kivy.clock import Clock

    from kivy.core.window import Window

    from kivy.metrics import dp

    from kivy.uix.boxlayout import BoxLayout

    from kivy.uix.checkbox import CheckBox
    from kivy.uix.button import Button

    from kivy.uix.spinner import Spinner, SpinnerOption

    from kivy.uix.gridlayout import GridLayout

    from kivy.uix.label import Label

    from kivy.uix.popup import Popup

    from kivy.uix.textinput import TextInput

    from kivy.graphics import Color, Line

    from Utils import async_start



    manager.title = "Slay the StarCraft"







    def _maximize_window(_dt: float = 0.0) -> None:

        try:

            maximize = getattr(Window, "maximize", None)

            if callable(maximize):

                maximize()

        except Exception:

            logger.debug("Could not maximize Slay window", exc_info=True)















    def _remove_hints_tab(_dt: float = 0.0) -> None:

        try:

            for tab in list(getattr(manager.tabs, "children", ())):

                if str(getattr(tab, "text", "")) == "Hints":

                    remove = getattr(manager, "remove_client_tab", None)

                    if callable(remove):

                        try:

                            remove(tab)

                            manager.log_panels.pop("Hints", None)

                            return

                        except Exception:

                            pass

                    try:

                        manager.tabs.remove_widget(tab)

                    except Exception:

                        pass

                    screen = None

                    for candidate in list(getattr(manager.screens, "children", ())):

                        if str(getattr(candidate, "name", "")) == "Hints":

                            screen = candidate

                            break

                    if screen is not None:

                        try:

                            manager.screens.remove_widget(screen)

                        except Exception:

                            pass

                    try:

                        manager.screens.local_screen_names.remove("Hints")

                    except Exception:

                        pass

                    manager.log_panels.pop("Hints", None)

                    return

        except Exception:

            logger.debug("Could not remove Hints tab", exc_info=True)

    Clock.schedule_once(_remove_hints_tab, 0)



    server = ServerProcess()

    manager.slay_launcher_server = server

    try:

        manager.bind(on_stop=lambda *_: server.stop())

    except Exception:

        pass







    if hasattr(manager, "connect_layout"):

        manager.connect_layout.height = 0

        manager.connect_layout.opacity = 0

        manager.connect_layout.disabled = True



    root = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(20))

    title = Label(

        text=f"[b]Slay the StarCraft[/b]  [size=13sp][color=#A9ADB5]v{PACKAGE_VERSION}[/color][/size]",

        markup=True, font_size="28sp", size_hint_y=None, height=dp(50),

    )

    root.add_widget(title)



    instruction_shell = BoxLayout(

        orientation="horizontal", padding=[dp(120), 0, dp(120), 0],

        size_hint_y=None, height=dp(300),

    )

    instructions = Label(

        text=(

            "The default settings are intended for players who are familiar with the starcraft 2 campaigns and can beat "

            "them on Brutal difficulty relatively easily. This will provide a challenging playthrough and a significant "

            "chance of needing to restart entirely if too many mistakes are made, but still leave room for experimenting "

            "with different strategies and strange unit combinations. It will likely take you multiple attempts before "

            "beating your first SlayTheStarcraft campaign. This is the intended experience.\n\n"

            "If you are not comfortable playing the default campaigns on Brutal difficulty, or do not want the challenge "

            "described above, then it is recommended to reduce the Mutation Frequency, increase the victory credit reward "

            "multiplier, and/or reduce the Gameplay Difficulty.\n\n"

            "When you are satisfied with your settings, click “Generate Run”. It will automatically save as you play, and "

            "when you open up this launcher again you can click “Load Existing Run” to resume your progress from any of your "

            "existing runs. To delete runs, delete the corresponding journey folder under “Saves”."

        ),

        font_size="18sp", halign="left", valign="top",

    )

    instructions.bind(size=lambda inst, value: setattr(inst, "text_size", (value[0], None)))

    instruction_shell.add_widget(instructions)

    root.add_widget(instruction_shell)







    form = GridLayout(

        cols=4, spacing=(dp(26), dp(12)), size_hint_y=None,

        height=dp(160), row_force_default=True, row_default_height=dp(74),

    )



    def field_label(text: str) -> Label:

        label = Label(

            text=text, halign="left", valign="middle", size_hint_y=None, height=dp(22),

        )

        label.bind(size=lambda inst, value: setattr(inst, "text_size", value))

        return label



    class SlayTextInput(TextInput):
        def keyboard_on_key_down(self, window, keycode, text, modifiers):
            if keycode[1] in ("backspace", "delete") and not self.readonly and not self._ime_composition:
                if self.selection_text:
                    self.delete_selection()
                else:
                    self.do_backspace(mode="del" if keycode[1] == "delete" else "bkspc")
                return True
            return super().keyboard_on_key_down(window, keycode, text, modifiers)

    def compact_text_input(**kwargs: Any) -> TextInput:
        control = SlayTextInput(size_hint_y=None, height=dp(34), input_type="text", keyboard_suggestions=False, **kwargs)
        def exclusive_focus(widget, focused):
            if focused:
                for other in manager.root.walk() if manager.root else ():
                    if isinstance(other, TextInput) and other is not widget:
                        other.focus = False
        control.bind(focus=exclusive_focus)
        return control



    difficulty_form = GridLayout(cols=2, spacing=dp(12), size_hint_y=None, row_default_height=dp(66), row_force_default=True)
    extra_form = GridLayout(cols=1, spacing=dp(12), size_hint_y=None, row_default_height=dp(66), row_force_default=True)
    developer_form = GridLayout(cols=2, spacing=dp(12), size_hint_y=None, row_default_height=dp(66), row_force_default=True)
    for group in (difficulty_form, extra_form, developer_form):
        group.bind(minimum_height=group.setter("height"))
    manager.slay_settings_groups = {"difficulty": difficulty_form, "extra": extra_form, "developer": developer_form}

    manager.slay_setup_fields = {}
    def add_field(label_text: str, control: Any, group: str = "main") -> None:

        field = BoxLayout(orientation="vertical", spacing=dp(4))

        field.add_widget(field_label(label_text))

        field.add_widget(control)
        manager.slay_setup_fields[id(control)] = field

        {"main": form, **manager.slay_settings_groups}[group].add_widget(field)
        return field



    credits_input = compact_text_input(

        text=str(DEFAULT_STARTING_CREDITS), multiline=False, input_filter="int",

    )

    seed_input = compact_text_input(text="", multiline=False, input_filter="int")
    player_name_input = compact_text_input(text=DEFAULT_PLAYER_NAME, multiline=False)
    save_name_input = compact_text_input(text="", hint_text="留空自动命名", multiline=False)
    save_name_row=BoxLayout(spacing=dp(6),size_hint_y=None,height=save_name_input.height)
    save_name_row.add_widget(save_name_input)
    random_name_button=Button(text="随机命名",size_hint_x=None,width=dp(100))
    from slay_theme import button as theme_button
    theme_button(random_name_button)
    def choose_random_name(*_):
        from slay_run_names import random_name
        save_name_input.text=random_name()
    random_name_button.bind(on_release=choose_random_name)
    save_name_row.add_widget(random_name_button)



    class SlaySpinnerOption(SpinnerOption):





        def __init__(self, **kwargs: Any) -> None:

            super().__init__(**kwargs)

            self.background_normal = ""

            self.background_down = ""

            self.background_color = (0.18, 0.20, 0.24, 1.0)

            self.color = (0.96, 0.97, 1.0, 1.0)

            with self.canvas.after:

                self._slay_border_color = Color(0.42, 0.50, 0.62, 1.0)

                self._slay_border = Line(rectangle=(self.x, self.y, self.width, self.height), width=1.0)

            self.bind(pos=self._sync_slay_border, size=self._sync_slay_border)



        def _sync_slay_border(self, *_args: Any) -> None:

            self._slay_border.rectangle = (self.x, self.y, self.width, self.height)



    def make_spinner(default_value: str, labels: dict[str, str]) -> Spinner:









        label_to_value = {label: value for value, label in labels.items()}

        spinner = Spinner(

            text=labels[default_value], values=tuple(labels.values()),

            option_cls=SlaySpinnerOption, sync_height=True,

            size_hint_y=None, height=dp(34),

        )

        spinner.slay_value = default_value
        spinner.slay_labels = labels



        def selected(instance: Spinner, text: str) -> None:

            instance.slay_value = label_to_value.get(text, default_value)



        spinner.bind(text=selected)

        return spinner



    from slay_zhcn import LANGUAGE, tr
    mode_button = make_spinner("adventure", {"adventure": "标准模式" if LANGUAGE == "zhCN" else "Standard Mode", "endless": "无尽模式" if LANGUAGE == "zhCN" else "Endless Mode", "expedition": "冒险模式" if LANGUAGE == "zhCN" else "Adventure Mode"})
    difficulty_button = make_spinner(DEFAULT_DIFFICULTY, {value: {'easy':'简单','medium':'普通','hard':'困难','brutal':'残酷'}[value] if LANGUAGE=='zhCN' else value.title() for value in DIFFICULTIES})

    game_speed_button = make_spinner(DEFAULT_GAME_SPEED, {

        "default": "Default", "slower": "Slower", "slow": "Slow",

        "normal": "Normal", "fast": "Fast", "faster": "Faster",

    })

    mutation_button = compact_text_input(text="1.00", multiline=False)
    blessing_button = compact_text_input(text="1.00", multiline=False)
    campaign_length_input = compact_text_input(text=str(DEFAULT_CAMPAIGN_LENGTH), multiline=False, input_filter="int")
    extra_shop_slots_button = make_spinner("0", {str(i): str(i) for i in range(4)})
    no_label,yes_label=("否","是") if LANGUAGE=="zhCN" else ("No","Yes")
    start_spear_button = make_spinner("no", {"no": no_label, "yes": yes_label})
    start_kerrigan_button = make_spinner("no", {"no": no_label, "yes": yes_label})

    victory_multiplier_input = compact_text_input(

        text=f"{DEFAULT_VICTORY_CREDIT_REWARD_MULTIPLIER:.2f}", multiline=False,

    )

    item_credit_input = compact_text_input(

        text=str(DEFAULT_ITEM_CREDIT_REWARD), multiline=False, input_filter="int",

    )







    add_field("游戏模式" if LANGUAGE == "zhCN" else "Game Mode", mode_button)
    race_row = BoxLayout(spacing=dp(2), size_hint_y=None, height=dp(34))
    race_checks = {}
    for race, chinese, english in (("terran", "人类", "Terran"), ("zerg", "异虫", "Zerg"), ("protoss", "星灵", "Protoss")):
        cell = BoxLayout(spacing=0)
        check = CheckBox(active=True, size_hint_x=None, width=dp(26))
        race_checks[race] = check
        cell.add_widget(check)
        cell.add_widget(Label(text=chinese if LANGUAGE == "zhCN" else english, font_size=dp(14)))
        race_row.add_widget(cell)
    def retain_one_race(widget, active):
        if not active and not any(check.active for check in race_checks.values()):
            widget.active = True
    for check in race_checks.values():
        check.bind(active=retain_one_race)
    manager.slay_identity_controls = (player_name_input, save_name_row, seed_input)
    manager.slay_race_control = race_row
    manager.slay_race_checkboxes = race_checks
    manager.slay_mode_selector = mode_button
    add_field("可用种族" if LANGUAGE == "zhCN" else "Available Races", race_row, "extra")
    multi_class_check = CheckBox(active=False, size_hint_x=None, width=dp(30))
    multi_class_row = BoxLayout(spacing=dp(6), size_hint_y=None, height=dp(34))
    multi_class_row.add_widget(multi_class_check)
    multi_class_row.add_widget(Label(text="每关额外获得1个SCV、工蜂和探机" if LANGUAGE == "zhCN" else "Start each mission with an extra SCV, Drone and Probe", font_size=dp(13)))
    add_field("固定三族工人祝福" if LANGUAGE == "zhCN" else "Always Enable Multi-Class", multi_class_row, "extra")
    manager.slay_multi_class_checkbox = multi_class_check
    fog_check = CheckBox(active=False, size_hint_x=None, width=dp(30))
    fog_row = BoxLayout(spacing=dp(6), size_hint_y=None, height=dp(34))
    fog_row.add_widget(fog_check)
    fog_row.add_widget(Label(text='只显示后面两层的任务详情' if LANGUAGE == 'zhCN' else 'Reveal mission details only two floors ahead', font_size=dp(13)))
    fog_field=add_field('战争迷雾' if LANGUAGE == 'zhCN' else 'Fog of War', fog_row, 'extra')
    def mode_changed(*_):
        fog_check.active = mode_button.slay_value == 'expedition'
        fog_row.disabled = mode_button.slay_value == 'endless'
        fog_row.opacity = 0 if mode_button.slay_value == 'endless' else 1
        if mode_button.slay_value=='endless' and fog_field.parent:extra_form.remove_widget(fog_field)
        elif mode_button.slay_value!='endless' and fog_field.parent is None:extra_form.add_widget(fog_field)
    mode_button.bind(text=mode_changed)
    manager.slay_fog_checkbox = fog_check
    add_field("玩家名称", player_name_input)
    add_field("存档名称", save_name_row)
    add_field("Gameplay Difficulty", difficulty_button, "difficulty")

    add_field("Blessing Frequency Multiplier", blessing_button, "difficulty")

    add_field("Victory Credit Reward Multiplier", victory_multiplier_input, "difficulty")

    add_field("Starting Credits", credits_input, "difficulty")

    add_field("Game Speed", game_speed_button, "difficulty")

    add_field("Mutation Frequency Multiplier", mutation_button, "difficulty")

    add_field("Item Credit Reward", item_credit_input, "difficulty")

    add_field("Seed (leave blank for random seed)", seed_input, "extra")

    # Standard route length is installed with its mode-specific controls.
    add_field("Extra Shop Slots", extra_shop_slots_button, "extra")
    add_field("Start with Spear of Adun", start_spear_button, "extra")
    add_field("Start with Kerrigan", start_kerrigan_button, "extra")

    def settings_popup(group_name, caption):
        if getattr(manager,'slay_settings_tabs',None):
            manager.screens.switch_screens(manager.slay_settings_tabs[group_name])
            return
        from kivy.uix.scrollview import ScrollView
        from slay_theme import panel, button
        grid = manager.slay_settings_groups[group_name]
        if grid.parent: grid.parent.remove_widget(grid)
        body = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(12))
        panel(body, border=False)
        for widget in grid.walk():
            if isinstance(widget, Button):button(widget)
            elif isinstance(widget, TextInput):
                widget.background_color=(.04,.09,.15,1)
                widget.foreground_color=(.86,.94,1,1)
                widget.cursor_color=(.28,.78,1,1)
            elif isinstance(widget, Label):widget.color=(.84,.92,.98,1)
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(grid);body.add_widget(scroll)
        popup = Popup(title=caption, content=body, size_hint=(.78,.76))
        def resize(*_):
            grid.cols = 2 if popup.width >= dp(760) and group_name == "difficulty" else 1
            for field in grid.children:
                field.height=dp(66);field.size_hint_y=None
        popup.bind(size=resize);resize()
        done = Button(text="完成" if LANGUAGE == "zhCN" else "Done", size_hint_y=None, height=dp(38))
        button(done);done.bind(on_release=popup.dismiss);body.add_widget(done)
        manager.slay_settings_popup=popup
        popup.open()

    from slay_run_options import setup_controls
    run_options = setup_controls(manager, add_field, mode_button, race_checks, campaign_length_input,
        [difficulty_button, mutation_button, blessing_button, victory_multiplier_input, credits_input, item_credit_input],
        dict(game_speed=game_speed_button, seed=seed_input, extra_shop_slots=extra_shop_slots_button,
             start_spear=start_spear_button, start_kerrigan=start_kerrigan_button,
             multi_class=multi_class_check, fog=fog_check))

    root.add_widget(form)



    status = Label(

        text="Create a new run or load one you already started.",

        size_hint_y=None, height=dp(54), halign="center", valign="middle",

    )

    status.bind(size=lambda inst, val: setattr(inst, "text_size", val))

    root.add_widget(status)



    button_row = BoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(52))

    generate_button = Button(text="Generate Run")

    load_button = Button(text="Load Existing Run")

    reset_button = Button(text="Reset to Default Settings")

    button_row.add_widget(generate_button)

    button_row.add_widget(load_button)

    button_row.add_widget(reset_button)

    root.add_widget(button_row)

    root.add_widget(Label(text="", size_hint_y=1))



    setup_tab = manager.add_client_tab("Slay Setup", root)

    manager.slay_setup_tab = setup_tab



    def set_busy(busy: bool, message: str) -> None:
        if not busy:manager.slay_transition_pending=False

        if hasattr(manager,'slay_commander_widgets'):
            manager.slay_commander_widgets['confirm'].disabled=busy
            for choice in manager.slay_commander_widgets['choices'].values():choice.disabled=busy
        manager.slay_commander_mode.disabled=busy
        generate_button.disabled = busy

        load_button.disabled = busy

        reset_button.disabled = busy

        for control in (campaign_length_input, extra_shop_slots_button, start_spear_button, start_kerrigan_button): control.disabled = busy
        multi_class_check.disabled = busy
        for check in race_checks.values(): check.disabled = busy
        credits_input.disabled = busy

        seed_input.disabled = busy

        difficulty_button.disabled = busy

        game_speed_button.disabled = busy

        mutation_button.disabled = busy

        blessing_button.disabled = busy

        victory_multiplier_input.disabled = busy

        item_credit_input.disabled = busy

        status.text = message
        current=getattr(manager,'slay_busy_popup',None)
        if busy:
            if current and getattr(current,'_is_open',False):
                current.content.children[0].text=message
            else:
                from slay_theme import panel
                from slay_expedition import lang
                body=BoxLayout(orientation='vertical',padding=dp(24),spacing=dp(12));panel(body)
                body.add_widget(Label(text=lang('Preparing journey','正在准备旅程'),font_size=dp(22)))
                body.add_widget(Label(text=message,font_size=dp(14)))
                current=Popup(title='',content=body,size_hint=(.60,.28),auto_dismiss=False)
                manager.slay_busy_popup=current;current.open()
        elif current:
            current.dismiss();manager.slay_busy_popup=None




    def show_error(message: str) -> None:

        set_busy(False, message)

        popup = Popup(title="Slay the StarCraft", content=Label(text=message), size_hint=(0.75, 0.35))

        popup.open()



    def switch_to_missions() -> None:

        tab = getattr(manager, "slay_mission_tab", None)

        if tab is not None and hasattr(manager, "screens"):

            try:

                manager.screens.switch_screens(tab)

                tab.active = True

                setup_tab.active = False





                if not getattr(manager, "slay_initial_map_scroll_done", False):

                    scroll = getattr(manager, "campaign_scroll_panel", None)

                    if scroll is not None:

                        scroll.scroll_y = 0.0

                        for delay in (0.05, 0.20):

                            Clock.schedule_once(

                                lambda _dt, view=scroll: setattr(view, "scroll_y", 0.0), delay

                            )

            except Exception:

                pass



    import asyncio
    async def close_run(navigate=True):
        from worlds.sc2 import slay_the_starcraft as slay
        if slay.enabled(manager.ctx) and slay.state_ready(manager.ctx):slay._persist_state(manager.ctx)
        task=getattr(manager.ctx,'sc2_run_task',None)
        if task and not task.done():
            bot=getattr(manager.ctx,'last_bot',None)
            if bot:bot.want_close=True
            try:await asyncio.wait_for(asyncio.shield(task),timeout=15)
            except asyncio.TimeoutError:
                raise RuntimeError('当前游戏仍在退出，请稍后再关闭存档。' if LANGUAGE=='zhCN' else 'The current game is still exiting. Please retry shortly.')
        manager.launching=None
        manager.clear_tooltip()
        for attr in ('slay_briefing_popup','slay_shop_popup','slay_sale_popup','slay_inventory_popup','slay_gift_popup','slay_treasure_popup','slay_extra_supply_popup','slay_battle_supply_popup','slay_stored_potions_popup','slay_event_popup','slay_boss_relic_popup','slay_initial_choice_popup','slay_results_popup'):
            popup=getattr(manager,attr,None)
            if popup:popup.dismiss()
            setattr(manager,attr,None)
        manager._slay_end_modal()
        manager.slay_shop_reopen_pending=False
        await manager.ctx.disconnect()
        await asyncio.to_thread(server.stop)
        manager.ctx.reset_server_state()
        os.environ.pop(RUN_DIR_ENV,None)
        manager.ctx.slay_config={};manager.ctx.slay_state_loaded=False
        manager.ctx.checked_locations=set();manager.ctx.server_locations=set();manager.ctx.finished_game=False
        manager.slay_chart_buttons=();manager.slay_gear_signature=None
        manager._slay_dynamic_route_signature=None;manager._slay_route_buttons={}
        manager.slay_history_page=0
        manager._slay_invalidate_shop_cache()
        if navigate:manager.screens.switch_screens(manager.slay_home_tab)
    async def close_requested():
        try:
            await close_run()
            set_busy(False,'')
        except Exception as exc:show_error(str(exc))
    def request_close(*_):
        if getattr(manager,'slay_transition_pending',False):return
        manager.slay_transition_pending=True
        set_busy(True,'正在关闭旅程…' if LANGUAGE=='zhCN' else 'Closing journey…')
        async_start(close_requested(),name='Close Slay journey')
    manager.slay_close_run=request_close
    def run_after_close(worker,name):
        if getattr(manager,'slay_transition_pending',False):return
        manager.slay_transition_pending=True
        set_busy(True,'正在准备旅程…' if LANGUAGE=='zhCN' else 'Preparing journey…')
        async def prepare():
            try:
                await close_run(navigate=False)
                threading.Thread(target=worker,name=name,daemon=True).start()
            except Exception as exc:show_error(str(exc))
        async_start(prepare(),name='Switch Slay journey')

    def activate_run_main_thread(run_dir: Path, manifest: dict[str, Any], port: int) -> None:



        os.environ[RUN_DIR_ENV] = str(run_dir)

        manifest = _touch_last_played(run_dir)

        player_name = str(manifest.get("player_name", DEFAULT_PLAYER_NAME)) or DEFAULT_PLAYER_NAME

        manager.slay_run_name = str(manifest.get("save_name") or f"冒险 {run_dir.name}")
        manager.ctx.username = player_name

        manager.ctx.auth = player_name

        manager.ctx.password = None

        set_busy(True,'正在连接存档并读取航线…' if LANGUAGE=='zhCN' else 'Connecting to the journey and loading its route…')
        async def activate():
            from worlds.sc2 import slay_the_starcraft as slay
            try:
                await manager.ctx.connect(f"127.0.0.1:{port}")
                deadline=time.monotonic()+30
                while True:
                    ctx=manager.ctx
                    connected=ctx.slot is not None and ctx.server is not None
                    if connected and ctx.custom_mission_order:
                        if not slay.enabled(ctx):
                            raise RuntimeError('存档配置未能匹配已连接的群岛关卡数据。请查看日志中的玩家名称和关卡匹配信息。' if LANGUAGE=='zhCN' else 'The saved journey configuration does not match the connected slot. Check player and mission metadata in the log.')
                        if slay.state_ready(ctx):break
                    if server.process is None or server.process.poll() is not None:
                        raise RuntimeError('读取存档时群岛服务端已退出。\n'+'\n'.join(server.output_tail))
                    if time.monotonic()>=deadline:
                        raise RuntimeError('群岛连接或存档关卡数据未在30秒内载入；请查看启动日志。' if LANGUAGE=='zhCN' else 'The local server connection or journey data did not load within 30 seconds. Check the launcher log.')
                    await asyncio.sleep(.05)
                set_busy(True,'正在读取检查点奖励…' if LANGUAGE=='zhCN' else 'Loading checkpoint rewards…')
                if not await slay.ensure_checkpoint_rewards(manager.ctx):
                    raise RuntimeError('检查点奖励查询超时，存档未进入航线。请重试读取存档。' if LANGUAGE=='zhCN' else 'Checkpoint reward lookup timed out. Please retry loading the journey.')
                # A new save may have the same items/check counts as the previous
                # one. Its campaign widgets and selected act must still refresh.
                manager.launching=None;manager.first_check=True
                manager.refresh_from_launching=False
                manager.last_slay_signature=None
                manager._slay_dynamic_route_signature=None
                manager._slay_route_buttons={};manager._slay_widget_run=None
                manager._slay_mission_widget_cache={}
                manager.slay_chart_buttons=();manager.slay_gear_signature=None
                manager.slay_view_act=None;manager.slay_active_act=None
                manager.slay_history_page=0;manager.slay_initial_map_scroll_done=False
                manager._slay_invalidate_shop_cache()
                manager.build_mission_table(0)
                switch_to_missions()
                set_busy(False,'存档已载入。' if LANGUAGE=='zhCN' else 'Journey loaded.')
            except Exception as exc:
                logger.exception('Journey activation failed: %s',run_dir)
                try:await close_run()
                except Exception:logger.exception('Failed to close an incomplete journey activation')
                show_error(str(exc))
        async_start(activate(),name='Slay authenticated journey activation')



    def start_existing(run_dir: Path, manifest: dict[str, Any]) -> None:

        def worker() -> None:

            try:

                Clock.schedule_once(lambda _dt: set_busy(True, "Starting private Archipelago server..."), 0)

                os.environ[RUN_DIR_ENV] = str(run_dir)

                port = server.start(run_dir)

                Clock.schedule_once(lambda _dt: activate_run_main_thread(run_dir, manifest, port), 0)

            except Exception as exc:

                logger.exception("Slay launcher failed to start run")

                Clock.schedule_once(lambda _dt, msg=str(exc): show_error(msg), 0)

        run_after_close(worker,"Slay run starter")



    def reset_defaults(*_args: Any) -> None:

        run_options["reset"]()
        multi_class_check.active = False
        for check in race_checks.values():
            check.active = True
        credits_input.text = str(DEFAULT_STARTING_CREDITS)

        seed_input.text = ""

        difficulty_button.text = DEFAULT_DIFFICULTY.title()

        difficulty_button.slay_value = DEFAULT_DIFFICULTY

        game_speed_button.text = "Faster"

        game_speed_button.slay_value = DEFAULT_GAME_SPEED

        mutation_button.text = "1.00"
        blessing_button.text = "1.00"
        campaign_length_input.text = str(DEFAULT_CAMPAIGN_LENGTH)
        for control, value in ((extra_shop_slots_button, "0"), (start_spear_button, "no"), (start_kerrigan_button, "no")):
            control.slay_value = value
            control.text = value if value == "0" else no_label

        victory_multiplier_input.text = f"{DEFAULT_VICTORY_CREDIT_REWARD_MULTIPLIER:.2f}"

        item_credit_input.text = str(DEFAULT_ITEM_CREDIT_REWARD)

        status.text = "Settings reset to defaults."



    def generate_pressed(*_args: Any) -> None:

        if getattr(manager,'slay_transition_pending',False):return
        try:

            starting_credits = int(credits_input.text.strip() or DEFAULT_STARTING_CREDITS)

        except ValueError:

            show_error("Starting Credits must be a whole number.")

            return

        if starting_credits < 0:

            show_error("Starting Credits cannot be negative.")

            return

        seed_text = seed_input.text.strip()

        try:

            seed = int(seed_text) if seed_text else None

        except ValueError:

            show_error("Seed must be a whole number or left blank.")

            return

        if seed is not None and seed < 0:

            show_error("Seed cannot be negative.")

            return

        try:

            victory_multiplier = float(victory_multiplier_input.text.strip() or "1.00")

        except ValueError:

            show_error("Victory Credit Reward Multiplier must be a decimal number.")

            return

        if victory_multiplier < 0 or victory_multiplier == float("inf") or victory_multiplier != victory_multiplier:

            show_error("Victory Credit Reward Multiplier must be a finite non-negative number.")

            return

        try:

            item_credit_reward = int(item_credit_input.text.strip() or DEFAULT_ITEM_CREDIT_REWARD)

        except ValueError:

            show_error("Item Credit Reward must be a whole number.")

            return

        if item_credit_reward < 0:

            show_error("Item Credit Reward cannot be negative.")

            return

        difficulty = str(getattr(difficulty_button, "slay_value", DEFAULT_DIFFICULTY))

        game_speed = str(getattr(game_speed_button, "slay_value", DEFAULT_GAME_SPEED))

        try:
            mutation_frequency = float(mutation_button.text.strip() or "1.0")
            blessing_frequency = float(blessing_button.text.strip() or "1.0")
            campaign_length = int(campaign_length_input.text.strip() or DEFAULT_CAMPAIGN_LENGTH)
            if not all(math.isfinite(value) and value >= 0 for value in (mutation_frequency, blessing_frequency)):
                raise ValueError("Frequency multipliers must be finite non-negative numbers.")
            if not MIN_CAMPAIGN_LENGTH <= campaign_length <= run_options["max_layers"]():
                raise ValueError(f"Campaign Length must be between {MIN_CAMPAIGN_LENGTH} and {MAX_CAMPAIGN_LENGTH}.")
        except ValueError as exc:
            show_error(str(exc))
            return

        selected_mode = mode_button.slay_value
        if selected_mode == 'expedition' and manager.slay_commander_mode.active:
            if not getattr(manager,'_slay_commander_confirmed',False):
                __import__('slay_commander_ui').open_selection(manager,generate_pressed)
                return
            manager._slay_commander_confirmed=False
            from slay_commanders import COMMANDERS
            commander=COMMANDERS[manager.slay_selected_commander]
            for race,check in race_checks.items():check.active=race in commander.get('races',(commander['race'],))
        selected_races = tuple(race for race, check in race_checks.items() if check.active)
        selected_multi_class = bool(multi_class_check.active)
        custom_player_name = player_name_input.text.strip() or DEFAULT_PLAYER_NAME
        custom_save_name = save_name_input.text.strip()
        if not custom_save_name:
            choose_random_name()
            custom_save_name=save_name_input.text.strip()
        set_busy(True, "Generating Slay run...")



        def worker() -> None:

            try:

                run_dir, manifest = generate_run(

                    starting_credits, difficulty, seed=seed,
                    player_name=custom_player_name, save_name=custom_save_name, game_mode=selected_mode, selected_races=selected_races, always_multi_class=selected_multi_class, fog_of_war=fog_check.active,

                    mutation_frequency=mutation_frequency, blessing_frequency=blessing_frequency,

                    victory_credit_reward_multiplier=victory_multiplier,

                    item_credit_reward=item_credit_reward,

                    game_speed=game_speed, campaign_length=campaign_length,
                    extra_shop_slots=int(extra_shop_slots_button.slay_value),
                    start_with_spear=start_spear_button.slay_value == "yes",
                    start_with_kerrigan=start_kerrigan_button.slay_value == "yes",
                    **run_options["values"](),

                )

                Clock.schedule_once(lambda _dt: set_busy(True, "Starting private Archipelago server..."), 0)

                os.environ[RUN_DIR_ENV] = str(run_dir)

                port = server.start(run_dir)

                Clock.schedule_once(lambda _dt: activate_run_main_thread(run_dir, manifest, port), 0)

            except Exception as exc:

                logger.exception("Slay launcher run generation failed")

                Clock.schedule_once(lambda _dt, msg=str(exc): show_error(msg), 0)

        run_after_close(worker,"Slay run generator")



    def load_pressed(*_args: Any) -> None:

        available = list_runs()

        if not available:

            popup = Popup(

                title="Load Existing Run",

                content=Label(text="No launcher-created Slay runs were found yet."),

                size_hint=(0.72, 0.32),

            )

            popup.open()

            return



        list_layout = GridLayout(cols=1, spacing=dp(6), size_hint_y=None)

        list_layout.bind(minimum_height=list_layout.setter("height"))

        from kivy.uix.scrollview import ScrollView

        scroll = ScrollView()

        scroll.add_widget(list_layout)

        popup = Popup(title="Load Existing Run", content=scroll, size_hint=(0.90, 0.80))

        for run_dir, manifest in available:

            button = Button(text=_display_run_name(run_dir, manifest), size_hint_y=None, height=dp(64), halign="left", valign="middle", font_size=dp(14), padding=[dp(12), dp(4)])
            button.bind(size=lambda widget, value: setattr(widget, "text_size", (max(1, value[0]-dp(24)), value[1])))

            def choose(_btn: Any, rd: Path = run_dir, mf: dict[str, Any] = manifest) -> None:

                popup.dismiss()

                set_busy(True, f"Loading run {rd.name}...")

                start_existing(rd, mf)

            button.bind(on_release=choose)

            list_layout.add_widget(button)

        popup.open()



    generate_button.bind(on_release=generate_pressed)

    load_button.bind(on_release=load_pressed)
    manager.slay_load_run=load_pressed

    reset_button.bind(on_release=reset_defaults)





    try:

        manager.screens.switch_screens(setup_tab)

        setup_tab.active = True

    except Exception:

        pass

