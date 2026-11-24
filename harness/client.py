"""Resolve the client that invokes an ERS hook or command."""

import os
from pathlib import PurePath


def client(transcript_path=None, *, recorded=None):
    """Use a recorded client for commands run outside the hook process."""
    configured = os.environ.get('ERS_CLIENT')
    if configured in ('codex', 'claude'):
        return configured
    if isinstance(transcript_path, str):
        for part in reversed(PurePath(transcript_path).parts[:-1]):
            if part in ('.codex', '.claude'):
                return part[1:]
    return 'codex' if recorded == 'codex' else 'claude'
