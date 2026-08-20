"""Start NetCmd and write the process id for local monitoring."""

import os
import sys


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
os.chdir(SCRIPT_DIR)

from app.config import HOST, PORT
from app.main import app
import uvicorn


with open("server.pid", "w", encoding="utf-8") as pid_file:
    pid_file.write(str(os.getpid()))

print(f"Starting NetCmd on {HOST}:{PORT}")
uvicorn.run(app, host=HOST, port=PORT, log_level="info")
