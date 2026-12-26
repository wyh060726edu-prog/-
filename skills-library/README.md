# 场景渲染储备库（抖音AI视频项目通用）

2026-11-19 由用户从 GitHub 精选清单里挑定（第 13–24 号，21 号 pixel-path 要付费 key，用户不要，已去掉），给整个「金融博物馆」项目用，不只某一支片。
目标：场景画得精细、像真的街景、地标、店铺、城市夜景（如大湾区繁华景象），不再粗糙。

全部是 MIT 许可，这里放的是**精简副本**（去掉了图片、视频、音频、字体、3D 模型和大文件），原 LICENSE 和来源见每个目录的 `SOURCE.md`。

## 在云环境里怎么用

```bash
bash skills-library/install.sh          # 把下面 8 个 skill 软链接进 ~/.claude/skills
bash skills-library/fetch-full.sh diorama   # 要完整示例媒体时，克隆上游完整版到 _full/
```

## 每个库的读后要点

| # | 目录 | 上游 | 是什么 | 对我们怎么用 | 依赖与坑 |
|---|---|---|---|---|---|
| 13 | `diorama/` | [sloemo01/diorama](https://github.com/sloemo01/diorama) | Three.js 精细微缩场景手册（SKILL.md 3700 行）：64 色调色板+有序抖动+墨线轮廓，小人有真关节动画；三种画法：经典像素、描边卡通、像素+描边 | 一条街、夜市、银行、港口做成会动的精细微缩景。它的「预留空间、按动作全程查碰撞」规则正好治元素重叠 | 开工前要先回答两个问题：选哪种画法、模型自己写还是用网上免费模型（推荐 hybrid）。网上模型要查商用许可 |
| 14 | `noxe-pixel-engine/` | [danieljan-design/noxe-pixel-engine](https://github.com/danieljan-design/noxe-pixel-engine) | 浏览器里把 3D 场景实时渲染成像素画：昼夜（灯和窗户天黑自动亮）、雨雪雾雷、湖面湿街反射，能导 60fps MP4 带声音 | 维港夜景、霓虹湿街、渡轮空镜；时间从黄昏推到夜晚一键完成 | 不是 skill，是代码库，看 README；场景全是代码建模，无外部素材 |
| 15 | `anatomy/` | [wheresryan22/anatomy](https://github.com/wheresryan22/anatomy) | 画细节极密的等距 SVG 插画：每张 40–150 个零件、四档明暗、正确前后遮挡顺序 | 交易所、印钞机、港口吊机、银行金库的剖面图；它的零件清单和「从后往前画」规则可直接借 | Node 20.10+，Chromium 自检（我们环境已有） |
| 16 | `claude-drawing-skill/` | [cloveric/claude-drawing-skill](https://github.com/cloveric/claude-drawing-skill) | 中文 skill，Python（numpy+Pillow）程序化作画 83 种画风：水墨、水彩、油画厚涂、剪纸、复古水粉、黄金时代漫画等；能输出逐步画出来的动图 | 每期换主风格；做「一幅画慢慢画出来」的开场或留白段；封面插画 | 纯 CPU 离线；每种画风有自己的毛病清单，要画 2–4 轮再改 |
| 17 | `weilanx-claude-videos/` | [Azure12355/weilanx-claude-videos](https://github.com/Azure12355/weilanx-claude-videos) | 和我们几乎一样的流程：Remotion+React+SVG 讲解片，程序合成音效，动画卡字幕或拍子；8 个风格 skill（像素、黑金、台灯、Vox、FPS 等）+ 一个「从参考视频提炼风格」skill | 直接对照它的像素风 skill 和场景写法；它也用「锚词」做选题，distill skill 可用来拆用户给的参考视频 | 原样 skill 偏向它自己的工程结构，借方法别照搬路径 |
| 18 | `codixel/` | [mankidev/codixel](https://github.com/mankidev/codixel) | 教 Claude 画好像素画：别凭空画，先找真实参考图→像素化→加骨骼→动画→逐帧查；自带 `core/pixel.js`（火焰、烟、循环噪声） | 馆长、道具、地标（汇丰、中银大厦）先找实拍参考图再像素化，比凭空画好得多；烟和火焰直接用它的 | 参考图要可合法使用 |
| 19 | `iso-cities/` | [RayNCooper/iso-cities](https://github.com/RayNCooper/iso-cities) | `npx iso-cities "Central, Hong Kong"`：用 OpenStreetMap 真实楼体高度画等距像素城市，有黄昏等主题 | 香港、深圳、新加坡的真实城市俯瞰图做章节地标 | 2026-11-19 实测：地名查询 Nominatim 能连，但楼体数据源 Overpass（overpass-api.de）会断开云端连接，原样跑不通；要用时改成从 OpenFreeMap 矢量瓦片取楼体（20 号用的源，能连）。成图注明 © OpenStreetMap |
| 20 | `Three-geo-play/` | [lorenzoMezza/Three-geo-play](https://github.com/lorenzoMezza/Three-geo-play) | npm 包 `lm-three-geo-play`：OpenStreetMap 矢量瓦片在 Three.js 里立成 3D 道路、水面、楼体，带实时阴影 | 深圳湾、维港航拍式推镜 | 2026-11-19 实测 tiles.openfreemap.org 能连，可直接用；demo 数据太大已去掉 |
| 22 | `3dviz-pro-max/` | [viettranx/3dviz-pro-max](https://github.com/viettranx/3dviz-pro-max) | 把想法做成 Three.js/Blender 3D 场景，带场景目录、套件和骨骼 | 立体城市天际线、灯光、科普用 3D 模型 | skill 在 `skills/3dviz-pro-max/` |
| 23 | `claude-animated-shorts/` | [mromidev/claude-animated-shorts](https://github.com/mromidev/claude-animated-shorts) | 55–70 秒竖屏「2D 角色在 3D 世界里」短片：墨线、彩绘小镇、景深、滑动镜头；附 20 支参考片测出来的风格手册 | 馆长在立体街景里走；它的 QA 规则（静止超过 12 帧会像卡住，每个停留都要慢推镜）值得照用 | 要 `@remotion/three`；完整版 public/ 约 1.3GB，参考帧已去掉 |
| 24 | `blender-skills/` | [arjun988/blender-skills](https://github.com/arjun988/blender-skills) | 94 个 Blender 专项 skill（建模、灯光、渲染、HD-2D、像素、霓虹复古未来等风格） | 效果最真实的路线 | 要 Blender：`pip install bpy`（Blender 的 Python 版，约几百 MB，pypi 和 download.blender.org 实测能连）；渲染慢；`install.sh` 默认不装，要用再手动链接 |

## 2026-12-22 新增（真实影像、声音、合规）

用户要求 Claude 自己找好用的 skill 装上。从 GitHub 找了 14 个候选，读过代码后留下 5 个，另外自己写了 2 个小工具。

| 目录 | 来源 | 是什么 | 什么时候用 | 坑 |
|---|---|---|---|---|
| `archive-peek/` | 自写 | 互联网档案馆：搜片、远程看带时间的目录图、远程剪几秒，自动写出处 | **人物志、历史片找真实录像的第一步** | 许可要核实；PeriscopeFilm 有水印不能用 |
| `photo-25d/` | 自写（模型 Depth Anything V2 Small，Apache-2.0） | 一张老照片变成有前后层次的 60fps 推镜 | 只有照片、没有录像的人物和场景 | 先跑 `setup.sh`；强度别超过 2 |
| `archive-filmmaker/` | [Riley-Coyote](https://github.com/Riley-Coyote/archive-filmmaker) | 17 个开放馆藏的检索、许可登记、片尾署名清单 | 要照片、多馆藏一起搜、要核对署名 | 首次剪辑前跑 `afm.py setup`；只借检索和许可，剪辑仍用我们的 Remotion |
| `archival-short-films/`（参考） | [nicholaspatten](https://github.com/nicholaspatten/archival-short-films) | 35 个来源的一条命令检索 `scripts/search_sources.py`，外加配乐底噪检查、按拍剪歌 | 上一个搜不到时换它；老录音先跑 `noise_check.sh` | 别把 nypl、nga 放进来源，会先下很大的表 |
| `soundexpert/` | [atomcut](https://github.com/atomcut/soundexpert) | 音效设计方法 + 30 种物理合成音效（冲床、门锁、脚步、引擎、火、风、键盘）+ 响度测量 | 每支片配音效；真实声音代替通用「嗖」「叮」 | 我们的规则优先：同一秒最多 1 个音效 |
| `self-media-compliance-review/` | [JuneYaooo](https://github.com/JuneYaooo/self-media-compliance-review) | 发布前逐项查抖音违规风险（画面、台词、封面、标题、评论） | **每支交付前过一遍，尤其财经和在世人物** | 不是平台官方结论；抖音规则核对日期是 2026-06-19；自带案例多是小红书的，搜「投资」在抖音部分没有命中，所以财经边界仍以项目记忆里的红线为准 |
| `shipai-changpian/`（参考） | [trustfuture](https://github.com/trustfuture/shipai-changpian) | 实拍底轨纪录片工艺：证物卡、砸开场、镜内切分、素材配比和踩坑 | 人物志、财经调查类排分镜前读 | 只有文档，作者的脚本没开源 |

没装的和原因：news-documentary-video-skill（许可不许商用）；oil-cover（做封面要付费生图接口）；zhaozhao-video-effects（给真人出镜口播加特效，我们不露脸）；huashu-motion、motion-skills、motion-design-skill、photo-depth、antiaiclips、footage-scout（和已有的重复，或被上面几个覆盖）。

## 2026-12-26 新增（vibe-motion）

用户点名要 [vibe-motion/dance](https://github.com/vibe-motion/dance)，并要求把同一组织里好用的也装上。看过全部 22 个仓库的简介，克隆其中 12 个来看，把下面标了 skill 的都读过说明并挑脚本试跑。
上游大多没写开源许可，而本仓库是公开的，所以**不放副本**，由 `vibe-motion/install.sh` 从上游克隆锁定的提交到 `~/.cache/vibe-motion/`（`install.sh` 会自动调用）。

| skill / 位置 | 是什么 | 什么时候用 | 坑 |
|---|---|---|---|
| `dance` | 听音乐找重拍、切分、停顿，再按拍子编排 2D、3D、粒子和转场；`scripts/cues.py` 输出每个重音的时间和帧号，`scripts/seams.py` 检查转场前后画面是否对得上 | 股价卡点片、情绪短片、无配音片 | 自带的 Fearless Funk 是商业歌，用户 2026-12-26 定可以用（抖音二创），偶尔可能被静音或限流；节拍器估的 BPM 可能翻倍，以重音为准 |
| `sound` | 搜 Freesound 音效，按下载量和评分排序，直接下载 | 要真实音效时（收银机、开门、翻纸） | 加 `--license cc0`；默认会混进不可商用的。说明里的 `.claude/skills/sound` 要写成 `~/.claude/skills/sound`。别跑 `clash_freesound.py`，那是改作者自己 Mac 代理的 |
| `colorize` | 黑白变彩色转场：旋焦加动感模糊，彩色从左扫入，照片、视频都行 | 人物志、历史片老影像切到今天 | 先跑 `bash skills-library/vibe-motion/install.sh colorize` 装依赖；不会给真黑白照片「猜颜色」，素材本身要是彩色；颜色查找表取自剪映效果包，上游注明仅供学习研究，商用前先想清楚 |
| `perspective-illusion` | 压扁成平面插画的街景突然拉开纵深，无缝循环 | 开场 hook、章节过场 | 模板是横版，竖屏要改取景；整段 10 秒全画质，上游说约 30 分钟，先用 `--preview`；要 `npm i three@0.170.0`，并把全局 playwright 链接进 `node_modules`；仿真人物和品牌都是虚构的 |
| `disney-animation-rules` | 迪士尼 12 条动画原则改写成代码规则 | 动作发僵、没重量时对照改 | 只有文档 |
| `fisheye-motion` | 手机拍屏幕的质感：鱼眼、摩尔纹、推镜到某句话并划黄 | 新闻截图、公告、聊天记录当证据 | 工程已克隆在 `~/.cache/vibe-motion/fisheye-motion`，复制出来再用；渲染加 `--gl=angle` |
| `~/.cache/vibe-motion/remotion-code-motion-explainer/assets/shot-library`（MIT） | 63 个可改的 Remotion 镜头：数字滚动、对比、时间线、证据堆叠、玻璃仪表盘 | 排分镜时先翻 `shot-library.json` | 画面偏简单，要按我们的风格重新打磨；没装成 skill |
| `~/.cache/vibe-motion/skills/` 下 `remotion-3d-ticker`、`remotion-candlestick`、`light-spotlight-render` | 3D 照片滚动墙组件、K 线图做法、聚光灯扫字 | 需要时取用 | 没装成 skill；K 线那份只有文字说明，没有现成代码 |

没装的和原因：live（要另开 Nano Banana 3 账号，照片推镜已有 photo-25d）；auto-motion、create-vibe-motion、create-vibe-motion-3d（作者自己写明可以跳过）；remotion-starter（流程和我们重复）；iphone18pro、hoverslam、threejs-boids、3D-Chladni（单个题材的素材，用到再取，3D-Chladni 的媒体不可商用）；threejs-earth（航线地球，约 60 MB，要用再克隆）；wechat-2d、ruler-progress、claude-typer、pixel2motion、brand-launch-video-star、printed-curtain、remotion-vinyl-player 等（用处窄，或会联网拉别人的工程）。

## 共同的教训（从这些库读出来的）
- **先找真实参考，再用代码还原**（codixel、diorama 都这么说）：地标、店铺别凭空画。
- **给每个元素预留整块空间并全程查碰撞**（diorama）：这是治重叠的办法，渲染后照旧逐帧抽查。
- **静止画面也要慢推镜**（claude-animated-shorts）：超过 12 帧不动就像卡住。
- 代码画的场景到不了照片级；要「真实繁华」的空镜，配合免费实拍素材用。
