package dev.dmgaudio.fix;

/** What the themed volume bar does with a key and what it shows; no Android state, so it is testable. */
final class VolumeBar {
    static final int IGNORE = 0, RAISE = 1, LOWER = 2, SWALLOW = 3;
    // android.view.KeyEvent's values, written out so this class runs in host tests.
    static final int KEY_VOLUME_UP = 24, KEY_VOLUME_DOWN = 25, KEY_DOWN = 0, KEY_UP = 1;
    /** The bar stays this long after the last step: long enough to reach its EQ block. */
    static final long SHOWN_MS = 3000;
    /**
     * Both volume keys together open the Speaker EQ panel: the second key has to go down within
     * this of the first, and before the first has repeated. Later than that it is an ordinary press.
     */
    static final long COMBO_MS = 300;

    static boolean combo(boolean otherKeyHeld, long sinceOtherPressMs, int repeatsSoFar) {
        return otherKeyHeld && repeatsSoFar == 0 && sinceOtherPressMs >= 0 && sinceOtherPressMs <= COMBO_MS;
    }

    /**
     * The bar and its EQ block sit centred as one piece: bar, gap, block. These are how far each
     * one's centre is from the centre of the screen along the bar; the bar moves towards its first
     * step, the block sits after the last. The block is a window of its own, so only it takes a touch.
     */
    static int barOffset(int gap, int blockLong) {
        return -(gap + blockLong) / 2;
    }

    static int eqOffset(int barLong, int gap, int blockLong) {
        return barOffset(gap, blockLong) + barLong / 2 + gap + blockLong / 2;
    }

    /**
     * The bar's wanted long side, shortened where the screen is too small for bar, gap and block
     * with a little room at both ends, so the block never lands on the bar.
     */
    static int fitLong(int wanted, int available, int gap, int blockLong, int room) {
        return Math.max(blockLong, Math.min(wanted, available - 2 * room - gap - blockLong));
    }
    /** A held key: Android hands the service one press, so the steps while holding are the bar's own. */
    static final long REPEAT_FIRST_MS = 400, REPEAT_MS = 110;
    /** A hold never runs on without a release for longer than the whole range twice over. */
    static final int REPEAT_LIMIT = 30;
    // An entry for a service Android's accessibility manager does not know is removed from its
    // list at once (S2 Pro, 2026-12-15), and it learns of services only at installs, updates and
    // boot. The entry is written only when the service is known; a short wait covers an install
    // that has only just finished. Not known after that: only a restart helps.
    static final long KNOWN_POLL_MS = 100;
    static final long KNOWN_LIMIT_MS = 3000;
    // Set by the app once it has seen that this device is one the bar is offered on. Without it
    // the service switches itself off when Android starts it.
    static final String OFFERED = "offered";
    /** Stored by the app beside OFFERED: the device changes its volume with a dial, not with volume keys. */
    static final String DIAL = "dial";
    /** Whether this is the two-screen device, kept for the service like DIAL. */
    static final String TWO_SCREENS = "two_screens";

    /**
     * The Pocket DMG has no volume keys: its dial is GameWindow's, which sets the media volume
     * itself and draws its own indicator, a strip on the right edge (134 x 604 px at 17 px from
     * the edge on the 1240 x 1080 screen, read on 2026-12-20; gone 2 s after the last step).
     * There the bar is shown when the media volume changes, always on the right, and thick and
     * close enough to the edge to cover that strip. Nowhere else.
     */
    static boolean dial(String deviceProfile) {
        return "dmg".equals(deviceProfile);
    }

    /**
     * The dial device's bar: 62 dp at 5 dp from the edge. Its solid part (all but the shadow, one
     * 2 dp unit on the far side) then covers the strip exactly: 1089..1224 px over 1089..1223.
     */
    static final int DIAL_THICK_DP = 62, DIAL_EDGE_DP = 5;

    /** One block of a bar of this long side, as exactLength laid it out. */
    static int blockSize(int longSide, int unit, int max) {
        int blocks = Math.max(1, max);
        return Math.max(unit, (longSide - EDGES * unit - unit * (blocks - 1)) / blocks);
    }

    /** The dial device's EQ block: its face as tall as one block of the bar, plus frame and shadow. */
    static int dialBlockLong(int longSide, int unit, int max) {
        return blockSize(longSide, unit, max) + 3 * unit;
    }

