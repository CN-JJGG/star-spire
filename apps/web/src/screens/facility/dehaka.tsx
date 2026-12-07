/**
 * Facility.cs:206-210 —— 德哈卡不进设施内容：`if (id == "dehaka") { OpenPrimal(msg, running); return; }`。
 * WPF 里 PrimalStage 是 RowSpan=2 的覆盖层（BridgeWindow.xaml:256），连 94px 横幅一起盖住；
 * React 里原始进化腔是独立路由，所以进设施即跳 /session/:run/primal（由设施屏发起，不在这里画任何东西）。
 */
export function DehakaFacility() {
  return null;
}
