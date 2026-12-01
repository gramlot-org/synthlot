# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- A Kajenn application that serves the Gramlot synthesizer page.
- Many instruments in one page. Each instrument opens its own Sound and Design palettes.
- From 1 to 8 oscillators for each instrument.
- A multitrack recorder that loops: tracks of notes for any instrument, recording from the keys with
  count-in, metronome, quantize and overdub, and a transport with tempo and meter.
- Import of MIDI files into the recorder, with a sound for each General MIDI family.
- Songs with a name, and the `new_song` tool.
- A chat drawer with an assistant (Claude Haiku or Sonnet) that plays the page with the MCP tools.
- A Master panel with the output volume and the Waveform, Harmonics and Lissajous palettes.
- The MCP tools `list_pages`, `list_instruments`, `list_sounds`, `add_instrument`, `remove_instrument`,
  `select_sound`, `add_oscillator`, `remove_oscillator`, `set_knobs`, `set_master`, `play_notes`,
  `set_transport`, `list_tracks`, `set_recorder`, `add_track`, `set_track`, `clear_track`,
  `remove_track`, `play` and `stop`.
- The `gramlot-synth` command.
