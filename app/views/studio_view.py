"""Compatibility import for the consolidated SmartFile Studio workbench.

New application code should import :class:`DocumentStudioDialog` directly.
The historical ``StudioView`` name is an alias so callers never launch a second
editor implementation with a different document contract.
"""
from app.views.document_studio_dialog import DocumentStudioDialog

StudioView = DocumentStudioDialog

__all__ = ["DocumentStudioDialog", "StudioView"]
