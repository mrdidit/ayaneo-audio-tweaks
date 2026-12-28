package dev.dmgaudio.fix;

import android.content.Context;
import android.graphics.PixelFormat;
import android.net.Uri;
import android.opengl.GLSurfaceView;
import android.os.Handler;
import android.os.Looper;
import android.view.GestureDetector;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.BaseAdapter;
import android.widget.FrameLayout;
import android.widget.ListView;
import android.widget.TextView;

import javax.microedition.khronos.egl.EGLConfig;
import javax.microedition.khronos.opengles.GL10;

/**
 * The visualiser: projectM drawing over the running game or player, in a window of the whole
 * screen. The app underneath stays the one in front for Android, so its sound goes on. The sound
 * comes from the helper the spectrum bars use, so it is what the speakers play, every path.
 *
 * While it shows it holds the controller: left and right change the preset, up picks one at random,
 * down shows or hides the usage panel, Select opens the browser (presets, favourites, hidden and
 * crashed ones), Start opens "Visualisation Settings", A switches auto change, Y stars the preset,
 * X hides it for good, B or Back closes. By touch: a swipe left or right changes the preset, up is
 * random, down the usage panel, a long press the browser, a tap closes. It closes with the screen
 * as well, and draws only while it is shown.
 */
final class Visualiser implements GLSurfaceView.Renderer, Spectrum.Listener, Spectrum.Sound {
    /** {@code back}: closed by the user, who goes back to where it was opened from. */
    interface Closed { void closed(boolean back); }

    /** Pictures a second: the user's choice of 30 or 60, read when it opens. */
    private int fps = 30;
    /** The picture is drawn at this part of the screen's size each way, and scaled up: 2, or 1 for full. */
    private int scaleDown = 2;
    /** The other settings, as VisualiserPresets stores them. */
    private int autoMode, autoSeconds = 30, blendTenths = 15, sleepMinutes, beatTenths = 10;
    /** "Preset borders: Hidden": a preset's border sizes are cleared before the engine gets it. */
    private boolean borders = true;
    /** "Change on beats" (0 for off), "Mesh detail" and "Aspect correction". */
    private int cutTenths, meshWidth = 48;
    private boolean aspect = true;
    /** The change that is being made was asked for by a beat: it comes at once, with no blend. */
    private boolean cutting;
    private final Runnable beatChange = new Runnable() {
        @Override public void run() {
            if (!shown || covered() || cutTenths == 0) return;
            cutting = true;
            if (autoMode == VisualiserPresets.AUTO_IN_ORDER) step(1);
            else if (autoMode == VisualiserPresets.AUTO_FAVOURITES) favourite();
            else random();
            cutting = false;
        }
    };
    /** Sound waiting for the next picture: about a third of a second at most. */
    static final int WAITING_MOST = 8;
    private static final long NOTE_MS = 3000;
    static final String NO_FOLDER = "No presets folder yet. Choose one in the app, on the Audio Tweaks page.";
    static final String NO_DELETING = "The app may not delete in this folder yet.\nChoose the presets folder once more in the app.";
    private static final long DELETE_ASK_MS = 6000;
    static final String NO_PRESETS = "No presets found in the folder.";
    static final String HINT = "Left / right: preset · Up: random · Down: usage\nSelect: presets · Start: settings · A: auto change\n"
            + "Y: favourite · X: hide · B or tap: close";
    /** The button map shows once, on the first opening, for this long. */
    private static final long HINT_MS = 9000;
    /** A preset that has drawn this many pictures did not take the engine down. */
    static final int GOOD_PICTURES = 45;
    private static final long USAGE_MS = 1000;
    /** The graphics chip's own load figure, where the device lets an app read it. */
    private static final String GPU_BUSY = "/sys/class/kgsl/kgsl-3d0/gpu_busy_percentage";

    private final Context context;
    private final WindowManager windows;
    private final Closed closed;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final java.util.concurrent.ExecutorService reader = java.util.concurrent.Executors.newSingleThreadExecutor();
    private final java.util.ArrayDeque<short[]> waiting = new java.util.ArrayDeque<>();
    private FrameLayout root;
    private GLSurfaceView surface;
    private TextView note;
    private View list;
    private ListView listRows;
    private TextView listTitle;
    private String listFolder = "";
    /** The two menus' titles: bigger than their rows (his word, 2026-12-26). */
    static final int TITLE_SIZE = 20;
    static final String BROWSER_TITLE = "Preset Browser";
    /** The buttons of each screen, as its controls box and the "Controls" screen show them: button, what it does. */
    static final String[][] PICTURE_CONTROLS = {{"◄ ►", "Previous / next preset"}, {"L1 R1", "Previous / next preset"},
            {"▲", "Random preset"}, {"▼", "Usage panel on / off"}, {"A", "Auto change on / off"}, {"Y", "Favourite on / off"},
            {"X", "Hide the preset"}, {"Select", "Preset Browser"}, {"Start", "Visualisation Settings"}, {"B", "Close"}};
    static final String[][] TOUCH_CONTROLS = {{"Swipe ◄ ►", "Previous / next preset"}, {"Swipe ▲", "Random preset"},
            {"Swipe ▼", "Usage panel on / off"}, {"Long press", "Preset Browser"}, {"Tap", "Close"}};
    static final String[][] BROWSER_CONTROLS = {{"A", "Show preset / open folder"}, {"B", "Back"}, {"Y", "Favourite on / off"},
            {"X", "Hide"}, {"L1 R1", "Page up / down"}, {"Start", "Settings"}};
    static final String[][] HIDDEN_CONTROLS = {{"X", "Show again (unhide)"}, {"A", "Look at it"},
            {"Y", "Delete the file (asks first)"}, {"B", "Back"}};
    static final String[][] CRASHED_CONTROLS = {{"A", "Try again"}, {"X", "Delete the file (asks first)"}, {"B", "Back"}};
    static final String[][] SETTINGS_CONTROLS = {{"▲ ▼", "Pick a setting"}, {"◄ ► A", "Change"}, {"Select", "Preset Browser"},
            {"B", "Close"}};

    static String[][] browserControls(String folder) {
        return VisualiserPresets.HIDDEN_FOLDER.equals(folder) ? HIDDEN_CONTROLS
                : VisualiserPresets.CRASHED_FOLDER.equals(folder) ? CRASHED_CONTROLS : BROWSER_CONTROLS;
    }

