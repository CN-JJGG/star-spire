import { useState } from "react";
import type { DeveloperBattleRow, DeveloperEventRow, DeveloperShopFrame } from "../../protocol/events";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import { Button } from "../../ui/Button";
import { Icon } from "../../ui/Icon";
import { Card, CardGrid, Empty, LockBanner, Pagination, SearchField, qualityOf } from "../../ui/blocks";
import "./developer.css";

/**
 * 开发者房间：三个后端分支合到一屏。
 * 事件 / 试玩目录来自 route 帧（session.py:307 的 developerEvents / developerBattles），
 * 商店来自 developer_shop 帧（shop.py:150 的 developer_page）。
 *
 * actions.ts 把 start_developer_event 的参数写成 id/key，后端 battle.py:98 读的是 option；
 * developer_buy 还要带 query/page，后端才会回同一页（shop.py:14-16）。契约本轮不改，
 * 这里按后端字段原样发，并在发单后由后端回帧刷新本屏。
 */
const sendDev = send as unknown as (action: Record<string, unknown>) => void;

function preview(text?: string): string {
  const value = text ?? "";
  return value.length > 90 ? value.slice(0, 90) + "…" : value;
}

function cost(price: number): string {
  return price > 0 ? `${price} 军费` : "免费";
}

export function Developer() {
  const { developerShop, route } = useSession();
  const frame = developerShop as DeveloperShopFrame | null;
  const [query, setQuery] = useState("");

  const events = (route?.developerEvents ?? []) as DeveloperEventRow[];
  const battles = (route?.developerBattles ?? []) as DeveloperBattleRow[];
  const rows = frame?.rows ?? [];
  const running = Boolean(route?.running);

  const openShop = (nextQuery: string, page: number) => sendDev({
    action: "developer_shop", request: "screen", query: nextQuery, group: "全部", page,
  });
  const buy = (token: string) => sendDev({
    action: "developer_buy", request: "buy",
    token, query, group: "全部", page: frame?.page ?? 0,
  });

  return (
    <div className="dev">
      <div className="dev__top panel">
        <h1 className="dev__title">开发者房间</h1>
        <span className="dev__hint">仅开发模式 · 商店 {frame?.total ?? 0} 件</span>
        <Button className="dev__refresh" onClick={() => openShop(query, 0)}>刷新商店</Button>
      </div>
      {running ? <LockBanner text="关卡进行中：开发者商店只读，开发者事件与试玩需在战斗结束后启动。" /> : null}

      <div className="dev__body">
        <section className="dev__col" aria-labelledby="dev-events">
          <h2 className="dev__heading" id="dev-events">开发者事件<span className="dev__count">{events.length}</span></h2>
          <div className="dev__list">
            {events.map((event) => (
              <Card
                key={event.id}
                layout="stack"
                title={event.title}
                meta={event.id}
                actions={
                  <Button
                    variant="primary"
                    disabled={running}
                    aria-label={`开始事件：${event.title}`}
                    onClick={() => sendDev({ action: "start_developer_event", option: event.id })}
                  >
                    开始事件
                  </Button>
                }
              />
            ))}
            {events.length === 0 ? <Empty text="没有可开始的开发者事件：旅程配置需开启「开发者事件」。" /> : null}
          </div>
        </section>

        <section className="dev__col" aria-labelledby="dev-battles">
          <h2 className="dev__heading" id="dev-battles">试玩<span className="dev__count">{battles.length}</span></h2>
          <div className="dev__list">
            {battles.map((battle) => (
              <Card
                key={battle.id}
                layout="stack"
                title={battle.title}
                meta={battle.race}
                actions={
                  <Button
                    disabled={running}
                    aria-label={`窗口化试玩：${battle.title}`}
                    onClick={() => send({ action: "developer_play", mission: battle.id, windowed: true })}
                  >
                    窗口化试玩
                  </Button>
                }
              />
            ))}
            {battles.length === 0 ? <Empty text="没有可试玩的关卡：旅程配置需开启「自由选关」，并安装对应地图。" /> : null}
          </div>
        </section>

        <section className="dev__col dev__col--shop" aria-labelledby="dev-shop">
          <h2 className="dev__heading" id="dev-shop">开发者商店<span className="dev__count">{frame?.total ?? 0}</span></h2>
          <div className="dev__search">
            <SearchField value={query} onChange={setQuery} placeholder="搜索商品（名称或机器键）" />
            <Button aria-label="搜索开发者商品" onClick={() => openShop(query, 0)}>搜索</Button>
          </div>
          <CardGrid className="dev__grid">
            {rows.map((row) => (
              <Card
                key={row.token || row.name}
                quality={qualityOf(row)}
                icon={<Icon name={row.icon ?? null} size={38} />}
                title={row.name}
                badge={row.category}
                desc={preview(row.description)}
                status={row.eligible === false ? "不可购买" : cost(row.price)}
                actions={
                  <Button
                    variant="primary"
                    disabled={running || row.eligible === false || !row.token}
                    aria-label={`购买：${row.name}`}
                    onClick={() => buy(row.token)}
                  >
                    购买
                  </Button>
                }
              />
            ))}
            {rows.length === 0 ? <Empty text="没有匹配的开发者商品。" /> : null}
          </CardGrid>
          <Pagination page={frame?.page ?? 0} pages={frame?.pages ?? 1} onChange={(next) => openShop(query, next)} />
        </section>
      </div>
    </div>
  );
}
