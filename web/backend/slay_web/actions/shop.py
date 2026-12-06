"""商店：页面、购买/锁定/刷新/服务，以及开发者商店。"""
from .battle import battle_committed
from ..assets_url import icons


def developer(env, payload):
    command = payload
    action = command.get("action")
    from slay_developer_mode import enabled as developer_shop_enabled
    if not developer_shop_enabled(env.ctx):
        env.emit("notice",message="当前无法使用开发者商店。")
        return
    if action=="developer_buy":
        ok,message=env.shop.developer_buy(command.get("token"))
        if not ok:env.emit("notice",message=message)
    page=env.shop.developer_page(str(command.get("query","")),str(command.get("group","全部")),int(command.get("page",0)))
    env.emit("developer_shop",request=command.get("request"),**icons(page))


def shop(env, payload):
    command = payload
    action = command.get("action")
    if action != "shop":
        operation = {"buy":env.shop.buy,"lock_tech":env.shop.lock,"reroll_shop":env.shop.refresh,"shop_service":env.shop.service}[action]
        ok,message = (False,"关卡进行中。") if env.running() else operation(command.get("token"))
        if not ok:
            env.emit("notice",message=message)
    env.emit("shop",**icons(env.shop.snapshot()),running=env.running() or battle_committed(env.rules, env.ctx))
