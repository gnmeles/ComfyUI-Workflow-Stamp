"""Offline tests for Workflow Stamp (Filename + JSON). Standard library only; a stand-in replaces ComfyUI's
folder_paths, so neither ComfyUI nor a GPU is needed.

Run from the repository root:  python -m unittest discover -s tests -v
"""
import ast
import datetime
import importlib.util
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
fp = types.ModuleType('folder_paths')
fp.OUTPUT = None
fp.get_output_directory = lambda: fp.OUTPUT
sys.modules['folder_paths'] = fp


def load_package(folder, name):
    spec = importlib.util.spec_from_file_location(name, folder / '__init__.py', submodule_search_locations=[str(folder)])
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


pkg = load_package(ROOT, 'workflow_stamp_pkg')
ws = sys.modules['workflow_stamp_pkg.workflow_stamp']

NOW = datetime.datetime(2026, 12, 9, 15, 45, 1)
STAMP = '20261209_154501'
WF = {'last_node_id': 3, 'nodes': [{'id': 1, 'type': 'SaveImage'}], 'links': [], 'extra': {'ds': {}}, 'version': 0.4}
CLASS_ID = 'AIVFX_AutoFilename'
EXTENSION_ID = 'AIVFX.AutoFilename'


def front(path, temporary=False, modified=False):
    return json.dumps(dict(path=path, filename=path.rsplit('/', 1)[-1], temporary=temporary, modified=modified))


def snapshot(root):
    return sorted((str(pathlib.Path(r).relative_to(root)), tuple(sorted(d)), tuple(sorted(f))) for r, d, f in os.walk(root))


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base = pathlib.Path(t.name)
        self.out = self.base / 'Show' / 'Shot_A' / '06_Generations'
        self.out.mkdir(parents=True)
        fp.OUTPUT = str(self.out)
        self.node = ws.WorkflowStamp()

    def run_node(self, workflow_path='', extra=None, **kw):
        extra = {'workflow': WF} if extra is None else extra
        return self.node.build(workflow_path=workflow_path, extra_pnginfo=extra, unique_id='7', now=NOW, **kw)[0]

    def plain_output(self):
        fp.OUTPUT = str(self.base / 'ComfyUI' / 'output')
        pathlib.Path(fp.OUTPUT).mkdir(parents=True)
        return pathlib.Path(fp.OUTPUT)


class Naming(Base):
    def test_saved_workflow_with_project(self):
        self.assertEqual(self.run_node(front('workflows/Shots/comp_v004.json')), f'Shot_A_comp_v004_{STAMP}')

    def test_without_project_and_override(self):
        self.assertEqual(self.run_node(front('workflows/a.json'), include_project=False, name_override=' My shot / v2 '),
                         f'My_shot_v2_{STAMP}')

    def test_unsaved_api_and_manual(self):
        self.assertEqual(self.run_node(front('workflows/Unsaved Workflow.json', temporary=True), export_workflow_json=False),
                         f'Shot_A_Unsaved_{STAMP}')
        self.assertEqual(self.run_node('', export_workflow_json=False), f'Shot_A_Unsaved_{STAMP}')   # nothing written yet
        self.assertTrue(self.run_node('', extra={}, export_workflow_json=False).startswith('Shot_A_API_'))
        self.assertTrue(self.run_node('wf/Manual Name.json', export_workflow_json=False).startswith('Shot_A_Manual_Name_'))

    def test_no_project_without_06_generations(self):
        out = self.plain_output()
        self.assertEqual(self.run_node(front('workflows/x.json')), f'x_{STAMP}')
        self.assertEqual(self.run_node(front('workflows/x.json'), name_override='Shot 1', subfolder='Plates'),
                         f'Plates/Shot_1_{STAMP}')
        data = json.loads((out / 'Plates' / f'Shot_1_{STAMP}.workflow.json').read_text(encoding='utf-8'))
        self.assertIsNone(data['extra']['workflow_stamp']['project'])

    def test_spaces_and_punctuation(self):
        self.assertEqual(self.run_node(front('workflows/My Comp (final) v2.json'), export_workflow_json=False),
                         f'Shot_A_My_Comp_final_v2_{STAMP}')

    def test_greek_and_other_non_latin_names(self):
        self.assertEqual(self.run_node(front('workflows/Σκηνή_01.json'), export_workflow_json=False), f'Shot_A_01_{STAMP}')
        self.assertEqual(self.run_node(front('workflows/Σκηνή.json'), export_workflow_json=False), f'Shot_A_Workflow_{STAMP}')
        self.assertEqual(self.run_node(front('workflows/シーン_テスト.json'), export_workflow_json=False),
                         f'Shot_A_Workflow_{STAMP}')
        self.assertEqual(self.run_node(front('workflows/comp.json'), name_override='Σκηνή', export_workflow_json=False),
                         f'Shot_A_comp_{STAMP}')                          # override without ASCII is ignored
        for p in (f'Shot_A_01_{STAMP}', f'Shot_A_Workflow_{STAMP}'):
            self.assertTrue(p.isascii())

    def test_clean_and_part_length(self):
        self.assertEqual(ws.clean('  a:b*c?..'), 'a_b_c')
        self.assertEqual(len(ws.clean('x' * 300)), ws.MAX_PART)

    def test_subfolder(self):
        self.assertEqual(self.run_node(front('workflows/x.json'), subfolder='WF12 Upscale/T1'), f'WF12_Upscale/T1/Shot_A_x_{STAMP}')
        self.assertTrue((self.out / 'WF12_Upscale' / 'T1' / f'Shot_A_x_{STAMP}.workflow.json').is_file())
        self.assertEqual(ws.safe_subfolder('  '), '')
        with self.assertRaises(ws.StampError):                               # leading // = network path
            ws.safe_subfolder(' // ')

    def test_always_rerun(self):
        v = ws.WorkflowStamp.IS_CHANGED(name_override='')
        self.assertNotEqual(v, v)


