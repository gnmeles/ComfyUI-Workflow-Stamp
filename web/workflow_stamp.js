// Workflow Stamp (Filename + JSON) - frontend part.
// 1. Queue: wraps app.graphToPrompt and writes JSON {path, filename, temporary, modified} of the open workflow into
//    the workflow_path input of every Workflow Stamp node in the API prompt only (the graph itself is unchanged).
// 2. Preview: a read-only text box in the node, refreshed from GET /workflow_stamp/preview when the open workflow
//    or the node settings change (checked every 1.5 s) and every 30 s for the time. Never saved with the workflow,
//    never sent with a run, never creates files. Failures are shown in the box and never block queueing.
// The extension ID and node type below are kept from earlier versions so that saved workflows keep loading.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const TYPE = "AIVFX_AutoFilename";
const PREVIEW = "workflow_stamp_preview";
const ROUTE = "/workflow_stamp/preview";
const LOG = "[Workflow Stamp]";
const CHECK_MS = 1500;
const REFRESH_MS = 30000;
const SETTINGS = ["name_override", "include_project", "subfolder", "export_workflow_json"];

function activeWorkflowInfo() {
  try {
    const w = app.extensionManager?.workflow?.activeWorkflow;
    if (!w) return null;
    return { path: w.path ?? "", filename: w.filename ?? "", temporary: !!w.isTemporary, modified: !!w.isModified };
  } catch (e) {
    console.warn(LOG, "active workflow not available", e);
    return null;
  }
}

function widgetValue(node, name) {
  return node.widgets?.find((w) => w.name === name)?.value;
}

function formatPreview(r, info) {
  if (!r.ok) return `Problem:  ${r.error}`;
  const time = `${r.timestamp.slice(9, 11)}:${r.timestamp.slice(11, 13)}:${r.timestamp.slice(13, 15)}`;
  const state = r.workflow_kind === "saved" ? `saved${info?.modified ? ", unsaved changes" : ""}` : r.workflow_kind;
  const project = r.project
    ? [`Project:  ${r.project}`]
    : ["Project:  none detected, so the filename has no project part",
       "Tip:      to add one, use an output folder named <Project>\\06_Generations"];
  return [
    ...project,
    `Workflow: ${r.workflow}   (${state})`,
    `Folder:   ${r.folder}`,
    `Prefix:   ${r.prefix}`,
    `          ESTIMATE at preview time ${time}${r.suffix_added ? "; _NN added because the name is taken" : ""}`,
    `JSON:     ${r.sidecar ?? "export disabled"}${r.sidecar ? "   (estimate)" : ""}`,
    "Final:    fixed when the workflow runs (actual time, _02.. if taken);",
    "          the Save node then adds its counter, e.g. _00001_.png",
  ].join("\n");
}

async function refresh(node, info, key) {
  node.__workflowStamp = { key, time: Date.now() };
  const box = node.__workflowStampBox;
  const params = new URLSearchParams({ workflow: info ? JSON.stringify(info) : "" });
  for (const s of SETTINGS) params.set(s, String(widgetValue(node, s) ?? ""));
  try {
    const res = await api.fetchApi(`${ROUTE}?${params}`);
    if (res.status === 404) {
      box.value = "Preview not available yet: restart ComfyUI once after installing or updating.";
      return;
    }
    box.value = formatPreview(await res.json(), info);
  } catch (e) {
    box.value = `Preview unavailable: ${e}`;
  }
}

function checkAll() {
  const graph = app.canvas?.graph ?? app.graph;
  const nodes = graph?.nodes ?? graph?._nodes ?? [];
  const info = activeWorkflowInfo();
  for (const node of nodes) {
    if (node?.comfyClass !== TYPE || !node.__workflowStampBox) continue;
    const key = JSON.stringify([info, SETTINGS.map((s) => widgetValue(node, s))]);
    const last = node.__workflowStamp;
    if (!last || last.key !== key || Date.now() - last.time > REFRESH_MS) refresh(node, info, key);
  }
}

function addPreview(node) {
  if (typeof node.addDOMWidget !== "function") return;     // older frontend: no preview, node still works
  const box = document.createElement("textarea");
  box.readOnly = true;
  box.rows = 9;
  box.wrap = "off";                                         // no line breaks inside paths: scroll horizontally
  box.value = "Workflow Stamp preview: waiting…";
  box.style.cssText = "width:100%;font-family:monospace;font-size:11px;resize:none;opacity:0.85;"
    + "white-space:pre;overflow-x:auto;overflow-y:hidden;";
  const widget = node.addDOMWidget(PREVIEW, "workflow_stamp_preview", box,
    { serialize: false, getValue: () => "", setValue: () => {} });
  widget.serialize = false;                                 // not stored in the workflow
  if (widget.options) widget.options.serialize = false;     // not sent with a run
  node.__workflowStampBox = box;
}

app.registerExtension({
  name: "AIVFX.AutoFilename",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== TYPE) return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function (...args) {
      const r = created?.apply(this, args);
      try { addPreview(this); } catch (e) { console.warn(LOG, "preview box not added", e); }
      return r;
    };
  },
  setup() {
    const original = app.graphToPrompt;
    app.graphToPrompt = async function (...args) {
      const result = await original.apply(this, args);
      try {
        const info = activeWorkflowInfo();
        if (result?.output) {
          for (const node of Object.values(result.output)) {
            if (node?.class_type !== TYPE || !node.inputs) continue;
            if (info) node.inputs.workflow_path = JSON.stringify(info);
            delete node.inputs[PREVIEW];                    // safety: preview text is never sent
          }
        }
      } catch (e) {
        console.warn(LOG, "workflow name not added to this run", e);
      }
      return result;
    };
    setInterval(() => { try { checkAll(); } catch (e) { console.warn(LOG, "preview check failed", e); } }, CHECK_MS);
  },
});
