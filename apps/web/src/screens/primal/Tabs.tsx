/**
 * 页签行 —— PrimalChamber.xaml:137-147 + 页签样式 :76-90。
 * 三个页签 + 窄窗的单位下拉 + 「查看模型」切换（PrimalChamber.xaml.cs:298-300 / 285）。
 */
import { Button, Dropdown, makeStyles, mergeClasses, Option } from "@fluentui/react-components";
import type { ReactNode } from "react";
import { SkinStack } from "../../ui";
import { ChamberButton } from "./bits";
import type { Tab, Unit } from "./types";

const useTab = makeStyles({
  /** 行 77-79 —— FontSize 13.5 · SemiBold · Padding 15,6（继承默认 Button 的 MinHeight 32 / Margin） */
  root: {
    position: "relative",
    display: "inline-flex",
    alignItems: "center",
    justifyContent: "center",
    minWidth: 0, // xaml:76-77 页签没有 Width，Fluent 默认 96px 下限会撑宽
    minHeight: "32px",
    margin: "2px 5px 2px 0",
    padding: "6px 15px",
    border: "none",
    borderRadius: 0,
    background: "transparent",
    fontFamily: "var(--ss-font)",
    fontSize: "13.5px",
    fontWeight: 600,
    ":hover": { color: "#ffffff" },
    ":disabled": { opacity: 0.42 },
  },
  /** 内容框就位在壳里（padding 6,15 是唯一内缩）；不再 absolute，免得被整行拉高时文字偏上 */
  label: {},
});

/** 行 76-90 —— ChamberTab：primal-tab-up / -over / -selected / primal-btn-down。 */
function TabButton({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  const s = useTab();
  return (
    <Button
      appearance="transparent"
      className={mergeClasses("ss-skin", s.root)}
      style={{ color: active ? "#fff4d4" : "#e3efe4" }}
      onClick={onClick}
    >
      <SkinStack up={active ? "primal-tab-selected" : "primal-tab-up"} over="primal-tab-over" down="primal-btn-down" />
      <span className={s.label}>{children}</span>
    </Button>
  );
}

export function Tabs({
  tab,
  onTab,
  units,
  unitId,
  onUnit,
  wide,
  compact,
  focusModel,
  onToggleSpecimen,
}: {
  tab: Tab;
  onTab: (t: Tab) => void;
  units: Unit[];
  unitId: string;
  onUnit: (id: string) => void;
  wide: boolean;
  compact: boolean;
  focusModel: boolean;
  onToggleSpecimen: () => void;
}) {
  const market = tab === "market";
  const current = units.find((u) => u.id === unitId);
  return (
    <div style={{ display: "flex", alignItems: "center", margin: "6px 0", minHeight: 0 }}>
      <div style={{ display: "flex", flexWrap: "wrap", flex: 1, minWidth: 0 }}>
        <TabButton active={tab === "organ"} onClick={() => onTab("organ")}>
          器官装配
        </TabButton>
        <TabButton active={tab === "gene"} onClick={() => onTab("gene")}>
          基因编排
        </TabButton>
        <TabButton active={market} onClick={() => onTab("market")}>
          德哈卡科技
        </TabButton>
        {/* 行 144 —— 窄窗才出现的「查看模型 / 返回装配」 */}
        {compact && !market ? (
          <ChamberButton onClick={onToggleSpecimen}>
            {focusModel ? "返回装配" : "查看模型"}
          </ChamberButton>
        ) : null}
      </div>
      {/* 行 139 —— ComboBox：MaxWidth 220 · MinWidth 148；皮肤行 21-40 */}
      {!wide && !market ? (
        <Dropdown
          aria-label="选择单位"
          style={{ maxWidth: "220px", minWidth: "148px", flexShrink: 0 }}
          value={current ? current.name + (current.unlocked ? "" : " · 未解锁") : ""}
          selectedOptions={unitId ? [unitId] : []}
          onOptionSelect={(_, data) => {
            if (data.optionValue) onUnit(data.optionValue);
          }}
        >
          {units.map((u) => (
            <Option key={u.id} value={u.id}>
              {u.name + (u.unlocked ? "" : " · 未解锁")}
            </Option>
          ))}
        </Dropdown>
      ) : null}
    </div>
  );
}
