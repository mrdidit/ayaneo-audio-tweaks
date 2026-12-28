"""The app side of the headphone EQ over USB: the route tile's USB answer (run on a host JVM), the
call to the backend, the page's preamp and presets, and the overlay panel's headphone mode."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'
PANEL = (JAVA / 'HeadphoneEqPanel.java').read_text()
OVERLAY = (JAVA / 'OverlayEq.java').read_text()
SERVICE = (JAVA / 'RouteOverlayService.java').read_text()
CLIENT = (JAVA / 'RootClient.java').read_text()
MAIN = (JAVA / 'MainActivity.java').read_text()
SPEAKER = (JAVA / 'SystemEqPanel.java').read_text()

HARNESS = '''package dev.dmgaudio.fix;
import java.io.*; import java.nio.charset.StandardCharsets;
public final class UsbStatusHarness {
 public static void main(String[] args) throws Exception {
  ByteArrayOutputStream bytes=new ByteArrayOutputStream(); byte[] buffer=new byte[4096]; int n;
  while ((n=System.in.read(buffer))!=-1) bytes.write(buffer,0,n);
  RouteOverlayStatus status=RouteOverlayStatus.usb(Integer.parseInt(args[0]),new String(bytes.toByteArray(),StandardCharsets.UTF_8),Boolean.parseBoolean(args[1]));
  System.out.println(status.state);System.out.println(status.headphones);System.out.println(status.eqPath+" "+status.eqPaths);
  System.out.println(status.title);System.out.print(status.detail);
  RouteOverlayStatus speakers=RouteOverlayStatus.checking();
  if(speakers.headphones) throw new AssertionError("a speaker answer is marked as headphones");
  if(RouteOverlayStatus.opensOn(status,true)!=-1) throw new AssertionError("a USB answer names no speaker path");
  // 0.12.13: the panel's "i" names the path of what plays over the headphones; the tile's title stays plain.
  String on="usb_eq_supported=1\\nusb_eq_enabled=1\\nusb_rate=48000\\nusb_format=4\\nusb_eq_status=on\\n";
  String ull=on+"usb_route_count=1\\nusb_route_0_session=125\\nusb_route_0_stream=ultra_low_latency\\n";
  RouteOverlayStatus info=RouteOverlayStatus.usbForInfo(0,ull,false), tile=RouteOverlayStatus.usb(0,ull,false);
  if(!"USB headphones".equals(tile.title)) throw new AssertionError("the tile's title changed: "+tile.title);
  if(!"USB headphones \u00b7 ULL".equals(info.title)) throw new AssertionError("no path on the i: "+info.title);
  if(!info.detail.equals(tile.detail)||info.state!=tile.state||!info.headphones) throw new AssertionError("the i differs from the tile in more than its title");
  if(!"Primary".equals(RouteOverlayStatus.usbPaths(on+"usb_route_0_stream=low_latency\\n"))) throw new AssertionError("Primary");
  for(String media:new String[]{"deep_buffer","direct_pcm","compressed_offload","spatial"})
   if(!"Media".equals(RouteOverlayStatus.usbPaths("usb_route_0_stream="+media+"\\n"))) throw new AssertionError(media);
  if(!"Primary + ULL + Media".equals(RouteOverlayStatus.usbPaths("usb_route_2_stream=direct_pcm\\nusb_route_0_stream=ultra_low_latency\\nusb_route_1_stream=low_latency\\nusb_route_3_stream=deep_buffer\\n"))) throw new AssertionError("several streams");
  // Nothing it knows, nothing playing, or no answer: the title stays as it is.
  for(String none:new String[]{on,on+"usb_route_0_stream=other\\n",on+"usb_route_0_stream=none\\n",on+"usb_route_x_stream=low_latency\\n",on+"usb_route_123_stream=low_latency\\n",on+"route_0_stream=low_latency\\n"})
   if(!"USB headphones".equals(RouteOverlayStatus.usbForInfo(0,none,false).title)) throw new AssertionError("a path from nothing: "+none);
  if(!"USB headphones".equals(RouteOverlayStatus.usbForInfo(0,ull,true).title)) throw new AssertionError("a path on a look that timed out");
  if(!"USB headphones".equals(RouteOverlayStatus.usbForInfo(0,ull+"operation_busy=1\\n",false).title)) throw new AssertionError("a path on a busy look");
  if(!RouteOverlayStatus.usbPaths(null).isEmpty()) throw new AssertionError("null");
  // Only the backend's own word gives the overlays back to the speakers.
  String nl="\\n";
  if(!RouteOverlayStatus.usbRefused("usb_eq_supported=0"+nl+"usb_eq_status=unsupported"+nl+"success=0"+nl,false)) throw new AssertionError("the backend's no is not taken");
  if(!RouteOverlayStatus.usbRefused("usb_eq_supported=1"+nl+"usb_eq=1"+nl+"usb_eq_supported=0"+nl,false)) throw new AssertionError("the helper's later no is not taken");
  if(RouteOverlayStatus.usbRefused("usb_eq_supported=1"+nl+"usb_eq_status=idle"+nl,false)) throw new AssertionError("a yes is taken as a no");
  if(RouteOverlayStatus.usbRefused("usb_eq=1"+nl+"operation_busy=1"+nl+"success=0"+nl,false)) throw new AssertionError("a busy look is taken as a no");
  if(RouteOverlayStatus.usbRefused("usb_eq_supported=0"+nl+"operation_busy=1"+nl,false)) throw new AssertionError("a busy look is taken as a no");
  if(RouteOverlayStatus.usbRefused("usb_eq_supported=0"+nl,true)) throw new AssertionError("a look that timed out is taken as a no");
  if(RouteOverlayStatus.usbRefused("",false)||RouteOverlayStatus.usbRefused(null,false)||RouteOverlayStatus.usbRefused("su: not found"+nl,false)) throw new AssertionError("no answer is taken as a no");
 }
}'''


def answer(status, enabled=1, rate=96000, bits=4, gains='0,0,0,0,0,-12,0,0,0,0', mode='auto', level=0, supported=1, **more):
    fields = dict(usb_eq_supported=supported, usb_eq_enabled=enabled, usb_eq_gains=gains, usb_eq_mode=mode, usb_eq_level=level,
                  usb_eq_status=status, error='none', success=1)
    if rate:
        fields.update(usb_rate=rate, usb_format=bits)
    fields.update(more)
    return ''.join(f'{key}={value}\n' for key, value in fields.items())


class UsbRouteTileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('java'):
            raise unittest.SkipTest('A host JDK is needed for the route tile checks')
        cls.compiled = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.compiled.cleanup)
        classes = Path(cls.compiled.name)
        harness = classes / 'UsbStatusHarness.java'
        harness.write_text(HARNESS, encoding='utf-8')
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-d', str(classes), str(JAVA / 'RouteOverlayStatus.java'), str(harness)],
                       capture_output=True, text=True, check=True, timeout=60)

    def tile(self, text, code=0, timed_out=False):
        result = subprocess.run(['java', '-cp', self.compiled.name, 'dev.dmgaudio.fix.UsbStatusHarness', str(code), str(timed_out).lower()],
                                input=text, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        state, headphones, paths, title, detail = result.stdout.split('\n', 4)
        self.assertEqual((headphones, paths, title), ('true', '-1 0', 'USB headphones'))
        return state, detail

    def test_playing_with_the_curve_shows_rate_bits_and_on(self):
        self.assertEqual(self.tile(answer('on')), ('SUPPORTED', '96 kHz 24-bit\nHeadphone EQ on'))
        self.assertEqual(self.tile(answer('on', rate=44100, bits=2)), ('SUPPORTED', '44.1 kHz 16-bit\nHeadphone EQ on'))
        self.assertEqual(self.tile(answer('on', rate=384000, bits=3)), ('SUPPORTED', '384 kHz 24-bit\nHeadphone EQ on'))

    def test_off_flat_and_not_yet_written_are_told_apart(self):
        self.assertEqual(self.tile(answer('off', enabled=0)), ('IDLE', '96 kHz 24-bit\nHeadphone EQ off'))
        self.assertEqual(self.tile(answer('off', gains='0,0,0,0,0,0,0,0,0,0')), ('IDLE', '96 kHz 24-bit\nHeadphone EQ on · flat curve'))
        self.assertEqual(self.tile(answer('off', gains='0,0,0,0,0,0,0,0,0,0', mode='manual', level=0))[1],
                         '96 kHz 24-bit\nHeadphone EQ on · flat curve')
        # A flat curve with a manual level is a setting: it is on its way, not "flat".
        self.assertEqual(self.tile(answer('off', gains='0,0,0,0,0,0,0,0,0,0', mode='manual', level=-6))[1],
                         '96 kHz 24-bit\nHeadphone EQ on · follows in a moment')
        self.assertEqual(self.tile(answer('off'))[1], '96 kHz 24-bit\nHeadphone EQ on · follows in a moment')

    def test_nothing_playing_and_a_starting_sound(self):
        self.assertEqual(self.tile(answer('idle', rate=0)), ('IDLE', 'Nothing playing\nHeadphone EQ on'))
        self.assertEqual(self.tile(answer('never_used', rate=0, enabled=0)), ('IDLE', 'Nothing playing\nHeadphone EQ off'))
        self.assertEqual(self.tile(answer('waiting_for_stable_route', rate=0, success=0), code=5),
                         ('CHECKING', 'The sound is just starting\nHeadphone EQ on'))

    def test_what_is_not_heard_is_said_and_never_shown_as_on(self):
        self.assertEqual(self.tile(answer('unsupported_bit_width', rate=48000, bits=5, success=0), code=1),
                         ('UNSUPPORTED', '48 kHz 32-bit\nHeadphone EQ not heard at 32 bit: restart the device'))
        self.assertEqual(self.tile(answer('unsupported_rate', rate=768000, success=0), code=1),
                         ('UNSUPPORTED', '768 kHz 24-bit\nHeadphone EQ not heard at this sample rate'))
        for status in ('stage_missing', 'unsupported_route'):
            self.assertEqual(self.tile(answer(status, success=0), code=1),
                             ('UNSUPPORTED', '96 kHz 24-bit\nHeadphone EQ not heard on this USB output'))
        # "on" from the helper while the saved switch is off is not shown in the theme's colour.
        self.assertEqual(self.tile(answer('on', enabled=0))[0], 'IDLE')

    def test_faults_are_plain(self):
        self.assertEqual(self.tile('', timed_out=True), ('STALE', 'The audio service did not answer in time'))
        self.assertEqual(self.tile('usb_eq=1\noperation_busy=1\nsuccess=0\n'), ('BUSY', 'Another audio check is running; trying again'))
        self.assertEqual(self.tile('su: not found\n', code=127), ('ERROR', 'Grant root access to check the USB output'))
        self.assertEqual(self.tile(answer('unsupported', supported=0, rate=0, success=0, error='Switch on "Headphone EQ over USB"'), code=1),
                         ('UNSUPPORTED', 'Headphone EQ not available:\nSwitch on "Headphone EQ over USB"'))
        self.assertEqual(self.tile(answer('failed', success=0, error='write_refused'), code=1), ('ERROR', 'Could not be read'))
        self.assertEqual(self.tile(answer('something_new')), ('ERROR', 'Could not be read'))


class HeadphoneEqAppSourceTests(unittest.TestCase):
    def test_the_backend_call_carries_the_level_choice(self):
        call = CLIENT.split('static String usbEqArguments(boolean enabled, boolean manual, int levelHalfDb, int[] gainsHalfDb) {', 1)[1].split('\n    }\n', 1)[0]
        for needed in ('int level = manual ? levelHalfDb : 0;', 'if (level < -48 || level > 0) throw',
                       '.append(manual ? " manual " : " auto ").append(level);', 'if (gain < -12 || gain > 12) throw'):
            self.assertIn(needed, call)
        # Curve peak goes out as "manual" with the level the app worked out.
        self.assertIn('root.setUsbEq(on, spec.manual || spec.peak, spec.level(), spec.gains)', PANEL)
        self.assertIn('root.setUsbEq(on, mine.manual || mine.peak, mine.level(), mine.gains);', OVERLAY)
        # The tile's look never waits behind another command of the app, and only reads.
        tile = CLIENT.split('public Result inspectUsbEqOverlay() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (!COMMAND_LOCK.tryLock())', tile)
        self.assertIn('executeLocked("usb_system_eq.sh", "inspect", 10)', tile)
        self.assertNotIn('"set', tile)

    def test_the_page_has_the_three_preamp_choices_and_the_manual_slider(self):
        for needed in ('Ui.caption(activity, "Preamp")', 'Ui.segment(activity, "Auto")', 'Ui.segment(activity, "Curve peak")',
                       'Ui.segment(activity, "Manual")', 'manualPreamp = Ui.slider(activity, 48, false);',
                       'spec.preamp = manualPreamp.getProgress() - 48;',
                       'if (spec.peak) return EqResponse.peakCutHalfDb(spec.gains) / 2f;', 'store(preferences, shown());'):
            self.assertIn(needed, PANEL, needed)
        # What the backend holds is taken over; Curve peak is kept only when it is that very level.
        back = PANEL.split('static EqSpec backendSpec(Map<String, String> data, EqSpec local) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('EqResponse.peakCutHalfDb(spec.gains) == preamp', back)
        self.assertIn('java.util.Arrays.equals(local.gains, spec.gains)', back)
        self.assertIn('level.matches("0|-[1-9]|-[1-3][0-9]|-4[0-8]")', back)
        # A setting of the first trial builds (gains alone) is read as automatic.
        stored = PANEL.split('static EqSpec stored(SharedPreferences preferences) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('EqSpec.decode(preferences.getString(SPEC, null))', stored)
        self.assertIn('decode(preferences.getString(GAINS, ""))', stored)
        self.assertIn('only 44.1 to 384 kHz', PANEL)
        self.assertNotIn('192 kHz', PANEL)

    def test_own_presets_are_the_speaker_eqs_one_list(self):
        for needed in ('savePreset = Ui.chip(activity, "+ Save");', 'editPresets = Ui.chip(activity, "Edit");',
                       'presets.askName(suggestedPresetName(), shown());', 'presets.manage();',
                       'EqSpec saved = EqSpec.decode(value);'):
            self.assertIn(needed, PANEL, needed)
        # No list of its own: nothing in the panel stores or parses presets.
        self.assertNotIn('CUSTOM_PRESETS', PANEL)
        self.assertNotIn('Library.parse', PANEL)
        self.assertNotIn('new Library', PANEL)
        wiring = MAIN.split('headphoneEqPanel.setPresets(new HeadphoneEqPanel.Presets() {', 1)[1].split('headphoneEqPanel.setWorkingSync', 1)[0]
        self.assertIn('return systemEqPanel.presetLibrary();', wiring)
        self.assertIn('systemEqPanel.saveCustom(name, spec)', wiring)
        self.assertIn('manageEqPresets();', wiring)
        self.assertIn('systemEqPanel.setLibraryListener(headphoneEqPanel::presetsChanged);', wiring)
        # Every change of the list reaches the listener: a save, rename or delete, and one from the overlay.
        self.assertEqual(SPEAKER.count('if (libraryListener != null) libraryListener.run();'), 2)
        for method in ('private void storeLibrary() {', 'void reloadLibraryIfChanged() {'):
            self.assertIn('libraryListener.run();', SPEAKER.split(method, 1)[1].split('\n    }\n', 1)[0], method)
        save = SPEAKER.split('boolean saveCustom(String name, EqSpec spec) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('library.put(name, spec.encode())', save)
        self.assertIn('storeLibrary();', save)

    def test_the_apps_mark_moves_while_the_headphone_eq_is_read_or_written(self):
        self.assertIn('boolean working() { return busy; }', PANEL)
        self.assertIn('if (workingSync != null) workingSync.run();', PANEL.split('private void updateControls() {', 1)[1].split('\n    }\n', 1)[0])
        self.assertIn('headphoneEqPanel.setWorkingSync(this::showWorking);', MAIN)
        working = MAIN.split('private void showWorking() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('headphoneEqPanel != null && headphoneEqPanel.working()', working)
        self.assertIn('systemEqPanel != null && systemEqPanel.working()', working)

    def test_overlays_turn_to_the_headphones_only_while_they_are_in_use(self):
        in_use = PANEL.split('static boolean inUse(android.content.Context context) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('getBoolean(READY, false) && usbConnected(context)', in_use)
        # The app stores READY from the backend's own word that both files are loaded.
        self.assertIn('eqPrefs.edit().putBoolean(HeadphoneEqPanel.READY, usbEqConfigured(status)).apply();', MAIN)
        # One place decides, for the tile, the panel and the volume bar: in use, and not refused by the backend.
        self.assertEqual(SERVICE.count('HeadphoneEqPanel.inUse(this)'), 1)
        self.assertIn('private boolean phones() { return !headphonesRefused && HeadphoneEqPanel.inUse(this); }', SERVICE)
        self.assertEqual(SERVICE.count('phones()'), 6)  # Its definition, and: tile, panel, volume bar, turning, never elsewhere.
        self.assertIn('RootClient.Result asked = phones ? root.inspectUsbEqOverlay() : root.inspectRouteOverlay();', SERVICE)
        self.assertIn('RouteOverlayStatus status = phones ? RouteOverlayStatus.usb(result.exitCode, result.output, result.timedOut)', SERVICE)
        self.assertIn('View panel = eqPanel.build(phones ? OverlayEq.HEADPHONES : lastEqPath);', SERVICE)
        self.assertIn('if (!phones) eqPanel.noteOpening(lastEqNote);', SERVICE)
        bar = SERVICE.split('private void openOnPlayingPath() {', 1)[1].split('lastEqPath = -1;', 1)[0]
        self.assertIn('if (phones()) {', bar)
        self.assertIn('openEqPanel();', bar)
        # The service itself never writes the headphone EQ.
        self.assertNotIn('setUsbEq', SERVICE)

    def test_a_headphone_eq_that_is_not_there_gives_the_overlays_back_to_the_speakers(self):
        # Audit 84, RD1 (his yes, 2026-12-26). Only the backend's own word counts, never a busy or failed look.
        tile = SERVICE.split('private void refreshRoute(', 1)[1].split('handler.post(() -> {', 1)[0]
        self.assertIn('final boolean refused = phones && RouteOverlayStatus.usbRefused(asked.output, asked.timedOut);', tile)
        self.assertLess(tile.index('if (refused) {'), tile.index('asked = root.inspectRouteOverlay();'))
        self.assertIn('if (refused) headphonesRefused();', SERVICE)
        refused = SERVICE.split('private void headphonesRefused() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('headphonesRefused = true;', refused)
        self.assertIn('turnPanel();', refused)
        # The panel tells its host once, from its first read only.
        take = OVERLAY.split('private void takeHeadphones(RootClient.Result result, boolean inspect) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (inspect && refused != null && RouteOverlayStatus.usbRefused(result.output, result.timedOut)) {', take)
        self.assertIn('refused = null;', take)
        self.assertIn('eqPanel.onRefused(this::headphonesRefused);', SERVICE)
        # Nothing is stored: the next plug or pull asks the backend again.
        self.assertNotIn('HeadphoneEqPanel.READY', SERVICE)
        self.assertNotIn('HeadphoneEqPanel.READY', OVERLAY)

    def test_the_open_panel_follows_plugging_in_and_pulling_out(self):
        # His finding A, 2026-12-26: the panel stayed the Headphone EQ's after unplugging.
        self.assertIn('if (audio != null) audio.registerAudioDeviceCallback(outputs, handler);', SERVICE)
        self.assertIn('if (audio != null) audio.unregisterAudioDeviceCallback(outputs);', SERVICE)
        self.assertIn('@Override public void onAudioDevicesAdded(android.media.AudioDeviceInfo[] added) { outputsChanged(); }', SERVICE)
        self.assertIn('@Override public void onAudioDevicesRemoved(android.media.AudioDeviceInfo[] removed) { outputsChanged(); }', SERVICE)
        changed = SERVICE.split('private void outputsChanged() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertLess(changed.index('headphonesRefused = false;'), changed.index('turnPanel();'))
        turn = SERVICE.split('private void turnPanel() {', 1)[1].split('\n    }\n', 1)[0]
        # Only an open panel that shows the wrong output; the service stays while it turns.
        self.assertIn('if (stopped || cover == null || eqPanel == null || eqPanel.headphones() == phones()) return;', turn)
        self.assertLess(turn.index('turning = true;'), turn.index('closeEqPanel();'))
        self.assertLess(turn.index('closeEqPanel();'), turn.index('turning = false;'))
        self.assertIn('if (tile != null) openEqPanel(); else openOnPlayingPath();', turn)
        self.assertIn('if (panelOnly && tile == null && !turning) stopSelf();', SERVICE)
        # Closing the old panel still sends a change not yet written: closeEqPanel is the one way out.
        self.assertEqual(turn.count('eqPanel.close()'), 0)

    def test_the_headphone_panel_has_the_i_with_the_tiles_lines(self):
        # His finding B, 2026-12-26.
        self.assertIn('static final String USB_READING = "Checking USB output…";', OVERLAY)
        self.assertIn('static final String USB_UNREAD = "The USB output could not be read.";', OVERLAY)
        read = OVERLAY.split('    private void readRoute() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('routeInfo.setText(routeReading());', read)
        self.assertIn('said = RouteOverlayStatus.answered(found) ? routeSaid(found) : unread;', read)
        # The speakers' wording is unchanged.
        self.assertIn('static final String ROUTE_UNREAD = "The speaker route could not be read.";', OVERLAY)

    def test_preamp_has_a_button_before_the_presets_and_a_window_of_its_own(self):
        # His word, 2026-12-26: "preamp button before presets", "opened from a preamp button so from its own window".
        build = OVERLAY.split('    View build(int routePath) {', 1)[1].split('\n    private FrameLayout frame;', 1)[0]
        self.assertLess(build.index('presetLine.addView(preampChip, preampParams);'), build.index('presetLine.addView(scroller,'))
        self.assertIn('preampChip.setOnClickListener(view -> openPreamp());', build)
        self.assertIn('presetChips.add(preampChip);', build)  # Dimmed with the presets while the EQ is not usable.
        # The panel itself gets no preamp controls: they are made only when the window opens.
        self.assertNotIn('Ui.slider(', build)
        window = OVERLAY.split('    private void openPreamp() {', 1)[1].split('\n    private void preampChanged() {', 1)[0]
        self.assertIn('if (preampWindow != null || frame == null || !usable) return;', window)
        self.assertIn('String[] names = {"Auto", "Curve peak", "Manual"};', window)
        self.assertIn('preampSlider = Ui.slider(context, 48, false);', window)
        self.assertIn('shown().preamp = progress - 48;', window)
        self.assertIn('spec.peak = mode == 1;\n                spec.manual = mode == 2;', window)
        # A change goes the faders' way: marked, then written by the panel's one write.
        changed = OVERLAY.split('    private void preampChanged() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('edited();', changed)
        self.assertIn('queue(0);', window)
        self.assertIn('if (!tracking) queue(writeDelay());', window)
        self.assertNotIn('root.', window)
        # The controller, where it is switched on for the panel: it stays inside the window, and B closes the
        # window before the panel.
        self.assertIn('column.setDescendantFocusability(android.view.ViewGroup.FOCUS_BLOCK_DESCENDANTS);', window)
        self.assertIn('preampSlider.setFocusable(padOn());', window)
        self.assertIn('if (preampWindow != null) { focusPreamp(); return; }', OVERLAY)
        self.assertIn('if (event.getAction() == android.view.KeyEvent.ACTION_UP && (eqPanel == null || !eqPanel.back())) closeEqPanel();', SERVICE)
        back = OVERLAY.split('    boolean back() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (preampWindow == null) return false;', back)
        # The button says the choice in force; only the manual slider is live on "Manual".
        self.assertIn('return "Preamp · " + (spec.peak ? "Curve peak" : spec.manual ? levelText(spec.preamp) : "Auto");', OVERLAY)
        self.assertIn('preampSlider.setEnabled(usable && spec.manual);', OVERLAY)
        # Both writes already carried the choice: the speakers' and the headphones'.
        self.assertIn('root.setSystemEqV2(sentOn, sent[0].mode(), sent[0].level(), sent[0].gains)', OVERLAY)
        self.assertIn('root.setUsbEq(on, mine.manual || mine.peak, mine.level(), mine.gains);', OVERLAY)

    def test_the_output_choice_on_the_equalizer_page_is_lined_up_with_the_cards(self):
        # His screenshot, 2026-12-26: the box ran past the card's frame and sat tight on it.
        ui = (JAVA / 'Ui.java').read_text()
        self.assertIn('card.setBackground(new PixelBox(context, SURFACE, STROKE, 2, 4, false));', ui)  # A card's shadow edge: 4 dp.
        place = MAIN.split('eqOutputModes.setVisibility(View.GONE);', 1)[1].split('body.addView(systemEqPanel', 1)[0]
        self.assertIn('outputParams.setMarginEnd(Ui.dp(this, 4));', place)
        self.assertIn('outputParams.bottomMargin = Ui.dp(this, 12);', place)
        self.assertIn('body.addView(eqOutputModes, outputParams);', place)

    def test_the_overlay_panel_in_headphone_mode_reads_and_writes_only_the_headphone_backend(self):
        self.assertIn('static final int HEADPHONES = 3;', OVERLAY)
        self.assertIn('headphones = routePath == HEADPHONES;', OVERLAY)
        self.assertIn('if (headphones) specs[0].set(HeadphoneEqPanel.stored(preferences));', OVERLAY)
        self.assertIn('Ui.title(context, headphones ? "Headphone EQ" : "Speaker EQ", 17)', OVERLAY)
        self.assertIn('if (headphones) pathChips[index].setVisibility(View.GONE);', OVERLAY)
        read = OVERLAY.split('    private void read() {', 1)[1].split('final long before = SystemEqPanel.WRITES.get();', 1)[0]
        phones = read.split('if (headphones) {', 1)[1]
        self.assertIn('root.inspectUsbEq();', phones)
        self.assertIn('return;', phones)
        self.assertNotIn('SystemEq', phones)
        write = OVERLAY.split('    private void write() {', 1)[1].split('final boolean stale = seenWrites', 1)[0]
        phones = write.split('if (headphones) {', 1)[1]
        for needed in ('root.setUsbEq(on, mine.manual', 'HeadphoneEqPanel.store(preferences, mine);',
                       'preferences.edit().putBoolean(HeadphoneEqPanel.ON, on).apply();', 'HeadphoneEqPanel.overlayWrote();', 'return;'):
            self.assertIn(needed, phones, needed)
        for forbidden in ('setSystemEq', 'inspectSystemEq', 'storeSpecs', 'ON_INTENT', 'OVERLAY_WRITING'):
            self.assertNotIn(forbidden, phones, forbidden)
        # And the speaker mode is untouched by it: the speaker calls are still there, after the early return.
        rest = OVERLAY.split('final boolean stale = seenWrites', 1)[1]
        self.assertIn('root.setSystemEqV2(', rest)
        self.assertIn('root.setSystemEqV3(', rest)
        take = OVERLAY.split('private void takeHeadphones(RootClient.Result result, boolean inspect) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (!dirty[0]) specs[0].set(HeadphoneEqPanel.backendSpec(data, specs[0]));', take)
        self.assertIn('HeadphoneEqPanel.describe(data, failed, result.timedOut, enabled)', take)
        # The open Equalizer page reads again after a panel write.
        wrote = PANEL.split('static void overlayWrote() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (page != null) page.refresh();', wrote)

    def test_the_path_is_on_the_panels_i_only(self):
        # His word 2026-12-26: "Only on the I". The tile and the look at opening keep the plain answer.
        self.assertEqual(SERVICE.count('RouteOverlayStatus.usbForInfo('), 1)
        look = SERVICE.split('private RouteOverlayStatus lookAtHeadphonesUntilAnswered() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('return RouteOverlayStatus.usbForInfo(result.exitCode, result.output, result.timedOut);', look)
        self.assertEqual(SERVICE.count('RouteOverlayStatus.usb('), 1)


if __name__ == '__main__':
    unittest.main()
