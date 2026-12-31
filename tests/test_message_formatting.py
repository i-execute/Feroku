import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from feroku.inline.form import _input_title_symbol


class MessageFormattingTests(unittest.IsolatedAsyncioTestCase):
    def test_input_symbols_repeat_every_four_characters(self):
        for cycle in ("ABXY", "↑↓←→"):
            self.assertEqual(_input_title_symbol(0, cycle), "")
            self.assertEqual("".join(_input_title_symbol(i, cycle) for i in range(1, 9)), cycle * 2)

    async def test_topic_logs_use_rich_code_blocks_or_html(self):
        from feroku.log import TelegramLogsHandler

        logs = TelegramLogsHandler([], 10)
        from telethon.tl import types
        from feroku.inline.tl import TelethonBot

        client = AsyncMock()
        client.get_input_entity.return_value = types.InputPeerSelf()
        client.build_reply_markup = MagicMock(return_value=None)
        client._get_response_message = MagicMock()
        logs._mod = SimpleNamespace(
            config={"RICH_LOGS": True, "RICH_MODE": False},
            logchat=7,
            inline=SimpleNamespace(bot=TelethonBot(client)),
        )
        await logs._send_log("a < b & c\n\nline", 9)
        request = client.await_args.args[0]
        self.assertTrue(bytes(request))
        self.assertEqual(request.reply_to.reply_to_msg_id, 9)
        block = request.rich_message.blocks[0]
        self.assertIsInstance(block, types.PageBlockPreformatted)
        self.assertEqual(block.text.text, "a < b & c\nline")
        logs._mod.config["RICH_LOGS"] = False
        await logs._send_log("a", 9)
        self.assertEqual(client.send_message.await_args.args, (7, "<code>a</code>"))

    def test_rich_copy_and_mentions(self):
        from feroku import system_ui
        from telethon.tl.types import InputRichMessageHTML

        text = system_ui.copy_codes("<code>12.5 ms</code> <code>.help</code>")
        self.assertIn('type="copy_text" text="12.5 ms"', text)
        self.assertIn('text=".help"', text)
        self.assertTrue(bytes(InputRichMessageHTML(text)))
        self.assertEqual(system_ui.developer_text('<a href="x">@Author</a>'), "@Author")
        self.assertEqual(system_ui.developer_text("https://t.me/Author"), "@Author")

    def test_rich_text_collapses_repeated_line_breaks(self):
        from feroku.inline.tl import TelethonBot
        from feroku.tl_cache import CustomTelegramClient
        from feroku.system_ui import render

        for client in (TelethonBot, CustomTelegramClient):
            rich = client._rich_input(html="A\r\n\r\nB<br>\n<br/>C")
            self.assertEqual(rich.html, "A\nB<br>C")
            self.assertEqual(client._rich_input(markdown="A\n\nB").markdown, "A\nB")
        self.assertEqual(render("A\n\nB"), "A<br>B")

    def test_adjacent_rich_blocks_have_no_blank_lines(self):
        from feroku.Modules.Executor import Executor
        from feroku.Modules.Restart import Restart
        from feroku.inline.tl import TelethonBot
        from feroku.system_ui import render
        from feroku.tl_cache import CustomTelegramClient
        from telethon.tl.types import InputRichMessageHTML

        restart = Restart.strings
        status = render(restart["restarting"] + "\n" + restart["fully_loaded"].format(50, 137))
        self.assertIn("</h2><blockquote>", status)
        self.assertIn("</blockquote><blockquote>", status)
        shell = Executor.strings
        output = render(
            "start" + shell["stdout"] + "a\nb\n" + shell["stderr"] + "c\n" + shell["end"] + "\ntime"
        )
        self.assertIn("start<pre>", output)
        self.assertIn("a\nb</code></pre><pre>", output)
        self.assertTrue(output.endswith("c</code></pre>time"))
        source = InputRichMessageHTML(html="<pre>a</pre><br>\n<pre>b</pre>", rtl=True)
        for client in (TelethonBot, CustomTelegramClient):
            result = client._rich_input(rich_message=source)
            self.assertEqual(result.html, "<pre>a</pre><pre>b</pre>")
            self.assertTrue(result.rtl)
        self.assertIn("<br>", source.html)
