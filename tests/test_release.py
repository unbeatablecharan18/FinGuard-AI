"""Final release checks: Render configuration, initial seed and minimal readiness."""
import asyncio, os, tempfile, unittest
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import httpx
from finguard.config import Settings
from finguard.bootstrap import initialize
from finguard.api import create_app
from finguard.render_start import seed_if_empty,SEED_FILES
from finguard.security import Security

class FinalReleaseTests(unittest.TestCase):
    def test_render_origin_from_platform_not_request(self):
        with patch.dict(os.environ,{"RENDER":"true","RENDER_EXTERNAL_URL":"https://demo.onrender.com"},clear=True):
            s=Settings.from_env()
            self.assertEqual(s.mode,"public")
            self.assertEqual(s.public_origin,"https://demo.onrender.com")
            with self.assertRaises(ValueError):Security(s)
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(Settings.from_env().mode,"local")
    def test_seed_only_once_preserves_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);root=p/"data";seed=p/"seed";seed.mkdir()
            for name in SEED_FILES:(seed/name).write_bytes(name.encode())
            self.assertTrue(seed_if_empty(root,seed))
            (root/"demo.sqlite3").write_bytes(b"existing demo history")
            self.assertFalse(seed_if_empty(root,seed))
            self.assertEqual((root/"demo.sqlite3").read_bytes(),b"existing demo history")
    def test_seed_missing_fails_before_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);seed=p/"seed";seed.mkdir()
            with self.assertRaises(RuntimeError):seed_if_empty(p/"data",seed)
            self.assertEqual(list((p/"data").iterdir()),[])
    def test_internal_probe_does_not_grant_app_access(self):
        # Copy the fresh synthetic demo seed if the test run supplied one. Otherwise generate.
        with tempfile.TemporaryDirectory() as tmp:
            base=Settings(Path(tmp))
            seed=os.getenv("FINGUARD_TEST_SEED")
            if seed:seed_if_empty(base.root,Path(seed))
            initialize(base)
            s=replace(base,mode="public",public_origin="https://demo.onrender.com",
                session_secret="s"*40,analyst_password="analyst-test-phrase",viewer_password="viewer-test-phrase")
            async def check():
                app=create_app(s)
                async with app.router.lifespan_context(app):
                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://internal") as c:
                        probe=await c.get("/healthz")
                        self.assertEqual(probe.status_code,200)
                        self.assertEqual(probe.json(),{"status":"ok"})
                        self.assertEqual((await c.head("/healthz")).status_code,200)
                        self.assertEqual((await c.get("/health")).status_code,403)
                        self.assertEqual((await c.get("/api/v1/dashboard")).status_code,403)
                        self.assertEqual((await c.post("/healthz")).status_code,403)
                        self.assertEqual((await c.get("https://demo.onrender.com/api/v1/dashboard")).status_code,401)
            asyncio.run(check())
