# ComfyUI-Workflow-Stamp

Stamps every ComfyUI output with the workflow name, project and time, and saves a matching `.workflow.json`.

<!-- Screenshot: add docs/preview.png and the line ![Workflow Stamp node with its live preview](docs/preview.png) -->

## Overview

**Workflow Stamp (Filename + JSON)** is a single node that builds the `filename_prefix` for your Save nodes. Instead
of typing a prefix by hand, or ending up with hundreds of `ComfyUI_00042_.png` files, every output is named after the
workflow that produced it, the optional project and the exact time of the run:

| Before | After |
|---|---|
| `ComfyUI_00042_.png` | `MyShow_comp_20261209_163822_00001_.png` |
| — | `MyShow_comp_20261209_163822.workflow.json` (drag into ComfyUI to reopen the workflow) |

Here `comp` is the saved workflow `comp.json`, `MyShow` is the project and `20261209_163822` the time of the run.
The `_00001_` counter is added by the Save node as usual.

Each output can be traced back to the workflow that produced it. Next to the output, Workflow Stamp can also save the
complete, editable workflow, which you can reopen to reproduce the generation. This works for video and EXR outputs
too, which do not carry the workflow inside the file the way PNG does.

Version 1.0.0. No dependencies beyond ComfyUI.

## Features

- **Automatic workflow-based filenames:** the name of the open, saved workflow becomes part of every filename.
- **Optional project detection:** when ComfyUI's output folder is named `06_Generations`, its parent folder is used
  as the project name. With any other output folder the project part is simply left out. Nothing else is required.
