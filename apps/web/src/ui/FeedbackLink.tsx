import "./feedback.css";

/**
 * 报错界面的反馈表入口。
 *
 * 用户指定的腾讯文档（文本与地址只有这一份，改地址只改这里）：
 * 所有报错界面 —— 浮窗提示（showNotice / HudNotice）、渲染边界（ErrorBoundary）、
 * 各屏自己渲染的错误文案 —— 都在内容下方挂这一颗链接。
 */
export const FEEDBACK_URL = "https://docs.qq.com/sheet/DR2VyT0dmdWZGY3FI?tab=BB08J2";
export const FEEDBACK_LABEL = "尖塔反馈表";

/**
 * 反馈链接：普通 <a>，新窗口打开，不抢焦点、不占位遮挡原有按钮。
 * 放在报错内容 / 操作按钮下方（位置由调用方的排版决定）。
 */
export function FeedbackLink({ className }: { className?: string }) {
  return (
    <a
      className={className ? `ss-feedback-link ${className}` : "ss-feedback-link"}
      href={FEEDBACK_URL}
      target="_blank"
      rel="noopener noreferrer"
    >
      {FEEDBACK_LABEL}
    </a>
  );
}
