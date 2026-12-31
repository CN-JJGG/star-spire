/**
 * 商店屏 —— 照 基线源代码/Desktop/Market.cs:238-310 ShowShop。
 *
 * 设计意图：左栏是军需官柜台（立绘 / 可用军费 / 四个动作），右栏是三段货架（科技通栏，遗物与消耗品并排）。
 * 商品卡是一套控件的三个态：可购买（主按钮）/ 不可购买（整卡压暗、状态标转警告）/
 * 已锁定（卡片选中描边、锁定钮变「取消锁定」），不换按钮样式。
 * 样本只有四件科技、另两段为空时，遗物 / 消耗品是两块「空货架」格吃掉剩余高度，版面不留无意义的空白。
 * 种族造型（泰伦硬边 / 星灵光滑对称 / 异虫非对称）由 CommanderScreen 注入的 data-race 决定，这里只组合 ui/commander 的控件。
 */
import { makeStyles } from "@fluentui/react-components";
import { useEffect, useRef, useState } from "react";
import { deck } from "../../audio";
import { usePreviewShopFrame, usePreviewShopOverride } from "../../dev/commanderPreview";
import type { Action } from "../../protocol/actions";
import { useSession } from "../../session/client";
import { frames, latestOf, useFrames } from "../../session/store";
import { overlay } from "../../ui/overlay";
import {
  Button,
  Card,
  CommanderPortrait,
  CommanderScope,
  CommanderScreen,
  EmptyState,
  Grid,
  OfferItem,
  Plate,
  SectionHeader,
  TwoPane,
  Wallet,
  priceTag,
  rankRow,
  type DataRows,
} from "../../ui/commander";
import { Button as MonoButton } from "../../ui/monohud";
import { OptionRow } from "./controls";
import { openDeveloperShop } from "./developer";
import type { ShopOption, ShopRow } from "./types";
import "./shop.css";

/** Market.cs:259 —— 军需官显示名。 */
const OFFICER: Record<string, string> = {
  raynor: "雷诺",
  kerrigan: "凯瑞甘",
  artanis: "阿塔尼斯",
  mengsk: "蒙斯克",
  stukov: "斯托科夫",
  abathur: "阿巴瑟",
  dehaka: "德哈卡",
};

/**
 * Market.cs:190-236 —— 一张商品卡。卡本身不是按钮，动作只在「购买 / 锁定」两枚钮上；
 * 三种状态（可购买 / 不可购买 / 已锁定）是同一套控件的不同态：状态标、整卡压暗、卡片描边、按钮主次与禁用。
 */
function ShopCard({
  row,
  running,
  credits,
  floor,
  onCommand,
}: {
  row: ShopRow;
  running: boolean;
  credits: number;
  floor: number;
  onCommand: (action: "buy" | "lock_tech", token: string) => void;
}) {
  const part = row.category === "component" || row.category === "catalyst";
  const lockable = row.category === "technology" || part;
  const canAfford = credits - row.price >= floor;    // Market.cs:282
  const buyable = row.eligible && canAfford;
  // Market.cs:283 —— 按钮文案照基线：不可购买 / 超出透支线 / 军费不足 / 购买
  const moduleCard = row.category === "organ" || row.category === "gene";
  const buyLabel = !row.eligible
    ? (moduleCard && row.bought ? "本轮已购" : row.category === "primal" && row.bought ? "已解锁" : row.bought ? "已购买" : "不可购买")
    : !canAfford ? (floor < 0 ? "超出透支线" : "军费不足") : "购买";
  const stateText = !buyable ? buyLabel : row.locked ? "已锁定" : "可购买";
  const holdLabel = row.locked ? "取消锁定" : row.lockUsed ? "已保留一次" : part ? "锁定商品" : "锁定科技";   // Market.cs:287
  const rows: DataRows = [rankRow(row.quality), { label: "分组", value: row.group }, { label: "军费", value: priceTag(row.price) }];
  if (moduleCard) rows.splice(1, 0, { label: "持有数量", value: String(Number(row.bought)) });
  return (
    <OfferItem
      name={row.name}
      description={row.description}
      icon={row.icon}
      quality={row.quality}
      chip={{ text: stateText, tone: !buyable ? "warn" : row.locked ? "ok" : "accent" }}
      rows={rows}
      price={row.price}
      buyLabel={buyLabel}
      buyPrimary={buyable}
      buyDisabled={running || !buyable}
      sound={null}   // 购买音在下面的 command 里播（Reward），这里别再响一次
      onBuy={() => onCommand("buy", row.token)}
      secondary={
        lockable ? (
          // 次按钮而不是 ghost：monohud 的 ghost 禁用态反而会画出一圈底色，禁用的钮比可点的还显眼
          <MonoButton
            variant="secondary"
            size="sm"
            className="ck-offer-lock"
            disabled={running || !row.canLock}
            onClick={() => onCommand("lock_tech", row.token)}
          >
            {holdLabel}
          </MonoButton>
        ) : null
      }
      disabled={!buyable}
      selected={row.locked}
      iconSize={56}
    />
  );
}

