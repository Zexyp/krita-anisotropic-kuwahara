# Anisotropic Kuwahara

A GPU-accelerated filter plugin for **Krita 5** that applies structure-adaptive **Anisotropic Kuwahara Filtering** to create painterly, edge-preserving brush stroke effects.

All required dependencies are packaged directly with this plugin. No separate Python bullshit installation is needed.

---

## Overview & Workflow

1. Select the layer you want to stylize in Krita.
2. Open the filter from menu: **Filter → Artistic → Anisotropic Kuwahara...**.
3. Use the interactive preview canvas to inspect your image (can hold `Ctrl` to select a smaller box for faster rendering).
4. Adjust the settings in located in sidebar and click **Refresh** (or enable **Auto Refresh**).
5. Click **Add Layer** create the result as a new layer in your document, or **Cancel** to close the dialog.

---

## Interactive Canvas

The left displays an interactive preview of selected active layer.
While unrendered or awaiting an update, a checkerboard overlay indicates the preview target.

### Mouse Controls

| Action | Input |
| :--- | :--- |
| **Pan View** | `Left-Click + Drag` or `Middle-Click + Drag` |
| **Zoom In / Out** | `Mouse Wheel` |
| **Preview Region Selection** | `Ctrl + Left-Click + Drag` |
| **Clear Selection** | `Double Left-Click` or just `Ctrl + Left-Click` canvas |

### Keyboard Shortcuts

*Click the preview canvas first to give it keyboard focus.*

| Key | Action |
| :--- | :--- |
| `Arrow Keys` | Pan view |
| `+`, `=` | Zoom in |
| `-`, `_` | Zoom out |
| `0` | Match pixels (will be 1:1) |
| `F`, `Home` | Fit image |
| `.` | Fit selection |

---

## Filter Settings & Controls

### Parameters

-**Kuwahara**
    - **Radius**
      Controls the overall size of the brushstroke filter kernel. Larger values produce broader, more abstract paint strokes; smaller values preserve finer detail.
    - **Alpha**
      Controls the eccentricity (elongation) of the filter ellipse along image edges. Lower values stretch strokes more aggressively along contours; `1.00` provides balanced directional smoothing.
    - **Hardness**
      Controls the sharpness (*q*) of sector weighting. Higher values produce crisper, harder-edged color regions between brushstrokes; lower values blend neighboring sectors more softly.

### Diagnostics

- **Pass** - Inspect intermediate stages of the GPU shader pipeline:
    - **Output** - The final painterly Anisotropic Kuwahara result.
    - **Structure** - Raw local structure gradients computed via sobel operators.
    - **Blur** - Gaussian-smoothed structure used to stabilize edge directions.
    - **Orientation** - Local tangent vectors, flow angle (φ), and edge anisotropy (*A*).

### Actions

- **Defaults** - Resets to their default values.
- **Realtime** - When checked, sliders continuously updates while dragging instead of once you release them.
- **Refresh** - Manually renders the preview.
- **Auto Refresh** - Automatically re-renders the preview whenever a setting or selection changes.
- **Add Layer** - Applies the on a new layer.
- **Cancel** - Discards and closes the dialog.
