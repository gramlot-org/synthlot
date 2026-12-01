# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The synthesizer page: Page and PageStore in Python, Logic in index_aux.js beside it.

The PageStore is the room of the page: `instruments`, `library`, `sounds` and `master`. The browser
binds them with `dataBinder`. Each instrument has one panel. Data that only the browser uses stays
outside those branches: `focus`, `palettes`, `scope`, `ui`.
"""

import json
from urllib.parse import quote

from genro_bag import Bag
from gramlot import endpoint, source
from gramlot_py_server.kajennspa import Page as BasePage
from gramlot_py_server.kajennspa import PageStore as BasePageStore

from gramlot_synth.room import Room

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
WHITE_WIDTH = 40
WHITE_HEIGHT = 200
BLACK_WIDTH = 24
BLACK_HEIGHT = 125
FIRST_KEY = 48
OCTAVES = 3
# The scope palettes of the Master panel: Data name, caption and icon path.
SCOPES = [
    ("waveform", "Waveform", "M3 4h18v16H3z M5 12c2-6 4-6 6 0s4 6 6 0"),
    ("harmonics", "Harmonics", "M3 20h18 M6 20V6 M10 20v-9 M14 20v-5 M18 20v-3"),
    ("lissajous", "Lissajous", "M4 12c0-5 4-5 8 0s8 5 8 0-4-5-8 0-8 5-8 0"),
]
ADD_INSTRUMENT_ICON = "M4 4h16v16H4z M12 8v8 M8 12h8"
PLAY_ICON = "M7 5v14l12-7z"
STOP_ICON = "M6 6h12v12H6z"
# The piano roll: width of one beat and height of the drawing, in SVG units.
ROLL_BEAT = 16
ROLL_HEIGHT = 48
KEYBOARD_ICON = "M2 6h20v12H2z M7 6v12 M12 6v12 M17 6v12 M5 6v6h3V6 M10 6v6h3V6 M15 6v6h3V6"
# The waveform choices: value, caption and the SVG path of one icon, drawn on a 24x24 grid.
WAVEFORMS = [
    ("sine", "Sine", "M2 12 C5 2 8 2 12 12 C16 22 19 22 22 12"),
    ("triangle", "Triangle", "M2 12 L7 4 L17 20 L22 12"),
    ("sawtooth", "Saw", "M2 18 L12 6 L12 18 L22 6 L22 18"),
    ("square", "Square", "M2 18 L2 6 L12 6 L12 18 L22 18 L22 6"),
]


# The SVG paths of the icons, on a 24x24 grid.
SOUND_ICON = "M9 18V5l12-2v13 M9 18a3 3 0 1 1-6 0a3 3 0 1 1 6 0 M21 16a3 3 0 1 1-6 0a3 3 0 1 1 6 0"
# The commands of an instrument panel after its sound menu: name, caption and icon path.
PANEL_COMMANDS = [
    ("designer", "Design sound", "M4 21v-7 M4 10V3 M12 21v-9 M12 8V3 M20 21v-5 M20 12V3 M1 14h6 M9 8h6 M17 16h6"),
    ("remove", "Remove instrument", "M3 6h18 M8 6V4h8v2 M19 6l-1 14H6L5 6 M10 11v6 M14 11v6"),
]
# The icons of the Design palette toolbar and of the oscillator remove command.
OPEN_ICON = "M3 7V5h7l2 2h9v12H3z M3 10h18"
SAVE_ICON = "M5 3h11l3 3v15H5z M8 3v6h8V3 M8 21v-7h8v7"
ADD_ICON = "M12 5v14 M5 12h14"
CLOSE_ICON = "M6 6l12 12 M18 6L6 18"


def icon(path, color="#000"):
    """An image asset URL with one SVG path. A toolbar paints it with icon_color; an img shows `color`.
    The stroke is thin, so that the icon stays light at small sizes."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" fill="none" '
           f'stroke="{color}" stroke-width="1.1" stroke-linejoin="round" stroke-linecap="round"/></svg>')
    return "data:image/svg+xml," + quote(svg, safe="-_.!~*'()")


