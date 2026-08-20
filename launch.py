"""Start the NetCmd server using the shared application configuration."""

import os
import sys


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
os.chdir(SCRIPT_DIR)

from app.config import HOST, PORT
from app.main import app
import uvicorn


if __name__ == "__main__":
    print(f"NetCmd starting on {HOST}:{PORT}")
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")
