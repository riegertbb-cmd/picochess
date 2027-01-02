# upload_handler.py

import os
import sys
import tornado.web
from tornado import escape

from utilities import Observable
from dgt.api import Event
from gamecontrol import may_control

UPLOAD_BASE_DIR = "/opt/picochess/games"
UPLOAD_DIR = "uploads"
if "unittest" not in sys.modules:  # do not create directories while running tests
    os.makedirs(os.path.join(UPLOAD_BASE_DIR, UPLOAD_DIR), exist_ok=True)


class UploadHandler(tornado.web.RequestHandler):
    def initialize(self, shared=None):
        self.shared = shared

    def prepare(self):
        # fork: an administrator of PicoChess, no longer a user of the operating system, see docs/accounts.md
        self.settings["guard"].admin(self)

    async def post(self):
        if "file" not in self.request.files:
            self.set_status(400)
            self.finish("No file uploaded")
            return

        fileinfo = self.request.files["file"][0]
        original_name = os.path.basename(fileinfo["filename"])  # strip path components to prevent traversal

        # Check if uploaded file is a PGN file (by name)
        if not original_name.lower().endswith(".pgn"):
            self.set_status(400)
            self.finish("Only .pgn files are allowed.")
            return

        upload_dir = os.path.join(UPLOAD_BASE_DIR, UPLOAD_DIR)
        upload_file = os.path.join(upload_dir, original_name)

        # Verify resolved path stays inside the upload directory
        if not os.path.realpath(upload_file).startswith(os.path.realpath(upload_dir) + os.sep):
            self.set_status(400)
            self.finish("Invalid filename.")
            return

        file_rel_path = os.path.join(UPLOAD_DIR, original_name)

        # fork: the game would take the place of the one that somebody else plays, see docs/accounts.md
        if not may_control(self, self.shared, "load_game"):
            return

        try:
            with open(upload_file, "wb") as f:
                f.write(fileinfo["body"])
                event = Event.READ_GAME(pgn_filename=file_rel_path, show_headers=False)
                await Observable.fire(event)
        except Exception as e:
            self.set_status(500)
            self.finish(f"Failed to save file: {str(e)}")
            return

        name = escape.xhtml_escape(original_name)

        self.write(
            f"<div style='font-family:sans-serif; padding:2em; font-size:1.2em;'>"
            f"<h2>'{name}' was uploaded to games/uploads/.</h2>"
            "<br><br>"
            "<form action='/' method='get'>"
            "<button type='submit' style='"
            "width:100%; padding:1em; margin:1em 0; font-size:1.2em; "
            "background:#007bff; color:white; border:none; border-radius:0.4em; "
            "cursor:pointer;'>Go to game</button>"
            "</form>"
            "<form action='/upload' method='get'>"
            "<button type='submit' style='"
            "width:100%; padding:1em; margin:1em 0; font-size:1.2em; "
            "background:#007bff; color:white; border:none; border-radius:0.4em; "
            "cursor:pointer;'>Back to Uploads</button>"
            "</form>"
            "</div>"
        )
