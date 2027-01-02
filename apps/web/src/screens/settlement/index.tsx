import { AssetImage, HudButton, HudDataList, HudFrame, HudProvider, type HudDataRow } from "../../ui";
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
    { label: "战斗类型", value: kind, tone: frame.boss ? "danger" : frame.risk ? "warn" : "info" },
    { label: "关卡奖励", value: `+${frame.reward} 军费`, tone: "accent" },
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
        <header className="ss-settlement__hero">
          <AssetImage path="theme/Blizzard/mainmenustars.png" className="ss-settlement__stars" fit="cover" />
          {officer && <AssetImage path={`assets/commanders/${officer.Id}.png`} className="ss-settlement__art" fit="cover" />}
          <div className="ss-settlement__eyebrow">{place}</div>
          <h2 className="ss-settlement__title">{frame.title || "任务完成"}</h2>
          <strong className="ss-settlement__result">胜利</strong>
        </header>

        <HudFrame className="ss-settlement__frame" title="关卡结算" meta={officer?.Name ?? frame.commander}>
          <HudDataList rows={rows} />
        </HudFrame>

        {frame.played === false && (
          <div className="ss-settlement__note">开发者跳关 —— 不计入通关记录与解锁条件</div>
        )}

        <div className="ss-settlement__actions">
          {bio?.[0] && <span className="ss-settlement__sub">{bio[0]}</span>}
          <HudButton tone="hero" block={false} arrow sub={rewardPending ? "Reward" : "Continue"} onClick={onContinue}>
            {rewardPending ? "领取奖励" : "继续"}
          </HudButton>
        </div>
      </div>
    </HudProvider>
  );
}
