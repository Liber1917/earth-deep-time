# Phase 0 总结

- 日期：2026-11-28。网页验证和部署调查是 2026-11-29 补的
- 对应规格：`docs/handoff/IMPLEMENTATION_SPEC.md` 第 11 节的 Phase 0，以及 `AGENTS.md` 第 7 条（阶段末要总结的内容）
- 状态：数据这一侧完成；网页演示已验证；部署已决定并实施（GitHub Pages，见第 5.6 节）

## 1. 对照规格的 Phase 0 清单

| # | 规格要求 | 结果 |
|---|---|---|
| 1 | 检查仓库和运行环境 | 完成 |
| 2 | 审计 ETOPO 2022 的下载，生成现今地形的预览 | 完成。贴图 4096×2048，来自真实的 ETOPO 数据 |
| 3 | 检查 GPlates GeoData，跑一次历史重建测试 | 检查完成。历史重建测试**没有执行**（ADR-002，用户决定推迟） |
| 4 | 检查 Way et al. 的文件：维度、变量、单位、实验、许可 | 完成。见 `docs/data-audit-report.md` 3.3 |
| 5 | 确定 Amasia 和 Aurica 实际的气候和地形覆盖 | 完成。各只有一个端点：200 Ma 和 250 Ma |
| 6 | 定义第一个 EarthSnapshot，渲染现今地球和一个未来端点 | 完成。网页上能看现今地球和两个未来端点，见第 5 节 |
| 7 | 数据审计报告和阻碍清单 | 完成。`docs/data-audit-report.md` |

## 2. 变更的文件

仓库是新建的：`E:\Reverie Studio\彼岸\设定\未来地球\earth-deep-time`，分支 master，**还没有提交过**。

| 位置 | 文件 | 说明 |
|---|---|---|
| 根目录 | `README.md`、`pyproject.toml`、`uv.lock`、`.gitignore`、`AGENTS.md` | AGENTS.md 复制自交接包 |
| `science/` | `geo.py`、`raster.py`、`units.py`、`colormap.py`、`snapshots.py` | 坐标、栅格方向、单位、色带、快照 |
| `science/ingestion/` | `sources.py`、`fetch_sources.py` | 登记表；下载、校验、写来源清单 |
| `science/climate/` | `way.py` | 读取 Way et al. 的存档 |
| `science/pipelines/` | `build_web_assets.py` | 生成贴图、时间轴、快照 |
| `scenarios/` | `aurica_v1.yaml`、`amasia_v1.yaml`、`registry.yaml` | 情景文件和登记表 |
| `schemas/`、`templates/` | 两个 schema、两个模板 | 复制自交接包 |
| `docs/` | `data-audit-report.md`、本文件、`architecture/web-assets.md`、`decisions/ADR-001` 到 `006`、`handoff/` | |
| `tests/` | `unit/` 9 个文件，`data_quality/`、`scientific_validation/`、`integration/` 各 1 个 | |
| `datasets/manifests/` | 4 个 yaml | 入 Git |
| `datasets/raw/` | 约 1.1 GB 原始数据，只读 | 不入 Git |
| `datasets/web/` | 生成的贴图和说明文件，约 8.6 MB | **入 Git**（2026-11-29 决定，许可允许再分发） |
| `apps/web/` | 网页演示 | 见第 5 节 |

仓库之外还动过两处：