const useStyles = makeStyles({
  /** Market.cs:172 —— OverlayPanel 内容 Margin 18 */
  dialog: { display: "flex", flexDirection: "column", gap: "6px", margin: "18px", flex: 1, minHeight: 0 },
  dialogHint: { fontSize: "var(--ss-type-body)", color: "var(--ck-fg-dim)" },     // Market.cs:173
  /** Market.cs:174 —— 选择器 Margin 0,12,0,18 · MinHeight 34 */
  picker: { "& > *": { flexShrink: 0 }, display: "flex", flexDirection: "column", gap: "4px", margin: "12px 0 18px", minHeight: "34px", flex: "1 1 auto", overflowY: "auto" },
});

/**
 * Market.cs:166-187 —— 移除单位 / 丢弃物品的选择浮窗。
 * 源码用 ComboBox，控件层没有下拉框，改用一列可选行（同一套「选中一格」语义）。
 * 行、选中态与主次按钮都取指挥官控件层那一套（与货架、柜台同一屏语言），浮窗外框仍是 HUD 的 HudFrame。
 */
function ServicePicker({
  commander,
  title,
  hint,
  options,
  onConfirm,
  onBack,
}: {
  commander: string;
  title: string;
  hint: string;
  options: ShopOption[];
  onConfirm: (token: string) => void;
  onBack: () => void;
}) {
  const s = useStyles();
  const [selected, setSelected] = useState<string | null>(null);
  return (
    <CommanderScope id={commander} className={s.dialog}>
      <span className={s.dialogHint}>{hint}</span>
      <div className={s.picker}>
        {options.map((option) => (
          <OptionRow key={option.token} selected={selected === option.token} onClick={() => setSelected(option.token)}>
            {option.name}
          </OptionRow>
        ))}
      </div>
      {/* Market.cs:178-185 —— 确认是主按钮（未选中时禁用），返回是次按钮；基线的钮自己不响，这里照旧不播点击音 */}
      <Button variant="primary" block sound={null} disabled={!selected} onClick={() => selected && onConfirm(selected)}>
        {title}
      </Button>
      <Button block sound={null} onClick={onBack}>返回</Button>
    </CommanderScope>
  );
}

