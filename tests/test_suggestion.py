"""Run against a real A0 Lite checkout, with disposable state and no network."""

import asyncio
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[1]
APP = Path(os.getenv("A0LITE_APP", Path.home() / ".a0lite/app"))
sys.path.insert(0, str(APP.resolve() / "a0lite"))
NAME = "terminallylazy/prompt_suggestion"
SUGGESTION = "Run the tests for the parser"


def setUpModule():
    global agent, box, chat, llm, ui, suggestion
    home = Path(unittest.enterModuleContext(tempfile.TemporaryDirectory()))
    unittest.enterModuleContext(patch.dict(os.environ, A0LITE_HOME=str(home), HOME=str(home)))
    os.environ.pop("A0LITE_SESSION", None)
    folder = home / "config/.a0lite/plugins" / NAME
    folder.parent.mkdir(parents=True)
    folder.symlink_to(PLUGIN)
    from core import config, extensions, plugins, ui
    assert NAME in plugins.found() and NAME not in {p.name for p in plugins.enabled()}
    settings = {"plugins": {NAME: True}, "provider": "mock", "model": "test",
                "providers": {"mock": {"url": "https://invalid.test", "api": "mock", "key": ""}}}
    config.save(settings)
    extensions.load()
    from extensions import agent, chat, input as box, llm
    from plugins.terminallylazy.prompt_suggestion.extensions import suggestion