- 把交接包解压到了 `未来地球\earth-deep-time-agent-handoff\`。
- `E:\Temp` 下有几个临时目录，都不在仓库里（大小是 2026-11-29 量的）：

| 目录 | 大小 | 是什么 | 能不能删 |
|---|---|---|---|
| `E:\Temp\edt` | 66 MB | 审计的脚本、证据文件 | 能。审计结论已经写进报告 |
| `E:\Temp\pw` | 22 MB | 网页验证的脚本和 36 张截图 | 能。结论见第 5 节 |
| `E:\Temp\npm-cache` | 216 MB | npm 的缓存 | 能。下次装依赖会重新下载 |
| `E:\Temp\uv-cache` | 468 MB | uv 的缓存 | 能，但 `uv run` 要用。删了下次会重新下载 |

## 3. 运行过的命令

```bash
uv sync                                                     # 建 Python 3.12 环境
python science/ingestion/fetch_sources.py                   # 下载并校验，约 1.1 GB
python science/ingestion/fetch_sources.py --verify-only     # 重新校验并同步来源清单
uv run pytest
uv run ruff check science tests
uv run python -m science.pipelines.build_web_assets         # 生成 datasets/web/
```

网页部分的命令见第 5 节。2026-11-29 收尾时又跑了一遍 `uv run pytest` 和 `ruff check`，结果和第 4 节一样。

## 4. 测试结果

**114 个全部通过**（约 25 秒）。代码检查（ruff）全部通过。

| 目录 | 数量 | 内容 |
|---|---|---|
| `tests/unit/` | 78 | 不需要原始数据：坐标、栅格方向、单位、色带、快照、文档和登记表一致 |
| `tests/data_quality/` | 9 | 原始文件的哈希、坐标约定、已知地点；登记表里的文件名都真实存在 |
| `tests/scientific_validation/` | 18 | 和论文对照 |
| `tests/integration/` | 9 | 从头生成一遍网页资产并检查产物 |

`AGENTS.md` 要求测试的几项，对应关系如下：

| 要求 | 测了什么 |
|---|---|
| 坐标系 | ETOPO 是 EPSG:9518；Natural Earth 是 WGS 84 |
| 经度环绕 | 经度归一到 −180 到 180；贴图的第一列和最后一列是同一条经线 |
| 栅格方向 | 南北翻转的公式；贴图的第一行是北冰洋，最后一行是南极 |
| 单位 | 偏移和缩放的写法（`mb-1000`、`0.1 C`）；带偏移的变量拒绝自动导出 |
| 缺失值 | ETOPO 的 −99999 一格都没有；Way 存档的 −1e30 换成 NaN |
| 情景隔离 | 两个情景不共用未来的资产 |
| 缺失数据的行为 | 没有列出的时间，每一层都是"无数据"，并且带着一句说明 |

和论文对照的结果：

- 9 个实验的全球平均地表气温，和论文表 1 的差不超过 0.04 °C。
- 按纬度带算出的格子面积，和文件里记录的面积成比例，相对误差 9.8×10⁻⁶。
- Amasia 的大陆 86.9% 在北半球；Aurica 的大陆 66.9% 在南北纬 30 度以内。
- 各版地形的高程范围，和论文的描述一致。

其它：

- 可复现：同一段处理跑两遍，文件逐字节相同。
- 网页：仓库里没有它的自动化测试。另用临时脚本在浏览器里验证过，见第 5 节。
- 没有测的部分：性能（帧率）。规格把它放在 MVP 的验收里，不属于 Phase 0。

## 5. 网页演示

2026-11-29 补写。

### 5.1 是什么

`apps/web/` 是一个"静态网页"：全部是现成的文件（网页、图片、数据），不需要后端，也不需要 Python。它只读 `datasets/web/` 里的文件。

打包后的文件在 `apps/web/dist/`：22 个文件，9.4 MB。最大的一个是现今地形贴图，8.2 MB。网页运行时不访问任何外部网址。

### 5.2 怎么在本机看

```bash
cd apps/web
npm install
npm run build                                  # 类型检查加打包，输出 dist/
cd dist
python -m http.server 4180 --bind 127.0.0.1
```

然后打开 http://127.0.0.1:4180/ 。开发时用 `npm run dev`（默认 5173 端口）。更多的说明在 `apps/web/README.md`。

不能直接双击 `dist/index.html`。页面里的地址是站内路径，要由一个网页服务器提供。挂在本机根路径或
网上的子路径（GitHub Pages）都可以——前端会把部署前缀自动加到所有地址前面（5.6 节）。

### 5.3 页面上有什么

| 功能 | 说明 |
|---|---|
| 3D 地球 | 鼠标拖动或方向键旋转，滚轮缩放。打开后缓慢自转，一有操作就停 |
| 时间轴 | 滑块。有数据的时间点：Aurica 是 0 和 250 Ma，Amasia 是 0 和 200 Ma |
| 情景切换 | Aurica 和 Amasia 各读各的文件，互不影响 |
| 图层 | 地形、地表气温、降水、雪冰覆盖。一次显示一层 |
| 图例 | 色条、单位、全球平均值，都从 `meta.json` 读 |
| 信息面板 | 每一层的状态、来源和许可、假设、警告 |
| 没有数据 | 球体变中性灰，写"X Ma：没有数据"，给出跳到有数据时间的按钮 |
| 取不到数据 | 写明哪个地址、什么错误，有重试按钮 |

页面顶部固定写着"这是论文里的一次模拟结果，不是预测。"。

### 5.4 验证了什么

方法：用本机 Chrome 的"无头模式"（不开窗口的浏览器，由脚本操作）打开 `dist/`。文件由 `python -m http.server` 提供，和真正的静态托管一样。显卡是用软件模拟的。

三个临时脚本，共 51 项，全部通过：

| 脚本 | 项数 | 查了什么 |
|---|---|---|
| `verify.mjs` | 35 | 0 Ma 只能看地形；拖到 250 Ma 出现四个图层；249 Ma 和 125 Ma 显示"没有数据"，期间没有发出任何数据请求；切到 Amasia 后 250 Ma 没有数据、200 Ma 有；回到 0 Ma 时不自动换图层；窄屏（390 像素宽）没有横向溢出 |
| `verify-extra-dist.mjs` | 12 | 时间轴文件 404、贴图 404、托管服务把网页当成数据返回：三种情况都有清楚的提示，点重试能恢复；窄屏下顺序是球体、控件、信息面板 |
| `drag-zoom.mjs` | 4 | 拖动 300 像素后，画面的变化量是不动手时的 4 倍；方向键同理；滚轮向上滚，球体从 562 像素宽变到 742，向下滚回到 562 |

控制台没有报错，没有加载失败的请求。控制台有 4 条显卡性能提示，是软件模拟显卡在截图时产生的，不是程序的错误。

看了 7 张截图：0 Ma、250 Ma 的气温、250 Ma 的雪冰、125 Ma 没有数据、Amasia 200 Ma 的雪冰、图层按钮的放大图、拖动缩放之后。

验证中发现并修了一个问题。选中的图层在当前时间没有数据时，按钮是浅灰字配浅蓝底，看不清。原因是样式表里"无数据"的灰色排在"选中"的深色后面，把它盖住了。在 `apps/web/src/styles.css` 加了一条规则。重新打包后，51 项重跑通过。

### 5.5 没有验证的

- 没有人用真正的浏览器窗口、真正的鼠标手动试过。
- 显卡是软件模拟的，**帧率没有测**，不能拿来判断性能。
- 只试了 Chrome。Firefox 和 Safari 没试。
- 触摸手势没试。
- "占位数据"模式（`npm run dev:placeholder`）是搭网页时验证的，这次没有复验。
- 验证脚本是临时文件，放在 `E:\Temp\pw`，没有进仓库。

### 5.6 能不能放到网上

能。这个网页是静态的，放到任何一个静态托管服务上都能打开，本机不用开着任何东西。规格里要求的 FastAPI 后端还没有做，不影响这一步。

**2026-11-29 用户决定：这个网页可以公开，不需要访问保护。** 页面上只有公开的科学数据和通用的界面文字。

它有两条硬约束：

1. 必须挂在域名的根路径下。
2. 最大的单个文件是 8.2 MB。

各家的免费方案（条款会变，用之前再核对）：

| 平台 | 免费版 | 网址在根路径下吗 | 要不要改代码 | 结论 |
|---|---|---|---|---|
| Vercel（Hobby） | 免费。服务条款写的是个人或非商业用途 | 是 | 不用 | 技术上可行。用户最初问的是这一家 |
| Cloudflare Pages | 免费。单个文件上限 25 MiB | 是 | 不用 | 可行。没有查到"非商业"的限制 |
| GitHub Pages | 免费账号只能给公开的仓库开 | 不是。网址是 `用户名.github.io/仓库名/` | 要改，所有地址得带上仓库名 | 暂不推荐 |
| Netlify | 有免费额度 | 是 | 不用 | 可行，没有细查 |

Vercel 那一条需要用户判断：这是给工作室做设定用的工具，算不算"非商业用途"，由用户定。拿不准就选 Cloudflare Pages。

GitHub Pages 另有一层限制：官方文档写的是，免费账号只能给公开的仓库开 Pages，私有仓库要 GitHub Pro 或 Team。

以后如果想改成不公开：

- Vercel 免费版有 Vercel 登录保护，预览和正式部署都能开。统一密码是 Pro 的功能，每个项目每月 20 美元。
- Cloudflare 可以加 Cloudflare Access（访客用邮箱收验证码登录）。Zero Trust 免费版上限 50 个用户。

不管选哪家，都还差一步。`datasets/web/`（19 个文件，8.6 MB）进不进 Git，决定着托管的自动打包要不要重跑科学管线：

- 做法一：把 `datasets/web/` 放进 Git。以后推一次代码就自动更新网页。这些文件的许可都允许再分发，GPlates 的数据不在里面。
- 做法二：不放进 Git。每次在本机打包，再用命令行上传 `dist/`。

### 5.7 决定与实施（2026-11-29）

用户拍板：**GitHub Pages，仓库公开，资产放进 Git，做到推送为止**。完整理由和备选记在 `docs/decisions/ADR-007-deploy-github-pages.md`。

为此改了四处：

| 位置 | 改动 |
|---|---|
| `apps/web/src/logic/urls.ts` | 所有资产地址在发请求前统一加上部署前缀 `import.meta.env.BASE_URL`。JSON 和代码里写的仍是 `/x/y` 逻辑路径，管线不用改 |
| `apps/web/vite.config.ts` | `base` 由环境变量 `VITE_BASE` 决定（默认 `/`）；构建产物里生成空的 `.nojekyll`，关掉 Pages 默认的 Jekyll 处理 |
| `.gitignore` | 取消忽略 `datasets/web/` |
| `.github/workflows/deploy-pages.yml` | 新增。推到 master 后自动构建（只需 Node）并发布到 Pages |

在本机按 Pages 的目录结构（`dist/` 挂在 `earth-deep-time` 子路径下）把第 5.4 节的三个脚本全部复跑：**51 项全过**，无控制台错误、无加载失败的请求。

一个本机环境的插曲：Git Bash 会把 `/earth-deep-time/` 这类以 `/` 开头的值改写成 Git 的安装路径，构建前要加 `MSYS_NO_PATHCONV=1`。GitHub 的 Linux 构建机没有这个问题。

首次启用 Pages 需要在仓库设置里把 Source 设成 "GitHub Actions"，之后推代码即自动更新。

### 5.8 上线结果（2026-11-29）

- 仓库：https://github.com/Liber1917/earth-deep-time （公开，两次提交）
- 网址：**https://liber1917.github.io/earth-deep-time/** ，构建和发布由 Actions 自动完成，全部耗时约 1 分钟。

**上线过程遇到并解决了两件事。**

1. 账号里失效的自定义域名挡住了网址。用户的用户站仓库（`Liber1917.github.io`）在 2025-04 配置过自定义域名 `karlx.me`，这个域名现在已不存在（Google DNS 和阿里 DNS 都查无此域名）。GitHub 的规则是用户站配了自定义域名，账号下所有项目页都会跳到它，所以刚部署的页面会被跳到一个死地址。按用户的指示，把用户站的 CNAME 文件删了（该设置自动随之清除），并排查了账号下全部 133 个仓库和组织名下 3 个仓库：只有这一处配过 karlx.me，其余没有。用户站当时只有一个空页面，此改动没有影响其它内容。
2. 部署前缀被加两次。线上验证抓到一次多余的 404：快照还在加载的瞬间，贴图先按 meta.json 的地址（已带前缀）走回退分支，又被 `assetUrl` 加了一次前缀。快照到了以后自愈，所以界面没坏，但请求确实发出去了。本地在根路径验证时两次加前缀恰好无害，子路径下才暴露——这正是要用线上网址复验的意义。修复：`assetUrl` 改为幂等（已带前缀的地址原样返回），提交 `64dde2b`。

**线上复验**：用 https://liber1917.github.io/earth-deep-time/ 把第 5.4 节的三个脚本全部重跑（无头 Chrome 走本机代理），51 项全过，无页面错误、无加载失败的请求。curl 抽查首页、JS、时间轴 JSON、8.2 MB 地形贴图、`.nojekyll` 都是 200。

github.io 的标准域名在国内网络能不能稳定访问，本机没有测（这台机器的网络出口和普通用户不一样），只能由用户实际打开确认。

来源（都是 2026-11-29 读的原文）：

- Vercel 服务条款，https://vercel.com/legal/terms ："You shall only use the Services under a Hobby plan for your personal or non-commercial use."
- Vercel Hobby 计划，https://vercel.com/docs/plans/hobby ：部署保护一栏，免费版是 "Vercel Authentication for preview and production deployments, Deployment Protection Exceptions, and Shareable Links"；Pro 另加 "Password Protection for $20 per month per protected project"
- Cloudflare Pages 限额，https://developers.cloudflare.com/pages/platform/limits/ ："The maximum file size for a single Cloudflare Pages site asset is 25 MiB."；免费版最多 20,000 个文件、100 个项目
- Cloudflare Zero Trust 定价，https://www.cloudflare.com/plans/zero-trust-services/ ：Free Plan 是 "Best for teams under 50 users"，"50 user limit"
- GitHub Pages 限制，https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits ："GitHub Pages is available in public repositories with GitHub Free"；站点不超过 1 GB；带宽的软上限是每月 100 GB
- Netlify 的免费额度是 2026-11-28 查的，这次没有重新核对

## 6. Phase 0 的关口：已经有的，和要编写的

规格要求在这一步说清楚：什么已经存在，什么必须编写。**不能声称 0 到 250 Ma 的情景链是可用的。**

**已经有的**（都能追到来源）：

| 内容 | 时间 | 状态 |
|---|---|---|
| 现今的地形（ETOPO 2022） | 0 Ma | 观测基线 |
| Aurica 的地形和气候，4°×5° | 250 Ma | 已发表模拟 |
| Amasia 的地形和气候，4°×5° | 200 Ma | 已发表模拟 |

**必须编写，或者另找来源的**：

| 内容 | 情况 |
|---|---|
| 0 到 200（或 250）Ma 之间的大陆位置 | 没有任何来源。GPlates 包里有一条通到 250 Ma 的轨迹，但那是另一种大陆格局，已决定不采用（ADR-003） |
| 中间时段的气候 | 没有来源。只有端点的平衡状态 |
| 板块边界、俯冲带、洋中脊 | 没有来源。要按情景设定编写 |
| 更细的未来地形 | 论文的 1/4 度原图不在存档里。要联系作者，或者按 L2 的方式自己编写 |
| 现今的气候 | 没有导入。需要的话可以用 ERA5 或 Beck 的气候分区。这两个的来源和许可核实过了，没有下载（审计报告 3.6） |
| Amasia 在 250 Ma 的样子 | 没有来源。它的端点在 200 Ma |

## 7. 没有解决、没有验证的

没有执行：

- pyGPlates 的历史重建测试（ADR-002）。

没有解决（详细的在审计报告第 6 节）：

1. 存档文件名里的 f 是什么意思。
2. 地形变量没有写单位。
3. 论文的 1/4 度地形原图不在存档里。
4. Beck 的网站上 V3 归档的文件名和大小没有核实。ERA5 的数据量没有核实。
5. GPlates 数据的许可，两个来源说法不一致。2026-11-29 已查清：按 CC BY 4.0 执行，见审计报告 3.4。
6. E 盘空间波动很大。审计时剩 42 GB，同一天晚上还量到过 40 GB 左右；2026-11-29 00:32 复查剩 212 GB（C 盘剩 46 GB，D 盘剩 254 GB）。目前不紧张，但下载大文件之前要现量。

需要有人拍板的：

- **ADR-004**（用带山的那一版地形当端点）还是"提议中"。三版地形的气候差 3 °C 多，值得科学评审看一眼。
- 现代气候要不要导入。

已拍板的：网页放 GitHub Pages、仓库公开、网页资产进 Git（ADR-007，2026-11-29）。

## 8. 建议的下一步

1. 科学评审看一下审计报告和 ADR-004。
2. 决定中间时段怎么做：是只展示端点，还是编写情景轨迹。如果编写，就要把历史重建测试补上（ADR-002）。**2026-11-29 已定：编写情景轨迹，每 1 Ma 一帧。** 方案见 `docs/science/evolution-trajectory-plan.md`，决策见 ADR-008 到 ADR-010。还在等审阅，没有动手。
3. 用线上的网址把第 5.4 节的三个脚本再跑一遍（部署完成后）。
4. 进入 Phase 1（3D 地球的 MVP）。后端接口可以直接用 `science/snapshots.py` 里的逻辑。
