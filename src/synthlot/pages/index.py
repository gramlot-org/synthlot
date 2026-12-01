# Copyright 2026 Softwell S.r.l. - SPDX-License-Identifier: Apache-2.0
"""The synthesizer page: Page and PageStore in Python, Logic in index_aux.js beside it.

The PageStore is the room of the page: `instruments`, `library`, `sounds` and `master`. The browser
binds them with `dataBinder`. Each instrument has one panel. Data that only the browser uses stays
outside those branches: `focus`, `palettes`, `scope`, `ui`.
"""

import json
import os
from pathlib import Path
from urllib.parse import quote

from genro_bag import Bag
from gramlot import ChatPageStore, ChatPane, endpoint, source
from gramlot_py_server.kajennspa import Page as BasePage
from gramlot_py_server.kajennspa import PageStore as BasePageStore

from synthlot.assistant import MODELS, Assistant
from synthlot.room import MAX_BARS, QUANTIZE, Room

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
WHITE_WIDTH = 40
WHITE_HEIGHT = 140
BLACK_WIDTH = 24
BLACK_HEIGHT = 88
FIRST_KEY = 48
OCTAVES = 4
# The scope palettes of the Master panel: Data name, caption and icon path.
SCOPES = [
    ("waveform", "Waveform", "M3 4h18v16H3z M5 12c2-6 4-6 6 0s4 6 6 0"),
    ("harmonics", "Harmonics", "M3 20h18 M6 20V6 M10 20v-9 M14 20v-5 M18 20v-3"),
    ("lissajous", "Lissajous", "M4 12c0-5 4-5 8 0s8 5 8 0-4-5-8 0-8 5-8 0"),
]
PLAY_ICON = "M7 5v14l12-7z"
IMPORT_ICON = "M6 3h9l4 4v14H6z M15 3v4h4 M12 10v7 M9 14l3 3 3-3"
STOP_ICON = "M6 6h12v12H6z"
NEW_SONG_ICON = "M6 3h9l4 4v14H6z M15 3v4h4 M12 10v7 M8.5 13.5h7"
RECORD_ICON = "M12 6a6 6 0 1 0 .01 0 M12 10a2 2 0 1 0 .01 0"
RECORD_RED = "#ff4d4d"
PLAY_GREEN = "#4ade80"
# One size for every toolbar icon: about the height of a field and of a small knob.
ICON_SIZE = 24
# The icons of the top bar are smaller: the bar is thin.
BAR_ICON_SIZE = 18
# The synthlot logo of the top bar, as an image asset URL.
LOGO = "data:image/svg+xml," + quote((Path(__file__).parent / "synthlot-logo.svg").read_text(),
                                     safe="-_.!~*'()")
# The recorder icon of the top bar: a cassette with two reels.
RECORDER_ICON = ("M3 5h18v14H3z M6 19l2-4h8l2 4 M6.5 10a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0 -3 0 "
                 "M14.5 10a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0 -3 0 M9.5 10h5")
METRONOME_ICON = "M9 3h6l4 18H5z M8 15h8 M12 15l5-10"
ZOOM_OUT_ICON = "M10 4a6 6 0 1 0 .01 0 M14.5 14.5L20 20 M7 10h6"
ZOOM_IN_ICON = "M10 4a6 6 0 1 0 .01 0 M14.5 14.5L20 20 M7 10h6 M10 7v6"
# The zoom of the recorder: pixels for one beat, from ZOOM_MIN to ZOOM_MAX, ZOOM_DEFAULT at the start.
ZOOM_MIN, ZOOM_MAX, ZOOM_DEFAULT = 4, 96, 24
# The width of a track header, in pixels: the lanes start after it.
TRACK_HEAD = 260
# The recorder lanes: width of one beat and height of one lane, in SVG units.
LANE_BEAT = 16
LANE_HEIGHT = 40
# The waveform choices: value, caption and the SVG path of one icon, drawn on a 24x24 grid.
WAVEFORMS = [
    ("sine", "Sine", "M2 12 C5 2 8 2 12 12 C16 22 19 22 22 12"),
    ("triangle", "Triangle", "M2 12 L7 4 L17 20 L22 12"),
    ("sawtooth", "Saw", "M2 18 L12 6 L12 18 L22 6 L22 18"),
    ("square", "Square", "M2 18 L2 6 L12 6 L12 18 L22 18 L22 6"),
]


