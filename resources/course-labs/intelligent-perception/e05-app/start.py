from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
import os
os.chdir(Path(__file__).resolve().parent)
print('E05 本地 DEV: http://127.0.0.1:8767/ (Ctrl+C 停止)',flush=True)
ThreadingHTTPServer(('127.0.0.1',8767),SimpleHTTPRequestHandler).serve_forever()
