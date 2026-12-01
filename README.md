# gramlot-synth

A Web Audio synthesizer with many instruments in one page. Gramlot builds the page, Kajenn
serves it, and MCP clients can play it.

Each instrument is one synthesizer with its sound, its knobs and its held notes. The page shows
one panel for each instrument. The browser plays the sound. The server holds only the state of
the page, in its PageStore.

## Start

```sh
uv venv && uv pip install -e .
.venv/bin/gramlot-synth
```

Open <http://127.0.0.1:8790/synth/pages/>. The default port is 8790. Other options go to
`kajenn serve`, for example `--port 9000` or `--reload`.

## Play

- The first click or key on the page starts audio: a browser starts audio only after a user gesture.
  An MCP client can play only after that first click.
- Click a panel to give it the computer keys. A keyboard icon beside its name marks it.
  `A W S E D F T G Y H U J K O L P ;` play C4 to E5.
- Hold Shift to keep notes. Release Shift to release them.
- Press Z or X to move the instrument one octave down or up.
- The note icon on a panel opens the sound library as a menu: one submenu for each category,
  then My sounds.
- The sliders icon opens the Design palette. Its toolbar opens a sound, names and saves the sound
  and adds an oscillator. An instrument has from 1 to 8 oscillators; the × icon removes one.
  A wider palette shows more oscillators in a row.
- Each instrument has its own volume and balance in its Output module.
- The plus icon in the Master block adds an instrument. The bin icon on a panel removes it.
- The Transport block plays and stops the recorder tracks, in a loop. Its knobs set the tempo (BPM)
  and the beats of a bar; it shows the current bar and beat. Its record icon records on the selected track.
- The Recorder sits between the bar and the instruments; its drawer handle hides it and its splitter
  sets its height. Every track has its own sound, for example
  a piano track and a strings track; a click on the sound of a track opens the sound library.
  All tracks loop on the same number of bars. The + icon adds a track with a sound of the library.
- The zoom icons set the width of a beat. A long song scrolls sideways, the track headers stay on the
  left, and while it plays the lanes follow the playhead.
- Select a track (keyboard icon): the instrument with the focus takes its sound, and the track plays
  through that instrument. A change of its knobs or oscillators goes back to the track when you select
  another track.
- To record: select a track, press Record. One bar of metronome counts in, then the loop starts.
  The notes you play go into the selected track; an empty track name shows its sound; every turn of the loop adds the new notes to the
  old ones. Quantize rounds the start of each note.
- The import icon of the Recorder reads a MIDI file from your computer. Each part becomes a track with a
  sound of the library chosen from its General MIDI program; tempo, meter and loop length follow the
  file. The drum channel is left out: the recorder has no drums yet.
- While the transport plays, the notes of the selected track light its keys.
- The Master block sets the output volume. Its three icons open scope palettes on the output
  of every instrument: Waveform, Harmonics and Lissajous.
- Each palette is a window that you can move, resize and close. You can play while it is open.

Each browser window is a separate page with its own instruments.

## MCP

The MCP endpoint is `http://127.0.0.1:8790/synth/_meta/mcp` (Streamable HTTP). Add this URL to
the MCP client as an HTTP server.

| Tool | What it does |
| --- | --- |
| `list_pages` | The open pages and their instruments |
| `list_instruments` | The instruments of a page: ID, name, sound, oscillators, held notes |
| `list_sounds` | The names of the sounds of the library |
| `add_instrument` | A new instrument with its panel |
| `remove_instrument` | Remove an instrument and its panel |
| `select_sound` | Load a sound of the library into an instrument |
| `add_oscillator` | Add an oscillator layer to an instrument (at most 8) |
| `remove_oscillator` | Remove an oscillator layer; the last one stays |
| `set_knobs` | Set sound, oscillator and keyboard knobs |
| `set_master` | Set the Master volume |
| `play_notes` | Play notes together for a duration, for example `["C4", "E4", "G4"]` |
| `set_transport` | Set the tempo (BPM) and the meter (beats per bar) |
| `list_tracks` | The recorder tracks and the loop length |
| `set_recorder` | Set the loop length in bars, the quantize and the metronome |
| `add_track` | Add a track with a sound of the library |
| `set_track` | Replace the notes of a track: events (beat, length, notes, velocity) |
| `clear_track` | Remove the notes of a track |
| `remove_track` | Remove a track |
| `play` | Start the transport: every track that is not muted plays in a loop |
| `stop` | Stop the transport and release the held notes, or release one instrument |

Every tool except `list_pages` takes an optional `page` argument. Without it, the tool acts on
the page opened last. A wrong argument comes back as a tool error with a message the client can
correct.

## How it works

- `room.py`: `Room`, a Gramlot `PageStore` with `instruments`, `library`, `sounds` and `master`.
- `pages/index.py`: the page. Its `PageStore` is a `Room`. The browser `dataBinder` declarations
  carry each change over the PageStore WebSocket, in both directions.
- `pages/index_aux.js`: the Logic. `Mixer` makes one `Instrument` (a Web Audio chain) for each
  instrument of the page. `Sequencer` plays the tracks on the Web Audio clock, 120 ms ahead.
  `Recording` writes the notes played on the instrument of the selected track into that track.
- `application.py`: the Kajenn application. It keeps the room of each open page. Each MCP tool is
  a `@route(channel_channels="mcp")` and runs in a Kajenn operation of the pages dispatcher, as the
  PageStore channel does.

The rooms live in the server process. A restart empties them.

## Test

```sh
uv pip install -e ".[test]"
.venv/bin/python -m pytest
```

## License

Apache-2.0. See `LICENSE`.
