"""Add the project root to sys.path so tests can import top-level modules."""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Set required env vars before any app import
os.environ.setdefault("SERVICE_API_KEY", "test-key")
os.environ.setdefault("GEMINI_API_KEY", "fake-key")