- **Manual filename override:** type a name (for example a shot name) to use instead of the workflow name.
- **Automatic timestamps:** every run gets its own `YYYYMMDD_HHMMSS` time stamp.
- **Automatic subfolder creation:** an optional subfolder inside the output folder is created when the workflow runs
  and the workflow JSON is written (see [CoCo Saver](#coco-saver-exr-sequences-cocotools_io) for Save nodes that do
  not create folders themselves).
- **Live filename and output path preview:** a box inside the node shows the folder, prefix and JSON path the next run
  will use, without running anything or creating files.
- **Optional editable workflow JSON export:** saves the complete workflow as `<prefix>.workflow.json` next to the
  output, with a small block of run information.
- **Filename collision protection:** existing files are never overwritten. If the name is already taken, `_02`, `_03`,
  … is added.

## Installation

### Manual installation

1. Download the repository ZIP (**Code → Download ZIP** on GitHub).
2. Extract it into `ComfyUI/custom_nodes/`.
3. Ensure the folder is named `ComfyUI-Workflow-Stamp` (GitHub ZIPs extract as `ComfyUI-Workflow-Stamp-main`; rename
   it).
4. Restart ComfyUI.
5. Search for **"Workflow Stamp (Filename + JSON)"** (category **utils/filename**).

### Git installation

From the ComfyUI directory:

```bash
cd custom_nodes
git clone https://github.com/gnmeles/ComfyUI-Workflow-Stamp.git
```

Restart ComfyUI.

No additional Python dependencies required. The node is fully self-contained: it uses only the Python standard
library and modules that ship with ComfyUI.

### Removal

Stop ComfyUI and delete the `ComfyUI-Workflow-Stamp` folder. Nothing else is changed. Workflows that use the node
show it as missing; saved images, videos and `.workflow.json` files are unaffected.

## Quick Start

1. **Save your workflow** (for example as `comp.json`). The saved name is what appears in the filenames; an unsaved
   workflow is named `Unsaved`.
2. **Add the node:** double-click the canvas, search for **Workflow Stamp**, and add
   **Workflow Stamp (Filename + JSON)**.
3. **Give the Save node a `filename_prefix` input.** In current ComfyUI frontends, widgets accept links directly, so
   you can drop the connection onto the `filename_prefix` widget. In older frontends, right-click the Save node and
   choose **Convert Widget to Input → Convert filename_prefix to input**.
4. **Connect** the Workflow Stamp `filename_prefix` output to the Save node's `filename_prefix` input. One Workflow Stamp
   node can feed several Save nodes.
5. **Check the preview** inside the node. It shows the folder, prefix and JSON path that the next run will use.
6. **Run the workflow.** Outputs are written as `<prefix>_00001_.png` (or `.mp4`, `.exr`, …), plus
   `<prefix>.workflow.json` when JSON export is on.

A ready-made example is in `example_workflows/workflow_stamp_basic.json` (Load Image → Workflow Stamp → Save Image;
no models needed, it uses ComfyUI's `example.png`).

## Node Parameters

| Parameter | Type | Default | Behaviour |
|---|---|---|---|
| `name_override` | text | empty | A name used instead of the workflow name, for example a shot name. Empty uses the workflow name. It goes through the same safe-character rules as workflow names. |
| `include_project` | on/off | on | Starts the name with the project when one is detected (see [Optional project name](#optional-project-name)). Has no effect when no project is detected. |
| `subfolder` | text | empty | A relative folder inside ComfyUI's output folder, such as `renders/v2`. Workflow Stamp creates it when it writes the `.workflow.json`; with `export_workflow_json` off, the Save node must create it (core Save nodes do, CoCo Saver does not). `..`, absolute paths, drive letters, UNC paths and links that lead outside the output folder are refused with an error. |
| `export_workflow_json` | on/off | on | Also saves the complete editable workflow as `<prefix>.workflow.json` next to the output. Runs queued through the API without workflow data skip the file and log a warning. |
| `workflow_path` | text | empty | Filled in automatically by the browser when you queue; leave it empty. A relative workflow name typed here is used only when the browser sends none. |

**Output:** `filename_prefix` (text) has the form `[subfolder/][Project_]Workflow_YYYYMMDD_HHMMSS[_NN]`.

The node runs again on every queue, even when nothing has changed, so every run gets a new time and is never
served a cached prefix.

### Naming rules

- **Workflow name:** the name of the open, saved workflow. Unsaved workflows give `Unsaved`; runs queued through the
  API without workflow data give `API`.
- **Safe characters:** filenames use only `A–Z a–z 0–9 . _ -`, so they work in every tool (compositing, encoders,
  render farms). Spaces and other characters become `_`. Names written only in other scripts (for example Greek
  `Σκηνή`) become `Workflow`. Mixed names keep their Latin letters and digits (`Σκηνή_01` → `01`). Use
  `name_override` to choose a name yourself. Each name part is limited to 80 characters.
- **Never overwrites:** if any file in the target folder already starts with the name, `_02`, `_03`, … is added
  (two runs in the same second get `…_163822` and `…_163822_02`). The `.workflow.json` is created only if it does not
  exist, and the Save node's own counter is a second guard.
- **Windows path length:** the full path is kept under 260 characters by shortening the workflow part; the time is
  never shortened. If the output folder itself is too long, the node stops with a clear message.

### Optional project name

If ComfyUI's output folder is named `06_Generations`, its parent folder is used as the project:
`<shows>/MyShow/06_Generations` → project `MyShow`. Start ComfyUI with
`--output-directory <shows>/MyShow/06_Generations` (or any launcher that sets it) to use this.
With any other output folder there is no project and the name simply starts with the workflow name.

### The .workflow.json file

It contains the same workflow ComfyUI embeds in PNG files, so it reopens by drag and drop, plus a small
`extra.workflow_stamp` block: tool version, project, workflow path, whether the workflow was unsaved or had unsaved
changes, the time, the prefix and the node ID.

### Live preview

A read-only box inside the node shows what the next run will produce, without running anything and without creating
files or folders:

```
Project:  MyShow
Workflow: comp   (saved)
Folder:   <shows>\MyShow\06_Generations\renders
Prefix:   renders/MyShow_comp_20261209_163822
          ESTIMATE at preview time 16:38:22
JSON:     <shows>\MyShow\06_Generations\renders\MyShow_comp_20261209_163822.workflow.json   (estimate)
Final:    fixed when the workflow runs (actual time, _02.. if taken);
          the Save node then adds its counter, e.g. _00001_.png
```

When no project is detected, the box says so and shows how to add one. It refreshes when you switch workflows or
change a setting, and every 30 s to update the time. Long paths scroll sideways instead of wrapping. The preview is
never saved in the workflow and never sent with a run. It is served by a read-only endpoint,
`GET /workflow_stamp/preview`, which only reports names inside ComfyUI's output folder.

## Compatibility

Works with every node that takes a `filename_prefix` and uses ComfyUI's standard output naming:

| Save node | Result |
|---|---|
| Save Image (core) | `<prefix>_00001_.png` |
| Save Video / Save WEBM (core) | `<prefix>_00001_.mp4` / `.webm` |
| VHS Video Combine (VideoHelperSuite) | `<prefix>_00001.mp4` (+ `-audio` file when audio is connected) |
| Save EXR (HQ-Image-Save) | one file per frame: `<prefix>_00001_.exr`, `<prefix>_00002_.exr`, … |
| CoCo Saver (cocotools_io), sequence mode | `<prefix>_0001.exr`, `<prefix>_0002.exr`, … (see below) |

Not compatible: **Save EXR Frames** (HQ-Image-Save) takes an absolute file path with a frame pattern (`%04d`) instead
of a prefix.

### CoCo Saver: EXR sequences (cocotools_io)

The `filename_prefix` output connects directly to CoCo Saver's `filename` input; no extra nodes are needed. Verified
in a live run with cocotools_io 0.4.2 (5-frame sequence, 256×144).

Recommended settings:

| Node | Setting | Value |
|---|---|---|
| Workflow Stamp | `subfolder` | as needed (for example `renders/v2`) |
| Workflow Stamp | `export_workflow_json` | **on** when `subfolder` is set (see below) |
| CoCo Saver | `filename` | connected to Workflow Stamp `filename_prefix` |
| CoCo Saver | `file_path` | **empty** |
| CoCo Saver | `save_mode` | `sequence` |
| CoCo Saver | `use_versioning` | off |
| CoCo Saver | `file_type` | `exr` |

Save the workflow before queuing, otherwise the name is `Unsaved`.

What the live run produced:

- **Frame numbering:** four-digit, starting at 1: `<prefix>_0001.exr` … `<prefix>_0005.exr`, contiguous. The sequence
  pattern is `<prefix>_####.exr`. In CoCo's `single` mode a batch is numbered `_0`, `_1`, … without padding, so use
  `sequence` mode for frame sequences.
- **Workflow JSON placement:** `<prefix>.workflow.json` is written in the same folder as the frames.
- **Missing subfolder:** with `subfolder` set and `export_workflow_json` **off**, the run fails with
  `Saver error: Failed to write EXR` (the underlying error is *No such file or directory*) and no frames are written.
  CoCo Saver creates folders only for its own `file_path`, and Workflow Stamp creates the subfolder only when it writes
  the workflow JSON. Keep JSON export on, or create the subfolder beforehand.
- **`file_path` set:** CoCo writes the frames under `<output>/<file_path>/`, while Workflow Stamp writes the workflow
  JSON (and checks for existing names) in ComfyUI's output folder or its own `subfolder`. The frames and the JSON then
  end up in different folders. Use Workflow Stamp's `subfolder` instead of CoCo's `file_path`.

**Filename compatibility is not image-data compatibility.** Workflow Stamp only supplies the name; the pixel data
is written by CoCo Saver. Workflow Stamp makes no claim about colour or dynamic range, and does not provide HDR
support. In cocotools_io 0.4.2, CoCo Saver clamps image values to the 0–1 range before writing, so values above 1.0
(HDR or scene-linear highlights) are not preserved, and no colour-space metadata is written to the EXR. Check
your Save node if your pipeline needs values outside 0–1.

Not yet verified with CoCo Saver:

- **Same-second filename collisions:** the `_02` suffix for two runs started in the same second is verified with
  core Save nodes, but not yet with CoCo Saver.
- **Nuke sequence loading:** the `<prefix>_####.exr` frames have not yet been loaded as a sequence in Nuke.
- **EXR bit depth and compression:** the verified run wrote 16-bit half float with zips compression, which are
  CoCo's defaults. Whether a different bit depth or compression chosen on the node is kept when the workflow is saved
  and reopened has not been verified.

Tested with ComfyUI 0.47.0 and ComfyUI frontend 1.60.3 on Windows 11 (portable build, Python 3.13).
The offline tests run on Python 3.10 and 3.12 on Linux and Windows.

Saved workflows: the node's internal ID is `AIVFX_AutoFilename` (kept from earlier versions), so workflows saved with
earlier versions keep loading.

## Limitations

- The `.workflow.json` is written when the Workflow Stamp node runs, before the Save node. If the Save node then fails,
  the `.workflow.json` remains without matching media.
- With `export_workflow_json` off, Workflow Stamp does not create the `subfolder`. Save nodes that do not create
  folders themselves (for example CoCo Saver) then fail.
- The workflow name comes from the ComfyUI frontend. If a future frontend changes how it reports the open workflow,
  runs are named `Unsaved` until the node is updated.
- After installing or updating, restart ComfyUI once; until then the preview says it is not available yet.

## Tests

Offline, standard library only, no ComfyUI or GPU needed (a stand-in replaces ComfyUI's `folder_paths`).
From the repository root: `python -m unittest discover -s tests -v`.

## Licence

MIT — see `LICENSE`.
