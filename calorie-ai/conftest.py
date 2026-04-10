"""
KINETIC Calorie AI — pytest configuration.
Sets up sys.path so tests can import from data_pipeline, training, fastapi_integration.
The training submodules use bare imports (from dataset import ...) and expect to run
from within the training/ directory. We handle this by inserting both the project root
and the training/ subdirectory into sys.path.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).parent
TRAINING_DIR = ROOT / "training"
DATA_PIPELINE_DIR = ROOT / "data_pipeline"
FASTAPI_DIR = ROOT / "fastapi_integration"

# Insert project root first (for data_pipeline.*, fastapi_integration.* imports)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Insert training/ dir so training scripts' bare imports (from dataset import ...)
# resolve correctly without modification
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(1, str(TRAINING_DIR))
