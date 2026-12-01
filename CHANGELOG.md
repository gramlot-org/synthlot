# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- A Kajenn application that serves the Gramlot synthesizer page.
- Many instruments in one page. Each instrument opens its own Sound and Design palettes.
- From 1 to 8 oscillators for each instrument.
- Patterns that loop: a transport with tempo and meter, a pattern and a piano roll for each instrument.
- A Master panel with the output volume and the Waveform, Harmonics and Lissajous palettes.
- The MCP tools `list_pages`, `list_instruments`, `list_sounds`, `add_instrument`, `remove_instrument`,
  `select_sound`, `add_oscillator`, `remove_oscillator`, `set_knobs`, `set_master`, `play_notes`,
  `set_transport`, `set_pattern`, `clear_pattern`, `play` and `stop`.
- The `gramlot-synth` command.
