import unittest
from unittest.mock import AsyncMock, MagicMock, patch


class BotSetupTests(unittest.IsolatedAsyncioTestCase):
    async def test_token_setup_enables_inline_and_rechecks_bot(self):
        from feroku import main

        session = MagicMock()
        session.get.return_value.__aenter__.return_value.json = AsyncMock(
            side_effect=[
                {
                    "ok": True,
                    "result": {"is_bot": True, "supports_inline_queries": state},
                }
                for state in (False, True)
            ]
        )
        session.post.return_value.__aenter__.return_value.json = AsyncMock(
            return_value={"ok": True}
        )
        with patch.object(main.aiohttp, "ClientSession") as client:
            client.return_value.__aenter__.return_value = session
            status = await main.feroku._check_bot_token("123456789:" + "a" * 35)
        self.assertEqual(status, "ok")
        self.assertEqual(session.get.call_count, 2)
        self.assertEqual(session.post.call_args.kwargs["json"], {"supports_inline_queries": True})

    async def test_token_check_logs_network_code_without_token(self):
        import aiohttp
        from feroku import main

        token = "123456789:" + "a" * 35
        error = aiohttp.ClientConnectorError(None, OSError(111, token))
        with (
            patch.object(main.aiohttp, "ClientSession", side_effect=error),
            self.assertLogs(level="ERROR") as captured,
        ):
            status = await main.feroku._check_bot_token(token)
        self.assertEqual(status, "network")
        self.assertIn("errno=111", captured.output[0])
        self.assertIn("ClientConnectorError", captured.output[0])
        self.assertNotIn(token, captured.output[0])

    def test_api_setup_preserves_bot_token(self):
        import tempfile
        import json
        from pathlib import Path
        from feroku import main, configurator

        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(main, "CONFIG_PATH", Path(root, "config.json")),
            patch.object(main, "_CONFIG_CACHE", None),
            patch.object(main, "_CONFIG_MTIME_NS", None),
            patch("builtins.input", return_value="1234"),
            patch.object(configurator, "getpass", return_value="a" * 32),
        ):
            main.save_config_key("bot_token", "test-token")
            configurator.api_config()
            data = json.loads(main.CONFIG_PATH.read_text())
            self.assertEqual(
                data, {"bot_token": "test-token", "api_id": 1234, "api_hash": "a" * 32}
            )