    /** "Visualisation Settings": a menu of its own, in the app's controls. */
    private View menu;
    private int menuRow;
    private TextView[] menuNames;
    /** A row's control: the app's segmented choice, slider or switch; a slider's value is written beside it. */
    private View[] menuControls;
    private TextView[] menuValues;
    private boolean menuSyncing;
    /** The crashed preset X was pressed on once: a second X deletes its file. */
    private String deleteAsked;
    private final Runnable forgetDelete = () -> deleteAsked = null;
    private java.util.List<VisualiserPresets.Row> listShown = new java.util.ArrayList<>();
    private java.util.Set<String> skipped = new java.util.HashSet<>();
    private java.util.Set<String> favourites = new java.util.HashSet<>(), hidden = new java.util.HashSet<>();
    /** Never shown by itself: what took the engine down and what the user hid. */
    private java.util.Set<String> blocked = new java.util.HashSet<>();
    private final Runnable sleep = () -> close(false);
    private volatile boolean timing;
    private volatile int cpuHeat = -1, gpuHeat = -1;
    private final Runnable autoChange = new Runnable() {
        @Override public void run() {
            if (!shown || autoMode == VisualiserPresets.AUTO_OFF) return;
            if (!covered()) {
                if (autoMode == VisualiserPresets.AUTO_IN_ORDER) step(1);
                else if (autoMode == VisualiserPresets.AUTO_FAVOURITES) favourite();
                else random();
            }
            handler.postDelayed(this, autoSeconds * 1000L);
        }
    };
    private Uri folder;
    private java.util.List<VisualiserPresets.Entry> presets = new java.util.ArrayList<>();
    private int current = -1;
    private boolean shown;
    // The drawing thread's own.
    private long engine;
    private String presetText, pictureFolder;
    private int goodLeft;
    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (!shown || surface == null) return;
            surface.requestRender();
            handler.postDelayed(this, 1000 / fps);
        }
    };
    private final java.util.Random random = new java.util.Random();
    private TextView usage;
    // Counted by the drawing thread, read for the usage panel.
    private final java.util.concurrent.atomic.AtomicLong drawn = new java.util.concurrent.atomic.AtomicLong(),
            drawNanos = new java.util.concurrent.atomic.AtomicLong();
    private long usageAt, usageCpu, usageDrawn, usageNanos;
    private final Runnable showUsage = new Runnable() {
        @Override public void run() {
            if (!shown || usage == null) return;
            long now = android.os.SystemClock.elapsedRealtime(), cpu = android.os.Process.getElapsedCpuTime();
            long pictures = drawn.get(), nanos = drawNanos.get();
            long wall = Math.max(1, now - usageAt), made = pictures - usageDrawn;
            usage.setText(VisualiserPresets.usage(current, presets.size(), made * 1000.0 / wall,
                    made > 0 ? (nanos - usageNanos) / 1e6 / made : 0, VisualiserPresets.cpuPercent(cpu - usageCpu, wall),
                    gpuBusy(), cpuHeat >= 0 ? cpuHeat : null, gpuHeat >= 0 ? gpuHeat : null, milliamps(), charging()));
            usageAt = now; usageCpu = cpu; usageDrawn = pictures; usageNanos = nanos;
            handler.postDelayed(this, USAGE_MS);
        }
    };
    private final Runnable hideNote = () -> { if (note != null) note.setVisibility(View.GONE); };

    Visualiser(Context context, WindowManager windows, Closed closed) {
        this.context = context;
        this.windows = windows;
        this.closed = closed;
    }

    /** False when the window could not be shown. */
    boolean open() {
        if (shown || !VisualiserEngine.load()) return false;
        android.content.SharedPreferences preferences = context.getSharedPreferences(EqPrefs.FILE, 0);
        readSettings(preferences);
        favourites = new java.util.HashSet<>(preferences.getStringSet(VisualiserPresets.FAVOURITES, new java.util.HashSet<>()));
        hidden = new java.util.HashSet<>(preferences.getStringSet(VisualiserPresets.HIDDEN, new java.util.HashSet<>()));
        // A preset still marked as loading took the engine down last time: it is skipped from now on.
        skipped = new java.util.HashSet<>(preferences.getStringSet(VisualiserPresets.SKIPPED, new java.util.HashSet<>()));
        String unfinished = preferences.getString(VisualiserPresets.LOADING, null);
        if (unfinished != null) {
            skipped.add(unfinished);
            preferences.edit().putStringSet(VisualiserPresets.SKIPPED, skipped).remove(VisualiserPresets.LOADING).apply();
        }
        block();
        root = new FrameLayout(context) {
            @Override public void onScreenStateChanged(int state) {
                super.onScreenStateChanged(state);
                if (state == SCREEN_STATE_OFF) post(() -> close(false));
            }

            @Override public boolean dispatchKeyEvent(KeyEvent event) { return key(event) || super.dispatchKeyEvent(event); }
        };
        root.setBackgroundColor(Palette.alpha(Ui.SHADOW, 255));
        surface = new GLSurfaceView(context);
        surface.setEGLContextClientVersion(3);
        surface.setPreserveEGLContextOnPause(true);
        surface.setRenderer(this);
        surface.setRenderMode(GLSurfaceView.RENDERMODE_WHEN_DIRTY);
        surface.addOnLayoutChangeListener((view, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
            int width = (right - left) / scaleDown, height = (bottom - top) / scaleDown;
            if (width > 0 && height > 0) surface.getHolder().setFixedSize(width, height);
        });
        root.addView(surface, new FrameLayout.LayoutParams(-1, -1));
        // The preset's name and every other note: the theme's own colour in the app's pixel box.
        note = Ui.label(context, "", 14, Ui.ACCENT);
        note.setBackground(new Ui.PixelBox(context, Palette.alpha(Ui.SURFACE, Math.round(OverlayEq.PANEL_OPACITY * 255)),
                Ui.STROKE, 2, 3, false));
        note.setPadding(Ui.dp(context, 12), Ui.dp(context, 8), Ui.dp(context, 12), Ui.dp(context, 8));
        note.setGravity(Gravity.CENTER);
        note.setVisibility(View.GONE);
        FrameLayout.LayoutParams noteParams = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        noteParams.bottomMargin = Ui.dp(context, 24);
        root.addView(note, noteParams);
        GestureDetector gestures = new GestureDetector(context, new GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDown(MotionEvent event) { return true; }
            @Override public boolean onSingleTapUp(MotionEvent event) { close(true); return true; }
            @Override public void onLongPress(MotionEvent event) { showList(); }
            @Override public boolean onFling(MotionEvent from, MotionEvent to, float x, float y) {
                if (Math.abs(x) > Math.abs(y) * 1.5f) step(x < 0 ? 1 : -1);
                else if (Math.abs(y) > Math.abs(x) * 1.5f) { if (y < 0) random(); else toggleUsage(); }
                else return false;
                return true;
            }
        });
        root.setOnTouchListener((view, event) -> { awake(); gestures.onTouchEvent(event); return true; });
        root.setFocusable(true);
        root.setFocusableInTouchMode(true);
        WindowManager.LayoutParams params = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                // Focusable: the controller is the visualiser's while it shows. The app underneath
                // stays the one in front for Android all the same.
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON,
                PixelFormat.OPAQUE);
        params.gravity = Gravity.TOP | Gravity.LEFT;
        if (android.os.Build.VERSION.SDK_INT >= 28) {
            params.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        }
        try {
            windows.addView(root, params);
        } catch (RuntimeException error) {
            android.util.Log.w("AudioTweaks", "Could not show the visualiser", error);
            root = null;
            surface = null;
            return false;
        }
        shown = true;
        root.requestFocus();
        Spectrum.sound(this);
        Spectrum.listen(context, this);
        handler.post(tick);
        // The button map: once, on the first opening.
        if (!preferences.getBoolean(VisualiserPresets.HINT_SEEN, false)) {
            preferences.edit().putBoolean(VisualiserPresets.HINT_SEEN, true).apply();
            say(HINT, HINT_MS);
        }
        readFolder();
        if (autoMode != VisualiserPresets.AUTO_OFF) handler.postDelayed(autoChange, autoSeconds * 1000L);
        awake();
        return true;
    }

    private void readSettings(android.content.SharedPreferences preferences) {
        autoMode = VisualiserPresets.setting(preferences, VisualiserPresets.AUTO_MODE);
        autoSeconds = VisualiserPresets.setting(preferences, VisualiserPresets.AUTO_SECONDS);
        blendTenths = VisualiserPresets.setting(preferences, VisualiserPresets.BLEND_TENTHS);
        sleepMinutes = VisualiserPresets.setting(preferences, VisualiserPresets.SLEEP_MINUTES);
        scaleDown = VisualiserPresets.setting(preferences, VisualiserPresets.SCALE_DOWN);
        fps = VisualiserPresets.setting(preferences, VisualiserPresets.PICTURES);
        beatTenths = VisualiserPresets.setting(preferences, VisualiserPresets.BEAT_TENTHS);
        borders = VisualiserPresets.setting(preferences, VisualiserPresets.BORDERS) != 0;
        cutTenths = VisualiserPresets.setting(preferences, VisualiserPresets.CUT_TENTHS);
        meshWidth = VisualiserPresets.setting(preferences, VisualiserPresets.MESH);
        aspect = VisualiserPresets.setting(preferences, VisualiserPresets.ASPECT) != 0;
    }

    /** On the drawing thread. */
    private void look() {
        if (engine != 0) VisualiserEngine.look(engine, meshWidth, VisualiserPresets.meshHeight(meshWidth), aspect, cutTenths > 0,
                Math.max(1, cutTenths) / 10f, VisualiserPresets.CUT_SECONDS);
    }

    /** A setting was changed in the menu: stored, and in effect at once. */
    private void change(int setting, int by) {
        android.content.SharedPreferences preferences = context.getSharedPreferences(EqPrefs.FILE, 0);
        set(setting, VisualiserPresets.next(setting, VisualiserPresets.setting(preferences, setting), by));
    }

    private void set(int setting, int value) {
        android.content.SharedPreferences preferences = context.getSharedPreferences(EqPrefs.FILE, 0);
        android.content.SharedPreferences.Editor edit = preferences.edit().putInt(VisualiserPresets.SETTING_KEYS[setting], value);
        if (setting == VisualiserPresets.AUTO_MODE && value != VisualiserPresets.AUTO_OFF) edit.putInt(VisualiserPresets.AUTO_LAST, value);
        edit.apply();
        applySettings(preferences);
    }

    private void applySettings(android.content.SharedPreferences preferences) {
        int scaleBefore = scaleDown;
        boolean bordersBefore = borders, aspectBefore = aspect;
        int meshBefore = meshWidth;
        readSettings(preferences);
        boolean again = borders != bordersBefore || aspect != aspectBefore || meshWidth != meshBefore;
        if (scaleDown != scaleBefore && surface.getWidth() > 0) {
            surface.getHolder().setFixedSize(surface.getWidth() / scaleDown, surface.getHeight() / scaleDown);
        }
        final int pictures = fps;
        final float beat = beatTenths / 10f;
        final double blend = blendTenths / 10.0;
        surface.queueEvent(() -> {
            if (engine != 0) VisualiserEngine.tune(engine, pictures, beat, blend);
            look();
        });
        // A border, the mesh and the aspect are taken up with a preset: the one that shows is given again.
        if (again && current >= 0 && current < presets.size()) show(current, false, false);
        handler.removeCallbacks(autoChange);
        if (autoMode != VisualiserPresets.AUTO_OFF) handler.postDelayed(autoChange, autoSeconds * 1000L);
        awake();
    }

    /** A button or a touch: the sleep timer starts again. It closes the visualiser, and the screen then sleeps as usual. */
    private void awake() {
        handler.removeCallbacks(sleep);
        if (shown && sleepMinutes > 0) handler.postDelayed(sleep, sleepMinutes * 60000L);
    }

    private void block() {
        blocked = new java.util.HashSet<>(skipped);
        blocked.addAll(hidden);
    }

    /** The browser or the settings menu is over the picture. */
    private boolean covered() { return list != null || menu != null || help != null; }

    /** The preset's place inside the folder: what the lists know it by. */
    private String place(int index) { return index >= 0 && index < presets.size() ? presets.get(index).path() : null; }

    private void saveLists() {
        context.getSharedPreferences(EqPrefs.FILE, 0).edit()
                .putStringSet(VisualiserPresets.FAVOURITES, new java.util.HashSet<>(favourites))
                .putStringSet(VisualiserPresets.HIDDEN, new java.util.HashSet<>(hidden))
                .putStringSet(VisualiserPresets.SKIPPED, new java.util.HashSet<>(skipped)).apply();
    }

    /** Lists kept by the file's address, as before 0.12.5, go over to places inside the folder once it is read. */
    private void moveLists() {
        java.util.Set<String> stars = VisualiserPresets.byPlace(favourites, presets), hides = VisualiserPresets.byPlace(hidden, presets),
                skips = VisualiserPresets.byPlace(skipped, presets);
        if (stars.equals(favourites) && hides.equals(hidden) && skips.equals(skipped)) return;
        favourites = stars;
        hidden = hides;
        skipped = skips;
        saveLists();
        block();
    }

    /** A in "Crashed": the preset gets another try. If it takes the engine down again, it is back there. */
    private void tryAgain(int index) {
        String place = place(index);
        if (place == null) return;
        skipped.remove(place);
        saveLists();
        block();
        hideList();
        show(index, true, true);
    }

    /**
     * X in "Crashed", Y in "Hidden": asked once, and on a second press of the same button the file
     * is deleted from the user's folder.
     */
    private void delete(int index, String button) {
        final String place = place(index);
        if (place == null) return;
        if (!VisualiserPresets.writable(context, folder)) {
            say(NO_DELETING, HINT_MS);
            return;
        }
        final VisualiserPresets.Entry entry = presets.get(index);
        final String title = VisualiserPresets.title(entry.name);
        handler.removeCallbacks(forgetDelete);
        if (!place.equals(deleteAsked)) {
            deleteAsked = place;
            say("Delete this preset? " + button + " again deletes the file.\n" + title, DELETE_ASK_MS);
            handler.postDelayed(forgetDelete, DELETE_ASK_MS);
            return;
        }
        deleteAsked = null;
        final Uri tree = folder;
        reader.execute(() -> {
            final boolean gone = VisualiserPresets.delete(context, tree, entry);
            handler.post(() -> {
                if (!shown) return;
                int at = presets.indexOf(entry);
                if (!gone || at < 0) {
                    say("Could not delete " + title);
                    return;
                }
                presets.remove(at);
                if (at < current) current--;
                else if (at == current) current = -1;
                skipped.remove(place);
                favourites.remove(place);
                hidden.remove(place);
                saveLists();
                block();
                say("Deleted: " + title);
                if (list != null) browse(listFolder, null);
            });
        });
    }

    /** Y: the preset joins the favourites, or leaves them. */
    private void star(int index) {
        String place = place(index);
        if (place == null) return;
        boolean added = favourites.add(place);
        if (!added) favourites.remove(place);
        saveLists();
        say((added ? "Favourite: " : "No longer a favourite: ") + VisualiserPresets.title(presets.get(index).name));
    }

    /** X: the preset is never shown by itself again; X on it in the browser brings it back. */
    private void hide(int index) {
        String place = place(index);
        if (place == null) return;
        boolean added = hidden.add(place);
        if (!added) hidden.remove(place);
        saveLists();
        block();
        say((added ? "Hidden: " : "Shown again: ") + VisualiserPresets.title(presets.get(index).name));
        if (added && index == current && list == null) step(1);
    }

    /** Auto change on favourites only. */
    private void favourite() {
        int next = VisualiserPresets.favourite(presets, favourites, blocked, current, random.nextInt(1 << 20));
        if (next < 0) say("No favourites yet. Y adds the preset that shows.");
        else if (next != current) show(next, true, true);
    }

    /** The chosen folder is read on its own thread; then the preset shown last comes back. */
    private void readFolder() {
        folder = VisualiserPresets.folder(context);
        if (folder == null) {
            handler.postDelayed(() -> say(NO_FOLDER), NOTE_MS);
            return;
        }
        final Uri tree = folder;
        final String last = context.getSharedPreferences(EqPrefs.FILE, 0).getString(VisualiserPresets.LAST, "");
        // The preset used last starts at once, from the copy kept of its text: reading a large folder
        // takes seconds, and until then the engine showed its own built-in picture (his word,
        // 2026-12-26: "it should start latest used").
        reader.execute(() -> {
            final String[] kept = VisualiserPresets.kept(context);
            if (kept == null || !kept[0].equals(last)) return;
            handler.post(() -> {
                if (!shown || current >= 0 || blocked.contains(kept[0])) return;
                final String text = borders ? kept[1] : VisualiserPresets.noBorders(kept[1]);
                // The same mark as for every preset: if it takes the engine down, it is skipped next time.
                context.getSharedPreferences(EqPrefs.FILE, 0).edit().putString(VisualiserPresets.LOADING, kept[0]).commit();
                startedWith = kept[0];
                surface.queueEvent(() -> {
                    presetText = text;
                    goodLeft = GOOD_PICTURES;
                    if (engine != 0) VisualiserEngine.preset(engine, text, false);
                });
            });
        });
        reader.execute(() -> {
            VisualiserPresets.Folder found = VisualiserPresets.read(context, tree);
            final String pictures = found.pictures.isEmpty() ? null
                    : VisualiserPresets.pictures(context, tree, found.pictures).getAbsolutePath();
            handler.post(() -> {
                if (!shown) return;
                presets = found.presets;
                moveLists();
                if (pictures != null) {
                    surface.queueEvent(() -> {
                        pictureFolder = pictures;
                        if (engine != 0) VisualiserEngine.textures(engine, pictures);
                    });
                }
                int index = VisualiserPresets.allowed(presets, blocked, VisualiserPresets.find(presets, VisualiserPresets.place(last, presets)), 1);
                if (index < 0) say(NO_PRESETS);
                // Already showing from its kept copy: it is not loaded a second time.
                else if (current < 0 && presets.get(index).path().equals(startedWith)) current = index;
                else if (current < 0) show(index, false, false);
                startedWith = null;
            });
        });
    }

    /** The preset that was started from its kept copy, until the folder has been read. */
    private String startedWith;

    private void step(int by) {
        if (!shown || covered()) return;
        int next = VisualiserPresets.allowed(presets, blocked, VisualiserPresets.step(current, presets.size(), by), by);
        if (next < 0) say(folder == null ? NO_FOLDER : NO_PRESETS);
        else show(next, true, true);
    }

    /** Shows preset {@code index}: its text is read on the reading thread and handed to the drawing thread. */
    private void show(int index, boolean smooth, boolean named) {
        current = index;
        final VisualiserPresets.Entry entry = presets.get(index);
        final Uri tree = folder;
        final boolean cut = cutting;
        context.getSharedPreferences(EqPrefs.FILE, 0).edit().putString(VisualiserPresets.LAST, entry.path()).apply();
        if (named) say(VisualiserPresets.title(entry.name));
        reader.execute(() -> {
            final String read = VisualiserPresets.text(context, tree, entry);
            // Kept for the next opening, which starts with it at once.
            if (read != null) VisualiserPresets.keep(context, entry.path(), read);
            final String text = borders ? read : VisualiserPresets.noBorders(read);
            final boolean soft = smooth && blendTenths > 0 && !cut;
            // Written through before the engine gets it: if the engine goes down, the mark is still there.
            if (text != null) context.getSharedPreferences(EqPrefs.FILE, 0).edit().putString(VisualiserPresets.LOADING, entry.path()).commit();
            handler.post(() -> {
                if (!shown || current != index) return;
                if (text == null) {
                    say("Could not read " + VisualiserPresets.title(entry.name));
                    return;
                }
                surface.queueEvent(() -> {
                    presetText = text;
                    goodLeft = GOOD_PICTURES;
                    if (engine != 0) VisualiserEngine.preset(engine, text, soft);
                });
            });
        });
    }

    private void random() {
        if (!shown || covered()) return;
        int next = VisualiserPresets.allowed(presets, blocked,
                VisualiserPresets.other(current, presets.size(), random.nextInt(1 << 20)), 1);
        if (next < 0) say(folder == null ? NO_FOLDER : NO_PRESETS);
        else show(next, true, true);
    }

    /** A: auto change off, or back to the way it was on last. */
    private void toggleAuto() {
        if (!shown) return;
        android.content.SharedPreferences preferences = context.getSharedPreferences(EqPrefs.FILE, 0);
        int last = preferences.getInt(VisualiserPresets.AUTO_LAST, VisualiserPresets.AUTO_RANDOM);
        int mode = autoMode != VisualiserPresets.AUTO_OFF ? VisualiserPresets.AUTO_OFF
                : VisualiserPresets.value(VisualiserPresets.AUTO_MODE, last) == VisualiserPresets.AUTO_OFF ? VisualiserPresets.AUTO_RANDOM : last;
        preferences.edit().putInt(VisualiserPresets.SETTING_KEYS[VisualiserPresets.AUTO_MODE], mode).apply();
        applySettings(preferences);
        say(VisualiserPresets.settingLine(VisualiserPresets.AUTO_MODE, autoMode));
    }

    /** The usage panel, in the app's look, in the top left corner; a second call hides it. */
    private void toggleUsage() {
        if (!shown || covered()) return;
        if (usage != null) {
            handler.removeCallbacks(showUsage);
            root.removeView(usage);
            usage = null;
            timing = false;
            return;
        }
        usage = Ui.label(context, "", 13, Ui.TEXT);
        usage.setBackground(new Ui.PixelBox(context, Palette.alpha(Ui.SURFACE, Math.round(OverlayEq.PANEL_OPACITY * 255)),
                Ui.STROKE, 2, 3, false));
        int pad = Ui.dp(context, 10);
        usage.setPadding(pad, pad, pad, pad);
        FrameLayout.LayoutParams params = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.LEFT);
        params.setMargins(Ui.dp(context, 16), Ui.dp(context, 16), 0, 0);
        root.addView(usage, params);
        usageAt = android.os.SystemClock.elapsedRealtime();
        usageCpu = android.os.Process.getElapsedCpuTime();
        usageDrawn = drawn.get();
        usageNanos = drawNanos.get();
        timing = true;
        usage.setText("Measuring…");
        handler.postDelayed(showUsage, USAGE_MS);
    }

    /** Null where the device does not let an app read it. */
    private static Integer gpuBusy() {
        try (java.io.BufferedReader in = new java.io.BufferedReader(new java.io.FileReader(GPU_BUSY))) {
            String line = in.readLine();
            return line == null ? null : Integer.valueOf(line.replace("%", "").trim());
        } catch (java.io.IOException | RuntimeException unreadable) {
            return null;
        }
    }

    private android.content.Intent battery() {
        try {
            return context.registerReceiver(null, new android.content.IntentFilter(android.content.Intent.ACTION_BATTERY_CHANGED));
        } catch (RuntimeException refused) {
            return null;
        }
    }

    private boolean charging() {
        android.content.Intent state = battery();
        return state != null && state.getIntExtra(android.os.BatteryManager.EXTRA_PLUGGED, 0) != 0;
    }

    private Integer milliamps() {
        try {
            android.os.BatteryManager manager = (android.os.BatteryManager) context.getSystemService(Context.BATTERY_SERVICE);
            int micro = manager == null ? Integer.MIN_VALUE : manager.getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CURRENT_NOW);
            return micro == Integer.MIN_VALUE || micro == 0 ? null : micro / 1000;
        } catch (RuntimeException refused) {
            return null;
        }
    }

    private void say(String text) { say(text, NOTE_MS); }

    private void say(String text, long forMs) {
        if (note == null) return;
        note.setText(text);
        note.setVisibility(View.VISIBLE);
        handler.removeCallbacks(hideNote);
        handler.postDelayed(hideNote, forMs);
    }

    /** The controller. Anything not named here (the volume keys, say) is left to Android. */
    private boolean key(KeyEvent event) {
        int code = event.getKeyCode();
        boolean down = event.getAction() == KeyEvent.ACTION_DOWN, first = down && event.getRepeatCount() == 0;
        boolean back = code == KeyEvent.KEYCODE_BUTTON_B || code == KeyEvent.KEYCODE_BACK || code == KeyEvent.KEYCODE_ESCAPE;
        boolean start = code == KeyEvent.KEYCODE_BUTTON_START;
        boolean choose = code == KeyEvent.KEYCODE_BUTTON_A || code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER;
        boolean select = code == KeyEvent.KEYCODE_BUTTON_SELECT;
        if (down) awake();
        // Any other button takes the question about deleting back.
        // In "Hidden" the deleting button is Y (X shows the preset again there); everywhere else it is X.
        boolean inHidden = list != null && VisualiserPresets.HIDDEN_FOLDER.equals(listFolder);
        if (first && code != (inHidden ? KeyEvent.KEYCODE_BUTTON_Y : KeyEvent.KEYCODE_BUTTON_X)) deleteAsked = null;
        if (help != null) {
            // "Controls": up and down scroll, anything else goes back to the settings.
            if (code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN) {
                if (down && helpScroll != null) helpScroll.smoothScrollBy(0, Ui.dp(context, code == KeyEvent.KEYCODE_DPAD_UP ? -96 : 96));
            } else if (back || start || select || choose || code == KeyEvent.KEYCODE_BUTTON_X || code == KeyEvent.KEYCODE_BUTTON_Y) {
                if (!down) hideControls();
            } else {
                return false;
            }
            return true;
        }
        if (menu != null) {
            // "Visualisation Settings": up and down pick a setting, left, right or A change it at
            // once, B or Start closes, Select goes over to the browser.
            if (start || back) {
                if (!down) hideMenu();
            } else if (select) {
                if (!down) { hideMenu(); showList(); }
            } else if (code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN) {
                if (down) {
                    menuRow = Math.floorMod(menuRow + (code == KeyEvent.KEYCODE_DPAD_UP ? -1 : 1), menuNames.length);
                    markMenu();
                }
            } else if (code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT) {
                if (down && menuRow < VisualiserPresets.SETTING_NAMES.length) { change(menuRow, code == KeyEvent.KEYCODE_DPAD_LEFT ? -1 : 1); markMenu(); }
            } else if (choose) {
                // The last row is "Controls": A opens that screen (on the button's release, so it does not close it again).
                if (menuRow >= VisualiserPresets.SETTING_NAMES.length) { if (!down) showControls(); }
                else if (first) { change(menuRow, 1); markMenu(); }
            } else {
                return false;
            }
            return true;
        }
        if (list != null) {
            // In the browser up and down are its own. A opens the row, B goes up a folder and then
            // back to the picture, Select leaves it at once, Start goes over to the settings.
            boolean crashed = VisualiserPresets.CRASHED_FOLDER.equals(listFolder);
            if (select) {
                if (!down) hideList();
            } else if (start) {
                if (!down) { hideList(); showMenu(); }
            } else if (back) {
                if (!down) { if (listFolder.isEmpty()) hideList(); else browse(VisualiserPresets.parent(listFolder), listFolder); }
            } else if (choose) {
                if (!down) choose(listRows.getSelectedItemPosition());
            } else if (code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT) {
                if (down) page(code == KeyEvent.KEYCODE_DPAD_LEFT ? -1 : 1);
            } else if (code == KeyEvent.KEYCODE_BUTTON_L1 || code == KeyEvent.KEYCODE_BUTTON_R1) {
                if (down) page(code == KeyEvent.KEYCODE_BUTTON_L1 ? -1 : 1);
            } else if (code == KeyEvent.KEYCODE_BUTTON_Y || code == KeyEvent.KEYCODE_BUTTON_X) {
                VisualiserPresets.Row row = selectedRow();
                if (first && row != null && row.folder == null && row.setting < 0) {
                    if (crashed) {
                        // A crashed preset is neither starred nor hidden here: X deletes it, asked first.
                        if (code == KeyEvent.KEYCODE_BUTTON_X) delete(row.preset, "X");
                    } else if (inHidden && code == KeyEvent.KEYCODE_BUTTON_Y) {
                        // In "Hidden": Y deletes the file, asked first (his yes, 2026-12-26).
                        delete(row.preset, "Y");
                    } else {
                        if (code == KeyEvent.KEYCODE_BUTTON_Y) star(row.preset); else hide(row.preset);
                        browse(listFolder, null);
                    }
                }
            } else {
                return false;
            }
            return true;
        }
        if (back) {
            if (!down) close(true);
            return true;
        }
        if (select) {
            if (!down) showList();
            return true;
        }
        if (start) {
            if (!down) showMenu();
            return true;
        }
        if (choose) {
            if (first) toggleAuto();
            return true;
        }
        switch (code) {
            case KeyEvent.KEYCODE_DPAD_LEFT: case KeyEvent.KEYCODE_BUTTON_L1:
                if (first) step(-1);
                return true;
            case KeyEvent.KEYCODE_DPAD_RIGHT: case KeyEvent.KEYCODE_BUTTON_R1:
                if (first) step(1);
                return true;
            case KeyEvent.KEYCODE_DPAD_UP:
                if (first) random();
                return true;
            case KeyEvent.KEYCODE_DPAD_DOWN:
                if (first) toggleUsage();
                return true;
            case KeyEvent.KEYCODE_BUTTON_Y:
                if (first) star(current);
                return true;
            case KeyEvent.KEYCODE_BUTTON_X:
                if (first) hide(current);
                return true;
            default:
                return false;
        }
    }

    /** An empty controls box in the app's look; {@link #fillControls} writes it. */
    private android.widget.LinearLayout controlsBox() {
        android.widget.LinearLayout box = Ui.column(context);
        box.setBackground(new Ui.PixelBox(context, Ui.SURFACE_HIGH, Ui.STROKE, 2, 3, false));
        int pad = Ui.dp(context, 8);
        box.setPadding(pad, Ui.dp(context, 6), pad, pad);
        return box;
    }

    /** The box's heading and its buttons, two to a line: the button in the theme's colour, then what it does. */
    private void fillControls(android.widget.LinearLayout box, String heading, String[][] controls) {
        if (box == null) return;
        box.removeAllViews();
        box.addView(Ui.caption(context, heading), new android.widget.LinearLayout.LayoutParams(-1, -2));
        for (int index = 0; index < controls.length; index += 2) {
            android.widget.LinearLayout line = Ui.row(context);
            for (int side = 0; side < 2; side++) {
                android.widget.LinearLayout cell = Ui.row(context);
                cell.setGravity(Gravity.CENTER_VERTICAL);
                if (index + side < controls.length) {
                    TextView button = Ui.label(context, controls[index + side][0], 13, Ui.ACCENT);
                    button.setBackground(new Ui.PixelBox(context, Ui.SURFACE, Ui.ACCENT, 1, 2, false));
                    button.setPadding(Ui.dp(context, 6), Ui.dp(context, 1), Ui.dp(context, 6), Ui.dp(context, 1));
                    button.setGravity(Gravity.CENTER);
                    button.setMinWidth(Ui.dp(context, 26));
                    cell.addView(button, new android.widget.LinearLayout.LayoutParams(-2, -2));
                    TextView does = Ui.label(context, controls[index + side][1], 14, Ui.TEXT);
                    does.setSingleLine(true);
                    does.setEllipsize(android.text.TextUtils.TruncateAt.END);
                    android.widget.LinearLayout.LayoutParams doesParams = new android.widget.LinearLayout.LayoutParams(0, -2, 1);
                    doesParams.setMarginStart(Ui.dp(context, 6));
                    cell.addView(does, doesParams);
                }
                line.addView(cell, new android.widget.LinearLayout.LayoutParams(0, -2, 1));
            }
            Ui.add(box, line, 3);
        }
    }

    /**
     * "Controls", opened from "Visualisation Settings": every screen's buttons on one page. Any
     * button, or a tap, closes it and the settings are back.
     */
    private void showControls() {
        if (!shown || help != null) return;
        hideMenu();
        FrameLayout cover = new FrameLayout(context);
        cover.setBackgroundColor(Palette.alpha(Ui.SHADOW, Math.round(OverlayEq.COVER_DIM * 255)));
        cover.setOnClickListener(view -> hideControls());
        android.widget.LinearLayout panel = Ui.column(context);
        panel.setBackground(new Ui.PixelBox(context, Palette.alpha(Ui.SURFACE, Math.round(OverlayEq.PANEL_OPACITY * 255)),
                Ui.STROKE, 2, 3, false));
        final int pad = Ui.dp(context, 12);
        panel.setPadding(pad, pad, pad, pad);
        panel.setOnClickListener(view -> hideControls());
        panel.addView(Ui.title(context, "Controls", TITLE_SIZE), new android.widget.LinearLayout.LayoutParams(-1, -2));
        android.widget.LinearLayout boxes = Ui.column(context);
        String[] headings = {"While the picture shows", "By touch", BROWSER_TITLE, "Preset Browser · Hidden", "Preset Browser · Crashed",
                "Visualisation Settings"};
        String[][][] all = {PICTURE_CONTROLS, TOUCH_CONTROLS, BROWSER_CONTROLS, HIDDEN_CONTROLS, CRASHED_CONTROLS, SETTINGS_CONTROLS};
        for (int index = 0; index < all.length; index++) {
            android.widget.LinearLayout box = controlsBox();
            fillControls(box, headings[index], all[index]);
            Ui.add(boxes, box, 8);
        }
        helpScroll = new android.widget.ScrollView(context);
        helpScroll.addView(boxes, new FrameLayout.LayoutParams(-1, -2));
        panel.addView(helpScroll, new android.widget.LinearLayout.LayoutParams(-1, 0, 1));
        Ui.add(panel, Ui.label(context, "Up / down: scroll · any other button or a tap: back to the settings", 12, Ui.MUTED), 8);
        int width = Math.min(Ui.dp(context, 600), Math.max(1, root.getWidth() - Ui.dp(context, 24)));
        cover.addView(panel, new FrameLayout.LayoutParams(width, Math.max(1, root.getHeight() * 9 / 10), Gravity.CENTER));
        root.addView(cover, new FrameLayout.LayoutParams(-1, -1));
        help = cover;
    }

    private void hideControls() {
        if (help == null) return;
        root.removeView(help);
        help = null;
        helpScroll = null;
        root.requestFocus();
        showMenu();
    }

    private View help;
    private android.widget.ScrollView helpScroll;
    private android.widget.LinearLayout listControls;

    /**
     * The preset browser over the picture, in the app's look: it follows the chosen folder's own
     * subfolders. It opens in the folder of the preset that shows.
     */
    private void showList() {
        if (!shown || covered()) return;
        FrameLayout cover = new FrameLayout(context);
        cover.setBackgroundColor(Palette.alpha(Ui.SHADOW, Math.round(OverlayEq.COVER_DIM * 255)));
        cover.setOnClickListener(view -> hideList());
        android.widget.LinearLayout panel = Ui.column(context);
        panel.setBackground(new Ui.PixelBox(context, Palette.alpha(Ui.SURFACE, Math.round(OverlayEq.PANEL_OPACITY * 255)),
                Ui.STROKE, 2, 3, false));
        final int pad = Ui.dp(context, 8);
        panel.setPadding(pad, pad, pad, pad);
        panel.setClickable(true); // A touch on the panel never reaches the cover behind it.
        listTitle = Ui.title(context, "", TITLE_SIZE);
        listTitle.setPadding(pad, pad / 2, pad, pad);
        // By touch the title goes up a folder; the controller has B for that.
        listTitle.setOnClickListener(view -> { if (!listFolder.isEmpty()) browse(VisualiserPresets.parent(listFolder), listFolder); });
        panel.addView(listTitle, new android.widget.LinearLayout.LayoutParams(-1, -2));
        listRows = new ListView(context);
        listRows.setDividerHeight(0);
        listRows.setSelector(new android.graphics.drawable.ColorDrawable(Palette.alpha(Ui.ACCENT, 70)));
        listRows.setAdapter(new BaseAdapter() {
            @Override public int getCount() { return listShown.size(); }
            @Override public Object getItem(int position) { return listShown.get(position); }
            @Override public long getItemId(int position) { return position; }
            @Override public View getView(int position, View old, ViewGroup parent) {
                TextView row = old instanceof TextView ? (TextView) old : Ui.label(context, "", 14, Ui.TEXT);
                VisualiserPresets.Row shownRow = listShown.get(position);
                boolean isFolder = shownRow.folder != null, isPreset = !isFolder && shownRow.setting < 0;
                String document = isPreset ? presets.get(shownRow.preset).path() : null;
                row.setText(isFolder ? "[ " + shownRow.label + " ]"
                        : isPreset && favourites.contains(document) ? "* " + shownRow.label : shownRow.label);
                row.setTextColor(isPreset && shownRow.preset == current ? Ui.ACCENT
                        : isPreset && blocked.contains(document) ? Ui.MUTED : Ui.TEXT);
                row.setSingleLine(true);
                row.setEllipsize(android.text.TextUtils.TruncateAt.END);
                row.setPadding(pad, pad, pad, pad);
                return row;
            }
        });
        listRows.setOnItemClickListener((parent, view, position, id) -> choose(position));
        panel.addView(listRows, new android.widget.LinearLayout.LayoutParams(-1, 0, 1));
        // What the buttons do here, always in sight; it changes with the folder ("Hidden", "Crashed").
        listControls = controlsBox();
        Ui.add(panel, listControls, 8);
        int width = Math.min(Ui.dp(context, 520), Math.max(1, root.getWidth() - Ui.dp(context, 24)));
        int height = Math.max(1, root.getHeight() * 8 / 10);
        cover.addView(panel, new FrameLayout.LayoutParams(width, height, Gravity.CENTER));
        root.addView(cover, new FrameLayout.LayoutParams(-1, -1));
        list = cover;
        listFolder = "";
        listShown = new java.util.ArrayList<>();
        browse(current >= 0 ? presets.get(current).folder : "", null);
        listRows.requestFocus();
    }

    /** Shows {@code folder} in the browser, standing on the preset that shows or the folder just left. */
    private void browse(String folder, String cameFrom) {
        if (list == null) return;
        boolean same = folder.equals(listFolder) && cameFrom == null && !listShown.isEmpty();
        int kept = listRows.getSelectedItemPosition();
        listFolder = folder;
        listShown = VisualiserPresets.rows(presets, folder, favourites, hidden, skipped);
        // A folder of the browser's own that has just been emptied: back to the top.
        if (listShown.isEmpty() && !folder.isEmpty()) {
            browse("", folder);
            return;
        }
        listTitle.setText(folder.isEmpty() ? BROWSER_TITLE : "< " + VisualiserPresets.folderTitle(folder));
        fillControls(listControls, VisualiserPresets.HIDDEN_FOLDER.equals(folder) ? "Controls · Hidden"
                : VisualiserPresets.CRASHED_FOLDER.equals(folder) ? "Controls · Crashed" : "Controls", browserControls(folder));
        ((BaseAdapter) listRows.getAdapter()).notifyDataSetChanged();
        // A row that was changed where it stands (a star, a deleted neighbour) keeps the place.
        listRows.setSelection(same && kept >= 0 ? Math.min(kept, listShown.size() - 1)
                : VisualiserPresets.rowOf(listShown, current, cameFrom));
    }

    private VisualiserPresets.Row selectedRow() {
        int position = listRows == null ? -1 : listRows.getSelectedItemPosition();
        return position >= 0 && position < listShown.size() ? listShown.get(position) : null;
    }

    private void page(int by) {
        int rows = listRows.getLastVisiblePosition() - listRows.getFirstVisiblePosition();
        listRows.setSelection(VisualiserPresets.page(Math.max(0, listRows.getSelectedItemPosition()), listShown.size(), rows, by));
    }

    /** A row was chosen: a folder opens, a preset shows (a hidden one too); in "Crashed" it gets another try. */
    private void choose(int position) {
        if (list == null || position < 0 || position >= listShown.size()) return;
        VisualiserPresets.Row row = listShown.get(position);
        if (row.folder != null) {
            browse(row.folder, null);
            return;
        }
        if (VisualiserPresets.CRASHED_FOLDER.equals(listFolder)) {
            tryAgain(row.preset);
            return;
        }
        hideList();
        show(row.preset, true, true);
    }

    private void hideList() {
        if (list == null) return;
        root.removeView(list);
        list = null;
        listRows = null;
        listTitle = null;
        listControls = null;
        root.requestFocus();
    }

    /**
     * "Visualisation Settings" over the picture: every setting a row with the app's own control (a
     * slider for a time or an amount, a switch for on and off, a segmented choice for a few names),
     * in effect at once. By touch the control itself is used; a tap beside the panel closes it.
     */
    private void showMenu() {
        if (!shown || covered()) return;
        FrameLayout cover = new FrameLayout(context);
        cover.setBackgroundColor(Palette.alpha(Ui.SHADOW, Math.round(OverlayEq.COVER_DIM * 255)));
        cover.setOnClickListener(view -> hideMenu());
        android.widget.LinearLayout panel = Ui.column(context);
        panel.setBackground(new Ui.PixelBox(context, Palette.alpha(Ui.SURFACE, Math.round(OverlayEq.PANEL_OPACITY * 255)),
                Ui.STROKE, 2, 3, false));
        final int pad = Ui.dp(context, 12);
        panel.setPadding(pad, pad, pad, pad);
        panel.setClickable(true); // A touch on the panel never reaches the cover behind it.
        panel.addView(Ui.title(context, "Visualisation Settings", TITLE_SIZE), new android.widget.LinearLayout.LayoutParams(-1, -2));
        android.content.SharedPreferences preferences = context.getSharedPreferences(EqPrefs.FILE, 0);
        int count = VisualiserPresets.SETTING_NAMES.length;
        android.widget.LinearLayout rows = Ui.column(context);
        // One row more than there are settings: "Controls", which opens the screen that explains the buttons.
        menuNames = new TextView[count + 1];
        menuControls = new View[count + 1];
        menuValues = new TextView[count + 1];
        for (int index = 0; index < count; index++) {
            final int setting = index;
            int kind = VisualiserPresets.SETTING_KINDS[setting];
            android.widget.LinearLayout line = Ui.row(context);
            menuNames[setting] = Ui.label(context, VisualiserPresets.SETTING_NAMES[setting], 14, Ui.TEXT);
            line.addView(menuNames[setting], new android.widget.LinearLayout.LayoutParams(0, -2, 2));
            // The controller's buttons are read by the window; the controls themselves are for the finger.
            if (kind == VisualiserPresets.CHOICE) {
                Segmented choices = new Segmented(context, VisualiserPresets.SETTING_LABELS[setting]);
                choices.setDescendantFocusability(ViewGroup.FOCUS_BLOCK_DESCENDANTS);
                choices.setListener(position -> touched(setting, VisualiserPresets.SETTING_VALUES[setting][position]));
                menuControls[setting] = choices;
                line.addView(choices, new android.widget.LinearLayout.LayoutParams(0, -2, 3));
            } else if (kind == VisualiserPresets.SLIDER) {
                android.widget.SeekBar slider = Ui.slider(context, VisualiserPresets.sliderSteps(setting), false);
                slider.setFocusable(false);
                slider.setOnSeekBarChangeListener(new android.widget.SeekBar.OnSeekBarChangeListener() {
                    @Override public void onProgressChanged(android.widget.SeekBar bar, int steps, boolean byUser) {
                        if (byUser) touched(setting, VisualiserPresets.sliderValue(setting, steps));
                    }
                    @Override public void onStartTrackingTouch(android.widget.SeekBar bar) { }
                    @Override public void onStopTrackingTouch(android.widget.SeekBar bar) { }
                });
                menuControls[setting] = slider;
                android.widget.LinearLayout both = Ui.row(context);
                both.addView(slider, new android.widget.LinearLayout.LayoutParams(0, -2, 1));
                menuValues[setting] = Ui.label(context, "", 14, Ui.ACCENT);
                menuValues[setting].setGravity(Gravity.END);
                both.addView(menuValues[setting], new android.widget.LinearLayout.LayoutParams(Ui.dp(context, 96), -2));
                line.addView(both, new android.widget.LinearLayout.LayoutParams(0, -2, 3));
            } else {
                android.widget.Switch toggle = Ui.toggle(context, "");
                toggle.setFocusable(false);
                toggle.setOnCheckedChangeListener((button, on) -> touched(setting, VisualiserPresets.SETTING_VALUES[setting][on ? 0 : 1]));
                menuControls[setting] = toggle;
                android.widget.LinearLayout end = Ui.row(context);
                end.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
                end.addView(toggle, new android.widget.LinearLayout.LayoutParams(-2, -2));
                line.addView(end, new android.widget.LinearLayout.LayoutParams(0, -2, 3));
            }
            Ui.add(rows, line, 6);
        }
        android.widget.LinearLayout controlsLine = Ui.row(context);
        controlsLine.setGravity(Gravity.CENTER_VERTICAL);
        menuNames[count] = Ui.label(context, "Controls", 14, Ui.TEXT);
        controlsLine.addView(menuNames[count], new android.widget.LinearLayout.LayoutParams(0, -2, 2));
        android.widget.Button controlsButton = Ui.chip(context, "Show");
        controlsButton.setFocusable(false);
        controlsButton.setContentDescription("Show what every button does");
        controlsButton.setOnClickListener(view -> showControls());
        menuControls[count] = controlsButton;
        android.widget.LinearLayout controlsEnd = Ui.row(context);
        controlsEnd.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        controlsEnd.addView(controlsButton, new android.widget.LinearLayout.LayoutParams(-2, -2));
        controlsLine.addView(controlsEnd, new android.widget.LinearLayout.LayoutParams(0, -2, 3));
        Ui.add(rows, controlsLine, 6);
        // More settings than a low screen holds: the rows scroll, and the one stood on stays in sight.
        android.widget.ScrollView scroll = new android.widget.ScrollView(context);
        scroll.addView(rows, new FrameLayout.LayoutParams(-1, -2));
        panel.addView(scroll, new android.widget.LinearLayout.LayoutParams(-1, 0, 1));
        android.widget.LinearLayout menuBox = controlsBox();
        fillControls(menuBox, "Controls", SETTINGS_CONTROLS);
        Ui.add(panel, menuBox, 10);
        int width = Math.min(Ui.dp(context, 600), Math.max(1, root.getWidth() - Ui.dp(context, 24)));
        int height = Math.min(Ui.dp(context, 176 + 56 * (count + 1)), Math.max(1, root.getHeight() * 9 / 10));
        cover.addView(panel, new FrameLayout.LayoutParams(width, height, Gravity.CENTER));
        root.addView(cover, new FrameLayout.LayoutParams(-1, -1));
        menu = cover;
        menuRow = 0;
        markMenu();
    }

    /** A control was moved by the finger: stored and in effect at once, and the row is the one stood on. */
    private void touched(int setting, int value) {
        if (menuSyncing || menu == null) return;
        awake();
        menuRow = setting;
        set(setting, value);
        markMenu();
    }

    /** The row the controller stands on in the theme's colour, and every control on its stored value. */
    private void markMenu() {
        if (menu == null) return;
        android.content.SharedPreferences preferences = context.getSharedPreferences(EqPrefs.FILE, 0);
        menuSyncing = true;
        for (int setting = 0; setting < menuNames.length; setting++) {
            menuNames[setting].setTextColor(setting == menuRow ? Ui.ACCENT : Ui.TEXT);
            if (setting >= VisualiserPresets.SETTING_NAMES.length) continue; // "Controls" holds no value.
            int value = VisualiserPresets.setting(preferences, setting);
            View control = menuControls[setting];
            if (control instanceof Segmented) ((Segmented) control).setSelection(VisualiserPresets.choice(setting, value));
            else if (control instanceof android.widget.SeekBar) {
                ((android.widget.SeekBar) control).setProgress(VisualiserPresets.sliderAt(setting, value));
                menuValues[setting].setText(VisualiserPresets.settingValue(setting, value));
            } else ((android.widget.Switch) control).setChecked(VisualiserPresets.choice(setting, value) == 0);
        }
        menuSyncing = false;
        final View line = (View) menuNames[menuRow].getParent();
        line.post(() -> line.requestRectangleOnScreen(new android.graphics.Rect(0, 0, line.getWidth(), line.getHeight()), false));
    }

    private void hideMenu() {
        if (menu == null) return;
        root.removeView(menu);
        menu = null;
        menuNames = null;
        menuControls = null;
        menuValues = null;
        root.requestFocus();
    }

    void close(boolean back) {
        if (!shown) return;
        shown = false;
        handler.removeCallbacksAndMessages(null);
        reader.shutdownNow();
        // Closed with the engine still up: the preset that shows is not one to skip.
        loaded();
        Spectrum.sound(null);
        Spectrum.stop(this);
        synchronized (waiting) { waiting.clear(); }
        // The engine goes on its own thread, while the drawing context still lives.
        final java.util.concurrent.CountDownLatch gone = new java.util.concurrent.CountDownLatch(1);
        surface.queueEvent(() -> {
            if (engine != 0) VisualiserEngine.destroy(engine);
            engine = 0;
            gone.countDown();
        });
        surface.requestRender();
        try {
            gone.await(500, java.util.concurrent.TimeUnit.MILLISECONDS);
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
        }
        if (root.isAttachedToWindow()) windows.removeView(root);
        root = null;
        surface = null;
        note = null;
        list = null;
        listRows = null;
        listTitle = null;
        listControls = null;
        menu = null;
        menuNames = null;
        menuControls = null;
        menuValues = null;
        help = null;
        helpScroll = null;
        usage = null;
        closed.closed(back);
    }

    boolean shown() { return shown; }

    /** The bars' levels are not used here; listening keeps the helper running. */
    @Override public void onLevels(double[] decibels) { }

    @Override public void onSound(short[] samples) {
        synchronized (waiting) {
            if (waiting.size() >= WAITING_MOST) waiting.poll();
            waiting.add(samples);
        }
    }

    @Override public void onHeat(int cpu, int gpu) {
        cpuHeat = cpu;
        gpuHeat = gpu;
    }

    /** The preset has drawn for a moment: it is no longer the one to blame if the engine goes down. */
    private void loaded() {
        context.getSharedPreferences(EqPrefs.FILE, 0).edit().remove(VisualiserPresets.LOADING).apply();
    }

    @Override public void onSurfaceCreated(GL10 unused, EGLConfig config) {
        // A new context: what an engine of the old one held is gone with it.
        engine = 0;
    }

    @Override public void onSurfaceChanged(GL10 unused, int width, int height) {
        if (engine != 0) {
            VisualiserEngine.resize(engine, width, height);
            return;
        }
        engine = VisualiserEngine.create(width, height, fps);
        if (engine == 0) return;
        VisualiserEngine.tune(engine, fps, beatTenths / 10f, blendTenths / 10.0);
        look();
        if (pictureFolder != null) VisualiserEngine.textures(engine, pictureFolder);
        if (presetText != null) VisualiserEngine.preset(engine, presetText, false);
    }

    @Override public void onDrawFrame(GL10 unused) {
        if (engine == 0) return;
        while (true) {
            short[] samples;
            synchronized (waiting) { samples = waiting.poll(); }
            if (samples == null) break;
            VisualiserEngine.pcm(engine, samples, samples.length);
        }
        long before = System.nanoTime();
        VisualiserEngine.render(engine);
        // Only while the usage panel shows: waiting for the graphics chip makes the time the picture's own.
        if (timing) android.opengl.GLES30.glFinish();
        drawNanos.addAndGet(System.nanoTime() - before);
        drawn.incrementAndGet();
        if (cutTenths > 0 && VisualiserEngine.cut(engine)) handler.post(beatChange);
        if (goodLeft > 0 && --goodLeft == 0) handler.post(this::loaded);
    }
}