class LongPaths(Base):
    def test_full_path_stays_under_260(self):
        out = os.path.join(str(self.base), 'd' * (150 - len(str(self.base))), 'Shot', '06_Generations')
        fp.OUTPUT = out
        r = ws.resolve(out, ws.parse_workflow_info(front('workflows/' + 'w' * 200 + '.json')), True, now=NOW)
        self.assertLessEqual(len(os.path.join(r['folder'], r['base'])) + ws.RESERVE, ws.MAX_PATH)
        self.assertLessEqual(len(r['sidecar']), ws.MAX_PATH)
        self.assertTrue(r['workflow'].startswith('w') and len(r['workflow']) < ws.MAX_PART)
        self.assertTrue(r['base'].endswith(STAMP))                              # time is never cut

    def test_short_paths_not_shortened(self):
        r = ws.resolve(str(self.out), ws.parse_workflow_info(front('workflows/' + 'w' * 60 + '.json')), True, now=NOW)
        self.assertEqual(r['workflow'], 'w' * 60)

    def test_output_folder_too_long_is_refused(self):
        out = os.path.join(str(self.base), 'd' * 250, '06_Generations')
        with self.assertRaises(ws.StampError):
            ws.resolve(out, ws.parse_workflow_info(front('workflows/x.json')), True, now=NOW)


class Collisions(Base):
    def test_two_runs_in_the_same_second(self):
        first = self.run_node(front('workflows/x.json'))
        self.assertEqual(self.run_node(front('workflows/x.json')), first + '_02')
        self.assertEqual(self.run_node(front('workflows/x.json')), first + '_03')

    def test_names_written_by_common_save_nodes(self):
        base = f'Shot_A_x_{STAMP}'
        saved = {'Save Image': f'{base}_00001_.png', 'Save Video': f'{base}_00001_.mp4',
                 'VHS Video Combine': f'{base}_00001.mp4', 'VHS audio': f'{base}_00001-audio.mp4',
                 'EXR sequence': f'{base}_00002_.exr'}
        for label, name in saved.items():
            with self.subTest(saver=label):
                for f in self.out.iterdir():
                    f.unlink()
                (self.out / name).write_bytes(b'x')
                self.assertEqual(self.run_node(front('workflows/x.json'), export_workflow_json=False), base + '_02', label)
                self.assertEqual((self.out / name).read_bytes(), b'x')

    def test_similar_names_not_treated_as_collision(self):
        (self.out / f'Shot_A_x_{STAMP}1.png').write_bytes(b'x')
        self.assertEqual(self.run_node(front('workflows/x.json'), export_workflow_json=False), f'Shot_A_x_{STAMP}')

    def test_sidecar_never_overwritten(self):
        target = self.out / f'Shot_A_x_{STAMP}.workflow.json'
        with mock.patch.object(ws, 'unique_base', side_effect=lambda folder, base: base):
            self.run_node(front('workflows/x.json'))
            before = target.read_bytes()
            with self.assertRaises(FileExistsError):
                self.run_node(front('workflows/x.json'))
        self.assertEqual(target.read_bytes(), before)


