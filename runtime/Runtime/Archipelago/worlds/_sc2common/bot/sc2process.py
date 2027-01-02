import asyncio
import os
import os.path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import suppress
from typing import Any, Dict, List, Optional, Tuple, Union

import aiohttp
import portpicker
from worlds._sc2common.bot import logger

from . import paths, wsl
from .controller import Controller
from .paths import Paths
from .versions import VERSIONS


_DISPLAY_MODES = {"windowed": 0, "borderless": 1, "fullscreen": 2}


def _display_mode(value: Union[bool, int, str]) -> int:
    if isinstance(value, bool):
        return 2 if value else 0
    if isinstance(value, int):
        return value
    return _DISPLAY_MODES[str(value).strip().lower()]


class kill_switch:
    _to_kill: List[Any] = []

    @classmethod
    def add(cls, value):
        logger.debug("kill_switch: Add switch")
        cls._to_kill.append(value)

    @classmethod
    def kill(cls, value):
        logger.info(f"kill_switch: Process cleanup for 1 process")
        value._clean(verbose=False)

    @classmethod
    def kill_all(cls):
        logger.info(f"kill_switch: Process cleanup for {len(cls._to_kill)} processes")
        for p in cls._to_kill:
            # pylint: disable=W0212
            p._clean(verbose=False)


