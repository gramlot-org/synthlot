# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The assistant of the chat drawer: a Claude model that plays the page with the MCP tools of the app.

A chat message starts a conversation turn on a background thread, so the page keeps playing while the
model works. Each tool call goes through the MCP engine of the application on the server loop, inside
a Kajenn operation, as a call of an MCP client does. While the turn runs, one line of status shows what the
assistant does: the first line of the text the model writes before its tool calls, or a phrase for the tool.
The reply replaces the placeholder message and the status line clears.
"""

import json
import threading

import anthropic
from kajenn.mcp import McpEngine

MODELS = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5"}
PLACEHOLDER = "…"
THINKING = "Thinking…"
# The status phrase of a tool, when the model writes no text before its tool calls.
PHASES = {
    "list_tracks": "Reading the song…",
    "list_sounds": "Reading the sounds…",
    "list_instruments": "Reading the instruments…",
    "new_song": "Starting a new song…",
    "set_transport": "Setting the tempo…",
    "set_recorder": "Setting the loop…",
    "add_track": "Adding a track…",
    "set_track": "Writing a track…",
    "clear_track": "Clearing a track…",
    "remove_track": "Removing a track…",
    "add_instrument": "Adding an instrument…",
    "remove_instrument": "Removing an instrument…",
    "select_sound": "Choosing a sound…",
    "add_oscillator": "Designing the sound…",
    "remove_oscillator": "Designing the sound…",
    "set_knobs": "Setting the knobs…",
    "set_master": "Setting the volume…",
    "play_notes": "Playing notes…",
    "play": "Starting playback…",
    "stop": "Stopping…",
}
MAX_TURNS = 16
SYSTEM = """You play a synthesizer page through tools, like a musician at the instrument and a producer.
The page has synthesizer instruments and a multitrack recorder that loops. Each track has its own sound
from the library (see list_sounds). A beat is a quarter note; a bar has `meter` beats.
You can prepare patterns: set the tempo and meter with set_transport, the loop length with set_recorder,
add tracks with add_track, write their notes with set_track, then call play.
You can design sounds: add_instrument, select_sound, add_oscillator and set_knobs.
A sampled sound (list_sounds names them in `sampled`) plays recorded samples: prefer it for acoustic
instruments. It has no oscillators and no envelope knobs.
Use real note names such as C3, Eb4, F#2. Check list_tracks before you change tracks.
Answer briefly, in the language of the user. Do not describe every tool call: the page shows them."""


class Assistant:
    """One conversation of one page. `store` is the PageStore of the page; `application` its Kajenn app."""

    def __init__(self, store, application):
        self.store = store
        self.application = application
        self.history = []
        self.busy = False
        self.engine = McpEngine(router=application.route, channel="mcp", name="synthlot")

    def start(self, text, model):
        """Start a turn on a background thread. The answer is the text of the placeholder message."""
        if self.busy:
            return "I am still working on the previous message."
        self.busy = True
        threading.Thread(target=self.turn, args=(text, model), daemon=True).start()
        return PLACEHOLDER

    def turn(self, text, model):
        """Ask the model, run the tools it calls, and write the reply into the placeholder message."""
        try:
            self.history.append({"role": "user", "content": text})
            client = anthropic.Anthropic()
            tools = self.tools()
            reply = ""
            for _ in range(MAX_TURNS):
                self.status(THINKING)
                # A policy decline is retried on the default fallback model of the server, where one exists.
                response = client.beta.messages.create(
                    model=MODELS.get(model, MODELS["haiku"]), max_tokens=16000, system=SYSTEM, tools=tools,
                    messages=self.history, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
                self.history.append({"role": "assistant", "content": response.content})
                reply = "".join(block.text for block in response.content if block.type == "text")
                if response.stop_reason == "refusal":
                    reply = reply or "The model declined this request."
                    break
                calls = [block for block in response.content if block.type == "tool_use"]
                if not calls:
                    break
                results = []
                for call in calls:
                    self.status(phase(reply, call.name))
                    outcome = self.call_tool(call.name, call.input)
                    results.append({"type": "tool_result", "tool_use_id": call.id, "content": outcome["text"],
                                    "is_error": outcome["isError"]})
                self.history.append({"role": "user", "content": results})
            self.write(reply or "Done.")
        except anthropic.AuthenticationError:
            self.write("No API key: start the server with ANTHROPIC_API_KEY set.")
        except anthropic.APIError as error:
            self.write(f"The model service answered with an error: {error}")
        except Exception as error:  # noqa: BLE001 - the chat shows any failure of the turn
            if "authentication" in str(error).lower():
                self.write("No API key: start the server with ANTHROPIC_API_KEY set.")
            else:
                self.write(f"The turn failed: {error}")
        finally:
            self.status("")
            self.busy = False

    def tools(self):
        """The MCP tools of the application, without `page`: the assistant always plays its own page."""
        listing = self.loop(self.engine.dispatch({"method": "tools/list"}))
        tools = []
        for tool in listing["tools"]:
            if tool["name"] == "list_pages":
                continue
            schema = json.loads(json.dumps(tool["inputSchema"]))
            schema.get("properties", {}).pop("page", None)
            tools.append({"name": tool["name"], "description": tool.get("description", ""), "input_schema": schema})
        return tools

    def call_tool(self, name, arguments):
        payload = {"method": "tools/call",
                   "params": {"name": name, "arguments": dict(arguments, page=self.store.page_id)}}
        result = self.loop(self.engine.dispatch(payload))
        text = "\n".join(part.get("text", "") for part in result.get("content", []))
        return {"text": text, "isError": bool(result.get("isError"))}

    def write(self, text):
        """Replace the text of the last placeholder message of the chat, inside a Kajenn operation."""

        def replace():
            messages = self.store.conversation_messages("main")
            for node in reversed(list(messages.get_nodes())):
                if node.attr.get("role") == "assistant" and node.value == PLACEHOLDER:
                    messages.set_item(node.label, text, _attributes=dict(node.attr))
                    return

        self.loop(self.application.run(replace))

    def status(self, text):
        """Write the status line of the chat, inside a Kajenn operation. An empty text clears it."""
        self.loop(self.application.run(lambda: self.store.data.set_item("chats.main.feedback", text)))

    def loop(self, coroutine):
        """Run a coroutine on the server loop from this thread and wait for its result."""
        return self.application.server.run_on_loop(coroutine)


def phase(reply, tool):
    """The status line for a tool call: the first line of the text of the model, or the phrase of the tool."""
    line = reply.strip().splitlines()[0] if reply.strip() else ""
    return line or PHASES[tool]
