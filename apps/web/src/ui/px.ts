import type { GriffelStyle } from "@fluentui/react-components";

/**
 * Griffel（Fluent v9 的 makeStyles）把样式值的类型收成了 `string | 0`：
 * 写 `width: 320` 会报「Type '320' is not assignable to 'undefined'」，写 `width: "320px"` 才对。
 * px() 只做这一件事，保证 1:1 尺寸照抄 XAML 时仍然是一个能读的常量。
 */
export const px = (n: number): string => `${n}px`;

/**
 * 标定一份样式表项。用泛型保留字面量类型 —— 直接标注成 GriffelStyle 会丢掉上下文，
 * 嵌套的 `:hover` 之类会被判成不可赋值。
 */
export const S = <T extends GriffelStyle>(style: T): T => style;
