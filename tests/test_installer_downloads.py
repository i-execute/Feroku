import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import requests

from feroku import system_ui
from feroku.Modules.Installer import Installer


REPO = "https://raw.githubusercontent.com/example/modules/main"


def response(text, status=200):
    result = requests.Response()
    result.status_code = status
    result._content = text.encode()
    result.encoding = "utf-8"
    return result


class InstallerDownloadTests(unittest.IsolatedAsyncioTestCase):
    def test_module_list_grid_and_pagination(self):
        installer = Installer()
        installer.config["MODULE_REPOSITORIES"] = [REPO]
        entries = [{"name": f"Module{i}", "url": f"https://example/{i}.py"} for i in range(32)]
        _, first = installer._modules_markup(REPO, entries, 0)
        self.assertEqual([len(row) for row in first[:5]], [3, 3, 3, 3, 3])
        self.assertEqual(first[0][0]["args"], (REPO, "Module0", "https://example/0.py", 0))
        self.assertEqual(first[5][0]["text"], "1/3")
        self.assertEqual(first[5][1]["args"], (REPO, 1))
        _, last = installer._modules_markup(REPO, entries, 99)
        self.assertEqual([button["text"] for button in last[0]], ["Module30", "Module31"])
        self.assertEqual(last[1][1]["text"], "3/3")
        self.assertEqual(last[0][0]["args"][-1], 2)
        self.assertEqual(last[-2][0]["callback"], installer._inline__install_all)

    async def test_direct_install_resolves_each_time_and_retains_origin(self):
        installer = Installer()
        installer.load_module = AsyncMock(return_value=True)
        message = SimpleNamespace(message=".dlm https://github.com/example/modules/blob/main/Demo.py")
        with (
            patch.object(system_ui, "answer", return_value=message),
            patch.object(requests, "get", side_effect=[
                response("a" * 40), response("first"),
                response("b" * 40), response("second"),
            ]) as get,
        ):
            await installer.dlm(message)
            await installer.dlm(message)
        for index, (sha, source) in enumerate((("a", "first"), ("b", "second"))):
            self.assertEqual(
                get.call_args_list[index * 2 + 1].args[0],
                f"https://raw.githubusercontent.com/example/modules/{sha * 40}/Demo.py",
            )
            call = installer.load_module.await_args_list[index]
            self.assertEqual(call.args[0], source)
            self.assertEqual(call.kwargs["origin"], REPO + "/Demo.py")

    async def test_manifest_is_fresh_and_uses_one_revision(self):
        installer = Installer()
        with patch.object(requests, "get", side_effect=[
            response("a" * 40), response("A\nA.py\nB.py"),
            response("b" * 40), response("C.py"),
        ]) as get:
            first = await installer._get_repo_modules(REPO)
            second = await installer._get_repo_modules(REPO)
        self.assertEqual([m["name"] for m in first], ["A", "B"])
        self.assertEqual([m["name"] for m in second], ["C"])
        for index, entries in enumerate((first, second)):
            manifest = get.call_args_list[2 * index + 1].args[0]
            for entry in entries:
                self.assertEqual(entry["download_url"], manifest.replace("full.txt", entry["name"] + ".py"))

    async def test_install_stops_after_timeout(self):
        installer = Installer()
        installer.load_module = AsyncMock(return_value=True)
        counts = {}

        def get(url, **kwargs):
            name = url.rsplit("/", 1)[-1]
            counts[name] = counts.get(name, 0) + 1
            if name == "B.py" or counts[name] == 1 and name in ("full.txt", "A.py"):
                raise requests.Timeout()
            return response("A\nB\nC\nD\nE" if name == "full.txt" else name)

        with (
            patch.object(requests, "get", side_effect=get),
            patch("asyncio.sleep", new_callable=AsyncMock),
            patch.object(system_ui, "edit") as edit,
            self.assertLogs(level="WARNING"),
        ):
            await installer._inline__install_all(Mock(), "https://example.org/modules")
        self.assertEqual(counts, {"full.txt": 2, "A.py": 2, "B.py": 3})
        loaded = [call.args[0] for call in installer.load_module.await_args_list]
        self.assertEqual(loaded, ["A.py"])
        self.assertIn("1 of 5", edit.await_args.args[2])
        self.assertIn("B", edit.await_args.args[2])

    async def test_missing_file_is_not_retried(self):
        with patch.object(requests, "get", return_value=response("missing", 404)) as get:
            with self.assertRaises(requests.HTTPError):
                await Installer()._download_text(REPO + "/missing.py")
            get.assert_called_once()

    async def test_install_in_manifest_order(self):
        installer = Installer()
        call = Mock()
        events = []

        async def edit(module, target, text, **kwargs):
            self.assertIs(target, call)
            events.append(text)

        async def download(entry):
            events.append("download " + entry["name"])
            return entry["name"]

        async def install(source, target, **kwargs):
            self.assertIs(target, call)
            events.append(("install " + source, kwargs["_progress"]))
            return True

        with (
            patch.object(installer, "_download_text", return_value="Zed\nAlpha\nMiddle"),
            patch.object(installer, "_download_module", side_effect=download),
            patch.object(installer, "load_module", side_effect=install),
            patch.object(system_ui, "edit", side_effect=edit),
        ):
            await installer._inline__install_all(call, "https://example.org/modules")
        expected = []
        for index, name in enumerate(("Zed", "Alpha", "Middle"), 1):
            expected.extend([
                "download " + name,
                ("install " + name, (index, 3)),
            ])
        self.assertEqual(events[1:-1], expected)
        self.assertEqual(events[-1], installer.strings["dlmall_done"].format(3))

    async def test_failed_install_blocks_next_download(self):
        installer = Installer()
        with (
            patch.object(installer, "_download_text", return_value="Zed\nAlpha"),
            patch.object(installer, "_download_module", return_value="source") as download,
            patch.object(installer, "load_module", return_value=False),
            patch.object(system_ui, "edit") as edit,
        ):
            await installer._inline__install_all(Mock(), "https://example.org/modules")
        download.assert_awaited_once()
        self.assertIn("Stopped at Zed", edit.await_args.args[2])

    async def test_progress_copies_every_command_with_current_prefix(self):
        installer = Installer()
        installer.get_prefix = lambda: "!"
        module = SimpleNamespace(
            strings={"name": "Demo", "_cls_doc": "Save <text> & links"},
            commands={f"test{i}": None for i in range(7)},
        )
        text = installer._install_progress(module, 16, 65, "@example")
        self.assertIn("Installing 16/65", text)
        self.assertIn("<blockquote>Save &lt;text&gt; &amp; links</blockquote>", text)
        from feroku.inline.types import InlineMessage

        call = Mock(spec=InlineMessage)
        call.edit = AsyncMock()
        await system_ui.edit(installer, call, text, copy_buttons=True)
        card = call.edit.await_args.kwargs["rich_html"]
        self.assertEqual(card.count('type="copy_text"'), 8)
        for index in range(7):
            self.assertIn(f'text="!test{index}"', card)
        installer.config["RICH_MODE"] = False
        await system_ui.edit(installer, call, text, copy_buttons=True)
        plain = call.edit.await_args.args[0]
        self.assertNotIn("<tg-button", plain)
        self.assertIn("<code>!test6</code>", plain)
        self.assertIn("@example", text)

    async def test_slow_download_updates_same_form(self):
        installer = Installer()
        call = Mock()
        with (
            patch("asyncio.wait", new_callable=AsyncMock, return_value=(set(), set())),
            patch.object(installer, "_download_module", return_value="source"),
            patch.object(system_ui, "edit") as edit,
        ):
            result = await installer._download_for_install(call, {"name": "Demo"}, 16, 65)
        self.assertEqual(result, "source")
        self.assertIs(edit.await_args.args[1], call)
        self.assertIn("Downloading 16/65", edit.await_args.args[2])
        self.assertIn("Demo", edit.await_args.args[2])
