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
# The limits of one turn: steps of the model, tool errors in a row, output tokens, kept exchanges.
MAX_TURNS = 16
MAX_ERRORS = 3
MAX_TOKENS = 8000
MAX_EXCHANGES = 20
SYSTEM = """You are a musician and a producer at a shared synthesizer page. You play it through tools.

# The page
- The page has instruments with keyboards and a multitrack recorder that plays a loop.
- A beat is a quarter note. A bar has `meter` beats. The loop has `bars` x `meter` beats, the same for every track.
- Each track has its own sound from the library, and a list of events.
- An event is {"at": start beat from 0, "length": beats, "notes": ["C3", "E3"], "velocity": 1-127}.
  The notes of one event sound together. Every event must end inside the loop: at + length <= loop beats.
- Each user message comes with the state of the page: the song, its tracks and the sound names.
  Use the track IDs and the sound names of that state. Do not invent them.

# Writing music
- Use real note names: C3, Eb4, F#2. C4 is middle C.
- Registers: bass C1-C3, chords and pads C3-C5, melody C4-C6.
- Chords: three or four notes in close voicing, with smooth voice leading from chord to chord.
- Use the progressions and rhythms of the genre the user asks for. Vary the velocity: accents 100-120,
  other notes 60-90. Leave rests: not every beat needs a note.
- Tempo: ballad 60-80 bpm, pop 90-120, house 120-128, techno 125-140, drum and bass 160-175.
- Meter: 4 for 4/4, 3 for 3/4. Write 6/8 as meter 6, one beat for each eighth note, and halve the bpm.
- For a new idea, call new_song first. Set the tempo and the meter with set_transport and the loop with
  set_recorder before you write the tracks.

# Sounds
- Sampled sounds (`sampled` in list_sounds) play recorded instruments: use them for piano, strings, guitar,
  bass, brass, woodwinds and voices. They have no oscillators and no envelope knobs.
- The synthesizer sounds are for pads, leads, basses and effects. You can shape them with add_oscillator
  and set_knobs.
- The recorder has no drum kit. For percussion use "Taiko Drum" or "Synth Drum", or tell the user.

# Working
- Do the work with the tools, then call play when the user wants to hear it.
- When a tool answers with an error, read it, correct the call and try again.
- Before your tool calls, write one short line that says what you do now, for example "Writing the bass line".
- At the end, answer briefly in the language of the user: what you made and how to change it.
- The user plays the page, not the tools: do not name tools or list the tool calls in your answer.
- The chat shows plain text: write no Markdown, no asterisks and no backticks."""


class Assistant:
    """One conversation of one page. `store` is the PageStore of the page; `application` its Kajenn app."""

    def __init__(self, store, application):
        self.store = store
        self.application = application
        self.history = []
        self.busy = False
        self.cancelled = False
        self.engine = McpEngine(router=application.route, channel="mcp", name="synthlot")

    def start(self, text, model):
        """Start a turn on a background thread. The answer is the text of the placeholder message."""
        if self.busy:
            return "I am still working on the previous message."
        # start runs inside the operation of the chat request, on the server loop: it writes Data directly.
        self.cancelled = False
        self.busy = True
        self.store.data.set_item("assistant.busy", True)
        threading.Thread(target=self.turn, args=(text, model), daemon=True).start()
        return PLACEHOLDER

    def turn(self, text, model):
        """Ask the model, run the tools it calls, and write the reply into the placeholder message.

        The user message carries the state of the page. The turn stops after MAX_TURNS steps, after
        MAX_ERRORS tool errors in a row, or when the user presses Stop; the reply says why.
        """
        try:
            client = anthropic.Anthropic()
            tools = self.tools()
            self.history.append({"role": "user", "content": [{"type": "text", "text": text},
                                                             {"type": "text", "text": self.page_state()}]})
            self.history = trimmed(self.history, MAX_EXCHANGES)
            reply, ending, errors = "", "", 0
            for _ in range(MAX_TURNS):
                if self.cancelled:
                    ending = "Stopped."
                    break
                self.status(THINKING)
                # A policy decline is retried on the default fallback model of the server, where one exists.
                # The system prompt and the tools do not change: the cache keeps them between requests.
                response = client.beta.messages.create(
                    model=MODELS[model], max_tokens=MAX_TOKENS, tools=tools, messages=self.history,
                    system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default")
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
                    errors = errors + 1 if outcome["isError"] else 0
                    results.append({"type": "tool_result", "tool_use_id": call.id, "content": outcome["text"],
                                    "is_error": outcome["isError"]})
                self.history.append({"role": "user", "content": results})
                if errors >= MAX_ERRORS:
                    ending = f"I stopped after {MAX_ERRORS} tool errors in a row: {outcome['text']}"
                    break
            else:
                ending = f"I stopped after {MAX_TURNS} steps: the work is not complete. Ask me to go on."
            self.write("\n\n".join(part for part in (reply, ending) if part) or "Done.")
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
            self.set_busy(False)

    def page_state(self):
        """The state of the page as text: the song and its tracks, and the names of the sounds."""
        song = self.call_tool("list_tracks", {})["text"]
        sounds = json.loads(self.call_tool("list_sounds", {})["text"])
        sampled = set(sounds["sampled"])
        synths = [name for name in sounds["sounds"] if name not in sampled]
        return (f"State of the page.\nSong: {song}\nSynthesizer sounds: {', '.join(synths)}\n"
                f"Sampled sounds: {', '.join(sounds['sampled'])}")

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
        # The cache breakpoint on the last tool keeps the list of tools between requests.
        tools[-1]["cache_control"] = {"type": "ephemeral"}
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

    def stop(self):
        """Stop the turn before its next step. The reply says that it stopped."""
        self.cancelled = True

    def set_busy(self, busy):
        """Write `assistant.busy` of the page from the thread of the turn: Stop shows while a turn runs."""
        self.busy = busy
        self.loop(self.application.run(lambda: self.store.data.set_item("assistant.busy", busy)))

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


def trimmed(history, exchanges):
    """The history from the start of the last `exchanges` user messages. A user message starts an exchange
    when its first block is text: tool results never start one, so a tool call keeps its result."""
    starts = [index for index, message in enumerate(history)
              if message["role"] == "user" and message["content"][0]["type"] == "text"]
    return history[starts[-exchanges]:] if len(starts) > exchanges else history