class Sidecar(Base):
    def test_content_and_metadata(self):
        p = self.run_node(front('workflows/Shots/x.json', modified=True))
        data = json.loads((self.out / (p + '.workflow.json')).read_text(encoding='utf-8'))
        self.assertEqual((data['nodes'], data['extra']['ds']), (WF['nodes'], {}))
        meta = data['extra']['workflow_stamp']
        self.assertEqual((meta['project'], meta['workflow_path'], meta['unsaved'], meta['modified'], meta['filename_prefix']),
                         ('Shot_A', 'workflows/Shots/x.json', False, True, p))
        self.assertEqual(meta['tool'], 'Workflow Stamp ' + ws.__version__)
        self.assertNotIn('workflow_stamp', WF['extra'])                     # original workflow object untouched

    def test_no_sidecar_when_disabled_or_api(self):
        self.run_node(front('workflows/x.json'), export_workflow_json=False)
        self.run_node('', extra={})
        self.assertEqual(list(self.out.iterdir()), [])


class Preview(Base):
    def q(self, **kw):
        base = dict(workflow=front('workflows/Shots/T1.json'), name_override='', include_project='true', subfolder='',
                    export_workflow_json='true')
        base.update(kw)
        return ws.preview(base, now=NOW)

    def test_matches_real_run_and_creates_nothing(self):
        before = snapshot(self.base)
        r = self.q(subfolder='WF12/new_dir')
        self.assertEqual(snapshot(self.base), before)
        self.assertTrue(r['ok'])
        self.assertEqual((r['project'], r['workflow'], r['workflow_kind']), ('Shot_A', 'T1', 'saved'))
        self.assertEqual(r['folder'], os.path.abspath(str(self.out / 'WF12' / 'new_dir')))
        run = self.node.build(workflow_path=front('workflows/Shots/T1.json'), subfolder='WF12/new_dir',
                              extra_pnginfo={'workflow': WF}, now=NOW)[0]
        self.assertEqual(run, r['prefix'])
        self.assertTrue(pathlib.Path(r['sidecar']).is_file())

    def test_collision_estimate_and_flags(self):
        (self.out / f'Shot_A_T1_{STAMP}_00001_.png').write_bytes(b'x')
        r = self.q(include_project='false', export_workflow_json='false')
        self.assertEqual((r['prefix'], r['suffix_added'], r['sidecar']), (f'T1_{STAMP}', False, None))
        r = self.q()
        self.assertEqual((r['prefix'], r['suffix_added']), (f'Shot_A_T1_{STAMP}_02', True))

    def test_unsaved_override_and_no_project(self):
        self.assertEqual(self.q(workflow=front('workflows/Unsaved Workflow.json', temporary=True))['workflow'], 'Unsaved')
        self.assertEqual(self.q(workflow='')['workflow'], 'Unsaved')
        self.assertEqual(self.q(name_override='Plate A')['workflow_kind'], 'override')
        self.plain_output()
        r = self.q()
        self.assertEqual((r['project'], r['prefix']), (None, f'T1_{STAMP}'))
        json.dumps(r)

    def test_route_not_registered_outside_server(self):
        self.assertFalse(ws.register_routes())
        self.assertFalse(pkg.PREVIEW_ROUTE_REGISTERED)


