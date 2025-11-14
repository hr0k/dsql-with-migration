"""Global Test Fixtures"""

import os
import sys
from pathlib import Path

import pytest

# Add src/layers/common to PYTHONPATH for dsql module imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / "src" / "layers" / "common"))


@pytest.fixture(scope="session")
def aws_credentials():
    """Mock AWS credentials for moto"""
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
    os.environ["AWS_SECURITY_TOKEN"] = "testing"
    os.environ["AWS_SESSION_TOKEN"] = "testing"
    os.environ["AWS_DEFAULT_REGION"] = "ap-northeast-1"
