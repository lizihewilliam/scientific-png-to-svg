---
name: scientific-png-to-svg
description: Convert scientific illustrations, manuscript figures, and transparent PNGs into pure-vector, semantically grouped, PowerPoint-native editable SVGs with occlusion reconstruction and cross-figure color locking. Use whenever the user asks to turn a PNG or scientific figure into an editable SVG, split an illustration into movable vector groups for PowerPoint/Illustrator, fix overlapping elements ("图压图"), align colors across companion figures, or refine a Nature-style matte scientific illustration before vectorization.
---

# Scientific PNG to Editable SVG

将科研插图、论文示意图或透明底 PNG 转换为纯矢量、按语义分组、无遮挡缺口、且在 PowerPoint（"转换为形状"）与 Illustrator 中 100% 原生可编辑的 SVG 文件。本工作流同时适用于 Gemini、Codex、Antigravity 等具备 Python 沙盒环境的端侧与云端智能体。

## When to Use

- 用户提供一张 PNG/WebP 科研插图，希望拆分为可独立移动、可单独调色的分组 SVG 素材
- 插图中存在"图压图"（前景元素压住背景元素、气泡尾巴靠近人物边缘等），需要补全被遮挡信息，避免拆组后出现缺口或残边
- 多张配套论文插图需要保持完全一致的色板与手绘笔触风格（例如 Nature 风格的哑光低饱和插图）
- 用户在 PowerPoint 中导入 SVG 并执行"转换为形状"后出现边框变形、圆弧错位或无法解组，需要修复为 PPT 原生兼容矢量

## Core Principles

1. **禁止栅格套壳**：输出 SVG 必须是 100% 纯矢量路径或几何图元，严禁在 SVG 中嵌入 `<image>` 或 Base64 PNG。
2. **先连通域隔离，再空间切分**：处理非重叠或近邻对象时，先用透明通道连通域（Connected Components）分离对象 ID，再做空间分割，防止相邻元素的细长部件（如气泡尾巴、衣角）被切入错误分组。
3. **双引擎矢量化（Dual-Engine）**：几何规则图形用纯 SVG 原语重建，有机手绘图形用 LAB 聚类 + Catmull-Rom 三次贝塞尔曲线追踪，二者按画布坐标混合组装。
4. **绝不手写简化人物**：面对带有手绘笔触、发丝、衣褶的复杂有机主体，禁止用简单几何圆/矩形替代；应保留原图或先生成同风格独立透明 PNG 再追踪。
5. **PPT 原生兼容**：禁用 SVG 椭圆弧命令 `A/a` 与嵌套 `transform="rotate/translate/scale"`，所有缩放与旋转必须预先烘焙（bake）为画布绝对坐标。
6. **跨图锁色（Palette-Lock）**：配套插图绝不依赖生成模型的原始 RGB 输出；必须从基准 SVG 提取按明度排序的 Hex 色板，对新图对应分组执行 1:1 色阶映射。

## Workflow

### Step 0: 前置图像优化（仅当原图未定稿时执行）

如果用户从概念起稿或原图存在风格/构图问题，在转 SVG 前先定稿 2K 透明底 RGBA PNG：

- 风格控制：采用期刊级哑光扁平手绘风格（matte low-saturation hand-drawn aesthetic），去掉卡通高光、厚重渐变与多余投影，减少矢量化时的噪点色块。
- 独立素材生成：若需要替换或新增复杂有机主体（如改变人物朝向或人数），以已有定稿图为强视觉参考，单独生成该主体的 2K 透明底 PNG，再进入 Step 2 追踪，确保笔触与发丝风格完全一致。
- 地图与边界严谨性：涉及地理区域时，去除无关内部国界线，完整保留关键岛屿与区域轮廓。

### Step 1: 自主语义分组与遮挡审计

在写任何转换代码前，先运行 `scripts/svg_toolkit.py inspect` 检查 PNG 的透明通道连通域，并制定分组方案。

```bash
python3 scripts/svg_toolkit.py inspect input.png
```

按以下规则评估"该合还是该拆"：

- **应合并为同一 `<g>`**：在版面微调时总是共同移动的语义整体（例如：并排的听众人物组、同一盘餐食及其配菜、带有固定内部图标的徽章、包含柱子与台阶的建筑整体）。
- **应拆分为独立 `<g>`**：用户后续可能需要单独拖拽、缩放、替换或改描边粗细的独立模块（例如：每个对话气泡、每个独立卡片、人物与背景建筑、地图与食物）。
- **遮挡（"图压图"）处理策略**：
  - 背景是几何规则结构（建筑、卡片、圆环、气泡、坐标轴）：直接用纯 SVG 几何图元完整重建背景，使其在前景移开后 100% 完整无缺口。
  - 背景是有机纹理或地图（地球、手绘底图）：在矢量化前，先用 OpenCV 图像修复（inpainting）或局部重绘补全被前景遮挡的区域，再分别追踪背景与前景。
  - 紧邻无重叠但边界框交叉（如气泡尾巴伸到人物头部上方）：严格按连通域 ID 提取各自掩码（mask），严禁按简单矩形 `x/y` 坐标一刀切。

