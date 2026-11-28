import subprocess
import sys
import time
import os

python_exe = os.path.abspath(os.path.join(".venv", "Scripts", "python.exe"))
streamlit_exe = os.path.abspath(os.path.join(".venv", "Scripts", "streamlit.exe"))

print("=" * 60)
print("🚀 Starting E-commerce AI Shopping Concierge System")
print("=" * 60)
print(f"Python Executable: {python_exe}")

# 1. Start FastAPI Backend on port 8000
print("\n[1/2] Launching FastAPI Backend on http://127.0.0.1:8000 ...")
backend_proc = subprocess.Popen(
    [python_exe, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload"],
    cwd=os.path.abspath(os.path.dirname(__file__))
)

time.sleep(3)

# 2. Start Streamlit UI on port 8501
print("\n[2/2] Launching Streamlit Frontend on http://127.0.0.1:8501 ...")
frontend_proc = subprocess.Popen(
    [streamlit_exe, "run", os.path.join("frontend", "💬_Chat.py"), "--server.port", "8501", "--server.headless", "true"],
    cwd=os.path.abspath(os.path.dirname(__file__))
)

print("\n" + "=" * 60)
print("✅ All services are up and running!")
print("🌐 Streamlit UI: http://localhost:8501")
print("🌐 FastAPI Docs: http://localhost:8000/docs")
print("=" * 60)
print("Press Ctrl+C to terminate both servers.\n")

try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    print("\nShutting down servers...")
    backend_proc.terminate()
    frontend_proc.terminate()
    print("Shutdown complete.")
