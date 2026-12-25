<p align="center">
  <img src="frontend/brand/imaig3-icon.svg" width="84" alt="">
</p>

<h1 align="center">ImAIg3 Studio</h1>

<p align="center">
  <strong>A local AI image studio for Windows.</strong><br>
  Generate from a prompt, work on a specific part of an image, and revisit any version in your canvas.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#studio-in-motion">Watch the demo</a> ·
  <a href="docs/studio-guide.md">User guide</a> ·
  <a href="#license">License</a>
</p>

> [!IMPORTANT]
> **Responsible use.** ImAIg3 Studio is intended for ordinary, responsible use. Do not use it to create, edit, or share images intended to harm, threaten, or harass any person, community, organization, or other entity. Respect people’s beliefs, religions, and sentiments.

![ImAIg3 Studio with a black dark-mode background, a prompt, generation controls, and a finished greenhouse image](docs/readme-studio-dark.jpg)

## Studio in motion

![Animated demo showing Twin Ripple, the live preview handoff, crop and mask editing, and Mint Arcade light mode](docs/studio-workflow.gif)

The demo uses the studio’s CPU preview worker with a previously generated greenhouse image.

## What you can do

| Workflow | In the studio |
| --- | --- |
| **Generate and reimagine** | Run MOSS Image SFT, Qwen Image Edit NF4, or FLUX 3 Image Klein INT8 locally. Watch previews develop as a job runs. |
| **Edit a specific area** | Crop for context and select a shape with SAM 2.1 Tiny, a brush, a lasso, or a color wand. The compositor keeps the original dimensions and preserves unselected pixels. |
| **Explore multiple versions** | Compare with the previous image, undo or redo an edit, or branch from an earlier version. Each canvas saves its own prompts, settings, and history. |
| **Find and save your work** | Search your local library and export PNGs with prompt, seed, and settings stored in their metadata. |
| **Make the workspace yours** | Choose from five palettes with a pure black background in dark mode or a tinted background in light mode. Adjust or pause the Twin Ripple particle animation. |

<table>
  <tr>
    <td width="50%"><a href="docs/readme-crop-mask.jpg"><img src="docs/readme-crop-mask.jpg" alt="Crop and mask editor with a pink selection on the greenhouse"></a></td>
    <td width="50%"><a href="docs/readme-studio-light.jpg"><img src="docs/readme-studio-light.jpg" alt="Mint Arcade light mode with a greenhouse image loaded for editing"></a></td>
  </tr>
  <tr>
    <td align="center"><strong>Crop &amp; mask editor</strong></td>
    <td align="center"><strong>Mint Arcade · Light</strong></td>
  </tr>
</table>

## Quick start

You’ll need **Windows**, **Git**, **Python 3.10+**, and a CUDA-capable **NVIDIA GPU** for image inference.

1. Clone the repo and install the Windows runtime.

   ```powershell
   git clone https://github.com/nirajghode29/ImAIge.git
   cd ImAIge
   .\setup.ps1
   ```

2. Run `start.bat` and open [127.0.0.1:7860](http://127.0.0.1:7860).
3. Open **Models → Add local model** to point the studio at a complete local model folder. Image model weights are downloaded separately.

| Model | Use |
| --- | --- |
| [MOSS Image SFT](https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT) | Text-to-image generation |
| [Qwen Image Edit NF4](https://huggingface.co/ovedrive/qwen-image-edit-4bit) | Reference-based editing |
| [FLUX 3 Image Klein INT8](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy) | Generation and editing with a [separate runtime](docs/studio-guide.md#flux-3-laptop-setup) |
| [SAM 2.1 Tiny](https://huggingface.co/facebook/sam2.1-hiera-tiny) | Optional CPU object selection, installed by `setup.ps1` |

See the [user guide](docs/studio-guide.md) for model setup, configuration, memory management, and validation. To explore the UI without an NVIDIA GPU, see the [CPU-only preview instructions](docs/studio-guide.md#cpu-only-ui-preview).

## License

ImAIg3 Studio is available for **personal, noncommercial use by individuals** under the [ImAIg3 Studio Personal Use License](LICENSE).

**Commercial use requires prior written permission from Niraj Ghode or a paid commercial license issued by him.** [Request commercial permission or pricing](https://github.com/nirajghode29/ImAIge/issues/new?title=Commercial%20licensing%20inquiry).

Model weights, dependencies, and bundled third-party material have their own terms. The bundled FLUX prompt templates are covered by the [Comfy Org MIT notice](backend/flux-prompts-LICENSE.txt).