class Security(Base):
    BAD = ('..', '../x', 'a/../b', 'a\\..\\b', '/abs', '\\abs', '\\\\server\\share', '//server/share', 'C:/x', 'C:x',
           'c:\\Windows', 'D:')

    def test_preview_rejects_bad_subfolders_and_workflow_paths(self):
        before = snapshot(self.base)
        for bad in self.BAD:
            for field, value in (('subfolder', bad), ('workflow', bad), ('workflow', front(bad.replace('\\', '/')))):
                with self.subTest(field=field, value=value):
                    r = ws.preview({'workflow': front('workflows/x.json'), field: value}, now=NOW)
                    self.assertFalse(r['ok'])
                    self.assertEqual(set(r), {'ok', 'error', 'version'})      # no paths returned on error
                    self.assertIn('relative path', r['error'])
        self.assertEqual(snapshot(self.base), before)

    def test_run_rejects_the_same(self):
        for bad in self.BAD:
            with self.subTest(value=bad):
                with self.assertRaises(ws.StampError):
                    self.run_node(front('workflows/x.json'), subfolder=bad)
                with self.assertRaises(ws.StampError):
                    self.run_node(bad)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_valid_results_stay_inside_output(self):
        for sub in ('', 'a', 'a/b c/d', 'x'):
            r = ws.preview({'workflow': front('workflows/x.json'), 'subfolder': sub}, now=NOW)
            self.assertTrue(r['ok'])
            for key in ('folder', 'sidecar'):
                self.assertTrue(ws.inside(str(self.out), r[key]), (sub, key))

    def test_link_inside_output_cannot_escape(self):
        outside = self.base / 'outside'
        outside.mkdir()
        (outside / f'secret_x_{STAMP}.txt').write_text('x')
        link = self.out / 'link'
        try:
            os.symlink(outside, link, target_is_directory=True)
        except (OSError, NotImplementedError) as e:
            if os.name != 'nt':
                self.skipTest(f'symlinks not permitted here: {e}')
            import subprocess                                                  # Windows: a junction needs no privilege
            done = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(outside)], capture_output=True)
            if done.returncode != 0:
                self.skipTest(f'neither symlink nor junction permitted here: {e}')
        r = ws.preview({'workflow': front('workflows/x.json'), 'subfolder': 'link'}, now=NOW)
        self.assertFalse(r['ok'])
        self.assertIn('outside the output folder', r['error'])

    def test_preview_code_path_is_read_only(self):
        tree = ast.parse((ROOT / 'workflow_stamp.py').read_text(encoding='utf-8'))
        funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        writers = {'open', 'makedirs', 'mkdir', 'write', 'write_text', 'write_bytes', 'remove', 'unlink', 'rmdir',
                   'rename', 'replace', 'symlink', 'chmod', 'copy', 'move'}
        for name in ('preview', 'resolve', 'parse_workflow_info', 'check_relative', 'safe_subfolder', 'project_name',
                     'workflow_name', 'inside', 'taken', 'unique_base', 'fit_name', 'clean'):
            calls = {c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, 'id', '')
                     for c in ast.walk(funcs[name]) if isinstance(c, ast.Call)}
            if name in ('clean', 'check_relative', 'workflow_name'):
                calls.discard('replace')                                   # str.replace on text, not os.replace
            self.assertEqual(calls & writers, set(), name)


class Registration(unittest.TestCase):
    def test_class_id_kept_for_saved_workflows(self):
        self.assertEqual(list(pkg.NODE_CLASS_MAPPINGS), [CLASS_ID])
        self.assertIs(pkg.NODE_CLASS_MAPPINGS[CLASS_ID], ws.WorkflowStamp)
        self.assertEqual(pkg.NODE_DISPLAY_NAME_MAPPINGS, {CLASS_ID: 'Workflow Stamp (Filename + JSON)'})
        self.assertEqual(ws.WorkflowStamp.CATEGORY, 'utils/filename')
        self.assertEqual(pkg.WEB_DIRECTORY, './web')

    def test_js_keeps_ids_and_preview_rules(self):
        js = (ROOT / 'web' / 'workflow_stamp.js').read_text(encoding='utf-8')
        self.assertIn(f'name: "{EXTENSION_ID}"', js)
        self.assertIn(f'const TYPE = "{CLASS_ID}"', js)
        self.assertIn(f'const ROUTE = "{ws.ROUTE}"', js)
        for s in ('serialize: false', 'widget.serialize = false', 'delete node.inputs[PREVIEW]', 'ESTIMATE',
                  'res.status === 404', 'box.wrap = "off"', 'none detected, so the filename has no project part'):
            self.assertIn(s, js)

    def test_every_input_has_a_one_line_tooltip(self):
        t = ws.WorkflowStamp.INPUT_TYPES()
        self.assertEqual(list(t['required']), ['name_override', 'include_project', 'subfolder', 'export_workflow_json',
                                               'workflow_path'])
        for name, (_, opts) in t['required'].items():
            with self.subTest(input=name):
                tip = opts.get('tooltip', '')
                self.assertTrue(tip and '\n' not in tip and len(tip) <= 80, tip)
        self.assertEqual(t['hidden']['extra_pnginfo'], 'EXTRA_PNGINFO')
        self.assertEqual(ws.WorkflowStamp.RETURN_TYPES, ('STRING',))