class Composer(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.screen = self.enterContext(patch.object(ui, "terminal", io.StringIO()))
        self.enterContext(patch("os.get_terminal_size", return_value=os.terminal_size((80, 24))))
        self.enterContext(patch("extensions.progress.begin"))
        self.enterContext(patch.dict(llm.APIS, mock=self.provider))
        box.history.clear()
        self.target = box.Box(history=box.history)
        box.boxes[:] = [self.target]
        agent.messages[:] = [{"role": "system", "content": "private instructions"}]
        self.samples = []
        self.prediction = SUGGESTION

    async def asyncTearDown(self):
        chat.end()
        box.boxes.clear()

    async def provider(self, provider, model, messages, on_text, tools):
        llm.usage.clear()
        if tools is not None:
            llm.usage["total_tokens"] = 123
            return {"role": "assistant", "content": "Parser fixed. Want me to test it?"}
        self.samples.append(messages)
        llm.usage["total_tokens"] = 10
        if isinstance(self.prediction, Exception):
            raise self.prediction
        text = await self.prediction() if callable(self.prediction) else self.prediction
        on_text(text)
        return {"role": "assistant", "content": text}

    async def turn(self, text="Fix the parser", wait=True):
        box.history.append(text)
        await agent.turn(text)
        if wait and suggestion.running:
            await suggestion.running

    async def test_preview_is_not_input(self):
        agent.attach({"type": "text", "text": "private attachment"})
        await self.turn()
        self.assertEqual(len(self.samples), 1)
        instruction, exchange = self.samples[0]
        self.assertIn("under 20 words", instruction["content"])
        self.assertEqual(json.loads(exchange["content"]), {"user": "Fix the parser", "assistant": agent.messages[-1]["content"]})
        self.assertEqual(llm.usage, {"total_tokens": 123})
        self.assertEqual(len(agent.messages), 3)
        shown = box.CODE.sub("", self.screen.getvalue())
        self.assertIn(SUGGESTION, shown)
        self.assertIn("Tab Accept  Esc Dismiss", shown)
        self.assertEqual(self.target.text, "")
        box.press(self.target, "enter")
        self.assertFalse(self.target.done)
        box.press(self.target, "tab")
        self.assertEqual(self.target.text, SUGGESTION)
        self.assertEqual(self.target.cursor, len(SUGGESTION))
        self.assertFalse(self.target.done)
        self.assertEqual(box.history, ["Fix the parser"])
        if "undo" in box.KEYS.values():
            box.press(self.target, "undo")
            self.assertEqual(self.target.text, "")
            box.press(self.target, "redo")
        box.insert(self.target, " please")
        box.press(self.target, "enter")
        self.assertEqual(self.target.result, SUGGESTION + " please")

    async def test_preview_after_interactive_answer(self):
        from core import kernel

        box.history.append("Fix the parser")
        turn = await kernel.answer(box.history[-1])
        await turn
        if suggestion.running:
            await suggestion.running
        self.assertIn(SUGGESTION, box.CODE.sub("", self.screen.getvalue()))
        box.press(self.target, "tab")
        self.assertEqual(self.target.text, SUGGESTION)
        self.assertFalse(self.target.done)

    async def test_escape_typing_and_command_completion(self):
        await self.turn()
        box.press(self.target, "escape")
        box.press(self.target, "tab")
        self.assertEqual(self.target.text, "")
        await self.turn()
        box.insert(self.target, "/hel")
        box.press(self.target, "tab")
        self.assertEqual(self.target.text.strip(), "/help")
        box.press(self.target, "cancel")
        box.press(self.target, "tab")
        self.assertEqual(self.target.text, "")

    async def test_no_sample_for_draft_dialog_external_or_image_only(self):
        box.insert(self.target, "my draft")
        await self.turn()
        self.assertEqual(self.target.text, "my draft")
        box.press(self.target, "cancel")
        box.boxes.append(box.Box(label="Secret", secret=True))
        await self.turn()
        box.boxes.pop()
        await agent.turn("[system] Background session 0 has finished")
        await self.turn("[Image]")
        box.boxes.clear()
        await self.turn()
        self.assertFalse(self.samples)

    async def test_typing_while_waiting_cancels_and_never_restores_ghost(self):
        self.prediction = asyncio.Event().wait
        await self.turn(wait=False)
        task = suggestion.running
        await asyncio.sleep(0)
        box.insert(self.target, "x")
        box.press(self.target, "backspace")
        with self.assertRaises(asyncio.CancelledError):
            await task
        box.press(self.target, "tab")
        self.assertEqual(self.target.text, "")
        self.assertEqual(llm.usage, {"total_tokens": 123})

    async def test_codex_adapter_sends_only_prediction_instructions_without_tools(self):
        bodies = []

        async def events(provider, path, body):
            bodies.append(body)
            yield {"type": "response.output_text.delta", "delta": SUGGESTION}

        provider = llm.Provider("demo", "", "", api="codex", body={"instructions": "chat", "tools": [{"type": "web_search"}]})
        with patch.object(llm, "current", return_value=(provider, "test")), patch.object(llm, "events", events):
            self.assertEqual(await suggestion.predict("test", "ready"), SUGGESTION)
        self.assertNotIn("tools", bodies[0])
        self.assertIn("Predict", bodies[0]["input"][0]["content"])
        self.assertIn("tools", provider.body)

    async def test_latest_turn_wins_even_if_cancel_is_ignored(self):
        started, release = asyncio.Event(), asyncio.Event()

        async def late():
            started.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                await release.wait()
            return "stale"

        self.prediction = late
        await self.turn(wait=False)
        older = suggestion.running
        await asyncio.wait_for(started.wait(), 1)
        self.prediction = "newer"
        await self.turn("Test the parser")
        release.set()
        await older
        box.press(self.target, "tab")
        self.assertEqual(self.target.text, "newer")
        self.assertEqual(llm.usage, {"total_tokens": 123})

    async def test_failure_timeout_and_chat_change_are_silent(self):
        self.prediction = RuntimeError("private provider error")
        await self.turn()
        with patch.object(suggestion, "TIMEOUT", 0.01):
            self.prediction = asyncio.Event().wait
            await self.turn()
        self.assertNotIn("private provider error", self.screen.getvalue())
        self.assertNotIn("Tab Accept", box.CODE.sub("", self.screen.getvalue()))
        self.assertEqual(len(self.samples), 2)
        self.assertEqual(llm.usage, {"total_tokens": 123})
        self.prediction = SUGGESTION
        await self.turn()
        chat.end()
        box.press(self.target, "tab")
        self.assertEqual(self.target.text, "")

    def test_filter(self):
        for text in ("", "...", "—", "/exit", "x\x1b[2Jy", "x\ny", "[Image #2]", "[Pasted 12kb]",
                     "Delegated task finished", "FIX the parser", "word " * 20, "x" * 181):
            with self.subTest(text=text):
                self.assertEqual(suggestion.offerable(text, "Fix the parser"), "")
        self.assertEqual(suggestion.offerable("  运行测试  ", ""), "运行测试")


if __name__ == "__main__":
    unittest.main()
