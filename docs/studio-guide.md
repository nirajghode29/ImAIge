# ImAIg3 Studio User Guide

A local image studio for **MOSS Image SFT** generation, **Qwen Image Edit NF4** editing, and **FLUX 3 Image Klein INT8** generation and editing. The interface pairs a prompt composer with an animated canvas, live image previews, independent session tabs, image history, and a searchable local library.

The main workspace fits the desktop window, with a compact multicolor **A space for your imagination** heading. Fine-tune opens in a dialog so settings do not push the create/edit actions below the window. Narrow windows use a **Controls / Canvas** switch. **Appearance** in the top bar offers Original Plum, Mint Arcade, Lavender Day, Peach Garden, and Blue Hour as accent palettes in Dark mode and color schemes in Light mode. Dark mode uses a pure black page background with neutral panels. UI and particle preferences save in this browser and synchronize between its open app tabs. The image canvas remains black in every mode.

## Start on Windows

1. Open PowerShell in this folder and run `./setup.ps1` once. Python 3.10+ and an NVIDIA GPU are required. Setup creates an isolated `.venv` and installs PyTorch with CUDA 12.8, including RTX 50-series support.
2. Double-click **start.bat**. The app opens at **http://127.0.0.1:7860**.

If PowerShell prevents a local script from running, use `powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1` for that invocation. No persistent execution-policy change is needed.

Default model directories:

