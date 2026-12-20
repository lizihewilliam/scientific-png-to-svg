# PowerPoint Native SVG Compatibility & Troubleshooting Checklist

PowerPoint's "Convert to Shape" (转换为形状) engine uses a strict subset of SVG 1.1. Violating these rules often looks fine in a web browser but breaks immediately inside PowerPoint.

## Safe vs. Unsafe SVG Constructs

| Feature | Unsafe in PowerPoint | Safe Replacement |
| :--- | :--- | :--- |
| Rounded boxes | Hand-coded `A` arc `<path>` | `<rect x="..." y="..." width="..." height="..." rx="..." ry="..." />` |
| Circles & badges | `<path>` with `A` arcs or crescent shadow hacks | `<circle cx="..." cy="..." r="..." />` |
| Rotated objects | `<g transform="rotate(36 500 500)">` | Pre-bake rotated coordinates into `M L C Z` via `rotated_rrect_path()` |
| Scaled traced groups | `<g transform="translate(...) scale(...)">` | Bake `scale`, `tx`, `ty` directly during path generation (`--target-box`) |
| Organic fills | Embedded `<image href="data:image/png;base64,...">` | Pure `<path fill="#HEX" fill-rule="evenodd" d="M... C... Z" />` |
| Semantic grouping | Flat ungrouped `<path>` list | One `<g id="semantic_name">` per movable module |

## Troubleshooting Playbook

1. **Adjacent element edge bleeds into another group** (e.g., speech-bubble tail sticking onto a person's head):
   - Cause: Slicing by rectangular `x/y` coordinates instead of connected components.
   - Fix: Run `svg_toolkit.py inspect`, identify exact component IDs, and pass `--component-ids` to `vectorize`.
2. **Background shows a cutout hole after moving foreground in PPT**:
   - Cause: Tracing the visible pixels of an occluded background layer.
   - Fix: Rebuild geometric backgrounds from scratch with primitives, or run OpenCV `cv2.inpaint` / isolated regeneration on organic backgrounds before tracing.
3. **Color shift between two companion figures on the same slide** (e.g., cool slate-blue vs. neutral grey):
   - Cause: Image generators subtly drift white balance across independent generations.
   - Fix: Run `svg_toolkit.py remap-palette --ref-svg <anchor.svg> --ref-group <g1> --target-svg <new.svg> --target-group <g2>` to lock hex fills 1-to-1 by luminance rank.
4. **Vectorized character looks overly simplified / clipart-like**:
   - Cause: Hand-coding organic human figures with geometric primitives.
   - Fix: Generate an isolated 2K transparent PNG strictly referencing the existing figure's brush style, then trace with `svg_toolkit.py vectorize --n-colors 6`.
5. **Dashed lines or thin outlines disappear when scaled down to journal column width**:
   - Fix: Calculate physical print width first (e.g., target 0.5 pt stroke at 2.5 cm printed width on a 2048 px canvas requires ~14.5 px stroke width).
