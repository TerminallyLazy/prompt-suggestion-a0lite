[![A0 Lite Plugin](https://api.agent-zero.ai/lite/plugins/badge.svg?repo=terminallylazy/prompt-suggestion-a0lite)](https://www.agent-zero.ai/p/lite/plugins/?repo=terminallylazy/prompt-suggestion-a0lite)

# Prompt Suggestion for A0 Lite

After a successful interactive reply, the plugin can show one dim follow-up in the empty composer. **Tab** turns it into an editable draft. **Esc** dismisses it. Typing your own text or recalling a previous message dismisses it too. Enter never sends a preview. After accepting, edit and send as usual. On A0 Lite 0.11.0 and later, Ctrl+Z undoes acceptance.

## Install

Requires A0 Lite 0.10.1 or later. No extra packages or credentials. If you already have `terminallylazy/prompt_suggestion` bundled or installed locally, skip the first two commands.

Run these in A0 Lite, one at a time:

```text
/plugins check TerminallyLazy/prompt-suggestion-a0lite
/plugins install TerminallyLazy/prompt-suggestion-a0lite
/plugins on terminallylazy/prompt_suggestion
```

The plugin starts **off** because it uses an extra model request. To disable it, run `/plugins off terminallylazy/prompt_suggestion`. If you toggle it from a shell, run `/reload` in the open session.

## Try it

Ask “Before writing a CSV parser, ask me whether to include tests.” After the reply, leave the input empty for a few seconds. Look for **Tab Accept** and **Esc Dismiss**. The model can return nothing, especially when the task is already complete.

## What goes to the model

Enabling this can cost **one additional request per eligible turn** to your current provider and model. It sends the prediction instruction, up to the first 2,000 characters of the submitted prompt (without paste/image markers), and up to the last 4,000 characters of the final answer. It doesn't send the chat's system prompt, tool results, or separate attachments. Text quoted in the prompt or answer is still included.

The request runs in the background, without tools or retries. A new turn, typing, or a chat change discards the old prediction. The plugin stops waiting after 12 seconds; the provider may still charge for a started request. No suggestion is shown on failure or when the model returns no useful next step. Previews are never added to conversation history. To customize the prediction instruction, override `prompts/prompt-suggestion.md` in an A0 Lite config root.

## Test

Run `~/.a0lite/app/.venv/bin/python -B tests/test_suggestion.py` from this directory. Set `A0LITE_APP` to a checkout root to test a fork instead. The tests use temporary state and simulated provider responses.

Inspired by [T3 Code's prompt suggestion behavior](https://github.com/pingdotgg/t3code/blob/main/packages/provider-core/src/server/promptSuggestion.ts).
