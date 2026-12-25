"""Stop owned worker processes, including Windows virtualenv child processes."""
import os
import subprocess


def terminate_worker(process):
    if process is None or process.poll() is not None:
        return
    if os.name == 'nt':
        # python.exe in a Windows venv may be a launcher with a Python child.
        # Reaping only the launcher would leave the model and its lock alive.
        subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=False)
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill(); process.wait()
