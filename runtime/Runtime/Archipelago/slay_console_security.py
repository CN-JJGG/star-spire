"""控制台开发者命令的口令授权（纯标准库：Ed25519 签名 + scrypt 口令派生）。

只有开发者解锁类命令（解锁指挥官 / 实验版）需要口令；作弊类命令（/credits、/victory、
/godmode、/boon、/addtest…）不经过本模块，保持开放。

设计约束：
* 口令本身从不落盘、不进日志、不进异常文本：它只是 scrypt 的输入，派生出 32 字节
  Ed25519 种子；本模块只嵌入由它派生的**公钥**常量。没有口令就算不出私钥，因此
  无法签发有效凭证。
* 授权结果是一份带签名的 JSON 凭证（schema 固定、带域分隔前缀）。服务端与运行时
  各自独立验签，谁都不能靠伪造/旧版明文解锁文件绕过。
* 校验失败一律拒绝（fail closed）：长度错、非规范编码、非法点、多余字段、版本或
  scope 不符、签名不符、任何解析异常都按未授权处理。
* 只用标准库：嵌入式 Python 没有 cryptography/nacl 之类第三方库。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import threading
import time
from pathlib import Path

__all__ = [
    "AuthorizationError", "GRANT_VERSION", "SCOPES", "PUBLIC_KEY_HEX",
    "ed25519_public_key", "ed25519_sign", "ed25519_verify",
    "derive_public_key", "verify_password", "issue_grant", "verify_grant",
    "grant_path", "read_grant", "write_grant", "has_valid_grant",
    "progression_clears", "commander_available", "reset_throttle",
    "CHAIN_ORDER", "UNLOCK_CHAIN", "DEFAULT_UNLOCKED", "EXPERIMENT_COMMANDERS", "PROGRESSION_FILE",
]

# --------------------------------------------------------------------------- Ed25519（RFC 8032）

_P = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_D2 = 2 * _D % _P
_SQRT_M1 = pow(2, (_P - 1) // 4, _P)
_IDENTITY = (0, 1, 1, 0)
_IDENTITY_BYTES = b"\x01" + b"\x00" * 31


def _mod_sqrt(value: int) -> int | None:
    """p ≡ 5 (mod 8)：返回平方根，无解返回 None。"""
    value %= _P
    if value == 0:
        return 0
    root = pow(value, (_P + 3) // 8, _P)
    if root * root % _P != value:
        root = root * _SQRT_M1 % _P
        if root * root % _P != value:
            return None
    return root


def _recover_x(y: int, sign: int) -> int:
    y2 = y * y % _P
    x2 = (y2 - 1) * pow(_D * y2 + 1, _P - 2, _P) % _P
    x = _mod_sqrt(x2)
    if x is None:
        raise ValueError("点不在曲线上。")
    if x == 0 and sign:
        raise ValueError("非法的点编码。")
    if x & 1 != sign:
        x = _P - x
    return x


def _point_add(first, second):
    x1, y1, z1, t1 = first
    x2, y2, z2, t2 = second
    a = (y1 - x1) * (y2 - x2) % _P
    b = (y1 + x1) * (y2 + x2) % _P
    c = t1 * _D2 * t2 % _P
    d = z1 * 2 * z2 % _P
    e, f, g, h = b - a, d - c, d + c, b + a
    return (e * f % _P, g * h % _P, f * g % _P, e * h % _P)


def _point_mul(scalar: int, point):
    result = _IDENTITY
    addend = point
    scalar = int(scalar)
    while scalar > 0:
        if scalar & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        scalar >>= 1
    return result


def _point_compress(point) -> bytes:
    x, y, z, _ = point
    z_inv = pow(z, _P - 2, _P)
    return ((y * z_inv % _P) | ((x * z_inv % _P & 1) << 255)).to_bytes(32, "little")


def _point_decompress(data: bytes):
    if len(data) != 32:
        raise ValueError("点编码长度错误。")
    raw = int.from_bytes(data, "little")
    sign = raw >> 255
    y = raw & ((1 << 255) - 1)
    if y >= _P:
        raise ValueError("非规范的点编码。")
    x = _recover_x(y, sign)
    return (x, y, 1, x * y % _P)


_BASE_Y = 4 * pow(5, _P - 2, _P) % _P
_BASE_X = _recover_x(_BASE_Y, 0)
_BASE = (_BASE_X, _BASE_Y, 1, _BASE_X * _BASE_Y % _P)


def _is_small_order(point) -> bool:
    return _point_compress(_point_mul(8, point)) == _IDENTITY_BYTES


def _secret_expand(seed: bytes) -> tuple[int, bytes]:
    if not isinstance(seed, (bytes, bytearray)) or len(seed) != 32:
        raise ValueError("Ed25519 种子必须是 32 字节。")
    digest = hashlib.sha512(bytes(seed)).digest()
    scalar = int.from_bytes(digest[:32], "little")
    scalar &= (1 << 254) - 8      # 清最低 3 位与最高位
    scalar |= 1 << 254            # 置位 254（clamping）
    return scalar, digest[32:]


def ed25519_public_key(seed: bytes) -> bytes:
    """32 字节种子 → 32 字节公钥（RFC 8032 §5.1.5）。"""
    scalar, _ = _secret_expand(seed)
    return _point_compress(_point_mul(scalar, _BASE))


def ed25519_sign(seed: bytes, message: bytes) -> bytes:
    """32 字节种子签名，返回 64 字节 R||S（RFC 8032 §5.1.6）。"""
    scalar, prefix = _secret_expand(seed)
    public = _point_compress(_point_mul(scalar, _BASE))
    message = bytes(message)
    nonce = int.from_bytes(hashlib.sha512(prefix + message).digest(), "little") % _L
    r = _point_compress(_point_mul(nonce, _BASE))
    challenge = int.from_bytes(hashlib.sha512(r + public + message).digest(), "little") % _L
    return r + ((nonce + challenge * scalar) % _L).to_bytes(32, "little")


def ed25519_verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """严格验签（RFC 8032 §5.1.7）：任何不合规范/非法的输入都返回 False。"""
    try:
        if not isinstance(public_key, (bytes, bytearray)) or len(public_key) != 32:
            return False
        if not isinstance(signature, (bytes, bytearray)) or len(signature) != 64:
            return False
        public_key, signature, message = bytes(public_key), bytes(signature), bytes(message)
        point_a = _point_decompress(public_key)
        if _is_small_order(point_a):
            return False
        encoded_r, encoded_s = signature[:32], signature[32:]
        point_r = _point_decompress(encoded_r)
        if _is_small_order(point_r):
            return False
        s = int.from_bytes(encoded_s, "little")
        if s >= _L:                                   # 非规范的 S
            return False
        k = int.from_bytes(hashlib.sha512(encoded_r + public_key + message).digest(), "little") % _L
        left = _point_compress(_point_mul(s, _BASE))
        right = _point_compress(_point_add(point_r, _point_mul(k, point_a)))
        return hmac.compare_digest(left, right)
    except Exception:
        return False


# --------------------------------------------------------------------------- 口令 → 种子 → 公钥

# 公开的 KDF 参数：盐固定、可公开；安全性来自口令本身。
_KDF_SALT = b"star-spire/console-grant/v2"
_KDF_N = 1 << 15
_KDF_R = 8
_KDF_P = 1
_KDF_DKLEN = 32
_KDF_MAXMEM = 128 * 1024 * 1024

# 由授权口令经上面的 KDF 派生出的 Ed25519 公钥（只有公钥，口令与私钥都不在仓库里）。
PUBLIC_KEY_HEX = "a08be0220274190ecfe167fe91f131f727346dd0e473889c310b8ae8983350ca"


class AuthorizationError(Exception):
    """口令无效或无权执行该命令。异常文本永不含口令。"""


def _derive_seed(password: str) -> bytes:
    if not isinstance(password, str) or not password:
        raise AuthorizationError("口令无效或无权执行该命令。")
    return hashlib.scrypt(password.encode("utf-8"), salt=_KDF_SALT, n=_KDF_N, r=_KDF_R, p=_KDF_P,
                          maxmem=_KDF_MAXMEM, dklen=_KDF_DKLEN)


def _expected_public_key() -> bytes:
    return bytes.fromhex(PUBLIC_KEY_HEX)


def derive_public_key(password: str) -> str:
    """口令 → 公钥 hex。只在离线生成/校验 PUBLIC_KEY_HEX 时用。"""
    return ed25519_public_key(_derive_seed(password)).hex()


# 轻微失败限速：连续失败若干次后，下一次尝试先短暂等待，拖慢暴力猜测。
_FAILURE_LOCK = threading.Lock()
_FAILURES = 0
_FAILURE_THRESHOLD = 5
_FAILURE_STEP = 0.25
_FAILURE_DELAY_CAP = 2.0


def _throttle_delay() -> float:
    with _FAILURE_LOCK:
        failures = _FAILURES
    if failures < _FAILURE_THRESHOLD:
        return 0.0
    return min(_FAILURE_STEP * (failures - _FAILURE_THRESHOLD + 1), _FAILURE_DELAY_CAP)


def _note_result(success: bool) -> None:
    global _FAILURES
    with _FAILURE_LOCK:
        _FAILURES = 0 if success else min(_FAILURES + 1, 64)


def reset_throttle() -> None:
    """清空失败计数（测试用）。"""
    global _FAILURES
    with _FAILURE_LOCK:
        _FAILURES = 0


def _authorize(password: str) -> bytes:
    """口令正确则返回 Ed25519 种子，否则抛 AuthorizationError（不泄漏任何细节）。"""
    delay = _throttle_delay()
    if delay:
        time.sleep(delay)
    try:
        seed = _derive_seed(password)
    except AuthorizationError:
        _note_result(False)
        raise
    except Exception:
        _note_result(False)
        raise AuthorizationError("口令无效或无权执行该命令。") from None
    try:
        expected = _expected_public_key()
        derived = ed25519_public_key(seed)
    except Exception:
        _note_result(False)
        raise AuthorizationError("口令无效或无权执行该命令。") from None
    if not hmac.compare_digest(derived, expected):     # 常量时间比较
        _note_result(False)
        raise AuthorizationError("口令无效或无权执行该命令。")
    _note_result(True)
    return seed


def verify_password(password: str) -> bool:
    """口令是否与模块内嵌公钥匹配（常量时间比较）。"""
    try:
        _authorize(password)
    except Exception:
        return False
    return True


# --------------------------------------------------------------------------- 授权凭证

GRANT_VERSION = 2
GRANT_DOMAIN = b"star-spire/console-grant/v2\n"
GRANT_DIR = "console_grants"
MAX_GRANT_BYTES = 4096

# 受保护的 scope 白名单。其他命令（作弊类）不需要授权，因此不在这里。
_SCOPE_FILES = {
    "commander:kerrigan": "commander_kerrigan.json",
    "commander:artanis": "commander_artanis.json",
    "commander:mengsk": "commander_mengsk.json",
    "experiment:abathur": "experiment_abathur.json",
    "experiment:dehaka": "experiment_dehaka.json",
    "experiment:stukov": "experiment_stukov.json",
}
SCOPES = tuple(_SCOPE_FILES)

CHAIN_ORDER = ("raynor", "kerrigan", "artanis", "mengsk")
# 主线前三位（雷诺、凯瑞甘、阿塔尼斯）初始可用；任意一位通关一周目即可解锁蒙斯克，或使用签名授权。
DEFAULT_UNLOCKED = ("raynor", "kerrigan", "artanis")
UNLOCK_CHAIN = {"mengsk": DEFAULT_UNLOCKED}
EXPERIMENT_COMMANDERS = {"abathur": "experiment:abathur", "dehaka": "experiment:dehaka",
                         "stukov": "experiment:stukov"}
PROGRESSION_FILE = "commander_progression.json"

_GRANT_FIELDS = frozenset(("version", "scope", "issued_at", "nonce", "sig"))
_NONCE_PATTERN = re.compile(r"[0-9a-f]{32}")
_SIGNATURE_PATTERN = re.compile(r"[0-9a-f]{128}")


def _canonical_json(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _signing_message(grant: dict) -> bytes:
    payload = {"version": grant["version"], "scope": grant["scope"],
               "issued_at": grant["issued_at"], "nonce": grant["nonce"]}
    return GRANT_DOMAIN + _canonical_json(payload)


def issue_grant(password: str, scope: str) -> dict:
    """口令正确则签发该 scope 的授权凭证；否则抛 AuthorizationError。"""
    if scope not in _SCOPE_FILES:
        raise ValueError("无效的授权范围。")
    seed = _authorize(password)
    grant = {"version": GRANT_VERSION, "scope": scope, "issued_at": int(time.time()),
             "nonce": secrets.token_hex(16)}
    grant["sig"] = ed25519_sign(seed, _signing_message(grant)).hex()
    return grant


def verify_grant(grant, scope: str) -> bool:
    """严格验签：字段、类型、版本、scope、编码、签名全部符合才算有效。"""
    try:
        if not isinstance(grant, dict) or set(grant) != _GRANT_FIELDS:
            return False
        if not isinstance(scope, str) or scope not in _SCOPE_FILES:
            return False
        version = grant["version"]
        if type(version) is not int or version != GRANT_VERSION:
            return False
        declared = grant["scope"]
        if not isinstance(declared, str) or declared != scope:
            return False
        issued_at = grant["issued_at"]
        if type(issued_at) is not int or not 0 <= issued_at < 2 ** 63:
            return False
        nonce, signature = grant["nonce"], grant["sig"]
        if not isinstance(nonce, str) or not _NONCE_PATTERN.fullmatch(nonce):
            return False
        if not isinstance(signature, str) or not _SIGNATURE_PATTERN.fullmatch(signature):
            return False
        return ed25519_verify(_expected_public_key(), _signing_message(grant), bytes.fromhex(signature))
    except Exception:
        return False


def grant_path(config_dir, scope: str) -> Path:
    """授权文件路径：<Config>/console_grants/<scope>.json（scope 走白名单，杜绝路径穿越）。"""
    if not isinstance(scope, str) or scope not in _SCOPE_FILES:
        raise ValueError("无效的授权范围。")
    return Path(config_dir) / GRANT_DIR / _SCOPE_FILES[scope]


def read_grant(config_dir, scope: str) -> dict | None:
    """读取授权文件；缺失或不可读返回 None（内容是否有效由 verify_grant 判定）。"""
    try:
        raw = grant_path(config_dir, scope).read_bytes()
    except (OSError, ValueError):
        return None
    if len(raw) > MAX_GRANT_BYTES:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def write_grant(config_dir, scope: str, grant: dict) -> Path:
    """原子写入授权文件。凭证本身无效时拒绝落盘。"""
    if not verify_grant(grant, scope):
        raise ValueError("授权凭证无效。")
    path = grant_path(config_dir, scope)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {key: grant[key] for key in ("version", "scope", "issued_at", "nonce", "sig")}
    encoded = json.dumps(payload, ensure_ascii=True, indent=2, sort_keys=True).encode("utf-8")
    handle = tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False)
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def has_valid_grant(config_dir, scope: str) -> bool:
    """<Config> 下是否存在该 scope 的有效签名授权（server 与 runtime 共用）。"""
    try:
        grant = read_grant(config_dir, scope)
    except Exception:
        return False
    return grant is not None and verify_grant(grant, scope)


# --------------------------------------------------------------------------- 指挥官准入（server 与 runtime 共用）

def progression_clears(config_dir) -> dict:
    """读取主线通关记录：只认 commander_progression.json 里正整数次数的 clears。"""
    try:
        data = json.loads((Path(config_dir) / PROGRESSION_FILE).read_bytes())
    except (OSError, ValueError, RecursionError):
        return {}
    raw = data.get("clears") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return {}
    return {key: value for key, value in raw.items()
            if key in CHAIN_ORDER and type(value) is int and value > 0}


def commander_available(config_dir, commander) -> bool:
    """该指挥官当前能否新建旅程。

    雷诺、凯瑞甘、阿塔尼斯初始可用；蒙斯克由「任意一位初始指挥官通关一周目」或签名授权解锁；
    实验版三位只看实验授权；未知指挥官一律按未授权处理。
    """
    if commander in DEFAULT_UNLOCKED:
        return True
    if commander in UNLOCK_CHAIN:
        clears = progression_clears(config_dir)
        required = UNLOCK_CHAIN[commander]
        required = (required,) if isinstance(required, str) else required
        return (any(clears.get(name, 0) > 0 for name in required)
                or has_valid_grant(config_dir, "commander:" + commander))
    if commander in EXPERIMENT_COMMANDERS:
        return has_valid_grant(config_dir, EXPERIMENT_COMMANDERS[commander])
    return False
