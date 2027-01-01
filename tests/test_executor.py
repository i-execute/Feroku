import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch


class ExecutorTests(unittest.IsolatedAsyncioTestCase):
    def test_sudo_reply_matches_form_in_same_peer_only(self):
        from feroku.Modules.Executor import Executor

        keys = set()
        for peer in (123, -123, -1000000000123):
            form = SimpleNamespace(form={"peer_id": peer, "chat": 123, "message_id": 42})
            reply = SimpleNamespace(chat_id=peer, id=42)
            self.assertEqual(Executor._message_key(form), Executor._message_key(reply))
            keys.add(Executor._message_key(form))
        self.assertEqual(len(keys), 3)

    async def test_kill_sudo_form_after_rich_output(self):
        import signal
        from feroku.Modules.Executor import Executor, SudoMessageEditor
        from feroku.inline.types import InlineMessage

        module = Executor()
        module.tg_id = 1
        manager = MagicMock()
        from feroku.inline.utils import Utils

        manager._rich_controls = Utils()._rich_controls
        manager._units = {"u": {"peer_id": -1000000000123, "message_id": 25}}
        manager.bot.edit_rich_message = AsyncMock()
        form = InlineMessage(manager, "u", 22)
        target = SimpleNamespace(pid=99, returncode=None)
        module._register_process("exec", "test", target, form, 99)
        editor = SudoMessageEditor(form, "test", module.strings, module)
        editor.update_process(target)
        await editor.update_stderr("[sudo-execution] password:")
        self.assertIs(editor.inline_editor.form, form)
        self.assertTrue(manager._units["u"]["force_me"])
        reply = SimpleNamespace(chat_id=-1000000000123, id=25)
        command = SimpleNamespace(
            message=".kill",
            is_reply=True,
            get_reply_message=AsyncMock(return_value=reply),
        )
        with (
            patch("os.killpg") as stop,
            patch("feroku.system_ui.answer", new_callable=AsyncMock),
        ):
            await module.kill(command)
            stop.assert_called_once_with(99, signal.SIGTERM)
            module._drop_process(99)
            await module.kill(command)
            self.assertEqual(stop.call_count, 1)

    def test_sudo_prompt_and_shell_specific_aliases(self):
        from feroku.Modules.Executor import (
            alias_prelude,
            normalize_sudo_stderr,
            sudo_stdin_command,
        )

        self.assertIn("expand_aliases", alias_prelude("/bin/bash"))
        self.assertEqual(alias_prelude("/bin/sh"), "")
        self.assertIn(
            "sudo -S -p '[sudo-execution] password:'", sudo_stdin_command("id", "/bin/bash")
        )
        self.assertIn("function sudo", sudo_stdin_command("id", "/usr/bin/fish"))
        self.assertIn(
            "[sudo-execution] password:",
            normalize_sudo_stderr("[sudo: [sudo-execution] password:] password:"),
        )


class ExecutorStreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_stream_retains_tail_and_replaces_invalid_utf8(self):
        from feroku.Modules.Executor import read_stream

        stream = asyncio.StreamReader()
        stream.feed_data(b"a" * 16383 + "Я".encode() + b"\xff")
        stream.feed_eof()
        update = AsyncMock()
        await read_stream(update, stream, 2)
        update.assert_awaited_once_with("a" * 4094 + "Я\ufffd")

    async def test_sudo_prompt_is_reported_before_eof(self):
        from feroku.Modules.Executor import read_stream, InlineSudoEditor

        stream = asyncio.StreamReader()
        ready = asyncio.Event()
        output = []

        async def update(text):
            output.append(text)
            ready.set()

        stream.feed_data(b"[sudo-execution] password:")
        task = asyncio.create_task(read_stream(update, stream, 0.01))
        try:
            await asyncio.wait_for(ready.wait(), timeout=1)
            self.assertTrue(InlineSudoEditor.password_requested(output[0]))
            self.assertFalse(task.done())
        finally:
            stream.feed_eof()
            await task
        self.assertEqual(len(output), 1)

    async def test_continuous_output_refreshes_before_eof(self):
        from feroku.Modules.Executor import read_stream

        stream = asyncio.StreamReader()
        updates = []
        refreshed = asyncio.Event()

        async def update(text):
            updates.append(text)
            refreshed.set()

        async def produce():
            while not refreshed.is_set():
                stream.feed_data(b"line\n")
                await asyncio.sleep(0.002)

        writer = asyncio.create_task(produce())
        reader = asyncio.create_task(read_stream(update, stream, 0.05))
        try:
            await asyncio.wait_for(refreshed.wait(), timeout=1)
            self.assertFalse(reader.done())
        finally:
            refreshed.set()
            await writer
            stream.feed_data(b"final")
            stream.feed_eof()
            await reader
        self.assertTrue(updates[-1].endswith("final"))
