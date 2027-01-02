import { HudButton, HudDataList, HudFrame, HudProvider, type HudDataRow } from "../../ui";
import type { SettlementFrame } from "../../protocol/frames";
import { accentOf, BIO, OFFICERS } from "../setup/data";
import "./settlement.css";

/**
 * 单关结算页 —— 任意一场战斗胜利落盘后由 settlement 帧弹出（session.py 的 finish_pending_victory）。
 *
 * 明细用 HudDataList（monohud 的 DataList 控件）。终局胜利另有整套通关结算画面（screens/victory），
 * 不走这里；这里只管一关打完后的结果，玩家点「继续」回到原本要去的地方（奖励卡或星图）。
 */
export default function SettlementScreen({
  frame,
  rewardPending,
  onContinue,
}: {
  frame: SettlementFrame;
  /** 本关胜利是否带出了待领取的战后奖励（有的话「继续」会进入奖励卡界面）。 */
  rewardPending: boolean;
  onContinue: () => void;
}) {
  const officer = OFFICERS.find((o) => o.Id === frame.commander);
  const bio = BIO[frame.commander];
  const theme = accentOf(frame.commander);
  const kind = frame.boss ? "首领战斗" : frame.risk ? "高危战斗" : "普通战斗";
  const place = [frame.sector, `第 ${frame.floor} 层`].filter(Boolean).join(" · ");
  const rows: HudDataRow[] = [
    { label: "关卡", value: frame.title || "—" },
    { label: "位置", value: place || "—" },
    { label: "战斗类型", value: kind, tone: frame.boss ? "danger" : frame.risk ? "warn" : "info" },
    { label: "战斗结果", value: "胜利", tone: "ok" },
    { label: "关卡奖励", value: frame.reward > 0 ? `+${frame.reward} 军费` : "无奖励", tone: frame.reward > 0 ? "accent" : "info" },
    { label: "当前军费", value: String(frame.credits) },
    { label: "累计胜场", value: `${frame.battles} 场` },
  ];

  return (
    <HudProvider
      className="ss-settlement"
      style={{
        ["--ss-home-accent" as string]: theme.accent,
        ...(theme.ink ? { ["--ss-home-ink" as string]: theme.ink } : null),
      }}
    >
      <div className="ss-settlement__card" role="document">
        <div className="ss-settlement__eyebrow">
          <span className="ss-settlement__eyebrow-line" aria-hidden="true" />
          关卡结算 · MISSION CLEAR
          <span className="ss-settlement__eyebrow-line" aria-hidden="true" />
        </div>
        <h2 className="ss-settlement__title">胜利</h2>
        <div className="ss-settlement__sub">
          {officer?.Name ?? frame.commander}
          {bio?.[0] ? ` · ${bio[0]}` : ""}
        </div>

        <HudFrame className="ss-settlement__frame" title="结算明细" meta={frame.title || undefined}>
          <HudDataList rows={rows} />
        </HudFrame>

        {frame.played === false && (
          <div className="ss-settlement__note">开发者跳关 —— 不计入通关记录与解锁条件</div>
        )}

        <div className="ss-settlement__actions">
          <HudButton tone="hero" block={false} arrow sub={rewardPending ? "Reward" : "Continue"} onClick={onContinue}>
            {rewardPending ? "领取奖励" : "继续"}
          </HudButton>
        </div>
      </div>
    </HudProvider>
  );
}
