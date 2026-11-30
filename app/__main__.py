"""Start the app: .venv/bin/python -m app  (the launcher file does this for you)."""
import threading
import webbrowser

from . import create_app

PORT = 5050

if __name__ == "__main__":
    app = create_app()
    threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
    # 127.0.0.1 only: the app is not reachable from other machines.
    app.run(host="127.0.0.1", port=PORT, debug=False)
