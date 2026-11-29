import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture
def demo_providers():
    """Providers demo penuh (tanpa jaringan) untuk pengujian pipeline."""
    from services.factory import build_demo_providers

    return build_demo_providers()
