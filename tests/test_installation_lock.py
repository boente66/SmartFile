import os
import subprocess
import sys

import pytest

from app.system.installation_lock import InstallationInUseError, InstallationLock


def _child(path):
    code = ('from app.system.installation_lock import InstallationLock; '
            'import sys; lock=InstallationLock(sys.argv[1]).acquire(); '
            'print("ready", flush=True); sys.stdin.read()')
    return subprocess.Popen([sys.executable, '-u', '-c', code, str(path)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def test_exclusive_per_installation_and_abandoned_lock(tmp_path):
    first, second = tmp_path / 'first', tmp_path / 'second'
    process = _child(first)
    try:
        assert process.stdout.readline().strip() == 'ready'
        with pytest.raises(InstallationInUseError):
            InstallationLock(first).acquire()
        with InstallationLock(second):
            assert (second / '.smartfile.lock').exists()
        process.kill()
        process.wait(timeout=10)
        assert (first / '.smartfile.lock').exists()
        with InstallationLock(first):
            pass
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        process.stdin.close()
        process.stdout.close()
