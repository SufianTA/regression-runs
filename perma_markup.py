"""Exercise the status and mode fragments without a database or a browser."""
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.template import Context, Engine

settings.configure(USE_I18N=False)
templates = Path("perma_web/perma/templates/archive")
header = (templates / "single-link.html").read_text()
snippet = header.split('<p class="creation">', 1)[1].split("</p>", 1)[1]
snippet = snippet.split('<div class="col col-sm-2 _livepage">', 1)[0]
engine = Engine()
selector = engine.from_string(snippet)
status = engine.from_string((templates / "iframe.html").read_text())
for primary in ("failed", "pending", "success"):
    for screenshot in (None, {"status": "success"}):
        link = {"primary_capture": {"status": primary}, "screenshot_capture": screenshot, "guid": "EXAMPLE"}
        ctx = Context({"link": link, "capture": link["primary_capture"]})
        with patch("django.urls.reverse", return_value="/example/"):
            controls = selector.render(ctx)
        options = primary == "success" or screenshot is not None
        assert ('class="view-mode"' in controls) == options, "unexpected empty mode selector"
        assert (">Standard</a>" in controls) == (primary == "success")
        assert (">Screenshot</a>" in controls) == bool(screenshot)
        if primary != "success":
            message = status.render(ctx)
            assert "capture-status" in message and f"Capture {primary}." in message
print("Checked six capture combinations")