/** Market.cs:238-310 —— 商店屏。 */
export default function ShopScreen() {
  const session = useSession();
  const state = useFrames();
  const shop = latestOf(state, "shop");
  const route = latestOf(state, "route");
  usePreviewShopOverride();   // 出图用：?commander= 时把商店帧换成该指挥官（见 dev/commanderPreview.ts）
  usePreviewShopFrame();      // 出图用：?shop=1 时推一份商店样本帧（后端没有对局时也能看货架）
  const requestedAfter = useRef<number | null>(null);
  const freshQuote = requestedAfter.current !== null && shop && shop.seq > requestedAfter.current;
  const frame = session.status === "fixtures" || freshQuote ? shop : null;
  const pending = useRef(false);          // Market.cs:154 marketPending
  const developerOpen = useRef(false);

  // 每次进入只请求一份新报价。旧帧的价格和令牌可能已失效。
  useEffect(() => {
    if (!state.connected) {
      requestedAfter.current = null;
      return;
    }
    if (session.status === "fixtures" || requestedAfter.current !== null) return;
    requestedAfter.current = latestOf(frames.getSnapshot(), "shop")?.seq ?? -1;
    session.send({ action: "shop" });
  }, [session, state.connected]);

  // Market.cs:240 —— 收到新帧就放开 pending
  useEffect(() => {
    pending.current = false;
  }, [frame?.seq]);

  // Market.cs:157-163 —— 一次只放一个动作出去；token 由后端给，前端不造。
  const command = (action: "buy" | "lock_tech" | "reroll_shop" | "shop_service", token: string | undefined) => {
    if (pending.current || !token) return;
    if (action === "buy") deck.click("Reward");   // Market.cs:159
    pending.current = true;
    void session.send({ action, token } as Action).catch(() => { pending.current = false; });
  };

  const openService = (kind: "remove" | "discard") => {
    if (!frame) return;
    const remove = kind === "remove";
    const options = remove ? frame.removeOptions : frame.discardOptions;
    if (options.length === 0) return;
    const title = remove ? "移除单位" : "丢弃物品";
    overlay.push({
      title,
      width: 470,   // Market.cs:171
      height: 480,
      picker: true,
      render: (handle) => (
        <ServicePicker
          commander={frame.commander}
          title={title}
          hint={remove ? "本次移除花费 " + frame.removePrice + " 军费，下次增加 100 军费。" : "选择要免费丢弃的一件物品。"}
          options={options}
          onConfirm={(token) => {
            command("shop_service", token);
            handle.close();
          }}
          onBack={handle.close}
        />
      ),
    });
  };

  if (!frame) {
    return (
      <CommanderScreen id={route?.commander ?? "raynor"} dataScreen="shop" banner={null} raw>
        <div className="sh-loading" role="status">
          <EmptyState title="正在读取商店商品…" />
        </div>
      </CommanderScreen>
    );
  }

  const running = frame.running;                 // session.py:588 含 battle_committed
  const wallet = state.wallet?.credits ?? frame.credits;
  // shop.py:128-130 —— 两个键与 canRefresh 在同一个 return dict 里，价格由后端定（非远征时后端自己给 250）
  const floor = state.wallet?.creditFloor ?? frame.creditFloor;
  const refreshPrice = frame.refreshPrice;
  const removeCost = frame.removePrice;
  const officer = OFFICER[frame.commander] ?? "";
  const dehaka = frame.commander === "dehaka";   // Market.cs:255-257

  const rows = frame.rows;
  const expandedPrimal = dehaka && rows.some((r) => r.category === "consumable");
  const techKinds = ["technology", "organ", "component", "catalyst"];
  if (expandedPrimal) techKinds.push("gene");
  const tech = rows.filter((r) => techKinds.includes(r.category));
  const relics = rows.filter((r) => r.category === "relic" || r.category === "primal");
  const supplies = rows.filter((r) => !techKinds.includes(r.category) && !["relic", "primal"].includes(r.category));
  const primalTitle = relics.some((r) => r.category === "relic") ? "原始单位与遗物" : "原始单位";

  const canRemove = !running && wallet - removeCost >= floor && frame.removeOptions.length > 0;   // Market.cs:268
  const canDiscard = !running && frame.discardOptions.length > 0;                                 // Market.cs:269
  const canRefresh = !running && Boolean(frame.canRefresh);                                       // Market.cs:263

  // Market.cs:276 —— 卡片按整条 Offer（类别 + id）区分，不只用 itemId。
  const card = (row: ShopRow) => (
    <ShopCard
      key={row.category + ":" + row.itemId}
      row={row}
      running={running}
      credits={wallet}
      floor={floor}
      onCommand={command}
    />
  );
  const shelf = (title: string, items: ShopRow[], grid: { min?: number; className?: string }) => (
    <section className="sh-section">
      <SectionHeader title={title} sub={items.length + " 件"} />
      {items.length ? (
        <Grid {...grid}>{items.map(card)}</Grid>
      ) : (
        <Card tone="ghost" className="sh-empty">
          <EmptyState title="本轮暂无商品" />
          <div className="sh-slots" aria-hidden>
            <span />
            <span />
            <span />
          </div>
        </Card>
      )}
    </section>
  );

  return (
    <CommanderScreen
      id={frame.commander}
      dataScreen="shop"
      title="军需商店"
      sub={"本轮货架 " + rows.length + " 件"}
      raw
    >
      <div className="sh-body" data-assembly={frame.commander==="abathur"||undefined}>
        {/* 左栏：军需官柜台 */}
        <aside className="sh-rail">
          <Plate className="sh-officer">
            <CommanderPortrait id={frame.commander} size={160} live />
            <div className="sh-officer-text">
              <span className="sh-officer-label">军需官</span>
              <span className="sh-officer-name">{officer}</span>
            </div>
          </Plate>
          {/* Market.cs:246-247 —— 余额为负时转红；有透支线时把底线写出来 */}
          <Wallet
            label="可用军费"
            value={floor < 0 ? wallet + " 军费（底线 " + floor + "）" : wallet + " 军费"}
            negative={wallet < 0}
          />
          <div className="sh-actions">
            {/* 基线的阵营钮自己不响（只有购买响 Reward），这里照旧不播点击音 */}
            <Button block sound={null} disabled={!canRefresh} onClick={() => command("reroll_shop", frame.refreshToken)}>
              {"刷新\u3000" + refreshPrice + " 军费"}
            </Button>
            <Button block sound={null} disabled={!canRemove} onClick={() => openService("remove")}>
              {"移除单位\u3000" + removeCost + " 军费"}
            </Button>
            {frame.developerShop && (
              <Button
                block
                sound={null}
                disabled={running}
                onClick={() => {
                  if (developerOpen.current) return;   // DeveloperMarket.cs:19
                  developerOpen.current = true;
                  openDeveloperShop(frame.commander, () => {
                    developerOpen.current = false;
                  });
                }}
              >
                全商品商店
              </Button>
            )}
            <Button block sound={null} disabled={!canDiscard} onClick={() => openService("discard")}>
              丢弃物品
            </Button>
          </div>
        </aside>

        {/* 右栏：三段货架（Market.cs:213-226 的三段与 1 : 1.45 的两栏） */}
        <div className="sh-shelf">
          {shelf(expandedPrimal ? "器官与基因" : dehaka ? "器官" : frame.commander === "abathur" ? "组件与催化剂" : "科技", tech, { className: "sh-tech-grid" })}
          <div className="sh-lower">
            <TwoPane
              leftStars={4.4}
              rightStars={6.4}
              left={shelf(dehaka ? primalTitle : "遗物", relics, { min: 260 })}
              right={shelf(dehaka && !expandedPrimal ? "基因" : "消耗品", supplies, { min: 260 })}
            />
          </div>
        </div>
      </div>
    </CommanderScreen>
  );
}
