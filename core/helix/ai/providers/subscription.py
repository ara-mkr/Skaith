"""Use an AI subscription through the vendor's own command-line app."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from pydantic import BaseModel

from helix.ai.providers.adapters import schema_instruction, split_system
from helix.ai.providers.base import LLMResponse, Message

WINDOWS = os.name == "nt"
# A desktop app started from the Finder does not inherit the shell's PATH.
_EXTRA_PATHS = (
    ("~/.local/bin", "~/AppData/Roaming/npm")
    if WINDOWS
    else ("~/.local/bin", "~/.grok/bin", "/opt/homebrew/bin", "/usr/local/bin", "~/.npm-global/bin")
)
_KEEP_ENV = ("HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "TMPDIR", "TERM", "SHELL",
             "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES",
             "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP",
             "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "SSL_CERT_FILE")  # fmt: skip
_KEEP_PREFIX = ("CLAUDE_", "ANTHROPIC_", "CODEX_", "OPENAI_", "GROK_", "XAI_", "MUSE_", "META_")
_NO_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no black box flashing up on Windows
_SHELL_SIGNS = re.compile(r'[&|<>^%!"\r\n]')


class SubscriptionError(RuntimeError):
    """The vendor's app could not answer. The message is safe to show."""


def search_path() -> str:
    extra = [str(Path(p).expanduser()) for p in _EXTRA_PATHS]
    return os.pathsep.join([os.environ.get("PATH", ""), *extra])


def check_arguments(path: str, args: list[str]) -> None:
    """npm installs a `.cmd` file on Windows, and Windows reads its arguments as shell text."""
    if path.lower().endswith((".cmd", ".bat")) and any(_SHELL_SIGNS.search(a) for a in args):
        raise SubscriptionError("That model name has characters Windows cannot pass on safely")


def child_environment() -> dict[str, str]:
    """Only what the vendor's app needs to start and find its own login."""
    env = {
        k: v for k, v in os.environ.items() if k.upper() in _KEEP_ENV or k.startswith(_KEEP_PREFIX)
    }
    return {**env, "PATH": search_path()}