    // GameWindow's own strip on the dial device, restyled by the wheel strip overlay: its window in
    // GameWindow's units (72 of them are stripUnit pixels), 20 from the right edge and centred, and
    // the room under the bar, where tools/make_wheel_strip.py draws the "EQ" label.
    static final String GAMEWINDOW = "com.ayaneo.gamewindow";
    static final String STRIP_PACKAGE = "dev.dmgaudio.fix.wheelstrip";
    static final String STRIP_LAYOUT = "layout_brightness", STRIP_LAYOUT_FILE = "res/layout/layout_brightness.xml";
    static final float STRIP_WIDE = 151f, STRIP_HIGH = 679f;
    static final int STRIP_EDGE = 20;
    /** Where the bar's panel ends, shadow included: the touch area is all of the strip's window below it. */
    static final float STRIP_TAP_TOP = 562.93f;
    /** GameWindow hides its strip this long after the last step. */
    static final long STRIP_SHOWN_MS = 2000;

    /**
     * Whether GameWindow's strip layout comes from the wheel strip overlay: Android names the file a
     * resource is read from, and GameWindow's own copy has a shortened name ("res/LE.xml").
     */
    static boolean stripIn(String layoutFile) {
        return STRIP_LAYOUT_FILE.equals(layoutFile);
    }

    /** Pixels for 72 of GameWindow's units, as it works them out from the screen (AppUiAdapter, 1.5.110). */
    static float stripUnit(int widthPx, int heightPx, int densityDpi) {
        float longSide = Math.max(widthPx, heightPx), shortSide = Math.min(widthPx, heightPx);
        if (shortSide <= 0 || densityDpi <= 0) return 0f;
        float unit = longSide * 72f / 1920f;
        int smallest = (int) (shortSide / (densityDpi / 160f));
        if (smallest >= 540) return unit;
        float factor = smallest <= 360 ? 0.8f : smallest <= 426 ? 1.1f : smallest <= 480 ? 0.6f : smallest <= 490 ? 0.7f : 0f;
        return unit - (longSide / shortSide - 1.7777778f) * unit * factor;
    }

    /**
     * The touch area round the strip's "EQ" label, as wide as the strip's window and from under the
     * bar to the window's foot (the label alone was easy to miss): width, height, distance from the right edge and
     * distance below the screen's middle, in pixels. Null when the screen is unknown.
     */
    static int[] stripTap(int widthPx, int heightPx, int densityDpi) {
        float unit = stripUnit(widthPx, heightPx, densityDpi);
        if (unit <= 0f) return null;
        float scale = unit / 72f;
        int edge = (int) (unit * STRIP_EDGE / 72f);
        float high = STRIP_HIGH - STRIP_TAP_TOP;
        float middle = STRIP_TAP_TOP + high / 2f - STRIP_HIGH / 2f;
        return new int[] {
                Math.round(STRIP_WIDE * scale),
                Math.round(high * scale),
                edge,
                Math.round(middle * scale)};
    }
    static final String VOLUME_CHANGED = "android.media.VOLUME_CHANGED_ACTION";
    static final String VOLUME_STREAM = "android.media.EXTRA_VOLUME_STREAM_TYPE";

    /**
     * The devices the bar is offered on, by the backend's device profile: the Pocket S2 Pro, and
     * the Pocket S mini since its key handling was read on 2026-12-15. The root script holds the
     * same, each with its one firmware. The Pocket ACE since 2026-12-20: Android 13 and the same
     * key handling as the S mini. The Pocket DMG on both its firmwares since 2026-12-20; its 0303
     * had GameWindow 1.5.66 then, whose key service leaves the volume keys alone. The Pocket EVO and
     * the Pocket FIT Elite (Android 16) since 2026-12-20 too. The Pocket DS since 2026-12-28: its
     * keys and its bottom-screen touch bar were watched stepping the media volume.
     */
    static boolean offeredOn(String deviceProfile) {
        return "s2pro".equals(deviceProfile) || "smini".equals(deviceProfile) || "ace".equals(deviceProfile)
                || "dmg".equals(deviceProfile) || "evo".equals(deviceProfile) || "fitelite".equals(deviceProfile)
                || "ds".equals(deviceProfile);
    }

