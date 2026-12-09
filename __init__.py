"""ComfyUI-Workflow-Stamp - Workflow Stamp (Filename + JSON). No dependencies beyond ComfyUI.

Install: put this folder in ComfyUI/custom_nodes and restart ComfyUI. Remove: delete the folder.
Compatibility: the node class ID 'AIVFX_AutoFilename' and the frontend extension ID 'AIVFX.AutoFilename' are kept
from earlier versions so that existing saved workflows keep loading.
"""
from .workflow_stamp import TYPE, WorkflowStamp, __version__, register_routes

NODE_CLASS_MAPPINGS = {TYPE: WorkflowStamp}
NODE_DISPLAY_NAME_MAPPINGS = {TYPE: 'Workflow Stamp (Filename + JSON)'}
WEB_DIRECTORY = './web'
__all__ = ['NODE_CLASS_MAPPINGS', 'NODE_DISPLAY_NAME_MAPPINGS', 'WEB_DIRECTORY']

PREVIEW_ROUTE_REGISTERED = register_routes()
