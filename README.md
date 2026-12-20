# Scientific PNG to SVG

A Python toolkit and agent skill for tracing scientific illustrations from PNG into SVG paths, with tools to inspect components, align palettes and check selected SVG features for PowerPoint. The initial skill and script were created with Gemini and are preserved here for further development.

## What it does

- Inspect connected components in a transparent PNG.
- Trace a whole foreground or selected components into a group of layered, colored SVG paths.
- Remap colors by luminance against another SVG group.
- Audit for embedded images, transforms and elliptical arcs; generate an exploded view of top-level groups.
- Provide a `SKILL.md` workflow and a PowerPoint checklist for a compatible AI agent.

The conversion is an approximation, not a recovery of the original editable artwork. Fine details, text, colors and overlaps can change. Connected components are not automatically semantic objects; grouping and reconstruction can require manual work. The audit checks only selected SVG features: a pass does not guarantee PowerPoint compatibility or editability. Check the result visually and test **Convert to Shape** in your own PowerPoint version. The exploded view is a diagnostic and contains transforms.

## Requirements and installation

Python 3 and `pip` are required. The declared dependencies are NumPy, OpenCV and Pillow. From this directory:

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
```

To use as an agent skill, copy `skills/scientific-png-to-svg/` into the skill directory supported by your agent and follow that platform's installation instructions. Platform compatibility has not been independently verified.

## Quick start

Use a transparent PNG for foreground detection. A PNG without transparency is treated as entirely foreground.

```bash
python skills/scientific-png-to-svg/scripts/svg_toolkit.py inspect input.png
python skills/scientific-png-to-svg/scripts/svg_toolkit.py vectorize input.png --out output.svg
python skills/scientific-png-to-svg/scripts/svg_toolkit.py audit output.svg
```

To select connected components, pass their IDs from `inspect` with `--component-ids 1,2`; use the same `--alpha-thresh` for both commands because their defaults differ. See each command's options with `python skills/scientific-png-to-svg/scripts/svg_toolkit.py vectorize --help` (also available for `inspect`, `remap-palette`, `audit`, and `explode`). `remap-palette` overwrites its target if `--out` is omitted.

## Files

- `skills/scientific-png-to-svg/scripts/svg_toolkit.py`: command-line toolkit.
- `skills/scientific-png-to-svg/SKILL.md`: agent workflow.
- `skills/scientific-png-to-svg/references/ppt_svg_checklist.md`: review checklist.
- `requirements.txt`: Python dependencies.

## Status and licensing

Initial Gemini-generated version. The code has not yet undergone comprehensive testing, and the claims in the bundled skill should be treated as workflow guidance rather than guaranteed results. No license was included in the source archive; licensing and rights should be resolved before declaring the project open source.

---

# 中文说明

Scientific PNG to SVG 是一套 Python 工具和 AI Agent Skill，帮助将科研插画的 PNG 描摹为 SVG 路径，便于后续在矢量软件或 PowerPoint 中检查与编辑。项目初始脚本和 Skill 由 Gemini 协助生成，保留以供继续维护。

## 功能

- 检查透明 PNG 的连通区域，供选择需要处理的部分。
- 将前景或指定连通区域描摹为分层着色的 SVG 路径。
- 依据参考 SVG 的颜色亮度调整另一组图形的配色。
- 检查嵌入图像、transform 和椭圆弧等 SVG 特征，生成分组展开图以辅助检查。
- 为兼容的 AI Agent 提供 Skill 工作流程和 PowerPoint 检查清单。

**使用边界：**描摹是近似重建，无法恢复原图的原始对象；细节、文字、颜色和遮挡关系可能发生变化。连通区域不等同于语义对象，分组和被遮挡部分可能需要人工处理。审核命令仅检查部分 SVG 特征，显示通过并不保证 PowerPoint 一定能转换或编辑。请目视检查并在自己的 PowerPoint 版本中测试“转换为形状”。展开图仅供检查，其本身含有 transform。

## 安装与使用

需要 Python 3 和 pip。下载或克隆本项目后，在项目目录执行：

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
```

将需要处理的透明图片命名为 `input.png` 并放在项目目录，运行：

```bash
# 查看连通区域
python skills/scientific-png-to-svg/scripts/svg_toolkit.py inspect input.png
# 描摹为 SVG
python skills/scientific-png-to-svg/scripts/svg_toolkit.py vectorize input.png --out output.svg
# 检查部分 SVG 特征
python skills/scientific-png-to-svg/scripts/svg_toolkit.py audit output.svg
```

没有透明背景的 PNG 会被视为整张图都是前景。要仅处理选定区域，可以使用 `--component-ids 1,2`；`inspect` 和 `vectorize` 的默认透明度阈值不同，选区域时请为两条命令指定相同的 `--alpha-thresh`。更多参数可在命令后添加 `--help` 查看。`remap-palette` 不指定 `--out` 时会覆盖目标 SVG。

若作为 Agent Skill 使用，可将 `skills/scientific-png-to-svg/` 复制到相应工具的技能目录，并遵循该工具的安装说明；不同平台的兼容性尚未独立验证。

## 下载与维护

在仓库页面点击 **Code → Download ZIP** 可下载当前文件；也可使用 Git 克隆仓库，后续通过提交记录维护版本。`skills/scientific-png-to-svg/scripts/svg_toolkit.py` 是工具脚本，`SKILL.md` 是 Agent 工作流程，`references/` 中是检查清单。

## 当前状态与许可

这是 Gemini 协助生成的初始版本，尚未经全面功能测试。原始压缩包没有包含许可证，代码权利与许可条件有待确认；在添加合适许可证之前，不应将公开仓库视为已授予开源许可。
