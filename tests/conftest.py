import os
import tempfile

os.environ["APP_SECRET"] = "test-secret"
os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(suffix=".db")
os.environ["DATA_DIR"] = tempfile.mkdtemp()
