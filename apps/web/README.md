# apps/web — 未来地球深时演示

一个网页演示：可旋转、可缩放的 3D 地球，能切换"情景"（一套写清楚的未来设定）、时间（0 到 250 Ma，Ma 是"百万年"）和图层（地形、地表气温、降水、雪冰覆盖）。

技术栈：Vite + React + TypeScript + three.js（原生 API，OrbitControls 来自 `three/addons`）。没有 UI 组件库、路由库、状态管理库。

## 安装

需要 Node.js 22 或更新版本。

```bash
cd apps/web
npm install
```

C 盘空间紧的话，把 npm 缓存放到别处（bash）：

```bash
npm_config_cache="E:/Temp/npm-cache" npm install
```

PowerShell 里写成 `$env:npm_config_cache="E:/Temp/npm-cache"; npm install`。

## 启动

```bash
npm run dev            # 读 datasets/web/ 下的真实资产（默认）
npm run dev:placeholder # 读 src/dev/ 下的占位数据（见下文）
```

启动后打开终端里打印的地址（默认 http://localhost:5173/）。

其他命令：

```bash
npm run typecheck   # 等于 npx tsc --noEmit
npm run build       # 先 tsc --noEmit，再 vite build，输出到 dist/
npm run preview     # 用 vite preview 看 dist/ 的构建结果
```

## 数据从哪来

网页只读 `datasets/web/` 下由科学管线生成的文件，约定见仓库根目录的
`docs/architecture/web-assets.md` 和 `schemas/snapshot.schema.json`。`vite.config.ts` 把
`publicDir` 指向 `../../datasets/web`，所以这些地址在开发时由 Vite 直接提供，构建时整目录拷进 `dist/`：

- `/timeline/<scenario_id>.json`：这个情景哪些时间有数据
- `/snapshots/<scenario_id>/<time_ma>.json`：某个时间的快照
- `/scenarios/<scenario_id>/<time_ma>/meta.json`：某个时间的来源、单位、色标、假设、警告
- `/modern/terrain_meta.json`：0 Ma 的元数据（注意文件名和其他时间点不同）
- `/modern/terrain.png`、`/scenarios/<scenario_id>/<time_ma>/{terrain,tsurf,prec,snowice}.png`：贴图

地址在代码和 JSON 里写的是站内逻辑路径（以 `/` 开头）。前端发请求前统一加上部署前缀
`import.meta.env.BASE_URL`（由 `vite.config.ts` 的 `base` 决定）：本地开发和默认构建是 `/`，
GitHub Pages 构建是 `/earth-deep-time/`。`npm run dev`、`npm run preview` 和把 `dist/` 放在静态
服务器根目录这三种方式都不用设任何东西；挂在子路径下时构建前设 `VITE_BASE=/子路径/`。

生成真实资产：在仓库根目录运行 `python -m science.pipelines.build_web_assets`。

## 部署（GitHub Pages）

推送到 master 后，`.github/workflows/deploy-pages.yml` 自动构建并发布到 GitHub Pages：

https://liber1917.github.io/earth-deep-time/

工作流设 `VITE_BASE=/earth-deep-time/` 构建（Pages 的站点挂在仓库名子路径下），只依赖 Node——
网页资产 `datasets/web/` 已在仓库里，CI 不重跑科学管线。构建产物里有一个空的 `.nojekyll`
（`vite.config.ts` 里的小插件生成），用来关掉 Pages 默认的 Jekyll 处理。

首次启用 Pages 要在仓库设置里把 Source 设成 "GitHub Actions"，之后推代码即自动更新。

## 占位开关

真实资产还没生成时，可以用占位数据开发和自测。占位数据放在 `src/dev/`：

- `placeholderData.ts`：两份示例 timeline、四份示例 snapshot、三份示例 meta。形状和契约一致，内容是编的。
- `placeholderTextures.ts`：用 Canvas 画等距圆柱投影的假贴图（第 0 行在最北），用 `three` 的 `CanvasTexture` 贴到球上。

打开方式，两种任选：

1. `npm run dev:placeholder`（它用 `.env.placeholder` 这个文件，里面有 `VITE_USE_PLACEHOLDER=true`）。
2. 任何命令前设环境变量 `VITE_USE_PLACEHOLDER=true`，例如 `VITE_USE_PLACEHOLDER=true npm run build`。

打开后页面右上角会显示"正在使用占位数据，不是真实数据"。

关着的时候（默认），`src/dev/` 的代码会被动态 `import` 摇掉，不进构建产物；真实数据路径（`src/services/DataSource.ts` 的 `HttpDataSource`）不依赖 `src/dev/` 里的任何东西。选择逻辑在 `src/services/createDataSource.ts`。

## 代码结构

```
src/
├─ types/contract.ts     和 JSON 一一对应的类型（Timeline、Snapshot、ScenarioMeta…）
├─ types/app.ts          情景 id、图层 id、球体此刻的状态
├─ logic/                纯函数：精确匹配时间点、拼地址、色条插值、中文标签
├─ services/             DataSource 接口、HttpDataSource（真实资产）、fetchJson、占位开关
├─ hooks/useAsync.ts     异步读取：处理竞态、情景隔离、重试
├─ components/
│  ├─ globe/             Globe.tsx（three.js 球体）、GlobeOverlay.tsx（"X Ma：没有数据"等提示）
│  ├─ timeline/          时间轴和刻度
│  ├─ layers/            图层按钮、图例
│  ├─ scenario/          情景切换
│  └─ info/              信息面板、错误提示
├─ dev/                  占位数据（只在开关打开时加载）
├─ App.tsx               状态只有三个：情景、时间、图层。其余由此推导
└─ styles.css
```

## 几条写死的规则

- 时间只认 `timeline.points` 里精确列出的点。拖到别的时间，球体变中性灰，并写"X Ma：没有数据"。不会换成最近的有数据的点。
- 当前时间没有的图层，按钮标"无数据"且点了没反应。不会自动换成别的图层。
- 两个情景的数据按 `scenario_id` 分别读取，键里带情景 id，不会串。
- 贴图不用旋转球体来对齐：贴图是等距圆柱投影，第 0 行在最北，和 `SphereGeometry` 默认方向一致。纹理设为 sRGB。页面打开后球会慢慢自转，一有操作就停；系统开了"减少动态效果"就不转。

## 已知限制

- 没有画 `modern/coastline_110m.geojson`（Phase 0 不要求）。
- 验证用的是无头 Chrome 自动化：点击、方向键、滑块赋值、窄屏视口、鼠标拖动旋转、滚轮缩放（2026-11-29，共 51 项通过，记录在 `docs/phase-0-report.md` 第 5 节）。显卡是软件模拟的，帧率没有测。
- 没有人用真正的浏览器窗口和鼠标手动试过。Firefox、Safari 和触摸手势也没试。