### Step 2: 双引擎纯矢量转换

根据每个语义分组的视觉属性选择对应引擎，并在同一 `viewBox` 坐标系下组装：

- **引擎 A - 纯几何重建（适用于流程图、架构图、UI 卡片、徽章、建筑、气泡、箭头）**：
  - 使用 `<rect rx ry>`、`<circle>`、`<line>`、`<polygon>`、`<polyline>` 与标准三次贝塞尔 `<path>`（仅含 `M L C Q Z`）。
  - 旋转元素（如倾斜的法槌、斜向标签）禁止写 `transform="rotate(...)"`，使用 `svg_toolkit.py` 中的坐标烘焙函数直接输出旋转后的 `M L C Z` 绝对坐标。
- **引擎 B - 有机手绘追踪（适用于人物、食物、植物、手绘地图、复杂图标）**：
  - 调用 `scripts/svg_toolkit.py vectorize` 执行：透明前景掩码提取 -> 暗部墨线分离 -> 内部区域 LAB 空间 K-means 聚类（默认 `K=6`，人物/复杂食物可调至 `6-8`）-> 形态学闭运算平滑 -> 2x 上采样轮廓提取 -> Catmull-Rom 三次贝塞尔拟合 -> 坐标直接烘焙到目标画布位置。

```bash
python3 scripts/svg_toolkit.py vectorize isolated_subject.png \
  --group-id group_people \
  --n-colors 6 \
  --dark-lum 126 \
  --target-box 94,650,660,485 \
  --out people_group.svg
```

- **图层顺序（Z-order）**：按"从后到前"依次写入 `<g id="...">`，确保遮挡关系自然且每个分组在 PPT 解组后均为独立完整对象。

### Step 3: 跨图锁色对齐（配套图必做）

当新生成的 SVG 需要与已有基准 SVG 并排展示时，运行色板锁色工具，将基准分组的明度色阶 1:1 映射到新分组：

```bash
python3 scripts/svg_toolkit.py remap-palette \
  --ref-svg reference_figure.svg \
  --ref-group group_audience \
  --target-svg new_figure.svg \
  --target-group group_people \
  --out new_figure_aligned.svg
```

### Step 4: 自动化审计与视觉核验

交付前必须同时完成代码级审计与渲染图视觉核验：

1. 运行自动化兼容性审计：

```bash
python3 scripts/svg_toolkit.py audit output.svg
```

确认输出满足：零 `<image>` 嵌入、零 `transform` 属性、零 `A/a` 椭圆弧命令、所有顶层元素均包裹在带 `id` 的 `<g>` 分组中。

2. 生成爆炸图（Exploded View）检查遮挡与残边：

```bash
python3 scripts/svg_toolkit.py explode output.svg --out exploded_check.svg
```

3. 将最终 SVG（若为配套图，连同基准 SVG 一起）渲染到实际 PPT 浅色背景上，人工肉眼核验：
   - 拆开后的每个分组边缘是否干净、无相邻元素残边
   - 被遮挡的背景分组是否 100% 完整无空洞
   - 配套图之间的色温、明度、描边粗细是否完全一致

## Gotchas

- **气泡尾巴或细长部件混入人物分组**：切勿用 `y > threshold` 切分，必须先用 `inspect` 查看连通域 ID，按 ID 构建独立 mask。
- **PowerPoint "转换为形状"后圆角/圆弧畸变**：PPT 对 SVG `A` 命令、嵌套 `transform` 及半月形内阴影路径解析极不稳定。详见 `references/ppt_svg_checklist.md`，一律改用原生 `<circle>`、`<rect rx ry>` 与烘焙后的 `M L C Z` 路径。
- **手绘人物变成廉价矢量简笔画**：一旦发现手写代码丢失了发丝、衣褶等核心风格属性，立即停止手写，改用参考图生成独立 2K 透明 PNG 后走引擎 B 追踪。
- **配套图出现肉眼可见的色偏（如偏蓝 vs 偏灰）**：即使提示词写明色号，图像模型也会产生轻微色温漂移。务必在矢量化后执行 Step 3 的 `remap-palette` 硬锁色。
- **K-means 色块边缘锯齿或碎点**：保持 `min-area >= 20` 与 `upscale=2`，并对每个色层做轻量形态学闭运算；切勿将 `n-colors` 设得过高（超过 10 会导致 PPT 解组后碎片过多、难以编辑）。