class Portability(unittest.TestCase):
    USER_FACING = ('.py', '.js', '.md', '.toml', '.json', '.yml')

    def files(self):
        for f in ROOT.rglob('*'):
            rel = f.relative_to(ROOT).parts
            if f.is_file() and f.suffix in self.USER_FACING and not {'tests', '.git', '__pycache__'} & set(rel):
                yield f

    def test_no_machine_paths_or_agent_mentions(self):
        bad = re.compile(r'(?<![A-Za-z])[A-Za-z]:[\\/]|AI[ _]?VFX|\bAgent\b|VFX_Plates|ComfyUI_windows_portable', re.I)
        for f in self.files():
            text = f.read_text(encoding='utf-8').replace(CLASS_ID, '').replace(EXTENSION_ID, '')
            self.assertEqual(bad.findall(text), [], f.name)

    def test_only_allowed_imports(self):
        allowed = {'copy', 'datetime', 'json', 'logging', 'os', 're', 'folder_paths', 'aiohttp', 'server', 'workflow_stamp'}
        for f in ROOT.glob('*.py'):
            tree = ast.parse(f.read_text(encoding='utf-8'))
            mods = {n.module or '' for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | \
                   {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            self.assertTrue(mods <= allowed, (f.name, mods - allowed))

    def test_copy_folder_install_into_plain_comfyui(self):
        with tempfile.TemporaryDirectory() as t:
            nodes = pathlib.Path(t, 'ComfyUI', 'custom_nodes')
            target = nodes / 'ComfyUI-Workflow-Stamp'
            shutil.copytree(ROOT, target, ignore=shutil.ignore_patterns('__pycache__', '.git'))
            out = pathlib.Path(t, 'ComfyUI', 'output')
            out.mkdir()
            with mock.patch.object(fp, 'OUTPUT', str(out)):
                mod = load_package(target, 'workflow_stamp_copy')
                p = mod.NODE_CLASS_MAPPINGS[CLASS_ID]().build(workflow_path=front('workflows/My Comp.json'),
                                                              subfolder='renders', extra_pnginfo={'workflow': WF}, now=NOW)[0]
                self.assertEqual(p, f'renders/My_Comp_{STAMP}')
                self.assertTrue((out / 'renders' / f'My_Comp_{STAMP}.workflow.json').is_file())
                r = sys.modules['workflow_stamp_copy.workflow_stamp'].preview({'workflow': ''}, now=NOW)
                self.assertEqual((r['project'], r['prefix'], r['folder']), (None, f'Unsaved_{STAMP}', str(out)))
                self.assertTrue((target / 'web' / 'workflow_stamp.js').is_file())


class Packaging(unittest.TestCase):
    def test_pyproject(self):
        text = (ROOT / 'pyproject.toml').read_text(encoding='utf-8')
        self.assertRegex(text, r'(?m)^name = "comfyui-workflow-stamp"$')
        self.assertRegex(text, r'(?m)^version = "%s"$' % re.escape(ws.__version__))
        self.assertRegex(text, r'(?m)^license = \{ file = "LICENSE" \}$')
        self.assertRegex(text, r'(?m)^dependencies = \[\]$')
        self.assertIn('[tool.comfy]', text)
        self.assertEqual(ws.__version__, '1.0.0')

    def test_example_workflow(self):
        data = json.loads((ROOT / 'example_workflows' / 'workflow_stamp_basic.json').read_text(encoding='utf-8'))
        types_ = {n['id']: n['type'] for n in data['nodes']}
        self.assertEqual(sorted(types_.values()), ['AIVFX_AutoFilename', 'LoadImage', 'SaveImage'])
        stamp = next(i for i, t in types_.items() if t == CLASS_ID)
        save = next(i for i, t in types_.items() if t == 'SaveImage')
        links = {tuple(l[1:5]) + (l[5],) for l in data['links']}
        self.assertIn((stamp, 0, save, 1, 'STRING'), links)
        node = next(n for n in data['nodes'] if n['type'] == CLASS_ID)
        self.assertEqual(len(node['widgets_values']), len(ws.WorkflowStamp.INPUT_TYPES()['required']))
        for n in data['nodes']:
            self.assertNotRegex(n['type'], r'Loader|Checkpoint|VAE|CLIP|KSampler')

    def test_ci_workflow(self):
        text = (ROOT / '.github' / 'workflows' / 'tests.yml').read_text(encoding='utf-8')
        for s in ('ubuntu-latest', 'windows-latest', '"3.10"', '"3.12"', 'python -m unittest discover -s tests'):
            self.assertIn(s, text)


if __name__ == '__main__':
    unittest.main()
