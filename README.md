# star-spire

星际尖塔移植项目。**新开发从零开始，仓库只保留指引；素材与游戏内容按需从 `../_素材库/` 取。**

## 先读这两份

| 文件 | 作用 |
|---|---|
| [`SOURCE-GUIDE.md`](SOURCE-GUIDE.md) | 哪份源码是权威、哪些目录不是这个客户端的界面、8 条移植硬规则 |
| [`AGENTS.md`](AGENTS.md) | 最短入口：三条规则 + 四条硬规则 |

## 源码在哪（不在本仓库里）

```
../基线源代码/Desktop/         启动器源码：33 个 .cs + 4 个 .xaml（C# / net7.0-windows / WPF）
../基线源代码/Archipelago/     协议与数据：session.py / shop.py / facility.py / route_view.py …
../基线源代码/Maps/            游戏内容：地图、mod、galaxy
../_素材库/                    贴图、运行时、SC2 侧内容（按需取，不进仓库）
```

## 仓库里有什么

```
star-spire/
├── SOURCE-GUIDE.md
├── AGENTS.md
├── README.md
└── LICENSE
```

其余目录（`assets/`、`Runtime/`、`Theme/`、`BattleUI/`、`scripts/`、`payload/`、`app/`、`Slay.*`、`metadata.json`）
已移到 `../_素材库/`。需要哪一份就搬回来，不要整批复制。
