import { AssetImage } from "../../ui/AssetImage";
import { Chip, CommanderArt, Divider, OfferGrid, Plate, Reveal, Stat, shelfState } from "../../ui/commander";
import "./mengsk.css";
import type { MengskProps } from "./types";

/**
 * 设计意图 —— 第一印象是御前指挥所：上方一纸敕令（皇家卫队部署权限），下方是军械库货架；
 * 视觉重心是敕令那一段（帝国徽记 + 权限卡）；信息分三层：敕令（权限与解锁进度）→ 军械库（本轮军需）→ 每张卡的角标状态。
 * 泰伦语言：直角、1px 实线、刻度线、铆钉点、警示条纹、等宽数字，不做圆角与柔光。
 */

/** Facility.cs:228-231 —— 蒙斯克没有页签，两段货架上下排：权限 / 军需 */
export function MengskFacility({ frame, running, send }: MengskProps) {
  const buy = (token: string) => send({ action: "facility_buy", token });
  const pending = frame.permissions.filter((row) => shelfState(row) !== "owned");
  const unlocked = frame.permissions.length - pending.length;
  const pendingCost = pending.reduce((sum, row) => sum + row.price, 0);
  const buyable = frame.offers.filter((row) => row.eligible).length;
  return (
    <div className="mk-stage">
      <Reveal index={0}>
        <Plate tone="raised" className="mk-decree">
          <i className="mk-rivet mk-rivet-tl" aria-hidden />
          <i className="mk-rivet mk-rivet-tr" aria-hidden />
          <i className="mk-rivet mk-rivet-bl" aria-hidden />
          <i className="mk-rivet mk-rivet-br" aria-hidden />
          <div className="mk-decree-main">
            <div className="mk-head">
              <span className="mk-stripes" aria-hidden />
              <AssetImage
                path="assets/commanders/race_terran.png"
                width={44}
                height={47}
                fit="contain"
                className="mk-emblem"
              />
              <div>
                <div className="mk-title">皇家卫队 · 部署权限</div>
                <div className="mk-sub">永久解锁精英部署</div>
              </div>
              <div className="mk-chips">
                <Chip tone="gold">{unlocked + " / " + frame.permissions.length + " 已解锁"}</Chip>
              </div>
            </div>
            <div>
              <div className="mk-rule" />
              <div className="mk-ticks" />
            </div>
            <div className="mk-stats">
              <Stat label="已解锁" value={unlocked + " / " + frame.permissions.length} tone={unlocked > 0 ? "ok" : undefined} />
              <Stat label="待解锁" value={pending.length + " 项"} />
              <Stat label="待解锁总价" value={pendingCost} tone="gold" hint="永久生效，不随战斗刷新" />
            </div>
            <OfferGrid
              rows={frame.permissions}
              min={520}
              compact
              running={running}
              onBuy={buy}
              empty="当前没有可解锁的部署权限。"
            />
          </div>
          <CommanderArt id="mengsk" height={210} className="mk-art" />
        </Plate>
      </Reveal>
      <Reveal index={1}>
        <div className="mk-armory">
          <div className="mk-armory-head">
            <span className="mk-stripes" aria-hidden />
            <div>
              <div className="mk-title">铁巢军需与皇家支援</div>
              <div className="mk-sub">每场战斗胜利后更新</div>
            </div>
            <div className="mk-chips">
              <Chip tone="accent">{buyable + " / " + frame.offers.length + " 可购"}</Chip>
            </div>
          </div>
          <Divider />
          <OfferGrid rows={frame.offers} min={500} running={running} onBuy={buy} />
        </div>
      </Reveal>
    </div>
  );
}
