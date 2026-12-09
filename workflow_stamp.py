"""Workflow Stamp (Filename + JSON) - a collision-free filename_prefix for ComfyUI's Save nodes.

Python standard library + ComfyUI's folder_paths (aiohttp and server, both part of ComfyUI, for the preview route).
- resolve(): one pure naming function used by the run (build) and by the preview, so the two cannot drift.
  It never writes; the only filesystem access is os.listdir of the target folder (collision check).
- Prefix: [subfolder/][Project_]Workflow_YYYYMMDD_HHMMSS[_NN]. _NN is added while any file in the target folder
  already starts with the name. The node re-runs on every queue (IS_CHANGED = NaN).
- Project: parent folder name when ComfyUI's output folder is named 06_Generations; otherwise none (part omitted).
- Filenames are ASCII-only for compatibility with other tools; the full path is kept under 260 characters
  (Windows MAX_PATH) by shortening the workflow part.
- Optional sidecar <prefix>.workflow.json: the complete editable workflow, created exclusively (never overwrites),
  with run metadata in extra.workflow_stamp.
- Preview: read-only GET /workflow_stamp/preview for the node's text box (web/workflow_stamp.js).
"""
import copy
import datetime
import json
import logging
import os
import re

import folder_paths

__version__ = '1.0.0'
TYPE = 'AIVFX_AutoFilename'          # node class ID kept from earlier releases: saved workflows depend on it
ROUTE = '/workflow_stamp/preview'
LOG = '[Workflow Stamp]'
SAFE = re.compile(r'[^A-Za-z0-9._-]+')
MAX_PART = 80
SIDECAR = '.workflow.json'
MAX_PATH = 259                       # Windows MAX_PATH (260) minus the terminating NUL
RESERVE = 32                         # room for "_NN", the Save node counter ("_00001_"), "-audio" and the extension
FALLBACK_NAME = 'Workflow'           # saved workflow whose name has no ASCII letters or digits


class StampError(ValueError):
    pass


def clean(text, limit=MAX_PART):
    t = SAFE.sub('_', str(text or '').strip()).strip('._-')
    return t[:limit].rstrip('._-')


def check_relative(value, what):
    """Refuse '..', absolute paths, drive letters and UNC paths (used for subfolder and workflow_path)."""
    s = str(value or '').strip().replace('\\', '/')
    if s.startswith('/') or re.match(r'^[A-Za-z]:', s) or '..' in s.split('/'):
        raise StampError(f'Workflow Stamp: {what} must be a relative path without "..": {value!r}')
    return s


def parse_workflow_info(value):
    """workflow_path is JSON sent by the frontend, a relative path typed by hand, or empty."""
    v = str(value or '').strip()
    info = None
    if v.startswith('{'):
        try:
            d = json.loads(v)
            info = dict(path=str(d.get('path') or ''), temporary=bool(d.get('temporary')),
                        modified=bool(d.get('modified')), source='frontend')
        except (ValueError, AttributeError):
            info = None
    if info is None:
        info = dict(path=v, temporary=not v, modified=False, source='manual' if v else 'none')
    check_relative(info['path'], 'workflow_path')
    return info


def workflow_name(path):
    stem = str(path or '').replace('\\', '/').rstrip('/').rsplit('/', 1)[-1]
    if stem.lower().endswith('.json'):
        stem = stem[:-5]
    return clean(stem)


def project_name(output_dir):
    """Optional convention: an output folder named 06_Generations belongs to the project named by its parent."""
    d = os.path.normpath(str(output_dir))
    if os.path.basename(d).casefold() == '06_generations':
        return clean(os.path.basename(os.path.dirname(d))) or None
    return None


def safe_subfolder(value):
    s = check_relative(value, 'subfolder').strip('/')
    if not s:
        return ''
    parts = s.split('/')
    if any(p.strip() in ('', '.') for p in parts):
        raise StampError(f'Workflow Stamp: invalid subfolder: {value!r}')
    cleaned = [clean(p) for p in parts]
    if not all(cleaned):
        raise StampError(f'Workflow Stamp: invalid subfolder: {value!r}')
    return '/'.join(cleaned)


def inside(root, path):
    """True when path stays inside root after resolving links and junctions."""
    root, path = os.path.realpath(root), os.path.realpath(path)
    return os.path.normcase(os.path.commonpath([root, path])) == os.path.normcase(root)


def taken(folder, base):
    try:
        names = os.listdir(folder)
    except (FileNotFoundError, NotADirectoryError):
        return False
    b = base.casefold()
    return any(n.casefold() == b or n.casefold().startswith((b + '_', b + '.')) for n in names)


def unique_base(folder, base):
    candidate, n = base, 2
    while taken(folder, candidate):
        candidate = f'{base}_{n:02d}'
        n += 1
    return candidate


def fit_name(folder, parts_before, name, stamp):
    """Shorten the workflow part so folder + base + RESERVE stays within MAX_PATH."""
    fixed = len(os.path.abspath(folder)) + 1 + sum(len(p) + 1 for p in parts_before) + 1 + len(stamp)
    room = MAX_PATH - RESERVE - fixed
    if room < 1:
        raise StampError(f'Workflow Stamp: output folder path is too long for Windows (260 characters): {folder}')
    return name if len(name) <= room else (name[:room].rstrip('._-') or name[:1])


