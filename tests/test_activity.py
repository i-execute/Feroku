import unittest
from unittest.mock import AsyncMock, Mock

from feroku.dispatcher import CommandDispatcher
from feroku.loader import Modules


class ActivityTests(unittest.IsolatedAsyncioTestCase):
    async def test_commands_emit_metadata_without_arguments(self):
        manager = Modules.__new__(Modules)
        manager._activity_listeners = set()
        events = []

        def record(kind, **fields):
            events.append((kind, fields))

        manager.subscribe_activity(record)
        manager.subscribe_activity(record)
        dispatcher = CommandDispatcher.__new__(CommandDispatcher)
        dispatcher._modules = manager
        failed = AsyncMock()
        for error in (None, ValueError("private")):
            await dispatcher.future_dispatcher(
                AsyncMock(side_effect=error), ".test private", failed, activity=("test", "Example")
            )
        failed.assert_awaited_once()
        self.assertEqual(
            [kind for kind, _ in events],
            ["command_started", "command_finished", "command_started", "command_failed"],
        )
        self.assertNotIn("private", repr(events))
        self.assertGreaterEqual(events[-1][1]["elapsed_ms"], 0)
        manager.unsubscribe_activity(record)
        manager.emit_activity("form_opened")
        self.assertEqual(len(events), 4)

    async def test_listener_failure_does_not_break_dispatch(self):
        manager = Modules.__new__(Modules)
        good = Mock()
        manager._activity_listeners = {Mock(side_effect=ValueError()), good}
        with self.assertLogs("feroku.loader", level="ERROR"):
            manager.emit_activity("inline_input")
        good.assert_called_once_with("inline_input")
