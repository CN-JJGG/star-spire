import asyncio
import os
import sys
from contextlib import suppress

from aiohttp import ClientWebSocketResponse
from worlds._sc2common.bot import logger
from .proto import sc2api_pb2 as sc_pb

from .data import Status


# The first map load compiles shaders and unpacks the map/mod. On a slow disk
# that can exceed the historical 180 second limit, so it is configurable.
STARTUP_TIMEOUT_ENV = "SLAY_SC2_STARTUP_TIMEOUT"
DEFAULT_STARTUP_TIMEOUT = 180
MIN_STARTUP_TIMEOUT = 30
MAX_STARTUP_TIMEOUT = 1800


def startup_timeout() -> float:
    """Effective create_game/join_game read timeout, in seconds."""
    raw = os.environ.get(STARTUP_TIMEOUT_ENV, "").strip()
    if not raw:
        return float(DEFAULT_STARTUP_TIMEOUT)
    try:
        value = float(raw)
    except ValueError:
        logger.warning(
            f"{STARTUP_TIMEOUT_ENV} 的值 {raw!r} 不是数字，仍使用默认 {DEFAULT_STARTUP_TIMEOUT} 秒。"
        )
        return float(DEFAULT_STARTUP_TIMEOUT)
    if value != value or not MIN_STARTUP_TIMEOUT <= value <= MAX_STARTUP_TIMEOUT:
        # nan compares false against every bound above, so it lands here too.
        logger.warning(
            f"{STARTUP_TIMEOUT_ENV}={raw} 超出 {MIN_STARTUP_TIMEOUT}–{MAX_STARTUP_TIMEOUT} 秒范围，仍使用默认 {DEFAULT_STARTUP_TIMEOUT} 秒。"
        )
        return float(DEFAULT_STARTUP_TIMEOUT)
    logger.info(f"地图创建或加入的等待上限为 {int(value)} 秒（{STARTUP_TIMEOUT_ENV}）。")
    return float(value)


class ProtocolError(Exception):

    @property
    def is_game_over_error(self) -> bool:
        return self.args[0] in ["['Game has already ended']", "['Not supported if game has already ended']"]


class ConnectionAlreadyClosed(ProtocolError):
    pass


class StartupWaitAborted(ProtocolError):
    """The host ended a startup wait early because the game had already failed.

    Raised in place of the normal timeout so the launcher can report the real
    cause (for example a lost DirectX device) instead of waiting for the read
    timeout to expire.
    """

    def __init__(self, message, reason=None):
        super().__init__(message)
        self.reason = reason


class Protocol:

    def __init__(self, ws):
        """
        A class for communicating with an SCII application.
        :param ws: the websocket (type: aiohttp.ClientWebSocketResponse) used to communicate with a specific SCII app
        """
        assert ws
        self._ws: ClientWebSocketResponse = ws
        self._status: Status = None

    async def __request(self, request, response_timeout=None):
        logger.debug("Sending request: {!r}", request)
        try:
            await self._ws.send_bytes(request.SerializeToString())
        except TypeError as exc:
            logger.exception("Cannot send: Connection already closed.")
            raise ConnectionAlreadyClosed("Connection already closed.") from exc
        logger.debug("Request sent")

        response = sc_pb.Response()
        try:
            startup = request.HasField("create_game") or request.HasField("join_game")
            response_bytes = await asyncio.wait_for(
                self._ws.receive_bytes(), timeout=startup_timeout() if startup else response_timeout
            )
        except TypeError as exc:
            if self._status == Status.ended:
                logger.info("Cannot receive: Game has already ended.")
                raise ConnectionAlreadyClosed("Game has already ended") from exc
            logger.error("Cannot receive: Connection already closed.")
            raise ConnectionAlreadyClosed("Connection already closed.") from exc
        except asyncio.TimeoutError as exc:
            if not startup:
                raise
            await self._ws.close()
            limit = int(startup_timeout())
            raise ProtocolError(
                f"地图创建或加入超过{limit}秒：星际2本地接口已连接，但游戏未完成地图加载。"
                f"请查看运行日志中的地图及依赖路径；如为首次启动，可设置环境变量 {STARTUP_TIMEOUT_ENV} "
                f"（{MIN_STARTUP_TIMEOUT}–{MAX_STARTUP_TIMEOUT} 秒）延长等待上限。"
            ) from exc
        except asyncio.CancelledError:
            # If request is sent, the response must be received before reraising cancel
            try:
                await self._ws.receive_bytes()
            except asyncio.CancelledError:
                logger.critical("Requests must not be cancelled multiple times")
                sys.exit(2)
            raise

        response.ParseFromString(response_bytes)
        logger.debug("Response received")
        return response

    async def _execute(self, *, _response_timeout=None, **kwargs):
        assert len(kwargs) == 1, "Only one request allowed by the API"

        response = await self.__request(sc_pb.Request(**kwargs), _response_timeout)

        new_status = Status(response.status)
        if new_status != self._status:
            logger.info(f"Client status changed to {new_status} (was {self._status})")
        self._status = new_status

        if response.error:
            logger.debug(f"Response contained an error: {response.error}")
            raise ProtocolError(f"{response.error}")

        return response

    async def ping(self):
        result = await self._execute(ping=sc_pb.RequestPing())
        return result

    async def quit(self):
        with suppress(ConnectionAlreadyClosed, ConnectionResetError):
            await self._execute(quit=sc_pb.RequestQuit())