    /**
     * The Pocket DS has two screens, and its Ayaneo home app can give each its own volume: its key
     * service then takes the volume keys and steps that screen's volume, not the media volume
     * (home app 1.0.125, read on 2026-12-28). The bar is drawn on the top screen, Android's default
     * display, and steps the media volume, so it steps aside while that option is on.
     */
    static boolean twoScreens(String deviceProfile) {
        return "ds".equals(deviceProfile);
    }

    /** Ayaneo's switch for it, a system setting. The home app reads a missing value as on. */
    static final String SCREEN_VOLUME_SETTING = "ayaneo/share/dual_screen_volume_control";

    /** Whether the keys are Ayaneo's: anything but a plain "0" (missing and unreadable included). */
    static boolean screenVolumeOn(String setting) {
        return !"0".equals(setting);
    }

    static final String PREFS = "volume_bar", POSITION = "position", WANTED = "wanted";
    static final String[] POSITIONS = {"top", "bottom", "left", "right"};
    static final String[] POSITION_LABELS = {"Top", "Bottom", "Left", "Right"};

    private VolumeBar() { }

    /**
     * Android hands the service every key press; only volume up and down are acted on, and only
     * while media volume is what they change. A first press moves one step. Its repeats and its
     * release are swallowed with it, and only then: a key whose press went on to Android (a call,
     * ringing, a refusal, a key already down when the service started) keeps going to Android
     * whole. Every other key is passed on untouched.
     */
    static int action(int keyCode, int keyAction, int repeatCount, boolean mediaVolumeIsTarget, boolean pressTaken) {
        if (keyCode != KEY_VOLUME_UP && keyCode != KEY_VOLUME_DOWN) return IGNORE;
        if (keyAction == KEY_UP) return pressTaken ? SWALLOW : IGNORE;
        if (keyAction != KEY_DOWN) return IGNORE;
        if (repeatCount > 0) return pressTaken ? SWALLOW : IGNORE;
        if (!mediaVolumeIsTarget) return IGNORE;
        return keyCode == KEY_VOLUME_UP ? RAISE : LOWER;
    }

    /**
     * Whether a held key takes another step: not past either end, not without limit, and never
     * with the screen off. Android stops handing keys to the service then, so the release of a
     * key held while the screen goes off would never arrive.
     */
    static boolean repeats(int direction, int step, int max, int repeatsSoFar, boolean screenInteractive,
                           int stepLeftByTheBar) {
        if (!screenInteractive) return false;
        // Something else moved the volume meanwhile (another app, a headset's own buttons, a
        // route change with its own step): the hold ends rather than stepping on from there.
        if (step != stepLeftByTheBar) return false;
        if (repeatsSoFar >= REPEAT_LIMIT) return false;
        return direction == RAISE ? step < max : direction == LOWER && step > 0;
    }

    static String validPosition(String position) {
        for (String known : POSITIONS) if (known.equals(position)) return known;
        return POSITIONS[0];
    }

    static boolean upright(String position) {
        return "left".equals(position) || "right".equals(position);
    }

    /**
     * The bar carries no text but one number: the current step, inside that step's own block
     * (step 1 in the first block, the top step in the last). Muted shows no number and no lit
     * block: the empty bar says it. -1 then.
     */
    /**
     * The bar's long side in pixels, made to fit its blocks exactly, so the space after the last
     * block equals the space before the first. unit is the pixel grid (frame, gap and shadow are
     * one unit each; two units of padding all round, plus the shadow on the far side).
     */
    static int exactLength(int wanted, int unit, int max) {
        int blocks = Math.max(1, max);
        int block = Math.max(unit, (wanted - EDGES * unit - unit * (blocks - 1)) / blocks);
        return EDGES * unit + block * blocks + unit * (blocks - 1);
    }

    /** Near side: frame and two units of padding. Far side: the same and the shadow. */
    static final int NEAR = 3, FAR = 4, EDGES = NEAR + FAR;

    static int numberedBlock(int step, int max) {
        if (step <= 0) return -1;
        return Math.min(step, Math.max(1, max)) - 1;
    }

    static String blockNumber(int step, int max) {
        return String.valueOf(Math.max(0, Math.min(step, Math.max(1, max))));
    }

    /** Whether this app's service is in Android's list of enabled accessibility services. */
    static boolean listed(String current, String component) {
        if (current == null) return false;
        for (String entry : current.split(":")) if (entry.equals(component)) return true;
        return false;
    }
}
