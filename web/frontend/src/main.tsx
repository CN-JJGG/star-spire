import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles/tokens.css";
import "./styles/sc2.css";
import "./styles/quality.css";
import "./styles/base.css";
// 副作用模块：接管 rAF 限帧与按钮点击音（Kivy slay_display.py:114-129 / slay_theme.py:167-184）。
import "./screens/settings/video-effects";
import "./screens/settings/sfx";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
