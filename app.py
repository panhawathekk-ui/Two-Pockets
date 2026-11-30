"""Start the Two Pockets website.

Run with:  python app.py
Then open: http://127.0.0.1:8000

Port 8000 is the default because macOS uses port 5000 for AirPlay Receiver.
"""

import os

from twopockets.web import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 8000)),
            debug=os.environ.get("FLASK_DEBUG") == "1")