def event_notes(event):
    """The MIDI numbers of a pattern event. A Bag stores a list of notes as a Bag of values."""
    notes = event.get_item("notes")
    return list(notes.values()) if isinstance(notes, Bag) else list(notes)


class PageStore(Room, BasePageStore):
    """The room of this page, with one instrument at the start. The MCP tools find it by page ID."""

    def main(self, root):
        super().main(root)
        self.add_instrument()
        self.application.register_room(self.page_id, self)

    def close(self):
        """Closing the page removes its room from the MCP tools."""
        if not self._closed:
            self.application.unregister_room(self.page_id)
        super().close()


class Page(BasePage):
    """Many synthesizers in one page. Each panel is one instrument: the focused panel takes the computer keys.

    The mouse, the computer keys and Hold mode write `held` of the instrument. Each panel opens its own
    Sound and Design palettes. The Master panel sets the output volume and opens the scope palettes,
    which show the output of every instrument.
    """

    title = "Gramlot Synth"

    def main(self, root):
        root.dataBinder("instruments", "instruments")
        root.dataBinder("library", "library")
        root.dataBinder("sounds", "sounds")
        root.dataBinder("master", "master")
        root.dataBinder("transport", "transport")
        # Browsers start audio only inside a user gesture: the first click or key on the page starts it.
        stage = root.div(class_="synth-frame stage", connect_onpointerdown="gramlot.logic.unlockAudio(this)",
                         connect_onkeydown="gramlot.logic.unlockAudio(this)")
        bar = stage.div(class_="room-bar")
        bar.h1("Gramlot Synth")
        self.transport_panel(bar.div(class_="transport", datapath="transport"))
        self.master_panel(bar.div(class_="master", datapath="master"))
        bar.dataRpc("add_instrument", result_path="focus", fired="^ui.addInstrument", _if="fired")
        # The panels follow `room_ids`: it changes only when an instrument is added or removed.
        stage.dataFormula("room_ids", "instruments ? instruments.keys().join(',') : ''", instruments="^instruments")
        # The sound menus follow `saved_ids`: it changes only when a sound is saved.
        stage.dataFormula("saved_ids", "library ? library.getItem('saved').keys().join(',') : ''",
                          library="^library")
        stage.div(class_="panels").remote("instrument_panels", ids="^room_ids", _cachedRemote=True)
        stage.dataController(func="mixInstruments", instruments="^instruments", master="^master")
        stage.dataController(func="transport", playing="^transport.playing", bpm="^transport.bpm")
        stage.dataController(func="keepFocus", ids="^room_ids", focus="=focus")
        stage.p("Click a panel to give it the keys · Shift: hold · Z/X: octave", class_="keys-hint")
        self.scope_palettes(root)

    # -- endpoints ----------------------------------------------------------------------------------

    @endpoint
    def add_instrument(self, **kwargs):
        """A new instrument for this page; the answer is its ID, which takes the focus."""
        return self.store.add_instrument()

    @endpoint
    def remove_instrument(self, instrument, **kwargs):
        self.store.remove_instrument(instrument)

    @endpoint
    def select_sound(self, instrument, name, **kwargs):
        """Load the sound called `name` into the instrument."""
        self.store.select_sound(instrument, name)

    @endpoint
    def save_sound(self, instrument, name, **kwargs):
        self.store.save_sound(instrument, name)

    @endpoint
    def add_oscillator(self, instrument, **kwargs):
        return self.store.add_oscillator(instrument)

    @endpoint
    def remove_oscillator(self, instrument, layer, **kwargs):
        self.store.remove_oscillator(instrument, layer)

    # -- page sections ------------------------------------------------------------------------------

    def transport_panel(self, transport):
        """Play and Stop, the tempo, the meter and the current bar and beat."""
        transport.h2("Transport")
        commands = self.icon_bar(transport, "Transport commands")
        commands.menuline(caption="Play", icon=icon(PLAY_ICON), checked="^.playing", action="this.SET('.playing', true)")
        commands.menuline(caption="Stop", icon=icon(STOP_ICON), action="this.SET('.playing', false)")
        transport.knob(value="^.bpm", min=40, max=240, step=1, size=36, showValue=True, live=True, lbl="BPM",
                       lbl_position="BC")
        transport.knob(value="^.meter", min=2, max=7, step=1, size=28, showValue=True, live=True, lbl="Beats",
                       lbl_position="BC")
        transport.div("^ui.position", class_="position", aria_label="Bar and beat")

    def master_panel(self, master):
        """The output volume of the page, the icons that open the scope palettes and Add instrument.
        An icon shows the selection background while its palette is open."""
        master.h2("Master")
        master.knob(value="^.volume", min=0, max=100, step=1, size=36, showValue=True, live=True,
                    aria_label="Master volume")
        scopes = self.icon_bar(master, "Master commands")
        for name, caption, path in SCOPES:
            scopes.menuline(caption=caption, icon=icon(path), checked=f"^palettes.{name}",
                            action=f"this.SET('palettes.{name}', !this.GET('palettes.{name}'))")
        scopes.menuline("-")
        scopes.menuline(caption="Add instrument", icon=icon(ADD_INSTRUMENT_ICON),
                        action="this.SET('ui.addInstrument', Date.now())")

    def palette(self, root, title, open_path, geometry, **kwargs):
        """A nonmodal window that the user can move, resize and close, opened by `open_path`.
        `geometry` is (left, top, width, height) as CSS lengths: the place where it opens first.
        The answer is the body of the window."""
        return self.palette_frame(root, title, open_path, geometry).center.contentPane(class_="palette-body",
                                                                                      **kwargs)

    def palette_frame(self, root, title, open_path, geometry):
        """The frame of a palette, for a palette with a toolbar in its top region."""
        left, top, width, height = geometry
        window = root.floatingPane(title=title, open=f"^{open_path}", left=left, top=top, width=width,
                                   height=height, class_="palette")
        return window.frame

    def icon_bar(self, parent, label):
        """A toolbar of orange icons, with the caption of each command as its tooltip."""
        return parent.menu(presentation="bar", labelPosition="tooltip", icon_size=22, icon_color="#ff8a1f",
                           aria_label=label, class_="icon-bar")

    @source
    def instrument_panels(self, root, ids=None, **kwargs):
        """One panel for each instrument of the page."""
        for instrument_id in filter(None, (ids or "").split(",")):
            self.instrument_panel(root, instrument_id)

    def instrument_panel(self, parent, instrument_id):
        """One synthesizer at `instruments.<id>`. Values that only the browser uses go under `ui.<id>`."""
        ui = f"ui.{instrument_id}"
        pane = parent.section(class_=f"^focus:={{}} === '{instrument_id}' ? 'synth focused' : 'synth'",
                              data_instrument=instrument_id,
                              datapath=f"instruments.{instrument_id}", tabindex=0,
                              connect_onfocusin=f"gramlot.logic.focus(this, '{instrument_id}')",
                              connect_onkeydown=f"gramlot.logic.computerKey(this, event, true, '{instrument_id}')",
                              connect_onkeyup=f"gramlot.logic.computerKey(this, event, false, '{instrument_id}')")
        header = pane.header(class_="synth-header")
        header.h2("^.name")
        # The keyboard icon marks the panel that receives the computer keys.
        header.img(src=icon(KEYBOARD_ICON, "#ff8a1f"), alt="Computer keys", title="This panel takes the computer keys",
                   class_=f"^focus:={{}} === '{instrument_id}' ? 'focus-icon on' : 'focus-icon'")
        self.display(header.formlet(columns=5, class_="display"), ui)
        commands = header.div(class_="panel-commands")
        self.sound_menu_slot(commands, instrument_id, SOUND_ICON)
        commands = self.icon_bar(commands, "Instrument commands")
        for name, caption, path in PANEL_COMMANDS:
            commands.menuline(caption=caption, icon=icon(path), action=f"this.SET('{ui}.{name}', true)")
        # The Remove icon writes `ui.<id>.remove`; the change calls the endpoint.
        header.dataRpc("remove_instrument", instrument=instrument_id, fired=f"^{ui}.remove", _if="fired")
        self.controls(pane.div(class_="panel"))
        self.pattern_row(pane.div(class_="pattern-row"), instrument_id)
        self.keyboard(pane.div(class_="keybed"), instrument_id)
        # A sound menu entry writes `ui.<id>.pick`; the change loads the sound.
        header.dataRpc("select_sound", instrument=instrument_id, name=f"^{ui}.pick", _if="name",
                       _onResult=f"this.SET('{ui}.pick', null)")
        self.sound_designer(pane, instrument_id)

    def sound_menu_slot(self, parent, instrument_id, icon_path):
        """A place for the sound menu of an instrument. It is built again when a sound is saved."""
        parent.div(class_="sound-menu").remote("sound_menu", instrument=instrument_id, icon_path=icon_path,
                                               saved="^saved_ids", _cachedRemote=True)

    @source
    def sound_menu(self, root, instrument=None, icon_path=None, **kwargs):
        """An icon that opens the sound library as a menu: one submenu for each category, then My sounds.
        An entry writes the sound name to `ui.<id>.pick`."""
        library = self.store.data.get_item("library")
        menu = self.icon_bar(root, "Sound").menuline(caption="Choose sound", icon=icon(icon_path)).menu()
        for category in library.get_item("factory").get_nodes():
            self.sound_entries(menu.menuline(caption=category.attr["caption"]).menu(), instrument, category.value)
        menu.menuline("-")
        saved = library.get_item("saved")
        if len(saved):
            self.sound_entries(menu.menuline(caption="My sounds").menu(), instrument, saved)
        else:
            menu.menuline(caption="My sounds", disabled=True)

    def sound_entries(self, menu, instrument_id, sounds):
        for node in sounds.get_nodes():
            name = node.attr["caption"]
            menu.menuline(caption=name, action=f"this.SET('ui.{instrument_id}.pick', {json.dumps(name)})")

    def sound_designer(self, pane, instrument_id):
        """The Design palette: a toolbar with Open, Name, Save and Add oscillator, then the oscillators.
        A command icon writes a value under `ui.<id>`; a dataRpc calls the endpoint on that change."""
        ui = f"ui.{instrument_id}"
        pane.dataFormula(f"{ui}.designerTitle", "'Design · ' + name", name="^.name", _init=True)
        pane.dataFormula(f"{ui}.presetName", "preset", preset="^.preset", _init=True)
        frame = self.palette_frame(pane, f"^{ui}.designerTitle", f"{ui}.designer", ("340px", "90px", "320px", "380px"))
        top = frame.top.div(class_="palette-toolbar")
        self.sound_menu_slot(top, instrument_id, OPEN_ICON)
        bar = self.icon_bar(top, "Sound commands")
        bar.menuline(group=True).textbox(value=f"^{ui}.presetName", placeholder="Name", aria_label="Sound name",
                                         width="10rem")
        bar.menuline(caption="Save sound", icon=icon(SAVE_ICON), action=f"this.SET('{ui}.save', Date.now())")
        bar.spacer(flex=1)
        bar.menuline(caption="Add oscillator", icon=icon(ADD_ICON), action=f"this.SET('{ui}.addOscillator', Date.now())")
        pane.dataRpc("save_sound", instrument=instrument_id, name=f"={ui}.presetName", fired=f"^{ui}.save",
                     _if="fired")
        pane.dataRpc("add_oscillator", instrument=instrument_id, fired=f"^{ui}.addOscillator", _if="fired")
        pane.dataRpc("remove_oscillator", instrument=instrument_id, layer=f"^{ui}.removeOscillator", _if="layer",
                     _onResult=f"this.SET('{ui}.removeOscillator', null)")
        # The list of oscillators follows `layerIds`: it changes only when an oscillator is added or removed.
        pane.dataFormula(f"{ui}.layerIds", "layers ? layers.keys().join(',') : ''", layers="^.synth.layers")
        # The grid is a plain div: a contentPane lays out its children inside its own shadow DOM.
        frame.center.contentPane(class_="palette-body").div(class_="oscillator-grid").remote(
            "oscillators", instrument=instrument_id, ids=f"^{ui}.layerIds", _if="ids", _cachedRemote=True)

    @source
    def oscillators(self, root, instrument=None, ids=None, **kwargs):
        """One section for each oscillator of the instrument. The last one has no remove icon."""
        labels = ids.split(",")
        for label in labels:
            self.layer(root.section(class_="layer compact", datapath=f"instruments.{instrument}.synth.layers.{label}"),
                       instrument, label, removable=len(labels) > 1)

    def pattern_row(self, row, instrument_id):
        """The Pattern switch and a piano roll of the pattern. The roll is drawn again when its events change."""
        ui = f"ui.{instrument_id}"
        row.checkbox(value="^.pattern.enabled", mode="switch", label="Pattern", aria_label="Pattern on")
        row.dataController(func="patternSignature", pattern="^.pattern", target=f"{ui}.patternSignature")
        row.div(class_="roll").remote("pattern_roll", instrument=instrument_id, signature=f"^{ui}.patternSignature",
                                      meter="^transport.meter", _cachedRemote=True)

    @source
    def pattern_roll(self, root, instrument=None, meter=None, **kwargs):
        """The events of the pattern as bars on a time line: one column for each beat, a line at each bar.
        The highest note is at the top."""
        pattern = self.store.data.get_item(f"instruments.{instrument}.pattern")
        events = [node.value for node in pattern.get_item("events").get_nodes()]
        if not events:
            root.span("No pattern", class_="roll-empty")
            return
        beats = pattern.get_item("bars") * meter
        notes = [note for event in events for note in event_notes(event)]
        low, high = min(notes), max(notes)
        step = ROLL_HEIGHT / (high - low + 1)
        svg = root.svg(viewBox=f"0 0 {beats * ROLL_BEAT} {ROLL_HEIGHT}", preserveAspectRatio="none",
                       class_="roll-plot", role="img", aria_label="Pattern")
        for beat in range(beats + 1):
            svg.line(x1=beat * ROLL_BEAT, y1=0, x2=beat * ROLL_BEAT, y2=ROLL_HEIGHT,
                     class_="roll-bar" if beat % meter == 0 else "roll-beat")
        for event in events:
            for note in event_notes(event):
                svg.rect(x=event.get_item("at") * ROLL_BEAT, y=(high - note) * step,
                         width=event.get_item("length") * ROLL_BEAT, height=step, class_="roll-note")

    def display(self, readouts, ui):
        """The current sound, the last note, its MIDI number, its intensity and the Hold state (Shift)."""
        readouts.div("^.preset", lbl="Sound", class_="readout")
        readouts.div("^.note", lbl="Note", class_="readout")
        readouts.div("^.midi", lbl="MIDI", class_="readout")
        readouts.div("^.intensity", lbl="Intensity", class_="readout")
        readouts.dataFormula(f"{ui}.holdText", "hold ? 'ON' : '–'", hold="^.hold", _init=True)
        readouts.div(f"^{ui}.holdText", lbl="Hold", class_="readout")

    def controls(self, panel):
        """Keys, envelope, filter, vibrato and output. No knob has a default: the room writes every value."""
        keys = self.module(panel, "Keys")
        self.knob(keys, ".velocity", "Key velocity", 1, 127, 1)
        self.knob(keys, ".transpose", "Octave", -2, 2, 1)
        synth = panel.div(datapath=".synth", class_="modules")
        envelope = self.module(synth, "Envelope")
        self.knob(envelope, ".attack", "Attack ms", 0, 2000, 10)
        self.knob(envelope, ".release", "Release ms", 0, 3000, 10)
        filter_ = self.module(synth, "Filter")
        self.knob(filter_, ".cutoff", "Cutoff Hz", 100, 12000, 50)
        self.knob(filter_, ".resonance", "Resonance", 0.1, 20, 0.1)
        vibrato = self.module(synth, "Vibrato")
        self.knob(vibrato, ".vibratoRate", "Rate Hz", 0.5, 12, 0.5)
        self.knob(vibrato, ".vibratoDepth", "Depth ¢", 0, 100, 1)
        output = self.module(synth, "Output")
        self.knob(output, ".volume", "Volume", 0, 100, 1)
        self.knob(output, ".balance", "Balance", -100, 100, 1)

    def knob(self, knobs, path, label, minimum, maximum, step, **options):
        knobs.knob(value=f"^{path}", min=minimum, max=maximum, step=step, lbl=label, lbl_position="BC",
                   showValue=True, live=True, **options)

    def module(self, parent, title):
        """A titled panel section with a formlet of knobs."""
        section = parent.section(class_="module")
        section.h2(title)
        return section.formlet(columns=1, class_="knobs")

    def layer(self, section, instrument_id, label, removable):
        """One compact oscillator block: on/off, remove, waveform, octave, detune and level."""
        head = section.div(class_="layer-head")
        head.h3(f"Osc {label[3:]}")
        head.checkbox(value="^.on", mode="switch", aria_label=f"Oscillator {label[3:]} on")
        if removable:
            self.icon_bar(head, "Oscillator commands").menuline(
                caption="Remove oscillator", icon=icon(CLOSE_ICON),
                action=f"this.SET('ui.{instrument_id}.removeOscillator', '{label}')")
        waves = section.menu(presentation="bar", labelPosition="tooltip", icon_size=14, icon_color="#ff8a1f",
                             aria_label="Waveform", class_="waveforms", width="100%")
        for value, caption, path in WAVEFORMS:
            waves.menuline(caption=caption, icon=icon(path), checked=f"^.waveform:={{}} === '{value}'",
                           action=f"this.SET('.waveform', '{value}')")
        knobs = section.formlet(columns=3, class_="knobs")
        self.knob(knobs, ".octave", "Oct", -2, 2, 1, size=28)
        self.knob(knobs, ".detune", "Det ¢", -50, 50, 1, size=28)
        self.knob(knobs, ".level", "Level", 0, 100, 1, size=28)

    def scope_palettes(self, root):
        """The waveform, harmonics and Lissajous figure of the page output, for the last note played."""
        self.signal_chart(self.palette(root, "Waveform", "palettes.waveform",
                                       ("calc(100vw - 490px)", "70px", "460px", "240px"),
                                       datapath="scope.waveform"), "milliseconds", "amplitude", -1, 1, "line")
        self.signal_chart(self.palette(root, "Harmonics", "palettes.harmonics",
                                       ("calc(100vw - 490px)", "330px", "460px", "240px"),
                                       datapath="scope.harmonics"), "harmonic", "level", 0, 1, "bar")
        self.lissajous(self.palette(root, "Lissajous", "palettes.lissajous",
                                    ("calc(100vw - 770px)", "70px", "260px", "280px"),
                                    datapath="scope.lissajous"))

    def lissajous(self, pane):
        """The output against itself a quarter period later. The Logic writes `.points`."""
        plot = pane.svg(viewBox="-1.1 -1.1 2.2 2.2", class_="lissajous-plot", role="img", aria_label="Lissajous figure")
        plot.line(x1=-1, y1=0, x2=1, y2=0, class_="lissajous-axis")
        plot.line(x1=0, y1=-1, x2=0, y2=1, class_="lissajous-axis")
        plot.polyline(points="^.points", class_="lissajous-trace")

    def signal_chart(self, pane, coordinate, measure, minimum, maximum, chart_type):
        """A chart of `.samples`: a line for the waveform, bars for the harmonics."""
        bar = chart_type == "bar"
        pane.chartView(storepath=".samples", rowMode="samples", engine="echarts" if bar else "uplot",
                       chartType=chart_type, captionField=coordinate, valueFields=measure,
                       sampleStart=1 if bar else 0, sampleStep=1 if bar else "^.step", sampleMin=minimum,
                       sampleMax=maximum, seriesOptions="^.options", legend=False, axes=False, height="100%")

    def keyboard(self, pane, instrument_id):
        """Three octaves plus a final C from FIRST_KEY. The sounding pitch adds the Octave transpose."""
        ui = f"ui.{instrument_id}"
        white_count = OCTAVES * 7 + 1
        drawing = pane.svg(viewBox=f"0 0 {white_count * WHITE_WIDTH} {WHITE_HEIGHT}",
                           class_="keyboard", role="img", aria_label="Keyboard",
                           connect_onpointerdown=f"gramlot.logic.keyboardPress(this, event, '{instrument_id}')",
                           connect_onpointermove=f"gramlot.logic.keyboardGlide(this, event, '{instrument_id}')",
                           connect_onpointerup=f"gramlot.logic.keyboardRelease(this, '{instrument_id}')",
                           connect_onpointerleave=f"gramlot.logic.keyboardRelease(this, '{instrument_id}')")
        defs = drawing.defs()
        white = defs.linearGradient(id=f"white-key-{instrument_id}", x1=0, y1=0, x2=0, y2=1)
        white.stop(offset="0%", stop_color="#f4f4f0")
        white.stop(offset="88%", stop_color="#ffffff")
        white.stop(offset="100%", stop_color="#d8d8d2")
        black = defs.linearGradient(id=f"black-key-{instrument_id}", x1=0, y1=0, x2=0, y2=1)
        black.stop(offset="0%", stop_color="#1a1a1a")
        black.stop(offset="85%", stop_color="#3a3a3a")
        black.stop(offset="100%", stop_color="#111111")
        whites = drawing.g(class_="whites")
        blacks = drawing.g(class_="blacks")
        x = 0
        for midi in range(FIRST_KEY, FIRST_KEY + OCTAVES * 12 + 1):
            name = NOTE_NAMES[midi % 12] + str(midi // 12 - 1)
            if "#" in name:
                blacks.rect(class_=f"^.held.n{midi}:={{}} ? 'key black on' : 'key black'",
                            fill=f"url(#black-key-{instrument_id})", data_midi=midi, x=x - BLACK_WIDTH // 2,
                            y=-4, width=BLACK_WIDTH, height=BLACK_HEIGHT, rx=3)
            else:
                whites.rect(class_=f"^.held.n{midi}:={{}} ? 'key white on' : 'key white'",
                            fill=f"url(#white-key-{instrument_id})", data_midi=midi, x=x + 1, y=-4,
                            width=WHITE_WIDTH - 2, height=WHITE_HEIGHT, rx=5)
                if name.startswith("C"):
                    octave = midi // 12 - 1
                    pane.dataFormula(f"{ui}.labels.c{octave}", f"'C' + ({octave} + (transpose ?? 0))",
                                     transpose="^.transpose", _init=True)
                    whites.text(f"^{ui}.labels.c{octave}", class_="key-label", x=x + WHITE_WIDTH // 2,
                                y=WHITE_HEIGHT - 14, text_anchor="middle")
                x += WHITE_WIDTH