# The SVG paths of the icons, on a 24x24 grid.
# The commands of an instrument panel after its sound menu: name, caption and icon path.
# The sample set of the sampler, built by `synthlot samples build`.
SAMPLE_SET = "musescore"
PANEL_COMMANDS = [
    # Design sound: a flask, with the level of its liquid.
    ("designer", "Design sound", "M9 3h6 M10 3v6l-5.5 9.5A1.7 1.7 0 0 0 6 21h12a1.7 1.7 0 0 0 1.5-2.5L14 9V3 M7 15h10"),
    ("remove", "Remove instrument", "M3 6h18 M8 6V4h8v2 M19 6l-1 14H6L5 6 M10 11v6 M14 11v6"),
]
# The icons of the Design palette toolbar and of the oscillator remove command.
OPEN_ICON = "M3 7V5h7l2 2h9v12H3z M3 10h18"
SAVE_ICON = "M5 3h11l3 3v15H5z M8 3v6h8V3 M8 21v-7h8v7"
ADD_ICON = "M12 5v14 M5 12h14"
CLOSE_ICON = "M6 6l12 12 M18 6L6 18"


def icon(path, color="#000"):
    """An image asset URL with one SVG path. A toolbar paints it with icon_color; an img shows `color`.
    The stroke of 1.5 keeps the icon light and readable at ICON_SIZE."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" fill="none" '
           f'stroke="{color}" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/></svg>')
    return "data:image/svg+xml," + quote(svg, safe="-_.!~*'()")


def event_notes(event):
    """The MIDI numbers of a track event. A Bag stores a list of notes as a Bag of values."""
    notes = event.get_item("notes")
    return list(notes.values()) if isinstance(notes, Bag) else list(notes)


class PageStore(Room, ChatPageStore, BasePageStore):
    """The room of this page, with one instrument at the start, and its chat. The MCP tools find it by
    page ID. A chat message goes to the assistant, which plays the page with the same tools."""

    def main(self, root):
        super().main(root)
        self.data.set_item("assistant", Bag(dict(model="haiku")))
        self.assistant = Assistant(self, self.application)
        self.add_sampled_sounds(SAMPLE_SET, self.application.sample_presets(SAMPLE_SET))
        self.add_instrument()
        self.application.register_room(self.page_id, self)

    def conversation_authors(self):
        return "You", "Synth"

    def process_message(self, text):
        """The reply comes later: the placeholder answers at once and the assistant replaces it."""
        return self.assistant.start(text, self.data.get_item("assistant.model"))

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

    title = "Synthlot"

    def main(self, root):
        root.dataBinder("instruments", "instruments")
        root.dataBinder("library", "library")
        root.dataBinder("sounds", "sounds")
        root.dataBinder("master", "master")
        root.dataBinder("transport", "transport")
        root.dataBinder("recorder", "recorder")
        root.dataBinder("assistant", "assistant")
        # Browsers start audio only inside a user gesture: the first click or key on the page starts it.
        page = root.borderContainer(height="100vh", class_="synth-frame",
                                    connect_onpointerdown="gramlot.logic.unlockAudio(this)",
                                    connect_onkeydown="gramlot.logic.unlockAudio(this)")
        # A contentPane lays out its children inside its shadow DOM: the row is a plain div.
        bar = page.contentPane(region="top").div(class_="room-bar")
        bar.img(src=LOGO, alt="synthlot", class_="room-logo")
        self.master_panel(bar.div(class_="master", datapath="master"))
        # Under the bar, the sidebar design gives the chat on the right the full height: the recorder
        # at the bottom stops at the chat.
        frame = page.borderContainer(region="center", design="sidebar")
        # The chat needs a model: without ANTHROPIC_API_KEY the page has no chat.
        # The panel icon of the top bar opens and closes it; the splitter sets its width.
        if os.environ.get("ANTHROPIC_API_KEY"):
            self.chat_panel(frame.contentPane(region="right", width=380, splitter=True, minSize=280, maxSize=720,
                                              hidden="^ui.chatOpen:=!{}", class_="chat-region"))
        # The recorder is an extra at the bottom, closed at the start: the recorder icon of the top bar opens
        # and closes it. Its splitter sets its height.
        recorder = frame.contentPane(region="bottom", height=300, splitter=True, minSize=140, maxSize=800,
                                     hidden="^ui.recorderOpen:=!{}", class_="recorder-region")
        self.recorder_panel(recorder.section(class_="recorder", aria_label="Recorder"))
        stage = frame.contentPane(region="center", class_="stage")
        bar.dataRpc("add_instrument", result_path="focus", fired="^ui.addInstrument", _if="fired")
        # The panels follow `room_ids`: it changes only when an instrument is added or removed.
        stage.dataFormula("room_ids", "instruments ? instruments.keys().join(',') : ''", instruments="^instruments")
        # The sound menus follow `saved_ids`: it changes only when a sound is saved.
        stage.dataFormula("saved_ids", "library ? library.getItem('saved').keys().join(',') : ''",
                          library="^library")
        stage.div(class_="panels").remote("instrument_panels", ids="^room_ids", _cachedRemote=True)
        stage.dataController(func="mixInstruments", instruments="^instruments", master="^master",
                             tracks="^recorder.tracks")
        stage.dataController(func="transport", playing="^transport.playing", bpm="^transport.bpm")
        stage.dataController(func="record", recording="^recorder.recording", armed="=recorder.armed")
        stage.dataController(func="keepFocus", ids="^room_ids", focus="=focus")
        # The palettes are inside the stage: a click in a palette also starts audio.
        self.scope_palettes(stage)

    # -- endpoints ----------------------------------------------------------------------------------

    @endpoint
    def stop_assistant(self, **kwargs):
        """Stop the turn of the assistant before its next step."""
        self.store.assistant.stop()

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
    def add_track(self, sound, **kwargs):
        """A new track with the sound called `sound`; the answer is its ID, which the page selects."""
        return self.store.add_track(sound)

    @endpoint
    def arm_track(self, track, instrument, **kwargs):
        """Select a track on the instrument with the focus; `track` "none" clears the selection."""
        self.store.arm_track(None if track == "none" else track, instrument)

    @endpoint
    def set_track_sound(self, choice, **kwargs):
        """`choice` is "<track>|<sound name>", written by the sound menu of a track."""
        track, name = choice.split("|", 1)
        self.store.set_track_sound(track, name)

    @endpoint
    def new_song(self, name, **kwargs):
        self.store.new_song(name)

    @endpoint
    def import_midi(self, song, **kwargs):
        """`song` is the JSON text of a MIDI file read by the Logic; the answer is a short report.
        The name of the file, without its extension, becomes the title of the song."""
        data = json.loads(song)
        data["title"] = data.get("file", "").rsplit(".", 1)[0].replace("_", " ")
        result = self.store.import_tracks(data)
        skipped = result["skipped"]
        left_out = f", {skipped} part{'s' if skipped > 1 else ''} left out (drums or empty)" if skipped else ""
        return (f"{data.get('file', 'MIDI')}: {result['tracks']} tracks, {result['notes']} notes, "
                f"{result['bars']} bars{left_out}")

    @endpoint
    def clear_track(self, track, **kwargs):
        self.store.clear_track(track)

    @endpoint
    def remove_track(self, track, **kwargs):
        self.store.remove_track(track)

    @endpoint
    def add_oscillator(self, instrument, **kwargs):
        return self.store.add_oscillator(instrument)

    @endpoint
    def remove_oscillator(self, instrument, layer, **kwargs):
        self.store.remove_oscillator(instrument, layer)

    # -- page sections ------------------------------------------------------------------------------

    def chat_panel(self, region):
        """The chat with the assistant, in a box with a thin orange border. It has no top bar: the choice of
        the model is a menu in the toolbar at the bottom, beside the attachment button."""
        chat = ChatPane(region, datapath="chat", class_="chat-box")
        chat.frame.top.set_attr(height="0px")
        models = chat.toolbar.menu(presentation="bar", aria_label="Model", class_="text-menu model-menu")
        choice = models.menuline(caption="Model").menu()
        for name in MODELS:
            choice.menuline(caption=name.capitalize(), checked=f"^assistant.model:={{}} === '{name}'",
                            action=f"this.SET('assistant.model', '{name}')")
        chat.toolbar.span("^assistant.model", class_="toolbar-label")
        # The status line: what the assistant does while its turn runs. The thread writes the feedback.
        chat.toolbar.span("^.conversation.feedback", class_="gramlot-chat-status chat-status", role="status",
                          aria_live="polite")
        # Stop shows while a turn runs: the assistant stops before its next step.
        stop = self.icon_bar(chat.toolbar.div(hidden="^assistant.busy:=!{}", class_="stop-command"),
                             "Assistant commands", size=BAR_ICON_SIZE)
        stop.menuline(caption="Stop the assistant", icon="stop", action="this.SET('ui.stopAssistant', Date.now())")
        chat.toolbar.dataRpc("stop_assistant", fired="^ui.stopAssistant", _if="fired")

    def number_field(self, parent, value, label, minimum, maximum):
        """A whole-number field with its label on the left, for a value with few steps."""
        group = parent.div(class_="small-field")
        group.span(label)
        group.numberTextBox(value=value, min=minimum, max=maximum, dtype="L", aria_label=label)

    def small_knob(self, parent, value, label, minimum, maximum, step=1):
        """A small knob with its label on the left, for the one-row blocks of the bar."""
        group = parent.div(class_="small-knob")
        group.span(label)
        group.knob(value=value, min=minimum, max=maximum, step=step, size=30, showValue=True, live=True,
                   aria_label=label)

    def master_panel(self, master):
        """The output volume of the page and the icons that open the scope palettes.
        An icon shows the selection background while its palette is open."""
        instruments = self.icon_bar(master, "Instruments", size=BAR_ICON_SIZE)
        instruments.menuline(caption="Add instrument", icon=icon(ADD_ICON),
                             action="this.SET('ui.addInstrument', Date.now())")
        volume = master.div(class_="master-volume")
        volume.span("Vol")
        volume.horizontalSlider(value="^.volume", min=0, max=100, step=1, live=True, thin=True,
                                aria_label="Master volume")
        # The scope palettes open beside the panels: a narrow screen has no room for them and hides their icons.
        scopes = self.icon_bar(master.div(class_="scope-commands"), "Master commands", size=BAR_ICON_SIZE,
                               count=len(SCOPES))
        for name, caption, path in SCOPES:
            scopes.menuline(caption=caption, icon=icon(path), checked=f"^palettes.{name}",
                            action=f"this.SET('palettes.{name}', !this.GET('palettes.{name}'))")
        panels = self.icon_bar(master, "Panels", size=BAR_ICON_SIZE)
        panels.menuline(caption="Recorder", icon=icon(RECORDER_ICON), checked="^ui.recorderOpen",
                        action="this.SET('ui.recorderOpen', !this.GET('ui.recorderOpen'))")
        # The last icon opens the chat. Without ANTHROPIC_API_KEY the page has no chat and no icon.
        if os.environ.get("ANTHROPIC_API_KEY"):
            assistant = self.icon_bar(master, "Assistant", size=BAR_ICON_SIZE)
            assistant.menuline(caption="Chat with the assistant", icon="panel-right", checked="^ui.chatOpen",
                               action="this.SET('ui.chatOpen', !this.GET('ui.chatOpen'))")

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

    def icon_bar(self, parent, label, size=ICON_SIZE, count=1, color=None):
        """A toolbar of orange icons, with the caption of each command as its tooltip.
        A bar chooses the icons it shows when it is built, before its row has a width: `count` gives it
        the width of its icons, so that no command goes into the overflow menu."""
        return parent.menu(presentation="bar", labelPosition="tooltip", icon_size=size, icon_color=color or "#ff8a1f",
                           aria_label=label, class_="icon-bar", min_width=f"{count * (size + 20) + 4}px")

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
        # The name shows only when the page has more than one instrument.
        header.h2("^.name", hidden="^room_ids:=!{}.includes(',')")
        # Columns of at least 4.5rem: the sound name takes two, so a long name does not reach the Note column.
        # On a narrow screen the readouts go to a second row instead of overlapping.
        self.display(header.formlet(col_min_width="4.5rem", class_="display"), instrument_id)
        # The first instrument of the page has no Remove icon: the page always keeps it.
        first = instrument_id == self.store.first_instrument()
        panel_commands = [command for command in PANEL_COMMANDS if not (first and command[0] == "remove")]
        commands = self.icon_bar(header.div(class_="panel-commands"), "Instrument commands",
                                 count=len(panel_commands))
        # A sampled sound has no oscillators to design.
        sampled = f"^instruments.{instrument_id}.synth.engine:={{}} === 'sampler'"
        for name, caption, path in panel_commands:
            options = dict(disabled=sampled) if name == "designer" else {}
            commands.menuline(caption=caption, icon=icon(path), action=f"this.SET('{ui}.{name}', true)", **options)
        # The Remove icon writes `ui.<id>.remove`; the change calls the endpoint.
        header.dataRpc("remove_instrument", instrument=instrument_id, fired=f"^{ui}.remove", _if="fired")
        self.controls(pane.div(class_="panel"))
        keybed = pane.div(class_="keybed")
        self.keyboard(keybed, instrument_id)
        keybed.p("Click a panel to give it the keys · Shift: hold · Z/X: octave", class_="keys-hint")
        # A sound menu entry writes `ui.<id>.pick`; the change loads the sound.
        header.dataRpc("select_sound", instrument=instrument_id, name=f"^{ui}.pick", _if="name",
                       _onResult=f"this.SET('{ui}.pick', null)")
        self.sound_designer(pane, instrument_id)

    def sound_menu_slot(self, parent, target, icon_path=None, caption="Choose sound", name_path=None, **attributes):
        """A place for a sound menu that writes the chosen name to `target`. It is built again when a sound
        is saved. With `name_path`, the menu shows the sound name at that path instead of an icon."""
        parent.div(class_="sound-menu", **attributes).remote(
            "sound_menu", target=target, icon_path=icon_path, caption=caption, name_path=name_path,
            saved="^saved_ids", _cachedRemote=True)

    @source
    def sound_menu(self, root, target=None, icon_path=None, caption=None, name_path=None, **kwargs):
        """The sound library as a menu. It opens from an icon, or from the sound name at `name_path`."""
        if name_path:
            menu = root.menu(presentation="bar", aria_label=caption, class_="sound-name").menuline(
                caption=f"^{name_path}").menu()
        else:
            menu = self.icon_bar(root, caption).menuline(caption=caption, icon=icon(icon_path)).menu()
        self.library_menu(menu, lambda name: f"this.SET('{target}', {json.dumps(name)})")

    def library_menu(self, menu, action):
        """The sound library in `menu`: General MIDI with a submenu for each family, Synth with its sounds,
        then My sounds. `action(name)` is the inline code of the entry of the sound called `name`."""
        library = self.store.data.get_item("library")
        families = menu.menuline(caption="General MIDI").menu()
        for family in library.get_item("gm").get_nodes():
            self.sound_entries(families.menuline(caption=family.attr["caption"]).menu(), family.value, action)
        sampled = library.get_item("sampled")
        if len(sampled):
            families = menu.menuline(caption="Sampled").menu()
            for family in sampled.get_nodes():
                self.sound_entries(families.menuline(caption=family.attr["caption"]).menu(), family.value, action)
        self.sound_entries(menu.menuline(caption="Synth").menu(), library.get_item("factory"), action)
        menu.menuline("-")
        saved = library.get_item("saved")
        if len(saved):
            self.sound_entries(menu.menuline(caption="My sounds").menu(), saved, action)
        else:
            menu.menuline(caption="My sounds", disabled=True)

    def sound_entries(self, menu, sounds, action):
        for node in sounds.get_nodes():
            menu.menuline(caption=node.attr["caption"], action=action(node.attr["name"]))

    def sound_designer(self, pane, instrument_id):
        """The Design palette: a toolbar with Open, Name, Save and Add oscillator, then the oscillators.
        A command icon writes a value under `ui.<id>`; a dataRpc calls the endpoint on that change."""
        ui = f"ui.{instrument_id}"
        pane.dataFormula(f"{ui}.designerTitle", "'Design · ' + name", name="^.name", _init=True)
        pane.dataFormula(f"{ui}.presetName", "preset", preset="^.preset", _init=True)
        frame = self.palette_frame(pane, f"^{ui}.designerTitle", f"{ui}.designer", ("340px", "90px", "320px", "380px"))
        top = frame.top.div(class_="palette-toolbar")
        self.sound_menu_slot(top, f"ui.{instrument_id}.pick", OPEN_ICON)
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

    # -- recorder -----------------------------------------------------------------------------------

    def recorder_panel(self, panel):
        """The multitrack recorder: a title row with its toolbar, then one row for each track.
        The toolbar has five groups: song, transport, loop, view and tracks.
        Every track loops on `recorder.bars`. The lanes are drawn again when `ui.recorderSignature`,
        the saved sounds or the zoom change."""
        root = panel
        head = panel.div(class_="recorder-head")
        head.h2("Recorder")
        song = self.toolbar_group(head, "Song")
        song.textbox(value="^recorder.title", aria_label="Song name", class_="song-title")
        bar = self.icon_bar(song, "Song commands", count=2)
        bar.menuline(caption="New song", icon=icon(NEW_SONG_ICON),
                     action="const name = prompt('Name of the new song', 'Untitled'); if (name) this.SET('ui.newSong', name)")
        bar.menuline(caption="Import a MIDI file", icon=icon(IMPORT_ICON), action="gramlot.logic.importMidi(this)")
        transport = self.toolbar_group(head, "Transport", datapath="transport")
        # Each command has its own bar, so each has its own colour: Play green, Stop orange, Record red.
        # Without tracks there is nothing to play; without a selected track there is nothing to record on.
        # Play pauses while the music plays, and the next Play goes on from the paused beat.
        # Stop goes back to the loop start.
        self.icon_bar(transport, "Play", color=PLAY_GREEN).menuline(
            caption="Play / Pause", icon=icon(PLAY_ICON), checked="^.playing", disabled="^ui.noTracks",
            action="gramlot.logic.playPause(this)")
        self.icon_bar(transport, "Stop").menuline(
            caption="Stop", icon=icon(STOP_ICON), disabled="^ui.noTracks", action="gramlot.logic.stopTransport(this)")
        self.icon_bar(transport, "Record", color=RECORD_RED).menuline(
            caption="Record on the selected track", icon=icon(RECORD_ICON), checked="^recorder.recording",
            disabled="^recorder.armed:=!{}",
            action="this.SET('recorder.recording', !this.GET('recorder.recording'))")
        self.small_knob(transport, "^.bpm", "BPM", 40, 240)
        self.number_field(transport, "^.meter", "Beats", 2, 7)
        position = transport.div(class_="small-field")
        position.span("Bar · beat")
        position.div("^ui.position", class_="position", aria_label="Bar and beat")
        loop = self.toolbar_group(head, "Loop")
        self.number_field(loop, "^recorder.bars", "Bars", 1, MAX_BARS)
        self.icon_bar(loop, "Metronome").menuline(
            caption="Metronome", icon=icon(METRONOME_ICON), checked="^recorder.metronome",
            action="this.SET('recorder.metronome', !this.GET('recorder.metronome'))")
        quantize_field = loop.div(class_="small-field")
        quantize_field.span("Quantize")
        quantize = quantize_field.menu(presentation="bar", aria_label="Quantize", class_="text-menu", min_width="80px")
        values = quantize.menuline(caption="^recorder.quantize", label="Quantize").menu()
        for value in QUANTIZE:
            values.menuline(caption=value, checked=f"^recorder.quantize:={{}} === '{value}'",
                            action=f"this.SET('recorder.quantize', '{value}')")
        view = self.toolbar_group(head, "View")
        zoom = self.icon_bar(view, "Zoom", count=2)
        zoom.menuline(caption="Zoom out", icon=icon(ZOOM_OUT_ICON), disabled="^ui.noTracks",
                      action=f"this.SET('ui.zoom', Math.max({ZOOM_MIN}, Math.round(this.GET('ui.zoom') / 1.5)))")
        zoom.menuline(caption="Zoom in", icon=icon(ZOOM_IN_ICON), disabled="^ui.noTracks",
                      action=f"this.SET('ui.zoom', Math.min({ZOOM_MAX}, Math.round(this.GET('ui.zoom') * 1.5)))")
        tracks = self.toolbar_group(head, "Tracks")
        self.sound_menu_slot(tracks, "ui.addTrack", ADD_ICON, "Add track")
        panel.div("^ui.importStatus", class_="import-status", aria_live="polite")
        root.dataRpc("new_song", name="^ui.newSong", _if="name", _onResult="this.SET('ui.newSong', null)")
        root.dataRpc("import_midi", song="^ui.import", _if="song",
                     _onResult="this.SET('ui.import', null); this.SET('ui.importStatus', result)",
                     _onError="this.SET('ui.import', null); this.SET('ui.importStatus', String(error.message))")
        root.dataFormula("ui.noTracks", "!(tracks && tracks.getNodes().length)", tracks="^recorder.tracks",
                         _init=True)
        root.dataController(func="recorderSignature", tracks="^recorder.tracks", bars="^recorder.bars",
                            meter="^transport.meter")
        root.dataRpc("add_track", sound="^ui.addTrack", _if="sound",
                     _onResult="this.SET('ui.addTrack', null); this.SET('ui.armTrack', result)")
        # Selecting a track links it to the instrument with the focus.
        root.dataRpc("arm_track", track="^ui.armTrack", instrument="=focus", _if="track",
                     _onResult="this.SET('ui.armTrack', null)")
        root.dataRpc("set_track_sound", choice="^ui.trackSound", _if="choice",
                     _onResult="this.SET('ui.trackSound', null)")
        root.dataRpc("clear_track", track="^ui.clearTrack", _if="track", _onResult="this.SET('ui.clearTrack', null)")
        root.dataRpc("remove_track", track="^ui.removeTrack", _if="track",
                     _onResult="this.SET('ui.removeTrack', null)")
        panel.dataSetter("ui.zoom", ZOOM_DEFAULT)
        panel.div(class_="recorder-lanes").remote(
            "recorder_lanes", signature="^ui.recorderSignature", saved="^saved_ids", zoom="^ui.zoom",
            _cachedRemote=True)

    def toolbar_group(self, parent, label, **attributes):
        """A group of the recorder toolbar, with its name above the commands."""
        group = parent.div(class_="toolbar-group", role="group", aria_label=label, **attributes)
        group.span(label, class_="group-label")
        return group

    @source
    def recorder_lanes(self, root, zoom=ZOOM_DEFAULT, **kwargs):
        """A ruler with the bar numbers, then for each track: its header and its lane with the notes.
        A beat is `zoom` pixels wide: a long song scrolls sideways, and the track headers stay on the left.
        In a lane the highest note of the track is at the top; the playhead moves over every lane."""
        recorder = self.store.data.get_item("recorder")
        tracks = recorder.get_item("tracks").get_nodes()
        if not tracks:
            # Without tracks a ruler has nothing to measure.
            root.p("No tracks. Add one with + and record it, or ask an MCP client to write it.", class_="lanes-empty")
            return
        meter = self.store.data.get_item("transport.meter")
        bars = recorder.get_item("bars")
        beats = bars * meter
        # A short song fills the width; a long one keeps `zoom` pixels for each beat and scrolls.
        columns = f"grid-template-columns: {TRACK_HEAD}px minmax({beats * zoom}px, 1fr)"
        ruler = root.div(class_="ruler-row", style=columns)
        ruler.div(class_="ruler-head")
        # The bar numbers are HTML: an SVG text stretches with the lane. A number shows only where it fits.
        scale = ruler.div(class_="ruler-scale",
                          style=f"grid-template-columns: repeat({bars}, minmax({meter * zoom}px, 1fr))")
        step = max(1, -(-24 // (meter * zoom)))
        for bar_number in range(bars):
            scale.span(str(bar_number + 1) if bar_number % step == 0 else "", class_="ruler-text")
        for node in tracks:
            self.track_row(root.div(class_="track", style=columns), node.label, node.value, beats, meter)

    def track_sound_menu(self, head, track_id, preset):
        """The sound of a track as a menu: a click on its name opens the sound library."""
        menu = head.menu(presentation="bar", aria_label="Track sound", class_="track-instrument",
                         min_width="130px").menuline(
            caption=preset).menu()
        self.library_menu(menu, lambda name: f"this.SET('ui.trackSound', {json.dumps(track_id + '|' + name)})")

    def track_row(self, row, track_id, track, beats, meter):
        """One row: the header (sound, mute, more) and the lane of notes. A click on the row selects
        the track: the keys play it and Record records on it. The sound names the track."""
        row.set_attr(class_=f"^recorder.armed:={{}} === '{track_id}' ? 'track selected' : 'track'",
                     connect_onpointerdown=f"gramlot.logic.selectTrack(this, '{track_id}')")
        head = row.div(class_="track-head", datapath=f"recorder.tracks.{track_id}")
        self.track_sound_menu(head, track_id, track.get_item("preset"))
        head.button("M", class_="^.muted:={} ? 'mute-button on' : 'mute-button'", aria_label="Mute",
                    title="Mute", connect_onclick="this.SET('.muted', !this.GET('.muted'))")
        more = head.menu(presentation="bar", aria_label="Track", class_="text-menu more-menu", min_width="34px")
        actions = more.menuline(caption="⋯").menu()
        actions.menuline(caption="Clear notes", action=f"this.SET('ui.clearTrack', '{track_id}')")
        actions.menuline(caption="Remove track", action=f"this.SET('ui.removeTrack', '{track_id}')")
        lane = row.div(class_="lane")
        svg = lane.svg(viewBox=f"0 0 {beats * LANE_BEAT} {LANE_HEIGHT}", preserveAspectRatio="none",
                       class_="lane-plot", role="img", aria_label=f"Notes of {track.get_item('preset')}")
        for beat in range(beats + 1):
            # Long songs draw only the bar lines: a line for every beat would hide the notes.
            if beat % meter == 0 or beats <= 64:
                svg.line(x1=beat * LANE_BEAT, y1=0, x2=beat * LANE_BEAT, y2=LANE_HEIGHT,
                         class_="lane-bar" if beat % meter == 0 else "lane-beat")
        events = [node.value for node in track.get_item("events").get_nodes()]
        notes = [note for event in events for note in event_notes(event)]
        if notes:
            low, high = min(notes), max(notes)
            step = LANE_HEIGHT / max(high - low + 1, 6)
            for event in events:
                for note in event_notes(event):
                    svg.rect(x=event.get_item("at") * LANE_BEAT, y=(high - note) * step,
                             width=event.get_item("length") * LANE_BEAT, height=step, class_="lane-note")
        lane.div(class_="lane-playhead")

    def display(self, readouts, instrument_id):
        """The current sound, the last note, its MIDI number, its intensity and the Hold state (Shift).
        A click on the sound opens the library: the chosen sound loads into the instrument."""
        ui = f"ui.{instrument_id}"
        self.sound_menu_slot(readouts, f"{ui}.pick", name_path=f"instruments.{instrument_id}.preset", lbl="Sound")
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
        # Four knobs on one row, closer together, so the Envelope is as high as the other modules.
        # A sampled sound brings the envelope of its samples: the module hides.
        envelope = self.module(synth, "Envelope", columns=4, hidden="^.engine:={} === 'sampler'")
        self.knob(envelope, ".attack", "Attack ms", 0, 2000, 10)
        self.knob(envelope, ".decay", "Decay ms", 0, 5000, 10)
        self.knob(envelope, ".sustain", "Sustain %", 0, 100, 1)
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
        options.setdefault("size", 40)
        knobs.knob(value=f"^{path}", min=minimum, max=maximum, step=step, lbl=label, lbl_position="BC",
                   showValue=True, live=True, **options)

    def module(self, parent, title, columns=2, **attributes):
        """A titled panel section with a formlet of knobs on `columns` columns."""
        section = parent.section(class_="module", **attributes)
        section.h2(title)
        return section.formlet(columns=columns, class_="knobs")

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
        """OCTAVES octaves plus a final C from FIRST_KEY. The sounding pitch adds the Octave transpose."""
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