def resolve(output_dir, info, has_workflow, name_override='', include_project=True, subfolder='',
            export_workflow_json=True, now=None):
    """Pure naming (no writes). Raises StampError for invalid input."""
    if clean(name_override):
        name, kind = clean(name_override), 'override'
    elif not has_workflow and not info['path']:
        name, kind = 'API', 'api'
    elif info['temporary'] or not info['path']:
        name, kind = 'Unsaved', 'unsaved'
    elif workflow_name(info['path']):
        name, kind = workflow_name(info['path']), 'saved'
    else:
        name, kind = FALLBACK_NAME, 'fallback'
    project = project_name(output_dir)
    stamp = (now or datetime.datetime.now()).strftime('%Y%m%d_%H%M%S')
    sub = safe_subfolder(subfolder)
    folder = os.path.join(output_dir, *sub.split('/')) if sub else output_dir
    if not inside(output_dir, folder):
        raise StampError(f'Workflow Stamp: subfolder resolves outside the output folder: {subfolder!r}')
    before = [project] if include_project and project else []
    name = fit_name(folder, before, name, stamp)
    wanted = '_'.join(before + [name, stamp])
    base = unique_base(folder, wanted)
    return dict(project=project, workflow=name, workflow_kind=kind, workflow_path=info['path'],
                unsaved=info['temporary'], modified=info['modified'], workflow_source=info['source'],
                output_dir=os.path.abspath(output_dir), folder=os.path.abspath(folder), subfolder=sub,
                timestamp=stamp, base=base, suffix_added=base != wanted,
                prefix=f'{sub}/{base}' if sub else base,
                sidecar=os.path.abspath(os.path.join(folder, base + SIDECAR)) if export_workflow_json else None)


def preview(query, now=None):
    """Read-only preview for the node's text box. query: mapping of strings. Never writes."""
    flag = lambda k: str(query.get(k, 'true')).strip().lower() != 'false'
    try:
        r = resolve(folder_paths.get_output_directory(), parse_workflow_info(query.get('workflow', '')), True,
                    query.get('name_override', ''), flag('include_project'), query.get('subfolder', ''),
                    flag('export_workflow_json'), now)
        return dict(r, ok=True, version=__version__)
    except (ValueError, OSError) as e:
        return dict(ok=False, error=str(e), version=__version__)


def register_routes():
    """Register the read-only preview route; returns False outside a running ComfyUI server (e.g. tests)."""
    try:
        from aiohttp import web
        from server import PromptServer
    except ImportError:
        return False
    instance = getattr(PromptServer, 'instance', None)
    if instance is None:
        return False

    @instance.routes.get(ROUTE)
    async def _preview(request):
        return web.json_response(preview(request.rel_url.query))
    return True


class WorkflowStamp:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            'required': {
                'name_override': ('STRING', {'default': '', 'tooltip': 'Optional name used instead of the workflow name.'}),
                'include_project': ('BOOLEAN', {'default': True, 'tooltip': 'Start the name with the project, when one is detected.'}),
                'subfolder': ('STRING', {'default': '', 'tooltip': 'Optional relative subfolder inside the output folder.'}),
                'export_workflow_json': ('BOOLEAN', {'default': True, 'tooltip': 'Also save the editable workflow as <name>.workflow.json.'}),
                'workflow_path': ('STRING', {'default': '', 'tooltip': 'Filled in automatically when you queue; leave empty.'}),
            },
            'hidden': {'prompt': 'PROMPT', 'extra_pnginfo': 'EXTRA_PNGINFO', 'unique_id': 'UNIQUE_ID'},
        }

    RETURN_TYPES = ('STRING',)
    RETURN_NAMES = ('filename_prefix',)
    OUTPUT_TOOLTIPS = ('Connect to the filename_prefix input of a Save node.',)
    FUNCTION = 'build'
    CATEGORY = 'utils/filename'
    DESCRIPTION = ('Workflow name + project + date/time as filename_prefix for Save Image, Save Video and similar '
                   'nodes, with an optional .workflow.json next to the output.')

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float('nan')                       # new timestamp on every run, never a cached prefix

    def build(self, name_override='', include_project=True, subfolder='', export_workflow_json=True,
              workflow_path='', prompt=None, extra_pnginfo=None, unique_id=None, now=None):
        info = parse_workflow_info(workflow_path)
        workflow = extra_pnginfo.get('workflow') if isinstance(extra_pnginfo, dict) else None
        r = resolve(folder_paths.get_output_directory(), info, workflow is not None, name_override, include_project,
                    subfolder, export_workflow_json, now)
        if export_workflow_json:
            if workflow is None:
                logging.warning('%s No workflow data in this run (API queue); workflow JSON not written.', LOG)
            else:
                data = copy.deepcopy(workflow)
                extra = data.setdefault('extra', {}) if isinstance(data, dict) else {}
                extra['workflow_stamp'] = dict(tool='Workflow Stamp ' + __version__, created=r['timestamp'],
                                               project=r['project'], workflow_path=info['path'],
                                               unsaved=info['temporary'], modified=info['modified'],
                                               workflow_source=info['source'], filename_prefix=r['prefix'],
                                               node_id=unique_id)
                os.makedirs(r['folder'], exist_ok=True)
                with open(r['sidecar'], 'x', encoding='utf-8') as f:     # exclusive create: never overwrites
                    json.dump(data, f, ensure_ascii=False)
        logging.info('%s filename_prefix: %s', LOG, r['prefix'])
        return (r['prefix'],)
