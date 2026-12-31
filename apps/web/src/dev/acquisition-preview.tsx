import { useState } from "react";
import { createRoot } from "react-dom/client";
import "../styles/fonts.css";
import "../styles/tokens.css";
import "../styles/base.css";
import "../styles/acquisition-preview.css";
import { AcquisitionModal, type AcquiredItem } from "../ui";

const SAMPLE: AcquiredItem[] = [
  {
    id: "tech-infantry-weapons-2",
    kind: "tech",
    name: "步兵武器等级 2",
    description: "陆战队员、劫掠者与幽灵的远程武器伤害提高 1 点。",
    icon: "assets/icons/btn-upgrade-terran-infantryweaponslevel1.png",
    quality: 3,
    source: "银炉",
  },
  {
    id: "relic-jade-charm",
    kind: "relic",
    name: "玉护符",
    description: "获得时，立即获得 5 项种族通用科技。",
    icon: "assets/icons/btn-upgrade-nova-equipment-gunblade_sword.png",
    quality: 4,
    source: "巨型胶囊",
  },
  {
    id: "unit-medivac",
    kind: "unit",
    name: "医疗运输机",
    description: "新单位加入可用名册，可在后续关卡编入部队。",
    icon: "assets/icons/btn-unit-terran-medivac.png",
    quality: 2,
    source: "部队招募",
  },
  {
    id: "potion-nano-repair",
    kind: "potion",
    name: "纳米修复剂",
    description: "恢复一处受损的部队或建筑。",
    icon: "assets/icons/btn-ability-dehaka-healing.png",
    quality: 1,
    count: 2,
    source: "总体补给",
  },
];

function MockScreen({ onReopen }: { onReopen: () => void }) {
  return (
    <div className="acq-preview">
      <div className="acq-preview__backdrop" aria-hidden="true" />
      <header className="acq-preview__bar">
        <div className="acq-preview__brand">
          <span className="acq-preview__sigil">✦</span>
          <div>
            <div className="acq-preview__brand-title">星际尖塔</div>
            <div className="acq-preview__brand-sub">SLAY THE STARCRAFT // SECTOR III</div>
          </div>
        </div>
        <div className="acq-preview__resources">
          <span>军费 320</span>
          <span>遗物 4</span>
          <span>旅程 03</span>
        </div>
      </header>
      <main className="acq-preview__main">
        <div className="acq-preview__map" aria-hidden="true">
          <span className="acq-preview__node acq-preview__node--a" />
          <span className="acq-preview__node acq-preview__node--b" />
          <span className="acq-preview__node acq-preview__node--c" />
          <span className="acq-preview__path acq-preview__path--a" />
          <span className="acq-preview__path acq-preview__path--b" />
        </div>
        <section className="acq-preview__card">
          <span className="acq-preview__card-kicker">MISSION CONTROL</span>
          <h1>获得物品弹窗 · 控件预览</h1>
          <p>独立于浮窗栈的居中获取提示空间。确认或按 Esc 收起，再次打开可重复预览。</p>
          <button type="button" className="acq-preview__reopen" onClick={onReopen}>
            打开获得弹窗
          </button>
        </section>
      </main>
    </div>
  );
}

function Preview() {
  const [open, setOpen] = useState(true);
  return (
    <>
      <MockScreen onReopen={() => setOpen(true)} />
      {open && (
        <AcquisitionModal
          entries={SAMPLE}
          meta="本轮结算 · 4 类 5 件"
          onConfirm={() => setOpen(false)}
        />
      )}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<Preview />);
