# gramlot-synth

A shared Web Audio synthesizer. Gramlot builds the page, Kajenn serves it, and MCP clients
can play it.

One room holds many instruments. Each instrument is one synthesizer with its sound, its knobs
and its held notes. A browser window shows a panel for each instrument it owns. It plays the
sound of every instrument in the room. The browser plays the sound. The server holds only the
state of the room.

## Start

```sh
uv venv && uv pip install -e .
.venv/bin/gramlot-synth
```

Open <http://127.0.0.1:8790/synth/pages/>. The default port is 8790. Other options go to
`kajenn serve`, for example `--port 9000` or `--reload`.

Click **Enable audio** or a key: a browser starts audio only after a user gesture.

## Play

- Click a panel to give it the computer keys. `A W S E D F T G Y H U J K O L P ;` play C4 to E5.
- Hold Shift to keep notes. Release Shift to release them.
- Press Z or X to move the instrument one octave down or up.
- Select a sound in the **Sounds** drawer: it goes to the focused instrument.
- Edit the oscillators of the focused instrument in the **Sound** drawer. Save the result under a name.
- **Add instrument** adds a panel to this window. **Remove** removes it.
- The mixer row shows every instrument of the room. Its mute switch and volume act only in this window.

Open the page in a second window or on a second computer: both windows play the same room.

## MCP

The MCP endpoint is `http://127.0.0.1:8790/synth/_meta/mcp` (Streamable HTTP). Add this URL to
the MCP client as an HTTP server.

| Tool | What it does |
| --- | --- |
| `list_instruments` | The instruments of the room: ID, name, owner, sound, held notes |
| `list_sounds` | The names of the sounds of the library |
| `add_instrument` | A new instrument owned by the MCP client |
| `remove_instrument` | Remove an instrument from the room |
| `select_sound` | Load a sound of the library into an instrument |
| `set_knobs` | Set sound, oscillator and keyboard knobs |
| `play_notes` | Play notes together for a duration, for example `["C4", "E4", "G4"]` |
| `stop` | Release the held notes of one instrument or of all |

A wrong argument comes back as a tool error with a message the client can correct.

## How it works

- `room.py`: the shared store of the room, a Gramlot `PageStore`. The MCP tools and the pages write it.
- `pages/index.py`: the page. Its `PageStore` binds `instruments`, `library` and `sounds` of the room.
  The browser `dataBinder` declarations carry each change over the PageStore WebSocket.
- `pages/index_aux.js`: the Logic. `Mixer` makes one `Instrument` (a Web Audio chain) for each
  instrument of the room.
- `application.py`: the Kajenn application. Each MCP tool is a `@route(channel_channels="mcp")`.

The room lives in the server process. A restart empties it.

## Test

```sh
uv pip install -e ".[test]"
.venv/bin/python -m pytest
```

## License

Apache-2.0. See `LICENSE`.
