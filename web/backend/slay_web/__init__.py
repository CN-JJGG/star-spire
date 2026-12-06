"""Slay web 后端：把既有的 session.py 会话包在 WebSocket 后面。

这个包**不引入新依赖**（aiohttp 随便携运行时一起发布），也不改游戏逻辑。
规范化（把 671 行的 session() 拆成 action 模块）在 actions/ 下独立演进，
传输层只认"一行一个 JSON"这个既有约定。
"""

__all__ = ["server"]
