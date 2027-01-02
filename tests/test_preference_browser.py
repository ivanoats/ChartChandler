"""A disposable, fully synthetic packet for the preference reader."""
from base64 import b64encode
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from PIL import Image

from scripts.preference_reader import html

ROOT = Path(__file__).resolve().parents[1]


def png(color):
    buf = BytesIO()
    Image.new("RGB", (480, 720), color).save(buf, format="PNG")
    return b64encode(buf.getvalue()).decode()


def sample():
    sheets = [png("ivory"), png("beige")]
    details = [dict(top=.1, description="Narrow stream <img src=x>"), dict(top=.16, description="Wide stream")]
    pair = dict(id="a"*24, task="Compare </script><img src=x>", audience="Day walkers",
                left=sheets, right=sheets[::-1], views=dict(left=details, right=details[::-1]))
    other = dict(pair, id="b"*24, task="Locate the ford.", left=sheets[:1], right=sheets[1:],
                 views=dict(left=details[:1], right=details[:1]))
    return dict(version="preference-1", study="d"*64, pairs=[pair, other])


class PreferenceReader(TestCase):
    def test_packet_embedded_as_inert_json(self):
        packet = sample()
        document = html(packet)
        self.assertEqual(document, html(packet))
        self.assertNotIn(packet["pairs"][0]["task"], document)
        self.assertIn("default-src 'none'", document)
        payload = document.split('<script id="packet" type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(payload), packet)

    @skipUnless(os.getenv("CHART_BROWSER_TESTS") or os.getenv("CHART_CHANDLER_NATIVE"),
                "Set CHART_BROWSER_TESTS=1 with Chromium installed")
    def test_offline_reader(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "Reader.html"
            path.write_text(html(sample()), encoding="utf-8")
            subprocess.run(["node", "tests/renderers/web/preference.mjs", path],
                           check=True, cwd=ROOT, timeout=60)
