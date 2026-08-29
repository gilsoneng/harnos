import sys
import shutil
import uuid
from pathlib import Path

import pytest

# garante que o pacote `harness` (em engine/) seja importável nos testes
sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture
def tmp_path(request):
    """Create test workspaces locally when the OS TEMP ACL is restrictive.

    The standard pytest fixture uses the process-wide temporary directory. On
    some managed Windows environments that directory can be listed but not
    scanned by the test process, causing setup failures before the test runs.
    Keeping the fixture under the engine workspace preserves the same
    per-test isolation without depending on those ACLs.
    """
    path = Path(__file__).parent / ".pytest-workspaces" / f"{request.node.name}-{uuid.uuid4().hex}"
    path.mkdir(parents=True, exist_ok=False)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)
