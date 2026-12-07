/**
 * Monohud 的 hologram 包上游有 2 处 CanvasRenderingContext 收窄问题（Node/TS 5 的 lib 差异），
 * 本地不做类型检查：Vite 侧走别名直接编译源码，TS 侧用这条环境声明兜住。
 * 需要精确类型时，把 `@monohud/hologram` 的 tsconfig paths 指回去，并接受那 2 条上游报错。
 */
declare module "@monohud/react";
declare module "@monohud/fx";
declare module "@monohud/hologram";
declare module "@monohud/hologram/react";