class SubscriptionProvider:
    """Shared plumbing for the vendor apps."""

    provider_name = ""
    default_model = ""
    label = ""
    binary = ""
    sign_in = ""

    def __init__(self, *, timeout_seconds: float = 300.0) -> None:
        self._timeout = timeout_seconds

    @classmethod
    def path(cls) -> str | None:
        return shutil.which(cls.binary, path=search_path())

    @classmethod
    def signed_in(cls) -> bool:
        raise NotImplementedError

    @classmethod
    def _ask_status(cls, *args: str) -> subprocess.CompletedProcess[str] | None:
        path = cls.path()
        if path is None:
            return None
        try:
            return subprocess.run(  # noqa: S603
                [path, *args],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                creationflags=_NO_CONSOLE,
                timeout=15,
                check=False,
                env=child_environment(),
                stdin=subprocess.DEVNULL,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None

    def _run(self, args: list[str], prompt: str, folder: str) -> str:
        path = self.path()
        if path is None:
            raise SubscriptionError(f"{self.label} is not installed on this computer")
        check_arguments(path, args)
        try:
            done = subprocess.run(  # noqa: S603
                [path, *args],
                input=prompt,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                creationflags=_NO_CONSOLE,
                timeout=self._timeout,
                check=False,
                cwd=folder,
                env=child_environment(),
            )
        except subprocess.TimeoutExpired as exc:
            raise SubscriptionError(f"{self.label} took too long to answer") from exc
        except OSError as exc:
            raise SubscriptionError(f"{self.label} could not be started") from exc
        if not done.stdout.strip():
            raise SubscriptionError(f"{self.label} gave no answer. {self.sign_in}")
        return done.stdout

    def _response(self, text: str, model: str, tokens: tuple[int, int], t0: float) -> LLMResponse:
        if not text.strip():
            raise SubscriptionError(f"{self.label} gave an empty answer")
        return LLMResponse(
            provider=self.provider_name,
            model=model or self.default_model,
            text=text,
            input_tokens=tokens[0],
            output_tokens=tokens[1],
            latency_ms=(time.perf_counter() - t0) * 1000.0,
            cost_usd=0.0,  # covered by the plan; it counts towards the plan's own limits
        )


class ClaudePlanProvider(SubscriptionProvider):
    """Claude Pro, Max or Team through the Claude Code app."""

    provider_name = "claude_plan"
    default_model = "opus"
    label = "Claude Code"
    binary = "claude"
    sign_in = "Open Terminal, run claude and sign in, then try again."

    @classmethod
    def signed_in(cls) -> bool:
        status = cls._ask_status("auth", "status")
        try:
            return bool(status and json.loads(status.stdout).get("loggedIn"))
        except (ValueError, AttributeError):
            return False

    def complete(
        self,
        messages: list[Message],
        schema: type[BaseModel] | None = None,
        *,
        model: str | None = None,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        system, chat = split_system(messages)
        args = ["-p", "--output-format", "json", "--model", model or self.default_model,
                "--tools", "", "--safe-mode", "--restricted", "--strict-mcp-config",
                "--no-session-persistence"]  # fmt: skip
        rules = (system + schema_instruction(schema)).strip() or "Be helpful."
        with tempfile.TemporaryDirectory(prefix="quant-ai-") as folder:
            if WINDOWS:  # too long and too full of quotes for a Windows command line
                (Path(folder) / "rules.txt").write_text(rules, encoding="utf-8")
                args += ["--system-prompt-file", "rules.txt"]
            else:
                args += ["--system-prompt", rules]
            raw = self._run(args, _transcript(chat), folder)
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise SubscriptionError("Claude Code gave an answer that could not be read") from exc
        text = str(data.get("result") or "")
        if data.get("is_error"):
            if "authenticat" in text.lower() or "login" in text.lower():
                raise SubscriptionError(f"Claude Code is signed out. {self.sign_in}")
            raise SubscriptionError(f"Claude Code could not answer: {text[:160]}")
        usage = data.get("usage") or {}
        read = sum(
            int(usage.get(k) or 0)
            for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        )
        tokens = (read, int(usage.get("output_tokens") or 0))
        return self._response(text, model or "", tokens, t0)


class ChatGPTPlanProvider(SubscriptionProvider):
    """ChatGPT Plus, Pro or Business through the Codex app."""

    provider_name = "chatgpt_plan"
    default_model = "plan default"
    label = "Codex"
    binary = "codex"
    sign_in = "Open Terminal, run codex login, then try again."

    @classmethod
    def signed_in(cls) -> bool:
        status = cls._ask_status("login", "status")
        said = f"{status.stdout}{status.stderr}" if status else ""
        return bool(status and status.returncode == 0 and "Logged in" in said)

    def complete(
        self,
        messages: list[Message],
        schema: type[BaseModel] | None = None,
        *,
        model: str | None = None,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        system, chat = split_system(messages)
        args = ["exec", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config",
                "--ignore-rules", "--sandbox", "read-only", "--json",
                "--disable", "shell_tool", "--disable", "apps", "--disable", "plugins"]  # fmt: skip
        if model and model != self.default_model:
            args += ["--model", model]
        prompt = (
            f"{system}{schema_instruction(schema)}\n\nAnswer directly. Do not use any tool."
            f"\n\n{_transcript(chat)}"
        )
        with tempfile.TemporaryDirectory(prefix="quant-ai-") as folder:
            raw = self._run([*args, "-"], prompt, folder)
        text, tokens, problem = "", (0, 0), ""
        for line in raw.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue  # log lines are mixed into the stream
            if not isinstance(event, dict):
                continue
            item = event.get("item") or {}
            if item.get("type") == "agent_message":
                text = str(item.get("text") or "")
            elif event.get("type") in {"error", "turn.failed"}:
                detail = event.get("error") or {}
                problem = str(event.get("message") or detail.get("message") or "unknown problem")
            elif event.get("type") == "turn.completed":
                usage = event.get("usage") or {}
                tokens = (
                    int(usage.get("input_tokens") or 0),
                    int(usage.get("output_tokens") or 0),
                )
        if not text and problem:
            raise SubscriptionError(f"Codex could not answer: {problem[:160]}")
        return self._response(text, model or "", tokens, t0)


class GrokPlanProvider(SubscriptionProvider):
    """SuperGrok or X Premium through xAI's own Grok app."""

    provider_name = "grok_plan"
    default_model = "plan default"
    label = "Grok"
    binary = "grok"
    sign_in = "Open Terminal, run grok login, then try again."

    @classmethod
    def signed_in(cls) -> bool:
        # There is no status command. The list of models opens by saying when nobody is signed in.
        status = cls._ask_status("models", "--no-auto-update")
        said = f"{status.stdout}{status.stderr}".lower() if status else ""
        return bool(status and status.returncode == 0 and "not authenticated" not in said)

    def complete(
        self,
        messages: list[Message],
        schema: type[BaseModel] | None = None,
        *,
        model: str | None = None,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        args = ["--prompt-file", "prompt.txt", "--output-format", "json", "--max-turns", "1",
                "--tools", "", "--permission-mode", "dontAsk", "--sandbox", "strict",
                "--disable-web-search", "--no-subagents", "--no-memory", "--no-plan",
                "--no-auto-update"]  # fmt: skip
        if model and model != self.default_model:
            args += ["--model", model]
        with tempfile.TemporaryDirectory(prefix="quant-ai-") as folder:
            _write_prompt(folder, messages, schema)
            raw = self._run(args, "", folder)
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise SubscriptionError("Grok gave an answer that could not be read") from exc
        if data.get("type") == "error":
            problem = str(data.get("message") or "unknown problem")
            if any(w in problem.lower() for w in ("authenticat", "sign in", "log in", "login")):
                raise SubscriptionError(f"Grok is signed out. {self.sign_in}")
            raise SubscriptionError(f"Grok could not answer: {problem[:160]}")
        usage = data.get("usage") or {}
        read = sum(
            int(usage.get(k) or 0)
            for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        )
        tokens = (read, int(usage.get("output_tokens") or 0))
        return self._response(str(data.get("text") or ""), model or "", tokens, t0)


class MusePlanProvider(SubscriptionProvider):
    """A Muse Code subscription, which Meta only allows through its own Muse Code app.

    Written from Meta's documentation of 31 December 2026 and not yet tried with a real account.
    """

    provider_name = "muse_plan"
    default_model = "plan default"
    label = "Muse Code"
    binary = "muse"
    sign_in = "Open Terminal, run muse, type /login, then try again."

    @classmethod
    def signed_in(cls) -> bool:
        status = cls._ask_status("usage")  # reads the plan's limits without asking a model
        return bool(status and status.returncode == 0)

    def complete(
        self,
        messages: list[Message],
        schema: type[BaseModel] | None = None,
        *,
        model: str | None = None,
    ) -> LLMResponse:
        t0 = time.perf_counter()
        # Contributor mode would let Meta train on what is sent, and it is on by default.
        args = ["exec", "--prompt-file", "prompt.txt", "--max-model-steps", "1",
                "--approval-mode", "untrusted", "--sandbox-network", "restricted",
                "--contributor-mode", "off", "--no-session-log", "--workspace", "."]  # fmt: skip
        if model and model != self.default_model:
            args += ["--model", model]
        with tempfile.TemporaryDirectory(prefix="quant-ai-") as folder:
            _write_prompt(folder, messages, schema)
            text = self._run(args, "", folder)
        return self._response(text.strip(), model or "", (0, 0), t0)


def _write_prompt(folder: str, messages: list[Message], schema: type[BaseModel] | None) -> None:
    """For the apps that take one prompt from a file, where it is not seen in a process list."""
    system, chat = split_system(messages)
    text = (
        f"{system}{schema_instruction(schema)}\n\nAnswer directly. Do not use any tool."
        f"\n\n{_transcript(chat)}"
    )
    (Path(folder) / "prompt.txt").write_text(text, encoding="utf-8")


def _transcript(chat: list[dict[str, str]]) -> str:
    """The vendor apps take one prompt, so earlier turns are written out in order."""
    if len(chat) == 1:
        return chat[0]["content"]
    names = {"user": "USER", "assistant": "YOU"}
    return "\n\n".join(f"{names[m['role']]}: {m['content']}" for m in chat)


_PLAN_NAMES = {
    "claude_plan": "Claude",
    "chatgpt_plan": "ChatGPT",
    "grok_plan": "Grok",
    "muse_plan": "Muse",
}


def model_label(provider: str, model: str) -> str:
    """How a model is named on screen, and how its ideas are signed."""
    if provider in _PLAN_NAMES:
        name = "" if model in {"", "plan default"} else f" {model}"
        return f"{_PLAN_NAMES[provider]}{name} (your plan)"
    return model or provider


PLANS: dict[
    str,
    type[ClaudePlanProvider]
    | type[ChatGPTPlanProvider]
    | type[GrokPlanProvider]
    | type[MusePlanProvider],
] = {
    "claude_plan": ClaudePlanProvider,
    "chatgpt_plan": ChatGPTPlanProvider,
    "grok_plan": GrokPlanProvider,
    "muse_plan": MusePlanProvider,
}
