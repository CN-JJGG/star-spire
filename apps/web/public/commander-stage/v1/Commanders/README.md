# 指挥官实时舞台资产包

## 接入 Star Spire

本工作区使用独立的 `public/commander-stage/v1/Commanders/` 安装路径，避免写入素材同步脚本维护的目录链接。首页预热、选人页复用、开局释放及测试步骤见[项目预加载接入教程](INTEGRATION-PRELOAD.md)。

## 本地预览

在解压出的 `Commanders` 目录运行以下命令，再打开 http://127.0.0.1:8080/preview.html 。预览页提供六名指挥官、方形、横屏及竖屏取景，可播放和暂停。

~~~sh
python -m http.server 8080 --bind 127.0.0.1
~~~

## 模型与取景

雷诺、凯瑞甘、阿塔尼斯、蒙斯克和斯托科夫使用按顶点存储的几何遮蔽。德哈卡使用按姿势插值的近场与宽场方向遮蔽，并为头部和躯干采样甲壳凹槽图。法线、高光、场景灯、骨骼动画和素材定义的自发光在运行时绘制。

每名角色有独立的全动画取景范围。相机沿素材的视线方向观察角色，按当前容器的横向和纵向空间计算距离。取景数据匹配包内的骨骼和网格版本。更新模型几何、动画或附着粒子时应重新生成取景范围，更新遮蔽几何时应同步重新烘焙。

## 宿主消息

| 方向 | 消息 | 用途 |
|---|---|---|
| 舞台 → 宿主 | `{type:'ready'}` | 舞台可接收选人消息 |
| 宿主 → 舞台 | `{type:'select',id:'artanis',request:1}` | 选择角色，request 用于关联响应 |
| 舞台 → 宿主 | `{type:'loaded',id,request,renderer}` | 角色已载入 |
| 宿主 → 舞台 | `{type:'motion',value:false}` | false 暂停，true 播放 |
| 宿主 → 舞台 | `{type:'fps',value:30}` | 设置动画帧率上限 |
| 舞台 → 宿主 | `{type:'failed',error}` | 显示失败原因，有请求号时随消息返回 |

角色 ID 为 `raynor`、`kerrigan`、`artanis`、`mengsk`、`stukov`、`dehaka`。舞台通过 `window.chrome.webview` 通信，项目的 WebViewHost 或包内预览页提供这个接口。选人后默认播放。宿主可调用舞台窗口的 `captureCommander()` 获取当前透明 PNG 数据 URL。

## 交付校验

`manifest.json` 记录包内有效载荷的相对路径、字节数与 SHA-256。游戏模型、纹理和特效来自现有项目素材库，沿用原素材权利归属。Three.js 许可随库交付。
