import { Button, makeStyles, mergeClasses } from "@fluentui/react-components";
import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { pub } from "./paths";
import { reportGap } from "../diag";

/**
 * PORT-CONTRACT §7.1：图集类资源一律容错，等价 RouteChart.cs:22-26 的 File.Exists 判断。
 *
 * 加载失败时渲染同尺寸占位（#0B1C2E 底 + 1px #395F80 边框）；不写死任何宽高，
 * 尺寸完全由调用方给（width/height 属性或 style），所以布局不会因为 404 而变化。
 */
const useStyles = makeStyles({
  root: { display: "inline-block", verticalAlign: "middle", flexShrink: 0, objectFit: "fill" },
});

export function AssetImage({
  path,
  alt = "",
  fit = "fill",
  className,
  style,
  width,
  height,
}: {
  /** 相对 public/ 的路径，例如 `theme/Blizzard/mainmenustars.png`、`assets/icons/x.png`。 */
  path: string;
  alt?: string;
  fit?: CSSProperties["objectFit"];
  className?: string;
  style?: CSSProperties;
  width?: number | string;
  height?: number | string;
}) {
  const styles = useStyles();
  const [missing, setMissing] = useState(!path);
  useEffect(() => setMissing(!path), [path]);
  if (missing) {
    // 缺图时登记缺口，并画一个**看得出是坏**的方块（红框 + 文件名）
    reportGap({
      kind: "asset",
      where: "AssetImage",
      expected: path ? pub(path) : "(空 path：调用处没给图)",
      got: path ? "404" : "未提供",
    });
    return (
      <span
        role="img"
        aria-label={alt || path || "missing asset"}
        className={mergeClasses(styles.root, className)}
        style={{
          width,
          height,
          background: "repeating-linear-gradient(45deg, #3a1111 0 6px, #2a0c0c 6px 12px)",
          border: "1px solid #FF6B6B",
          color: "#FFB4B4",
          fontSize: "var(--ss-type-micro)",
          lineHeight: 1,
          overflow: "hidden",
          wordBreak: "break-all",
          display: "inline-block",
          ...style,
        }}
        title={path ? `缺图：${pub(path)}` : "缺图"}
      >
        {path ? path.split("/").pop() : ""}
      </span>
    );
  }
  return (
    <img
      src={pub(path)}
      alt={alt}
      className={mergeClasses(styles.root, className)}
      style={{ width, height, objectFit: fit, ...style }}
      onError={() => setMissing(true)}
    />
  );
}

const useTileStyles = makeStyles({
  /** 按钮形态：图片铺满（RouteHud.cs:121-131 的 34×34 支援格） */
  tile: { position: "relative", padding: 0, minWidth: 0, height: "auto", "& img, & span": { width: "100%", height: "100%", display: "block" } },
});

/**
 * RouteHud.cs:121-131 —— 「小格即按钮」：Button 包 Image。
 * 图集缺失时按钮仍可点（AssetImage 退成占位），不会因为 404 丢掉交互与布局。
 */
export function AssetImageButton({
  path,
  alt = "",
  fit = "fill",
  className,
  style,
  width,
  height,
  onClick,
  disabled,
  title,
  children,
}: {
  path: string;
  alt?: string;
  fit?: CSSProperties["objectFit"];
  className?: string;
  style?: CSSProperties;
  width?: number | string;
  height?: number | string;
  onClick?: () => void;
  disabled?: boolean;
  title?: string;
  children?: ReactNode;
}) {
  const styles = useTileStyles();
  return (
    <Button
      appearance="transparent"
      disabled={disabled}
      onClick={onClick}
      title={title}
      aria-label={title ?? alt}
      className={mergeClasses(styles.tile, className)}
      style={{ width, height, ...style }}
    >
      <AssetImage path={path} alt={alt} fit={fit} style={{ width: "100%", height: "100%", display: "block", border: "none", background: "transparent" }} />
      {children}
    </Button>
  );
}
