import { useState, type CSSProperties } from "react";
import { createRoot } from "react-dom/client";
import "../styles/fonts.css";
import "../styles/tokens.css";
import "../styles/base.css";
import {
  Button,
  Card,
  Chip,
  EmptyState,
  Hero,
  ItemIcon,
  Meter,
  OfferItem,
  Plate,
  SectionHeader,
  Stack,
  Stat,
  Stepper,
  Tabs,
  Wallet,
  priceTag,
  type DataRows,
} from "../ui/commander";
import "../styles/stukov-controls.css";

const scopeStyle = {
  "--ck-accent": "#6CEBC6",
  "--ck-accent-rgb": "108, 235, 198",
  "--ck-accent-ink": "#081a12",
} as CSSProperties;

const ICON = "btn-unit-zerg-infestedmarine.png";

function ControlSheet() {
  const [tab, setTab] = useState("culture");
  const [tab2, setTab2] = useState("army");

  const offerRows: DataRows = [
    { label: "品质", value: <span className="ck-rank">普通</span> },
    { label: "状态", value: "可购买", tone: "accent" },
    { label: "军费", value: priceTag(150) },
  ];

  return (
    <div className="ck-scope sk-preview" data-race="terran" data-commander="stukov" style={scopeStyle}>
      <header className="sk-preview-head">
        <div>
          <span className="sk-preview-kicker">STUKOV // INFESTED TERRAN CONTROL KIT</span>
          <h1 className="sk-preview-title">斯托科夫 · 精工生化控件</h1>
          <div className="sk-preview-sub">精工生化仪表：干净的深色面板、细金属描边、顶部高光与等宽数字，薄荷绿负责交互强调，紫肉色只作材质点缀；没有任何铺满背景的蒙版、雾气或随机裁剪</div>
        </div>
        <div className="sk-preview-swatches" aria-label="调色板">
          <span className="sk-swatch"><i style={{ background: "#6CEBC6" }} />#6CEBC6 交互荧光</span>
          <span className="sk-swatch"><i style={{ background: "#C97B8C" }} />#C97B8C 主肉色</span>
          <span className="sk-swatch"><i style={{ background: "#8E52A0" }} />#8E52A0 血管紫</span>
          <span className="sk-swatch"><i style={{ background: "#E8A6B0" }} />#E8A6B0 湿润高光</span>
          <span className="sk-swatch"><i style={{ background: "#0B1510" }} />#0B1510 面板底</span>
        </div>
      </header>

      <div className="sk-preview-grid">
        {/* 按钮 */}
        <section className="sk-demo-section">
          <SectionHeader title="按钮 Button" sub="柔和渐变 + 顶部高光 + 薄荷绿强调" />
          <div className="sk-demo-stage">
            <div className="sk-demo-row">
              <span className="sk-demo-label">VARIANTS</span>
              <Button variant="primary">开始培养</Button>
              <Button>查看宿主</Button>
              <Button variant="gold">飞升抉择</Button>
              <Button variant="danger">清除菌落</Button>
              <Button variant="ghost">取消</Button>
              <Button disabled>不可用</Button>
              <Button variant="primary" disabled>已锁定</Button>
            </div>
            <div className="sk-demo-row">
              <span className="sk-demo-label">SIZES</span>
              <Button variant="primary" size="sm">小型 SM</Button>
              <Button variant="primary">中型 MD</Button>
              <Button variant="primary" size="lg">大型 LG</Button>
              <Button size="sm">小型默认</Button>
              <Button size="lg">大型默认</Button>
            </div>
          </div>
        </section>

        {/* 页签 / 标签 */}
        <section className="sk-demo-section">
          <SectionHeader title="页签与标签 Tabs / Chip" sub="分段页签 + 底部强调线 + 克制的状态标签" />
          <div className="sk-demo-stage">
            <div className="sk-demo-row">
              <span className="sk-demo-label">TABS</span>
              <Tabs
                ariaLabel="实验室分页"
                value={tab}
                onChange={setTab}
                sound={null}
                items={[
                  { key: "culture", label: "样本培育" },
                  { key: "graft", label: "嫁接配置" },
                  { key: "research", label: "星灵研究" },
                  { key: "ascend", label: "病毒飞升" },
                ]}
              />
            </div>
            <div className="sk-demo-row">
              <Tabs
                ariaLabel="宿主类别"
                value={tab2}
                onChange={setTab2}
                sound={null}
                items={[
                  { key: "army", label: "感染部队" },
                  { key: "wild", label: "野生营地" },
                  { key: "worker", label: "工蜂宿主" },
                ]}
              />
            </div>
            <div className="sk-demo-row">
              <span className="sk-demo-label">CHIPS</span>
              <Chip>默认标签</Chip>
              <Chip tone="accent">可购买</Chip>
              <Chip tone="ok">已解锁</Chip>
              <Chip tone="gold">待选择</Chip>
              <Chip tone="danger">已失效</Chip>
            </div>
          </div>
        </section>

        {/* 卡片 */}
        <section className="sk-demo-section">
          <SectionHeader title="卡片 Card" sub="默认 / 浮起 / 可选 / 选中 / 禁用" />
          <div className="sk-demo-stage">
            <div className="sk-demo-cards">
              <Card>
                <div className="sk-demo-head-mini">
                  <ItemIcon icon={ICON} quality={2} size={38} />
                  <span className="ck-card-title">被感染的人类</span>
                </div>
                <p className="sk-demo-text">基础感染步兵，可被潜地蠕虫运送。</p>
                <div className="sk-demo-foot">
                  <Chip>默认</Chip>
                </div>
              </Card>
              <Card tone="raised">
                <div className="sk-demo-head-mini">
                  <ItemIcon icon={ICON} quality={3} size={38} />
                  <span className="ck-card-title">被感染的陆战队员</span>
                </div>
                <p className="sk-demo-text">重型感染单位，生命值与火力更高。</p>
                <div className="sk-demo-foot">
                  <Chip tone="accent">浮起</Chip>
                </div>
              </Card>
              <Card interactive>
                <div className="sk-demo-head-mini">
                  <ItemIcon icon={ICON} quality={4} size={38} />
                  <span className="ck-card-title">感染虫</span>
                </div>
                <p className="sk-demo-text">可释放感染真菌，压制敌方阵地。</p>
                <div className="sk-demo-foot">
                  <Chip tone="ok">可交互</Chip>
                </div>
              </Card>
              <Card tone="raised" selected>
                <div className="sk-demo-head-mini">
                  <ItemIcon icon={ICON} quality={4} size={38} />
                  <span className="ck-card-title">被感染的雷兽</span>
                </div>
                <p className="sk-demo-text">巨型感染单位，已选择为当前宿主。</p>
                <div className="sk-demo-foot">
                  <Chip tone="accent">已选中</Chip>
                  <Button size="sm" variant="ghost">卸下</Button>
                </div>
              </Card>
              <Card disabled>
                <div className="sk-demo-head-mini">
                  <ItemIcon icon={ICON} quality={5} size={38} />
                  <span className="ck-card-title">被感染的风暴</span>
                </div>
                <p className="sk-demo-text">缺少星灵供体样本，暂时无法嫁接。</p>
                <div className="sk-demo-foot">
                  <Chip tone="danger">缺少样本</Chip>
                </div>
              </Card>
              <Card tone="ghost">
                <div className="sk-demo-head-mini">
                  <ItemIcon icon={ICON} quality={1} size={38} />
                  <span className="ck-card-title">待解锁宿主</span>
                </div>
                <p className="sk-demo-text">推进战役或完成研究以解锁该宿主。</p>
                <div className="sk-demo-foot">
                  <Chip>虚框</Chip>
                </div>
              </Card>
            </div>
          </div>
        </section>

        {/* 数值控件 */}
        <section className="sk-demo-section">
          <SectionHeader title="数值控件 Stat / Meter / Stepper" sub="等宽数字 + 细描边进度条 + 一体式步进" />
          <div className="sk-demo-stage">
            <div className="sk-demo-stats">
              <Stat label="感染点数" value="2 / 4" tone="accent" hint="培养永久解锁" />
              <Stat label="突变容量" value="6 / 14" hint="科技 +1 · 飞升 +5" />
              <Stat label="可用军费" value="1,840" tone="gold" hint="本关结算后更新" />
            </div>
            <div className="sk-demo-meter-row">
              <div className="sk-demo-meter-label"><span>突变容量</span><b>6 / 14</b></div>
              <Meter value={6} max={14} label="突变容量" />
              <div className="sk-demo-meter-label"><span>星灵研究进度</span><b>1 / 3</b></div>
              <Meter value={1} max={3} tone="gold" label="星灵研究进度" />
            </div>
            <div className="sk-demo-row" style={{ marginTop: 16 }}>
              <span className="sk-demo-label">STEPPER / WALLET</span>
              <Stepper
                onDecrease={() => {}}
                onIncrease={() => {}}
                decreaseLabel="减少生命值"
                increaseLabel="增加生命值"
                sound={null}
              />
              <Wallet label="可用军费" value="1840" />
              <Chip tone="ok">等级 34</Chip>
            </div>
          </div>
        </section>

        {/* 面板与主视觉 */}
        <section className="sk-demo-section sk-preview-span">
          <SectionHeader title="面板 Plate / Hero / 分隔线" sub="干净面板 + 顶部高光 + 克制的紫肉材质" />
          <div className="sk-demo-stage">
            <div className="sk-demo-plate-row">
              <Plate tone="raised">
                <div className="sk-demo-head-mini">
                  <ItemIcon icon={ICON} quality={4} size={40} />
                  <div>
                    <div className="ck-card-title">基因实验室 · 样本摘要</div>
                    <div className="ck-card-sub">紧凑摘要面板，细描边与顶部高光</div>
                  </div>
                </div>
                <div className="sk-demo-stats">
                  <Stat label="人类原始样本" value="6" tone="accent" />
                  <Stat label="异虫原始样本" value="4" tone="accent" />
                  <Stat label="星灵原始样本" value="2" tone="accent" />
                </div>
              </Plate>
              <Stack>
                <Button variant="primary">培育样本</Button>
                <Button>查看详情</Button>
                <Button variant="ghost">稍后再说</Button>
              </Stack>
            </div>

            <Hero className="sk-demo-hero" minHeight={130} style={{ marginTop: 16 }}>
              <div className="sk-demo-hero-copy">
                <strong>斯托科夫 · 感染泰伦控件</strong>
                <span>深色精密仪表是骨架，紫肉色是生化实验室留下的材质痕迹：克制、干净、适合长时间阅读。</span>
              </div>
              <div className="sk-demo-row">
                <Chip tone="accent">泰伦骨架</Chip>
                <Chip tone="gold">感染侵蚀</Chip>
              </div>
            </Hero>
          </div>
        </section>

        {/* 货架卡样例 */}
        <section className="sk-demo-section sk-preview-span">
          <SectionHeader title="货架卡示例 OfferItem" sub="monohud Frame 切角 + 干净深色底板" />
          <div className="sk-demo-stage">
            <div className="sk-demo-offers">
              <OfferItem
                name="被感染的人类"
                description="被感染的人类步兵，可被潜地蠕虫运送。"
                icon={ICON}
                quality={2}
                chip={{ text: "可购买", tone: "accent" }}
                rows={offerRows}
                price={150}
                buyLabel="购买"
                buyPrimary
                sound={null}
                onBuy={() => {}}
              />
              <OfferItem
                name="被感染的星灵追猎者"
                description="需要星灵供体样本才能完成的感染嫁接。"
                icon={ICON}
                quality={4}
                chip={{ text: "缺少样本", tone: "warn" }}
                rows={[
                  { label: "品质", value: <span className="ck-rank">史诗</span> },
                  { label: "状态", value: "缺少供体样本", tone: "warn" },
                  { label: "军费", value: priceTag(300) },
                ]}
                price={300}
                buyLabel="不可购买"
                buyDisabled
                disabled
                sound={null}
                onBuy={() => {}}
              />
            </div>
          </div>
        </section>

        {/* 空态 */}
        <section className="sk-demo-section">
          <SectionHeader title="空态 EmptyState" sub="与整套控件的语言一致" />
          <div className="sk-demo-stage">
            <EmptyState title="暂无可用样本" text="赢下一场有星灵敌军的战斗后，可获得研究机会。" />
          </div>
        </section>
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<ControlSheet />);