| Task | Local folder | Model |
| --- | --- | --- |
| Generate | `D:\development\Models\Moss Image` | [OpenMOSS-Team/MOSS-Image-SFT](https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT) |
| Edit | `D:\development\Models\Qwen Image Edit 4bit` | [ovedrive/qwen-image-edit-4bit](https://huggingface.co/ovedrive/qwen-image-edit-4bit) |
| Generate + edit | `D:\development\Models\Flux 3` | [BFL FLUX 3 Image Klein · distilled INT8](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy) |
| Select objects | `app_data\models\sam2.1-hiera-tiny` | [facebook/sam2.1-hiera-tiny](https://huggingface.co/facebook/sam2.1-hiera-tiny) |

Keep the complete Hugging Face folder structure, including tokenizer, processor, scheduler, configuration, weight indexes, and all referenced weight shards. MOSS also needs its bundled `pipeline_moss_image.py`. The app loads that code directly from the supplied folder. It does not modify either image-model directory or download their weights automatically. The **Models** panel lists missing files. Refresh its download status after a download finishes; restarting the app is unnecessary. Setup downloads the smaller Apache-2.0 SAM 2.1 Tiny object selector once. To install it separately, run `.\.venv\Scripts\python.exe scripts/download_selector.py`. Manual selection tools work without it.

### FLUX 3 laptop setup

Run `./scripts/setup_flux.ps1` once. It pins the official ComfyUI inference implementation, creates `app_data/runtimes/flux-env`, and installs CUDA 13 PyTorch there for the optimized INT8 kernels. The main studio environment remains on its existing CUDA build. The FLUX runtime imports the inference code directly; it starts no ComfyUI server, custom nodes, or external image service.

After accepting the model repository conditions and signing into Hugging Face, download only the four laptop components:

```powershell
.\.venv\Scripts\python.exe scripts/download_flux.py --destination 'D:\development\Models\Flux 3' --http-ranges
```

The laptop bundle is about 17.7 GB on disk: the distilled INT8 transformer (5.8 GB), INT8 Qwen3-VL text encoder (4.9 GB), W4A8 prompt expansion model (6.7 GB, as selected by BFL's official workflows), and Flux 2 VAE (0.3 GB). It excludes BF16, base, FP8, and NVFP4 alternatives. An existing bundle with the larger INT8 prompt expansion model is also supported. Resumable HTTP ranges have bounded memory use and verify the official SHA256 checksum before a file becomes ready. Download metadata records the exact repository revision. Runtime wheels need additional disk space. The default Hugging Face downloader is available by omitting `--http-ranges`.

**Models → Add local model** opens the model profile form. Browse drives and folders inside the app, or paste the full folder path, select the supported family, and enter a display name. Files are used directly from that folder. Existing entries have **Change folder / name**. Profiles survive restarts. This supports the three implemented model families and their documented formats; unrelated checkpoints are not interchangeable.

Click the model card above the prompt to choose the engine for the active Create or Edit canvas. FLUX appears in both lists. Model choices persist separately for each mode in each tab. The model name and badge appear above the prompt and beside the canvas; completed images retain the model that actually made them, including in the library and PNG/JSON metadata. Changing a profile later does not alter jobs already in the queue.

## Create, edit, and save

- Write a prompt on the left, choose a canvas ratio and resolution, then select **Create image** or press **Ctrl+Enter**. Fine-tune steps, guidance, seed, exclusions, and previews in the expandable controls.
- The right canvas displays real decoded intermediate latents after the first step and every five steps. Loading and encoding show an animation with truthful status text; no preview is fabricated. Preview decoding adds overhead. Disable **Live image previews** for faster inference.
- FLUX uses lightweight RGB projections of its actual intermediate latents for previews, then its VAE for the final image. The distilled default is 16 Euler/simple steps with fixed CFG 1. Its prompt expansion model rewrites the request and reference into a scene caption before generation. Negative prompts and adjustable CFG are hidden for FLUX. Start at 512 or 768 px on the 16 GB laptop GPU. Crop/mask editing also works with FLUX and preserves unselected original pixels through the same compositor.
- **Twin Ripple** adds two flowing multicolor pixel waves around the empty-canvas illustration and a dense field of fine grains during loading. The selected defaults are the maximum settings from the approved preview: **1.6 px** size, **100%** density, and **1.4×** wave speed. Appearance keeps these three controls adjustable. Grains stay under two CSS pixels throughout assembly; they never grow into large mosaic tiles. The first real preview supplies the image colors and is released to the normal image element after a short transition. Later previews remain unobscured. With previews disabled, the handoff uses the final image. Pause stops only the animation, reduced-motion preferences use a static field, and background/hidden canvases stop rendering. Cancelling or switching canvases clears pending image loads.
- Select **Edit this image** on a finished image, enter an instruction, and run **Reimagine image** in the same tab. Each completed edit automatically becomes the input for the next instruction. **Continue editing** clears the instruction box and focuses it for another change; you can also replace the instruction directly. Upload or drag in a PNG, JPG, or WebP to start from an existing photograph.
- **Image versions** shows saved versions, including uploaded originals. Choose a thumbnail or **Undo** to restore that exact version as both the displayed image and the next editing source. **Redo** restores the forward path; Ctrl+Z and Ctrl+Shift+Z also work when focus is outside a text field. A new edit after Undo branches from the restored image and keeps alternate versions available. **Discard change** restores the parent and removes that change and its descendants from this canvas's working history; local PNGs and Library copies remain available to reopen. Selection, undo/redo, and discarded branches survive reloads. Compare shows the immediate previous version. Crop/mask selections are cleared when the source version changes so an old mask cannot silently target a new image.
- Reference uploads support up to **256 MB / 100 megapixels**, including 7418 × 5564 photos. The full-resolution original is saved byte-for-byte. A separate working reference (up to roughly one megapixel, maximum 1536 px on its longest edge) is prepared for the editor. The source card displays original, working, and output sizes; **Save original** downloads the full-size file. The nearest canvas ratio is selected automatically after upload. Whole-image edits use the selected 512 / 768 / 1024 px output resolution. Crop/mask edits retain the original image size as described below.
- **Crop & shape editing:** In Edit image mode, choose a reference, then **Select crop & paint mask**. Drag a rectangle around the target with some context. Drag any of its eight handles to resize it, drag inside to move it, or choose **Draw new crop**. Original-image pixel coordinates remain editable in the same window. **Select within crop** loads that area from the native original; **Select on whole image** starts directly on the full picture. The rectangle supplies model context; the pink selection can follow any shape.
- **Smart object selection:** Choose **Smart object** and click inside hair, clothing, or another object. Add **Include** clicks for missing pieces; use **Exclude**, Shift-click, or right-click to remove a face, background, or other unwanted area. Compare the three alternative masks when available. Object boundaries are approximate, especially fine hair and overlapping parts; combine clicks with manual tools to correct the result. Automatic selection waits until generation/editing has finished.
- **Manual refinement:** Paint with **Brush**, remove pixels with **Erase**, trace a **Freehand lasso**, or click vertices with **Polygon**. Finish a polygon with Enter, a double-click, the first vertex, or **Finish polygon**. Lasso, polygon, color wand, and smart selection support **Replace / Add / Subtract**. **Color wand** selects connected similar colors with adjustable tolerance. Undo/redo, grow/shrink edge, brush size, and inward edge softness help with cleanup. Use **Fit crop to selection** to frame the shape with context automatically. Wheel or +/− zooms, and Space + drag or **Pan** moves the view. Apply the selection, describe the change, then run **Reimagine image**. **Use whole image instead** removes the region selection.
- Local edits use the selected resolution for the model's crop, then resize and blend that patch back into the full-resolution original. The saved PNG retains the original image dimensions, and unpainted pixels remain unchanged in the decoded RGB/RGBA image. Edge feathering stays inside the mask. Qwen receives the cropped reference and text instruction; the mask constrains final compositing, rather than acting as a native inpainting input. Large crops may lose detail inside the edited area; choosing a small crop preserves more useful detail. Crops must be at least 16 pixels per side and between 1:4 and 4:1 in aspect ratio.
- Crop/mask selections persist per tab. Applying a selection saves its workspace link before the editor closes, so an immediate reload restores it. Reopening **Adjust crop & mask** restores the saved selection. Returning to **Crop context** and changing its bounds preserves the overlapping part of the mask when you return to **Select shape**. Live previews show the edited area in context, while full-resolution PNG downloads use the original-sized result.
- **New canvas** creates an independent session. Double-click a tab name to rename it. Tabs, prompts, reference images, settings, and selected results persist across restarts. Images remain in the library after a tab is closed. Active jobs must be cancelled before their tab can close.
- Every finished image is automatically saved under `outputs/YYYY-MM-DD/` as a PNG. Its prompt, seed, and settings are embedded in the PNG and stored in a companion JSON file. **Save as…** opens the browser's native save picker where supported; other browsers download a copy. **Files** opens the automatic output folder.

## Memory and scheduling

All tabs and browser clients use a single FIFO queue. Each image job runs in a fresh child process. The supervisor waits for process exit before starting another job, releasing the full CUDA context and all model allocations. Cancellation terminates and reaps the full owned process tree, including Windows virtualenv launchers. A cross-process file lock additionally prevents separate instances of this app from running inference together. Image workers unload after each job; repeated jobs incur model-loading time.

SAM runs locally on the CPU in a separate process and caches the current crop's embeddings for subsequent include/exclude clicks. It unloads after 25 seconds without selection requests, when the selection window closes, and before either image model loads. Object selection and image inference share the same scheduling lock, so their models never load simultaneously.

On a 16 GB GPU / 32 GB RAM machine, MOSS's full 9B text encoder is too large to keep alongside its image transformer. The app quantizes **only the MOSS prompt encoder** to NF4 at load time, computes positive and negative embeddings, releases that encoder, then loads the original BF16 image transformer with CPU offloading and the FP32 VAE. Quantizing the prompt encoder can change results compared with full-precision reference inference. Checkpoints on disk are untouched.

Qwen uses the quantization settings already stored in its NF4 checkpoint and `enable_model_cpu_offload()`, following the quantized model card. Available VRAM, system memory, other applications, and resolution affect whether a job fits. Start at 512 or 768 px. A memory error is shown in the app and the worker is unloaded so the next job can run.

FLUX runs in its own isolated worker in the **same FIFO queue and GPU lock**. It releases the prompt expansion model before loading the text encoder, releases the text encoder before loading the image transformer, and unloads the transformer before final VAE decoding. ComfyUI manages low-VRAM offloading within those stages. Every FLUX process is reaped before MOSS, Qwen, SAM, or another FLUX job starts. Cancellation terminates the owned process tree.

Model inference runs offline using local files. The server binds only to localhost; it has no external image API, analytics, CDN fonts, or hosting dependency.

## Configuration

Set environment variables before starting the app to override paths:

```powershell
$env:IMAIGE_MOSS_PATH = 'D:\development\Models\Moss Image'
$env:IMAIGE_QWEN_PATH = 'D:\development\Models\Qwen Image Edit 4bit'
$env:IMAIGE_FLUX_PATH = 'D:\development\Models\Flux 3'
$env:IMAIGE_SELECTOR_PATH = 'D:\development\ImAIge\app_data\models\sam2.1-hiera-tiny'
$env:IMAIGE_OUTPUT_DIR = 'D:\My Art'
.\.venv\Scripts\python.exe run.py
```

Optional `IMAIGE_DATA_DIR` changes the SQLite workspace, reference uploads, previews, cache, and worker-log directory (default `app_data`). Keep this directory to retain the library index and sessions. Keep outputs to retain the actual images. `app_data/worker.log` contains image-inference diagnostics; `app_data/selector.log` contains object-selector diagnostics. Change the port with `run.py --port 7861`; `--no-browser` suppresses automatic browser opening.

## Development and validation

The frontend uses plain ES modules and CSS; no Node build or network assets are needed. FastAPI serves the UI and API, SQLite persists metadata, and Server-Sent Events stream job status and image-preview names. PyTorch and model libraries load only in isolated workers. `requirements-lock.txt` records the installed, tested Windows environment; setup uses it as version constraints.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests -q --basetemp=app_data/test-run
node --check frontend/app.js
node --check frontend/region-editor.js
node --test tests/selection-geometry.test.mjs
node --test tests/soft-gather.test.mjs
```

Integration tests use a small isolated test worker, not downloaded model weights. They cover queue serialization, generation-to-edit lineage, actual saved PNG downloads, SSE completion, active/queued cancellation, error recovery, uploads, workspace persistence, validation, origin restrictions, missing shards, and duplicate jobs. Real model inference must be validated separately with the installed CUDA runtime and complete checkpoints.

### Verified on this machine · 3 November 2026

- Eighteen Python integration tests and four JavaScript geometry tests passed with the installed environment. JavaScript syntax, Python compilation, and package dependency checks passed.
- NVIDIA RTX 5080 Laptop GPU, 16 GB VRAM; PyTorch 2.11.0 + CUDA 12.8; Diffusers 0.38.0; Transformers 5.22.1; BitsAndBytes 0.50.2.
- MOSS produced a 512 × 512 greenhouse image at 10 steps in 69 seconds, including loading. Qwen edited that exact image at 10 steps in 156 seconds, including loading. Both jobs delivered live decoded previews, automatic PNG/JSON saves, and image history.
- A second canvas was queued and cancelled while Qwen was rendering; it did not start another model. GPU memory returned to idle after inference.
- Browser checks covered session tabs, prompt restoration after reload, model readiness, advanced controls, the create-to-edit handoff, and local image history. The native Save As picker remains a user-operated action; the PNG download endpoint is covered by integration tests.
- Large-upload regression checks verify that a real 7418 × 5564 JPEG is accepted, downloaded without byte changes, and passed to the editing queue as a bounded working reference. Additional checks cover EXIF rotation and cleanup after byte/pixel limit failures.
- Crop/mask integration checks verify native crop extraction, full-size output, exact unchanged pixels outside the mask (including unpainted holes), inward feathering, preview sizes, alpha preservation, EXIF orientation, immutable selections, source validation, and invalid-mask cleanup.
- A real Qwen crop/mask run on a 7418 × 5564 sample used a 2600 × 2600 native crop and a 512 × 512 model output, then saved a 7418 × 5564 PNG in 149 seconds. Pixel comparisons confirmed no changes outside the crop or in unpainted areas. Browser checks verified drag selection, numeric bounds, crop zoom, paint/erase, undo, keyboard painting, apply, and reopening a saved mask. The **Local edit demo** canvas contains the result.
- SAM 2.1 Tiny ran on the CPU against the supplied hair-selection example with include/exclude clicks. Browser checks covered crop-handle resizing, moving the crop without changing its pixel dimensions, automatic masks, polygon add/subtract, color wand, undo/redo, grow/shrink, zoom preservation across tool changes, automatic framing, and saved selection restoration after an immediate reload. A composite using the real hair mask preserved every unselected pixel and excluded the face. Automated checks cover selection coordinates and crop extraction, rejection during image inference, release before image inference, and Windows child-process cancellation. Geometry tests cover hit targets, bounds, native crop-size preservation, and automatic framing.
- Six Soft Gather lifecycle checks passed: releasing the first preview, keeping later previews unobscured, ignoring a late image after switching tabs, reduced motion, pause behavior, and retry after an image-load failure. Create and crop/mask Edit views fit without page scrolling at 1890 × 889, 1366 × 768, 1280 × 720, 1024 × 640, and 900 × 600. Fine-tune and the crop editor remain accessible in their dialogs.

### CPU-only UI preview

Install the web dependencies in a virtual environment, then run the preview server.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-web.txt
.\.venv\Scripts\python.exe scripts/preview_studio.py
```

Open [127.0.0.1:7861](http://127.0.0.1:7861). The preview uses a simulated worker and stores its session under `app_data/layout-preview`. A fresh checkout shows a placeholder in place of the sample image. Starting a preview job requires the studio runtime and model files to pass the standard readiness checks.

### Appearance and Twin Ripple verified · 4 November 2026

- Seventeen JavaScript checks passed across saved appearance preferences, particle lifecycle, preview handoff, fixed grain size, reduced motion, and selection geometry. A CPU-only browser smoke job confirmed the particles clear while the first live image preview is still rendering.
- All five palettes in Dark and Light modes retain a pure-black image canvas. Reloading restores the chosen palette, mode, and particle controls. Create and crop/mask Edit controls fit without page scrolling at 1280 × 720, 1024 × 640, 900 × 600, and 390 × 720; narrow screens use the Controls / Canvas switch. Appearance, model chooser, advanced settings, and crop/mask styling were checked in Light mode.
- UI screenshots: [Twin Ripple](twin-ripple-dark.jpg), [Mint Arcade Light](mint-arcade-light.jpg), and [Appearance controls](appearance-controls.jpg). These UI checks do not rerun GPU inference.

### Continued photo editing verified · 4 November 2026

- Twenty-four JavaScript checks and eleven studio API checks passed. They cover successive edits in one canvas, exact parent/source IDs, reverting and branching, discarded version recovery, uploaded originals, saved undo/redo, source migration, and incompatible mask cleanup, alongside the existing animation and geometry checks.
- An isolated CPU-only browser flow created V1, edited V1 to V2, edited V2 to V3, undid twice, reloaded, and redid twice. Discard restored V2 and retained V3 in Library. A new branch used V2 as its exact source and became the active V3 after reopening the app. Version controls fit at 1280 × 720, 900 × 600, and 390 × 720, with Dark/Light styling. No GPU inference was rerun for this history change.

### FLUX verified on this machine · 4 November 2026

- The four selected model files (17.75 GB decimal) passed their official SHA256 checksums, revision `9d36114cf7a2e03a45c28f5cc4987d20ebfdb6c1`. No BF16, base, or alternative image-model checkpoints were downloaded.
- The separate CUDA 13 environment passed dependency checks and executed both INT8 ConvRot and W4A8 matrix kernels on the RTX 5080 Laptop GPU. MOSS/Qwen remain on their existing CUDA 12.8 environment.
- Real 512 × 512, 16-step FLUX generation made a red teapot in 38.8 seconds, including model loading and prompt expansion. Editing that image to cobalt blue took 44.2 seconds. Both emitted real intermediate previews, saved PNG/JSON metadata, and preserved the source-image link. Models unloaded between jobs. These are measurements for these two prompts and settings, not speed guarantees at other resolutions.
- Model library checks cover supported Create/Edit modes, visible names and badges, per-mode canvas choices, local folders and custom names, immutable queued model paths, partial/corrupt files, missing runtimes, and stale workspace saves. Browser checks include drive/folder browsing, saved profile selection after an immediate reload, fixed FLUX guidance settings, and crop/mask controls at 1280 × 720, 1024 × 640, 900 × 600, and 390 × 720.
- Final checks passed: 25 Python integration checks, 10 JavaScript geometry/animation checks, JavaScript syntax, and dependency checks in both environments.
- Re-run real generation/edit validation with `.\.venv\Scripts\python.exe scripts/validate_flux.py`. It uses a separate workspace under `app_data/flux-validation`; existing user canvases are untouched. Display those actual results with `scripts/preview_studio.py --port 7862 --flux-validation`. This mode uses the real worker.