class SC2Process:
    """
    A class for handling SCII applications.

    :param host: hostname for the url the SCII application will listen to
    :param port: the websocket port the SCII application will listen to
    :param fullscreen: bool compatibility switch, or a display mode name ("windowed"/"borderless"/"fullscreen") / int 0-2, defaults to False
    :param resolution: (window width, window height) in pixels, defaults to (1024, 768)
    :param placement: (x, y) the distances of the SCII app's top left corner from the top left corner of the screen
                       e.g. (20, 30) is 20 to the right of the screen's left border, and 30 below the top border
    :param render:
    :param sc2_version:
    :param base_build:
    :param data_hash:
    """

    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        fullscreen: Union[bool, int, str] = False,
        resolution: Optional[Union[List[int], Tuple[int, int]]] = None,
        placement: Optional[Union[List[int], Tuple[int, int]]] = None,
        render: bool = False,
        sc2_version: str = None,
        base_build: str = None,
        data_hash: str = None,
    ) -> None:
        assert isinstance(host, str) or host is None
        assert isinstance(port, int) or port is None

        self._render = render
        # SC2 display modes: 0 = windowed, 1 = borderless fullscreen, 2 = exclusive fullscreen.
        # `fullscreen` also accepts a mode name/int from the launcher (default: borderless).
        display_mode = _display_mode(fullscreen)
        self._arguments: Dict[str, str] = {"-displayMode": str(display_mode)}
        if display_mode == 0:
            if resolution and len(resolution) == 2:
                self._arguments["-windowwidth"] = str(resolution[0])
                self._arguments["-windowheight"] = str(resolution[1])
            if placement and len(placement) == 2:
                self._arguments["-windowx"] = str(placement[0])
                self._arguments["-windowy"] = str(placement[1])

        self._host = host or os.environ.get("SC2CLIENTHOST", "127.0.0.1")
        self._serverhost = os.environ.get("SC2SERVERHOST", self._host)

        if port is None:
            self._port = portpicker.pick_unused_port()
        else:
            self._port = port
        self._used_portpicker = bool(port is None)
        self._tmp_dir = tempfile.mkdtemp(prefix="SC2_")
        self._process: subprocess = None
        self._session = None
        self._ws = None
        self._sc2_version = sc2_version
        self._base_build = base_build
        self._data_hash = data_hash

    async def __aenter__(self) -> Controller:
        kill_switch.add(self)

        def signal_handler(*_args):
            # unused arguments: signal handling library expects all signal
            # callback handlers to accept two positional arguments
            kill_switch.kill_all()

        signal.signal(signal.SIGINT, signal_handler)

        try:
            self._process = self._launch()
            self._ws = await self._connect()
        except:
            await self._close_connection()
            self._clean()
            raise

        return Controller(self._ws, self)

    async def __aexit__(self, *args):
        logger.debug("SC2 API connection closing")
        await self._close_connection()
        kill_switch.kill(self)
        signal.signal(signal.SIGINT, signal.SIG_DFL)

    @property
    def ws_url(self):
        return f"ws://{self._host}:{self._port}/sc2api"

    @property
    def versions(self):
        """Opens the versions.json file which origins from
        https://github.com/Blizzard/s2client-proto/blob/master/buildinfo/versions.json"""
        return VERSIONS

    def find_data_hash(self, target_sc2_version: str) -> Optional[str]:
        """ Returns the data hash from the matching version string. """
        version: dict
        for version in self.versions:
            if version["label"] == target_sc2_version:
                return version["data-hash"]
        return None

    def _launch(self):
        if self._base_build:
            executable = str(paths.latest_executeble(Paths.BASE / "Versions", self._base_build))
        else:
            executable = str(Paths.EXECUTABLE)
        if self._port is None:
            self._port = portpicker.pick_unused_port()
            self._used_portpicker = True
        args = paths.get_runner_args(Paths.CWD) + [
            executable,
            "-listen",
            self._serverhost,
            "-port",
            str(self._port),
            "-dataDir",
            str(Paths.BASE),
            "-tempDir",
            self._tmp_dir,
        ]
        for arg, value in self._arguments.items():
            args.append(arg)
            args.append(value)
        if self._sc2_version:

            def special_match(strg: str):
                """ Tests if the specified version is in the versions.py dict. """
                for version in self.versions:
                    if version["label"] == strg:
                        return True
                return False

            valid_version_string = special_match(self._sc2_version)
            if valid_version_string:
                self._data_hash = self.find_data_hash(self._sc2_version)
                assert (
                    self._data_hash is not None
                ), f"StarCraft 2 Client version ({self._sc2_version}) was not found inside sc2/versions.py file. Please check your spelling or check the versions.py file."

            else:
                logger.warning(
                    f'The submitted version string in sc2.rungame() function call (sc2_version="{self._sc2_version}") was not found in versions.py. Running latest version instead.'
                )

        if self._data_hash:
            args.extend(["-dataVersion", self._data_hash])

        if self._render:
            args.extend(["-eglpath", "libEGL.so"])

        # if logger.getEffectiveLevel() <= logging.DEBUG:
        if os.environ.get("SLAY_SC2_VERBOSE", "").lower() in {"1", "true"}:
            args.append("-verbose")
        logger.info(f"SC2 executable: {executable}; data root: {Paths.BASE}; API: {self.ws_url}")

        sc2_cwd = str(Paths.CWD) if Paths.CWD else None

        if paths.PF in {"WSL1", "WSL2"}:
            return wsl.run(args, sc2_cwd)

        startupinfo = None
        stderr = subprocess.DEVNULL
        if sys.platform == "win32":
            # The game owns a visible window independently of the background launcher.
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags = subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 1  # SW_SHOWNORMAL
            # Keep loader diagnostics in the launcher's inherited stderr log.
            stderr = None

        game_environment = getattr(self, "_slay_launch_environment", None)
        logger.info("SC2 launch argv: {}", args)
        process = subprocess.Popen(
            args,
            cwd=sc2_cwd,
            stderr=stderr,
            startupinfo=startupinfo,
            env=game_environment,
        )
        logger.info(f"SC2 process created: PID={process.pid}")
        return process

    async def _connect(self):
        deadline = time.monotonic() + 180
        self._session = aiohttp.ClientSession()
        attempt = 0
        while time.monotonic() < deadline:
            if self._process is None:
                raise RuntimeError("星际2启动已取消。")
            exit_code = self._process.poll()
            if exit_code is not None:
                raise RuntimeError(f"星际2在本地接口就绪前退出，退出代码：{exit_code}。请检查启动日志中的安装路径。")
            try:
                ws = await asyncio.wait_for(self._session.ws_connect(self.ws_url),
                                            timeout=min(3, max(0.1, deadline - time.monotonic())))
                # A websocket can connect just as our owned process exits. Do not
                # continue with a stale or unrelated endpoint in that race.
                if self._process is None:
                    await ws.close()
                    raise RuntimeError("星际2启动已取消。")
                exit_code = self._process.poll()
                if exit_code is not None:
                    await ws.close()
                    raise RuntimeError(f"星际2在本地接口连接完成时已退出，退出代码：{exit_code}。请检查启动日志中的安装路径。")
                logger.info(f"星际2本地接口已连接：{self.ws_url}")
                return ws
            except (aiohttp.ClientError, asyncio.TimeoutError):
                attempt += 1
                if attempt == 1 or attempt % 15 == 0:
                    logger.info(f"正在等待星际2本地接口：{self.ws_url}（尝试 {attempt} 次）")
                await asyncio.sleep(min(1, max(0, deadline - time.monotonic())))
        raise TimeoutError(f"星际2本地接口在180秒内未就绪：{self.ws_url}。请检查游戏启动画面与安装路径。")

    async def _close_connection(self):
        logger.info(f"Closing connection at {self._port}...")

        if self._ws is not None:
            await self._ws.close()

        if self._session is not None:
            await self._session.close()

    # pylint: disable=R0912
    def _clean(self, verbose=True):
        if verbose:
            logger.info("Cleaning up...")

        if self._process is not None:
            if paths.PF in {"WSL1", "WSL2"}:
                if wsl.kill(self._process):
                    logger.error("KILLED")
            elif self._process.poll() is None:
                for _ in range(3):
                    self._process.terminate()
                    time.sleep(0.5)
                    if not self._process or self._process.poll() is not None:
                        break
            else:
                self._process.kill()
                self._process.wait()
                logger.error("KILLED")
            # Try to kill wineserver on linux
            if paths.PF in {"Linux", "WineLinux"}:
                # Command wineserver not detected
                with suppress(FileNotFoundError):
                    with subprocess.Popen(["wineserver", "-k"]) as p:
                        p.wait()

        if os.path.exists(self._tmp_dir):
            shutil.rmtree(self._tmp_dir)

        self._process = None
        self._ws = None
        if self._used_portpicker and self._port is not None:
            portpicker.return_port(self._port)
            self._port = None
        if verbose:
            logger.info("Cleanup complete")
