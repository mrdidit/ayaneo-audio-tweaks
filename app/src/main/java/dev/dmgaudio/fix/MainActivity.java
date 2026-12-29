package dev.dmgaudio.fix;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Build;
import android.provider.Settings;
import android.util.DisplayMetrics;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.text.InputFilter;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;

import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity implements Help.Shower {
    static final String APP_NAME = "Ayaneo Audio Tweaks";
    /** Opened from the coffee shop card on the Settings page, after asking. */
    private static final String KOFI_PAGE = "https://ko-fi.com/mrdidit";
    private static final int EXPORT_REPORT = 41;
    private static final int EXPORT_COMPATIBILITY = 42;
    private static final int OVERLAY_PERMISSION = 43;
    private static final int OVERLAY_NOTIFICATION_PERMISSION = 44;
    private static final int EXPORT_PRESETS = 45;
    private static final int IMPORT_PRESETS = 46;
    private static final int UPDATE_NOTIFICATION_PERMISSION = 47;
    private static final int VISUALISER_FOLDER = 48;
    private static final int VISUALISER_LISTS_EXPORT = 49;
    private static final int VISUALISER_LISTS_IMPORT = 50;
    private static final int PAGE_OVERVIEW = 0;
    // Tweaks comes before Equalizer (asked for by the owner on 2026-12-07).
    private static final int PAGE_TWEAKS = 1;
    private static final int PAGE_EQUALIZER = 2;
    private static final int PAGE_DIAGNOSTICS = 3;
    private static final int PAGE_SETTINGS = 4;
    private static final String[] PAGE_NAMES = {"Overview", "Tweaks", "Equalizer", "Diagnostics", "Settings"};
    private static final String[] PAGE_HELP = {
            "What the app found on this device, and the state of every tweak at a glance.",
            "The fixes that are saved in the Magisk module and load when Android starts.",
            "The ten-band Speaker EQ, its presets, the preamp and the floating route tile.",
            "Checks to run while sound is playing, the system summary and the reports.",
            "Theme, sounds, controller behaviour, sharing your presets and updates."};
    private static final int TILE_SPEAKER_EQ = 0;
    private static final int TILE_AYA_EQ = 1;
    private static final int TILE_VOLUME = 2;
    private static final int TILE_PRECISION = 3;
    private static final int TILE_EXPANDER_LL = 4;
    private static final int TILE_EXPANDER_ULL = 5;
    private static final int TILE_EXPANDER_MEDIA = 6;
    private static final int TILE_GATE = 7;
    private static final int TILE_ULL_BASS = 8;
    private static final int TILE_MEDIA_GAIN = 9;
    private static final int TILE_EXACT_MUSIC = 10;
    private static final int TILE_EXACT_ULL = 11;
    private static final String[] TILE_NAMES = {"Speaker EQ", "Ayaneo Equalizer", "Volume curve", "Output precision",
            "Primary expander", "MMAP expander", "Media expander", "Speaker idle detector", "ULL bass cut", "Media gain",
            "Exact volume · music", "Exact volume · games"};
    private static final String[] TILE_HELP = {
            "The app's own ten-band equaliser for the built-in speakers. It works live and needs no restart.",
            "AYANEO's own equaliser from the system settings. Speaker EQ needs it to be inactive.",
            "The loudness of each of the fifteen speaker volume steps.",
            "Whether the primary speaker output runs at 24 bits.",
            "The factory expander on the low-latency path, which pushes quiet sounds down further.",
            "The factory expander on the ultra-low-latency (MMAP) path.",
            "The factory expander on the media paths used by music and video players.",
            "The detector that mutes the speakers when it decides nothing is playing.",
            "The factory bass cut on ultra-low-latency audio.",
            "The factory volume reduction on the media paths, which plays music and video players quieter than games.",
            "Exact volume for music playback: direct PCM and compressed offload follow Android's volume exactly.",
            "Exact volume for low latency games: ULL and MMAP follow Android's volume exactly."};
    private static final int LEVEL_NEUTRAL = 0;
    private static final int LEVEL_ACTIVE = 1;
    private static final int LEVEL_ATTENTION = 2;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    /** GitHub requests and downloads: they never wait behind, or hold up, an audio operation. */
    private final ExecutorService updateWorker = Executors.newSingleThreadExecutor();
    private TextView updateStatus;
    private Button updateButton;
    private Switch updateNotifySwitch;
    private boolean updateBusy;
    private final Map<String, String> status = new LinkedHashMap<>();
    private RootClient root;
    private SystemEqPanel systemEqPanel;
    private TextView headline;
    private TextView explanation;
    private TextView deviceLine;
    private TextView diagnosticText;
    private TextView volumeOptionDescription;
    private TextView customCurveSummary;
    private TextView expanderLlDescription;
    private TextView expanderUllDescription;
    private TextView expanderMediaDescription;
    private TextView eqModeDescription;
    /** Pocket DS: its Ayaneo equaliser has no startup fault, so the texts do not promise a repair. */
    private boolean eqPlainSwitch;
    private TextView tilesHint;
    private TextView routeTitle;
    private TextView routeDetail;
    private TextView verifyDetail;
    private TextView applyNote;
    private Button themeButton;
    private ProgressBar progress;
    private View statusDot;
    private Switch volumeSwitch;
    private Switch gateSwitch;
    private Switch precisionSwitch;
    /** The Output card: hidden on a device whose backend offers neither of its options. */
    private LinearLayout outputCard;
    private Switch eqPeriodicSwitch;
    private Switch expanderLlSwitch;
    private Switch expanderUllSwitch;
    private Switch expanderMediaSwitch;
    private Switch ullBassBypassSwitch;
    private Switch mediaGainUnitySwitch;
    private LinearLayout mediaGainOption;
    private TextView mediaGainDescription;
    private TextView ullBassDescription;
    private TextView factoryDspSelectionSummary;
    private Switch exactMusicSwitch;
    private Switch exactUllSwitch;
    private LinearLayout gamePathCard;
    private Segmented gamePathControl;
    private TextView gamePathDescription;
    private TextView gamePathNote;
    private LinearLayout volumeBarCard;
    private Switch volumeBarSwitch;
    private TextView volumeBarNote;
    private Segmented volumeBarPosition;
    private TextView volumeBarPositionLabel;
    private boolean volumeBarDial;

    /** No Position on the Pocket DMG: its volume shows in GameWindow's own strip, at GameWindow's place. */
    private void showVolumeBarPosition() {
        volumeBarPosition.setVisibility(volumeBarDial ? View.GONE : View.VISIBLE);
        volumeBarPositionLabel.setVisibility(volumeBarDial ? View.GONE : View.VISIBLE);
    }
    // The themed volume bar's switch shows what Android has: read once, then after each change.
    static final String VOLUME_BAR_REFUSED = "Android refused the volume bar service. Open this app's "
            + "info in Android's settings, choose \"Allow restricted settings\" in the menu at the top right, "
            + "then switch the bar on again.";
    static final String VOLUME_BAR_UNKNOWN = "Android does not know the volume bar service yet. "
            + "Nothing was changed. Restart the device once, then switch the bar on.";
    private boolean volumeBarKnown, volumeBarBusy, volumeBarSetting;
    // After an update Android may have taken the service out of its list: switched on again once.
    private boolean volumeBarRetried, volumeBarAutomatic;
    private TextView exactVolumeNote;
    private Segmented eqModeControl;
    private Segmented volumeModeControl;
    private VolumeCurveView curvePreview;
    private Button editCurveButton;
    private Button inspectButton;
    private static final String HELP_REFRESH = "Reads the device again: firmware, root, the Magisk module and the state of "
            + "every tweak. It changes nothing.";
    private static final String HELP_APPLY_RESTART = "The app was updated, but your tweaks still run with the previous "
            + "version. This applies your saved choices again with the new version, then offers the restart.";
    private static final String HELP_APPLY_AGAIN = "Writes the choices on the Tweaks page into the app's Magisk module "
            + "again. A restart then loads them; this box offers it once the choices are written.";
    private static final String HELP_RESTART = "Restarts Android so the saved tweaks are loaded. Close your game first: "
            + "nothing is saved for you.";
    private Button verifyButton;
    private Button applyButton;
    private Button restoreButton;
    private Button removeAllButton;
    private Ui.Mark railMark;
    private Ui.Mark editorMark;
    private Button exportButton;
    private Button copyButton;
    private Button diagnosticsButton;
    private Button compatibilityButton;
    private Button showOverlayButton;
    private Button routeButton;
    private boolean overlayPermissionPending;
    private LinearLayout tileGrid;
    private LinearLayout facts;
    private final View[] tileDots = new View[TILE_NAMES.length];
    private final TextView[] tileValues = new TextView[TILE_NAMES.length];
    private final TextView[] tileLabels = new TextView[TILE_NAMES.length];
    private final View[] tileViews = new View[TILE_NAMES.length];
    private final View[] pages = new View[PAGE_NAMES.length];
    private final ScrollView[] scrolls = new ScrollView[PAGE_NAMES.length];
    private final View[] navigation = new View[PAGE_NAMES.length];
    private final ImageView[] navigationIcons = new ImageView[PAGE_NAMES.length];
    /** On the Overview page while the Speaker EQ needs the user: says so and leads to the Equalizer page. */
    private LinearLayout eqAttention;
    private TextView eqAttentionText;
    private int page = PAGE_OVERVIEW;
    private int contentWidth;
    private boolean railLayout;
    private int statusLevel = LEVEL_NEUTRAL;
    private boolean busy;
    private boolean routeChecking;
    private boolean configurationLoaded;
    /** The Speaker EQ helper's latest readback of the filter stages, for the factory DSP tiles. */
    private LiveDsp liveDsp = LiveDsp.none();
    private boolean diagnosticsVisible;
    private String versionName = "";
    private String report = "";
    private String pendingExport = "";
    private String pendingCompatibility = "";
    private String volumeMode = "recommended";
    private String customVolumeCurve = "";
    private TextView noticeView;
    private boolean actionModeOpen;
    private boolean verifyRunning;
    private String pendingPresets = "";
    private AlertDialog explainDialog;
    private AlertDialog exitDialog;
    private android.app.Dialog eqEditor;
    private String verifySummary = "";
    // These two survive the rebuild of the screen that a theme change causes.
    private static boolean showThemeRow;
    /** After a change of text colour the focus returns to that choice, not to the Theme button. */
    private static boolean showTextRow;
    /** The control that takes the focus on a screen rebuilt for a new look, before it is first drawn. */
    private View rebuildFocus;
    /** The screen is being rebuilt for a new look only: what is known about the device still holds. */
    private static boolean keepStatus;
    private final Runnable hideNotice = () -> {
        if (noticeView != null) noticeView.setVisibility(View.GONE);
    };

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        // The theme comes first: every view takes its colours from it while it is built.
        Ui.loadTheme(this);
        Options.load(this);
        try {
            UpdateClient.ensureScheduled(this);
        } catch (RuntimeException refused) {
            // The switch on the Settings page plans it again.
        }
        Sfx.start(this);
        getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Ui.BACKGROUND));
        getWindow().setStatusBarColor(Ui.BACKGROUND);
        getWindow().setNavigationBarColor(Ui.BACKGROUND);
        root = new RootClient(this);
        versionName = installedVersion();
        buildInterface();
        boolean known = false;
        if (state != null) {
            restoreUiState(state);
            showPage(state.getInt("page", PAGE_OVERVIEW));
            known = keepStatus && restoreStatus(state);
        }
        // A new look, picked with the controller: the same control has the focus when the screen appears.
        if (rebuildFocus != null && page == PAGE_SETTINGS && !rebuildFocus.isInTouchMode()) rebuildFocus.requestFocus();
        rebuildFocus = null;
        keepStatus = false;
        // A new theme changes no audio: the device is not checked again for it.
        // Nor is the EQ read again: the panel shows the last answer, unless something wrote since.
        if (!known) perform("inspect");
        else if (!systemEqPanel.restoreLast()) systemEqPanel.refresh();
        UpdateClient.listener = updateListener;
        openUpdatesIfAsked(getIntent());
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        openUpdatesIfAsked(intent);
    }

    /** The update notification opens the Settings page at the Updates card. */
    private void openUpdatesIfAsked(Intent intent) {
        if (intent == null || !UpdateClient.OPEN_UPDATES.equals(intent.getAction())) return;
        intent.setAction(null);
        showPage(PAGE_SETTINGS);
        updateButton.post(() -> {
            updateButton.requestRectangleOnScreen(new android.graphics.Rect(0, 0, updateButton.getWidth(),
                    updateButton.getHeight()), true);
            if (!updateButton.isInTouchMode()) updateButton.requestFocus();
        });
    }

    /** Puts back what the last check found, after the screen was rebuilt in another theme. */
    private boolean restoreStatus(Bundle state) {
        Map<String, String> saved = parseStatus(state.getString("status", ""));
        if (!saved.containsKey("root")) return false;
        status.clear();
        status.putAll(saved);
        headline.setText(state.getString("headline", ""));
        headline.setTextColor(state.getBoolean("headlineAttention", false) ? Ui.ACCENT : Ui.TEXT);
        setExplanation(state.getString("explanation", ""));
        deviceLine.setText(state.getString("deviceLine", ""));
        statusLevel = state.getInt("statusLevel", LEVEL_NEUTRAL);
        verifySummary = state.getString("verifySummary", "");
        if (!verifySummary.isEmpty()) verifyDetail.setText(verifySummary);
        renderTiles();
        renderFacts();
        updateControls();
        return true;
    }

    private String installedVersion() {
        try {
            PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
            return info.versionName == null ? "" : info.versionName;
        } catch (PackageManager.NameNotFoundException | RuntimeException unavailable) {
            return "";
        }
    }

    private void restoreUiState(Bundle state) {
        customVolumeCurve = state.getString("customVolumeCurve", "");
        volumeMode = "custom".equals(state.getString("volumeMode")) ? "custom" : "recommended";
        volumeModeControl.setSelection("custom".equals(volumeMode) ? 1 : 0);
        volumeSwitch.setChecked(state.getBoolean("volume", false));
        gateSwitch.setChecked(state.getBoolean("gate", false));
        precisionSwitch.setChecked(state.getBoolean("precision", false));
        eqPeriodicSwitch.setChecked(state.getBoolean("eq_periodic", false));
        expanderLlSwitch.setChecked(state.getBoolean("expander_ll",
                state.getBoolean("expander", false)));
        expanderUllSwitch.setChecked(state.getBoolean("expander_ull", false));
        expanderMediaSwitch.setChecked(state.getBoolean("expander_media", false));
        ullBassBypassSwitch.setChecked(state.getBoolean("ull_bass_bypass", false));
        mediaGainUnitySwitch.setChecked(state.getBoolean("media_gain_unity", false));
        exactMusicSwitch.setChecked(state.getBoolean("exact_volume_music", false));
        exactUllSwitch.setChecked(state.getBoolean("exact_volume_ull", false));
        if (usbEqSwitch != null) usbEqSwitch.setChecked(state.getBoolean("usb_eq", false));
        gamePathControl.setSelection(state.getInt("game_path", 0));
        eqModeControl.setSelection(state.getInt("eq", 1));
        configurationLoaded = state.getBoolean("configurationLoaded", false);
        report = state.getString("report", "");
        pendingExport = state.getString("pendingExport", "");
        pendingCompatibility = state.getString("pendingCompatibility", "");
        pendingPresets = state.getString("pendingPresets", "");
        overlayPermissionPending = state.getBoolean("overlayPermissionPending", false);
        diagnosticText.setText(report);
    }

    // ---------------------------------------------------------------- layout

    /** The gap above and below the navigation rail and the pages beside it. */
    static final int RAIL_EDGE_DP = 8;

    private void buildInterface() {
        DisplayMetrics metrics = getResources().getDisplayMetrics();
        // Handhelds held sideways get a navigation rail; upright screens a bottom bar.
        boolean rail = metrics.widthPixels > metrics.heightPixels;
        railLayout = rail;
        int navigationSize = rail ? dp(86) : dp(66);
        // The navigation is a rounded panel like the cards, set in from the screen edge.
        int navigationInset = dp(12);
        // The pages take the whole width beside the menu, so a wider screen such as the Pocket EVO's
        // is filled with the same gaps as the Pocket DMG's instead of leaving empty bands at the sides.
        contentWidth = rail ? metrics.widthPixels - navigationSize - navigationInset : metrics.widthPixels;
        LinearLayout frame = new LinearLayout(this);
        frame.setOrientation(rail ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        frame.setBackgroundColor(Ui.BACKGROUND);
        FrameLayout content = new FrameLayout(this);
        LinearLayout bar = buildNavigation(rail);
        if (rail) {
            LinearLayout.LayoutParams barParams = new LinearLayout.LayoutParams(navigationSize, -1);
            // The menu and the pages share one top and one bottom edge: the pages are cut there,
            // not by the screen.
            barParams.setMargins(navigationInset, dp(RAIL_EDGE_DP), 0, dp(RAIL_EDGE_DP));
            frame.addView(bar, barParams);
            LinearLayout.LayoutParams contentParams = new LinearLayout.LayoutParams(0, -1, 1);
            contentParams.setMargins(0, dp(RAIL_EDGE_DP), 0, dp(RAIL_EDGE_DP));
            frame.addView(content, contentParams);
        } else {
            frame.addView(content, new LinearLayout.LayoutParams(-1, 0, 1));
            LinearLayout.LayoutParams barParams = new LinearLayout.LayoutParams(-1, navigationSize);
            barParams.setMargins(navigationInset, 0, navigationInset, navigationInset);
            frame.addView(bar, barParams);
        }
        // Messages from the app appear in its own window, not as system toasts.
        FrameLayout window = new FrameLayout(this);
        window.addView(frame, new FrameLayout.LayoutParams(-1, -1));
        noticeView = Ui.label(this, "", 14, Ui.TEXT);
        noticeView.setBackground(new Ui.PixelBox(this, Ui.SURFACE_HIGH, Ui.ACCENT, 2, 4, false));
        noticeView.setPadding(dp(14), dp(10), dp(18), dp(14));
        noticeView.setVisibility(View.GONE);
        noticeView.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        FrameLayout.LayoutParams noticeParams = new FrameLayout.LayoutParams(-2, -2,
                Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        noticeParams.setMargins(dp(20), 0, dp(20), rail ? dp(22) : navigationSize + navigationInset + dp(12));
        window.addView(noticeView, noticeParams);
        setContentView(window);
        keepGamepadFocus(window);
        pages[PAGE_OVERVIEW] = buildOverview();
        // Built in their original order (Tweaks uses views the Equalizer page creates); shown in PAGE_* order.
        pages[PAGE_EQUALIZER] = buildEqualizer();
        pages[PAGE_TWEAKS] = buildTweaks();
        pages[PAGE_DIAGNOSTICS] = buildDiagnostics();
        pages[PAGE_SETTINGS] = buildSettings();
        for (View view : pages) content.addView(view, new FrameLayout.LayoutParams(-1, -1));
        showPage(PAGE_OVERVIEW);
        renderTiles();
        renderFacts();
        updateControls();
    }

    private LinearLayout buildNavigation(boolean rail) {
        LinearLayout bar = rail ? Ui.column(this) : Ui.row(this);
        bar.setBackground(Ui.outlined(this, Ui.SURFACE, 20, Ui.STROKE));
        bar.setGravity(rail ? Gravity.CENTER_HORIZONTAL : Gravity.CENTER);
        if (rail) {
            ImageView logo = new ImageView(this);
            railMark = new Ui.Mark();
            logo.setImageDrawable(railMark);
            logo.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            LinearLayout.LayoutParams logoParams = new LinearLayout.LayoutParams(dp(58), dp(42));
            logoParams.topMargin = dp(8);
            logoParams.bottomMargin = dp(2);
            bar.addView(logo, logoParams);
        }
        int[] icons = new int[PAGE_NAMES.length];
        icons[PAGE_OVERVIEW] = R.drawable.ic_nav_overview;
        icons[PAGE_TWEAKS] = R.drawable.ic_nav_tweaks;
        icons[PAGE_EQUALIZER] = R.drawable.ic_nav_equalizer;
        icons[PAGE_DIAGNOSTICS] = R.drawable.ic_nav_diagnostics;
        icons[PAGE_SETTINGS] = R.drawable.ic_nav_settings;
        int[][] selection = {{android.R.attr.state_selected}, {}};
        for (int index = 0; index < PAGE_NAMES.length; index++) {
            final int target = index;
            LinearLayout item = Ui.column(this);
            item.setGravity(Gravity.CENTER);
            item.setFocusable(true);
            item.setContentDescription(PAGE_NAMES[index] + " page");
            GradientDrawable ring = Ui.shape(Color.TRANSPARENT, dp(16));
            ring.setStroke(dp(2), Ui.ACCENT);
            StateListDrawable itemBackground = new StateListDrawable();
            itemBackground.addState(new int[]{android.R.attr.state_focused}, ring);
            itemBackground.addState(new int[]{}, Ui.shape(Color.TRANSPARENT, dp(16)));
            item.setBackground(itemBackground);
            ImageView icon = new ImageView(this);
            icon.setImageResource(icons[index]);
            icon.setImageTintList(new ColorStateList(selection, new int[]{Ui.ACCENT, Ui.MUTED}));
            navigationIcons[index] = icon;
            icon.setScaleType(ImageView.ScaleType.FIT_CENTER);
            icon.setPadding(dp(16), dp(4), dp(16), dp(4));
            icon.setDuplicateParentStateEnabled(true);
            StateListDrawable pill = new StateListDrawable();
            pill.addState(new int[]{android.R.attr.state_selected}, Ui.shape(Ui.ACCENT_WASH, dp(15)));
            pill.addState(new int[]{}, Ui.shape(Color.TRANSPARENT, dp(15)));
            icon.setBackground(pill);
            item.addView(icon, new LinearLayout.LayoutParams(dp(56), dp(30)));
            TextView label = Ui.label(this, PAGE_NAMES[index], 11, Ui.MUTED);
            label.setTextColor(new ColorStateList(selection, new int[]{Ui.TEXT, Ui.MUTED}));
            label.setDuplicateParentStateEnabled(true);
            label.setGravity(Gravity.CENTER);
            label.setSingleLine(true);
            LinearLayout.LayoutParams labelParams = new LinearLayout.LayoutParams(-2, -2);
            labelParams.topMargin = dp(3);
            item.addView(label, labelParams);
            item.setOnClickListener(view -> {
                Sfx.play(Sfx.SELECT);
                // With a gamepad, A opens the page at its top; a tap only shows it.
                if (view.isInTouchMode()) showPage(target);
                else enterPage(target);
            });
            Help.set(item, PAGE_NAMES[index], PAGE_HELP[index] + " A opens the page at its top, B comes back here, "
                    + "and L1 and R1 step through the pages from anywhere.");
            navigation[index] = item;
            // The entries share the height of the rail, so all of them are in view on any screen.
            LinearLayout.LayoutParams itemParams = rail ? new LinearLayout.LayoutParams(-1, 0, 1)
                    : new LinearLayout.LayoutParams(0, -1, 1);
            int inset = dp(4);
            itemParams.setMargins(inset, rail ? dp(2) : inset, inset, rail ? dp(2) : inset);
            bar.addView(item, itemParams);
        }
        return bar;
    }

    private String versionLabel() { return versionName.isEmpty() ? "" : "v" + versionName; }

    private void showPage(int target) {
        if (target < 0 || target >= pages.length || pages[target] == null) return;
        page = target;
        for (int index = 0; index < pages.length; index++) {
            pages[index].setVisibility(index == target ? View.VISIBLE : View.GONE);
            navigation[index].setSelected(index == target);
        }
        if (target != PAGE_EQUALIZER && systemEqPanel != null
                && (systemEqPanel.samplePlaying() || sampleWaiting || sampleRestart)) {
            // The sample belongs to the Equalizer page: it stops when another page is opened.
            stopSample("");
        }
        if (target == PAGE_DIAGNOSTICS) renderFacts();
        if (target == PAGE_EQUALIZER && systemEqPanel != null) systemEqPanel.updateBootResult();
    }

    /** Shows a page from its top and puts focus on its first control, as A on the menu does. */
    private void enterPage(final int target) {
        showPage(target);
        final ScrollView scroll = scrolls[target];
        if (scroll == null) return;
        // The page was hidden until now, so it has to be laid out before a control in it can take focus.
        final android.view.ViewTreeObserver observer = scroll.getViewTreeObserver();
        observer.addOnGlobalLayoutListener(new android.view.ViewTreeObserver.OnGlobalLayoutListener() {
            @Override public void onGlobalLayout() {
                if (scroll.getViewTreeObserver().isAlive()) scroll.getViewTreeObserver().removeOnGlobalLayoutListener(this);
                if (page != target) return;
                scroll.scrollTo(0, 0);
                View first = android.view.FocusFinder.getInstance().findNextFocus(scroll, null, View.FOCUS_DOWN);
                if (first != null) first.requestFocus();
            }
        });
        scroll.requestLayout();
    }

    private boolean isMenu(View view) {
        for (View item : navigation) if (item == view) return true;
        return false;
    }

    private final Pad.Host padHost = new Pad.Host() {
        @Override public boolean inMenu(View view) { return isMenu(view); }
        @Override public View menuEntry() { return navigation[page]; }
        @Override public void explain(String title, String text) { MainActivity.this.explain(title, text); }
    };

    /** For dialogs, which have no page menu. */
    private final Pad.Host dialogHost = new Pad.Host() {
        @Override public boolean inMenu(View view) { return false; }
        @Override public View menuEntry() { return null; }
        @Override public void explain(String title, String text) { MainActivity.this.explain(title, text); }
    };

    /**
     * L1 and R1 step through the pages, as tabs do on a console. B goes from a page back to the
     * menu, and from the menu asks before leaving the app. The D-pad and Y follow {@link Pad}.
     */
    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        int code = event.getKeyCode();
        boolean pressed = event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0;
        if (code == KeyEvent.KEYCODE_BUTTON_L1 || code == KeyEvent.KEYCODE_BUTTON_R1) {
            if (pressed) {
                int step = code == KeyEvent.KEYCODE_BUTTON_R1 ? 1 : pages.length - 1;
                showPage((page + step) % pages.length);
                navigation[page].requestFocusFromTouch(); // A shoulder button does not end touch mode by itself.
                Sfx.play(Sfx.PAGE);
            }
            return true;
        }
        if (code == KeyEvent.KEYCODE_BUTTON_B || code == KeyEvent.KEYCODE_BACK || code == KeyEvent.KEYCODE_ESCAPE) {
            View focus = getCurrentFocus();
            // A slider that is picked up is put down first, and a text selection is closed first.
            if (Pad.isHeld(focus) || actionModeOpen) return super.dispatchKeyEvent(event);
            if (pressed) {
                boolean onPage = focus != null && !isMenu(focus);
                // After a touch nothing is in focus. A controller's B (which some modes send as Back) still
                // goes to the menu first; only the system's own Back gesture asks to leave straight away.
                boolean fromPad = code == KeyEvent.KEYCODE_BUTTON_B
                        || (event.getDevice() != null && !event.getDevice().isVirtual());
                if (onPage || (focus == null && fromPad)) {
                    navigation[page].requestFocusFromTouch();
                    Sfx.play(Sfx.BACK);
                } else {
                    confirmExit();
                }
            }
            return true;
        }
        if (Pad.dispatch(getWindow(), event, padHost)) return true;
        return super.dispatchKeyEvent(event);
    }

    @Override public void onActionModeStarted(android.view.ActionMode mode) {
        super.onActionModeStarted(mode);
        actionModeOpen = true;
    }

    @Override public void onActionModeFinished(android.view.ActionMode mode) {
        super.onActionModeFinished(mode);
        actionModeOpen = false;
    }

    /** Recolours the header picture, which is drawn in the original greens, for another theme. */
    private static android.graphics.ColorFilter heroTint() {
        int tint = Palette.mix(Ui.ACCENT, Ui.TEXT, 0.45f);
        float red = Color.red(tint) / 255f, green = Color.green(tint) / 255f, blue = Color.blue(tint) / 255f;
        float top = Math.max(red, Math.max(green, blue));
        // Brightness of the picture (it is mostly green) times the theme's tint.
        float[] grey = {0.25f, 0.65f, 0.10f};
        float[] matrix = new float[20];
        float[] scale = {red / top, green / top, blue / top};
        for (int channel = 0; channel < 3; channel++) {
            for (int source = 0; source < 3; source++) matrix[channel * 5 + source] = grey[source] * scale[channel] * 1.25f;
        }
        matrix[18] = 1;
        return new android.graphics.ColorMatrixColorFilter(matrix);
    }

    /** A vertically scrolling page whose content keeps a readable width on wide screens. */
    private ScrollView scrolling(LinearLayout body, int page) {
        ScrollView scroll = new ScrollView(this);
        scrolls[page] = scroll;
        scroll.setBackgroundColor(Color.TRANSPARENT);
        scroll.setVerticalScrollBarEnabled(false);
        // The page itself is never a focus stop: with a gamepad, focus goes straight to a control.
        scroll.setFocusable(false);
        scroll.setDescendantFocusability(ViewGroup.FOCUS_AFTER_DESCENDANTS);
        // Beside the rail the page starts and ends on the rail's own edges.
        body.setPadding(dp(16), railLayout ? 0 : dp(16), dp(16), railLayout ? 0 : dp(28));
        scroll.addView(body, new FrameLayout.LayoutParams(contentWidth, -2, Gravity.CENTER_HORIZONTAL));
        return scroll;
    }

    private View buildOverview() {
        LinearLayout body = Ui.column(this);
        FrameLayout hero = new FrameLayout(this);
        // Framed like the cards below it: the same border and shadow, so its right edge lines up with theirs.
        hero.setBackground(new Ui.PixelBox(this, Ui.SURFACE, Ui.STROKE, 2, 4, false));
        hero.setPadding(0, 0, dp(4), dp(4));
        hero.setClipToOutline(true);
        ImageView art = new ImageView(this);
        art.setImageResource(R.drawable.app_wallpaper);
        if (Ui.palette() != Palette.ALL[0]) art.setColorFilter(heroTint());
        art.setScaleType(ImageView.ScaleType.CENTER_CROP);
        art.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        hero.addView(art, new FrameLayout.LayoutParams(-1, -1));
        View scrim = new View(this);
        scrim.setBackground(new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT,
                new int[]{Palette.alpha(Ui.BACKGROUND, 245), Palette.alpha(Ui.BACKGROUND, 175),
                        Palette.alpha(Ui.BACKGROUND, 50)}));
        hero.addView(scrim, new FrameLayout.LayoutParams(-1, -1));
        // A seasonal theme's tree with its presents: above the picture, below the scanlines and the frame.
        final Festive.Art festive = Festive.of(Ui.palette());
        final int festiveCell = Math.max(1, Math.round(3.4f * getResources().getDisplayMetrics().density));
        if (festive != null) {
            View tree = new View(this);
            tree.setBackground(new Ui.Pixels(festive, festiveCell));
            tree.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            FrameLayout.LayoutParams treeParams = new FrameLayout.LayoutParams(
                    Festive.WIDE * festiveCell, Festive.HIGH * festiveCell, Gravity.BOTTOM | Gravity.END);
            treeParams.setMargins(0, 0, 3 * festiveCell, 2 * festiveCell);
            hero.addView(tree, treeParams);
            // Light snow in the theme's colours over the whole card, behind the text (his words, 2026-12-24).
            hero.addView(new SnowView(this, Ui.palette(), dp(2)), new FrameLayout.LayoutParams(-1, -1));
        }
        View lines = new View(this);
        lines.setBackground(Ui.scanlines(this));
        lines.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        hero.addView(lines, new FrameLayout.LayoutParams(-1, -1));
        // The picture covers the box's own border, so the frame is drawn again on top.
        hero.setForeground(new android.graphics.drawable.InsetDrawable(
                Ui.box(this, Color.TRANSPARENT, Ui.STROKE), 0, 0, dp(4), dp(4)));
        LinearLayout heroText = Ui.column(this);
        heroText.setGravity(Gravity.BOTTOM);
        // Beside the tree, not over it.
        heroText.setPadding(dp(18), dp(14), festive == null ? dp(18) : (Festive.WIDE + 4) * festiveCell, dp(16));
        heroText.addView(Ui.caption(this, "Ayaneo"));
        TextView name = Ui.label(this, "Audio Tweaks", 30, Ui.TEXT);
        name.setTypeface(Ui.font(this, true));
        heroText.addView(name);
        deviceLine = Ui.label(this, "Checking device…", 13, Ui.MUTED);
        Ui.add(heroText, deviceLine, 2);
        hero.addView(heroText, new FrameLayout.LayoutParams(-1, -1));
        if (!railLayout) {
            // The navigation rail already shows the version; without a rail it goes here.
            TextView versionChip = Ui.label(this, versionLabel(), 12, Ui.ACCENT);
            versionChip.setTypeface(Ui.font(this, true));
            versionChip.setPadding(dp(10), dp(4), dp(10), dp(4));
            versionChip.setBackground(Ui.box(this, Palette.alpha(Ui.BACKGROUND, 225), Ui.ACCENT));
            versionChip.setContentDescription("Version " + versionName);
            FrameLayout.LayoutParams versionParams = new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.END);
            versionParams.setMargins(dp(14), dp(14), dp(14), dp(14));
            hero.addView(versionChip, versionParams);
        }
        // The header is part of the page and scrolls away with it.
        body.addView(hero, new LinearLayout.LayoutParams(-1, railLayout ? dp(118) : dp(138)));

        eqAttention = Ui.row(this);
        eqAttention.setGravity(Gravity.CENTER_VERTICAL);
        eqAttention.setBackground(new Ui.PixelBox(this, Ui.SURFACE_HIGH, Ui.WARNING, 2, 4, false));
        eqAttention.setPadding(dp(16), dp(10), dp(14), dp(14));
        eqAttentionText = Ui.label(this, "", 15, Ui.TEXT);
        eqAttention.addView(eqAttentionText, new LinearLayout.LayoutParams(0, -2, 1));
        Button openEq = Ui.button(this, "Open Equalizer", Ui.BUTTON_PRIMARY);
        openEq.setOnClickListener(view -> {
            if (view.isInTouchMode()) showPage(PAGE_EQUALIZER);
            else enterPage(PAGE_EQUALIZER);
        });
        LinearLayout.LayoutParams openEqParams = new LinearLayout.LayoutParams(-2, -2);
        openEqParams.setMarginStart(dp(12));
        eqAttention.addView(openEq, openEqParams);
        eqAttention.setVisibility(View.GONE);
        Ui.add(body, eqAttention, 12);

        LinearLayout stateCard = Ui.card(this);
        Ui.add(body, stateCard, 12);
        LinearLayout statusRow = Ui.row(this);
        progress = new ProgressBar(this);
        progress.setIndeterminateTintList(ColorStateList.valueOf(Ui.ACCENT));
        statusRow.addView(progress, new LinearLayout.LayoutParams(dp(22), dp(22)));
        statusDot = Ui.dot(this, Ui.IDLE);
        statusRow.addView(statusDot, new LinearLayout.LayoutParams(dp(10), dp(10)));
        headline = Ui.title(this, "Checking this device…", 19);
        LinearLayout.LayoutParams headlineParams = new LinearLayout.LayoutParams(0, -2, 1);
        headlineParams.setMarginStart(dp(12));
        statusRow.addView(headline, headlineParams);
        stateCard.addView(statusRow);
        explanation = Ui.label(this, "Allow root access in Magisk when prompted.", 14, Ui.MUTED);
        Ui.add(stateCard, explanation, 8);
        inspectButton = Ui.button(this, "Refresh", Ui.BUTTON_TONAL);
        // One box, one button: whatever the device needs next (apply after an update, apply again,
        // restart) takes the place of Refresh here. There is no second card for it.
        inspectButton.setOnClickListener(v -> {
            String action = overviewAction(status);
            perform("apply_restart".equals(action) ? "apply" : action);
        });
        Ui.add(stateCard, inspectButton, 14);
        Help.set(inspectButton, "Refresh", HELP_REFRESH);

        LinearLayout.LayoutParams captionParams = new LinearLayout.LayoutParams(-1, -2);
        captionParams.topMargin = dp(20);
        captionParams.setMarginStart(dp(4));
        body.addView(Ui.caption(this, "Current state"), captionParams);
        tilesHint = Ui.label(this, "The state of each tweak appears here after the first check.", 13, Ui.MUTED);
        LinearLayout.LayoutParams hintParams = new LinearLayout.LayoutParams(-1, -2);
        hintParams.topMargin = dp(8);
        hintParams.setMarginStart(dp(4));
        body.addView(tilesHint, hintParams);
        tileGrid = Ui.column(this);
        // The tiles have no shadow: they end where the frames of the cards above them end.
        tileGrid.setPadding(0, 0, dp(4), 0);
        Ui.add(body, tileGrid, 2);
        int columns = contentWidth >= dp(430) ? 2 : 1;
        LinearLayout line = null;
        for (int index = 0; index < TILE_NAMES.length; index++) {
            View tile = buildTile(index);
            if (columns == 1) {
                Ui.add(tileGrid, tile, 8);
                continue;
            }
            if (index % 2 == 0) {
                line = new LinearLayout(this);
                Ui.add(tileGrid, line, 8);
            }
            LinearLayout.LayoutParams tileParams = new LinearLayout.LayoutParams(0, -1, 1);
            if (index % 2 == 1) tileParams.setMarginStart(dp(8));
            line.addView(tile, tileParams);
        }
        return scrolling(body, PAGE_OVERVIEW);
    }

    private void chooseTheme() { chooseTheme(Ui.seasonalList(this)); }

    /**
     * The theme chooser: every theme shown in its own colours, two to a row. The seasonal themes
     * have a list of their own behind "Seasonal themes", so the first list stays as it was. The
     * button is a switch between the two lists: the chooser opens with the list last switched to,
     * until "Classic" switches back (his words, 2026-12-24).
     */
    private void chooseTheme(final boolean seasonal) {
        final Palette[] themes = seasonal ? Palette.SEASONAL : Palette.ALL;
        LinearLayout body = dialogBody(seasonal ? "Seasonal themes" : "Theme", "");
        ScrollView scroll = new ScrollView(this);
        scroll.setFocusable(false);
        LinearLayout grid = Ui.column(this);
        scroll.addView(grid, new ScrollView.LayoutParams(-1, -2));
        LinearLayout.LayoutParams scrollParams = new LinearLayout.LayoutParams(-1, -2, 1);
        scrollParams.topMargin = dp(12);
        body.addView(scroll, scrollParams);
        final TextView waitNote = Ui.label(this, "A step is still running. Choose again when it has finished.", 13, Ui.ACCENT);
        waitNote.setVisibility(View.GONE);
        Ui.add(body, waitNote, 8);
        Button cancel = Ui.cancel(this, "Cancel");
        Button other = Ui.button(this, seasonal ? "Classic" : "Seasonal themes", Ui.BUTTON_QUIET);
        LinearLayout actions = Ui.row(this);
        actions.addView(other, new LinearLayout.LayoutParams(-2, -2));
        actions.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        actions.addView(cancel, new LinearLayout.LayoutParams(-2, -2));
        Ui.add(body, actions, 12);
        AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        cancel.setOnClickListener(v -> dialog.dismiss());
        other.setOnClickListener(v -> {
            dialog.dismiss();
            Ui.saveSeasonalList(this, !seasonal);
            chooseTheme(!seasonal);
        });
        View current = null;
        LinearLayout line = null;
        for (int index = 0; index < themes.length; index++) {
            final Palette theme = themes[index];
            boolean chosen = theme == Ui.palette();
            if (index % 2 == 0) {
                line = Ui.row(this);
                Ui.add(grid, line, index == 0 ? 0 : 8);
            }
            View entry = themeEntry(theme, chosen);
            entry.setOnClickListener(v -> {
                if (theme != Ui.palette() && busy) {
                    // The rebuilt screen would lose the running step's result.
                    waitNote.setVisibility(View.VISIBLE);
                    return;
                }
                dialog.dismiss();
                if (theme == Ui.palette()) return;
                Sfx.play(Sfx.APPLY);
                Ui.saveTheme(this, theme);
                showThemeRow = true;
                // What is known about the device stays valid, unless a check is running right now.
                keepStatus = !busy && !routeChecking;
                recreate(); // Every view is rebuilt in the new colours; selections are kept.
            });
            LinearLayout.LayoutParams entryParams = new LinearLayout.LayoutParams(0, -2, 1);
            if (index % 2 == 1) entryParams.setMarginStart(dp(8));
            line.addView(entry, entryParams);
            if (chosen) current = entry;
        }
        if (themes.length % 2 == 1 && line != null) {
            LinearLayout.LayoutParams gap = new LinearLayout.LayoutParams(0, 1, 1);
            gap.setMarginStart(dp(8));
            line.addView(new View(this), gap);
        }
        present(dialog, 460);
        // With a gamepad, start on the theme in use. The window gives focus to its first
        // control while it opens, so this waits until that has happened.
        final View start = current;
        if (start != null) start.post(() -> { if (!start.isInTouchMode()) start.requestFocus(); });
    }

    /** One theme in the chooser, drawn in that theme's colours whatever theme is in use. */
    private View themeEntry(Palette theme, boolean chosen) {
        LinearLayout entry = Ui.row(this);
        entry.setFocusable(true);
        entry.setClickable(true);
        entry.setDefaultFocusHighlightEnabled(false); // The box draws its own focus frame.
        entry.setMinimumHeight(dp(52));
        entry.setPadding(dp(12), dp(8), dp(15), dp(11));
        StateListDrawable background = new StateListDrawable();
        background.addState(new int[]{android.R.attr.state_focused},
                new Ui.PixelBox(this, theme.surface, Ui.TEXT, 3, 3, true));
        background.addState(new int[]{},
                new Ui.PixelBox(this, theme.surface, chosen ? theme.accent : theme.stroke, 2, 3, true));
        entry.setBackground(background);
        View lamp = new View(this);
        lamp.setBackgroundColor(theme.accent);
        entry.addView(lamp, new LinearLayout.LayoutParams(dp(16), dp(16)));
        // The longest seasonal names are a size smaller, so "IN USE" still fits beside them.
        TextView name = Ui.label(this, theme.name, theme.name.length() > 12 ? 14 : 16, theme.text);
        name.setTypeface(Ui.font(this, true));
        name.setSingleLine(true);
        LinearLayout.LayoutParams nameParams = new LinearLayout.LayoutParams(0, -2, 1);
        nameParams.setMarginStart(dp(10));
        entry.addView(name, nameParams);
        if (chosen) entry.addView(Ui.label(this, "IN USE", 11, theme.accent), new LinearLayout.LayoutParams(-2, -2));
        entry.setContentDescription(theme.name + " theme" + (chosen ? ", in use" : ""));
        return entry;
    }

    private View buildTile(int index) {
        LinearLayout tile = Ui.row(this);
        tile.setPadding(dp(14), dp(11), dp(12), dp(11));
        tile.setBackground(Ui.focusable(this, Ui.SURFACE, Ui.STROKE, 14));
        tile.setMinimumHeight(dp(60));
        tileDots[index] = Ui.dot(this, Ui.IDLE);
        tile.addView(tileDots[index], new LinearLayout.LayoutParams(dp(9), dp(9)));
        LinearLayout text = Ui.column(this);
        tileLabels[index] = Ui.label(this, TILE_NAMES[index], 12, Ui.MUTED);
        text.addView(tileLabels[index]);
        tileValues[index] = Ui.label(this, "Not checked", 14, Ui.TEXT);
        text.addView(tileValues[index]);
        LinearLayout.LayoutParams textParams = new LinearLayout.LayoutParams(0, -2, 1);
        textParams.setMarginStart(dp(12));
        tile.addView(text, textParams);
        tile.setOnClickListener(view -> {
            Sfx.play(Sfx.SELECT);
            View option = tileOption(index);
            if (option != null) {
                revealOption(PAGE_TWEAKS, option);
            } else if (view.isInTouchMode()) {
                showPage(PAGE_EQUALIZER);
                if (scrolls[PAGE_EQUALIZER] != null) scrolls[PAGE_EQUALIZER].scrollTo(0, 0);
            } else {
                enterPage(PAGE_EQUALIZER);
            }
        });
        Help.set(tile, TILE_NAMES[index], TILE_HELP[index] + " A opens the page where it is set.");
        tileViews[index] = tile;
        return tile;
    }

    /** The control on the Tweaks page that sets what a tile shows; null for the Speaker EQ, which has its own page. */
    private View tileOption(int index) {
        switch (index) {
            case TILE_AYA_EQ: return eqModeControl;
            case TILE_VOLUME: return volumeSwitch;
            case TILE_PRECISION: return precisionSwitch;
            case TILE_EXPANDER_LL: return expanderLlSwitch;
            case TILE_EXPANDER_ULL: return expanderUllSwitch;
            case TILE_EXPANDER_MEDIA: return expanderMediaSwitch;
            case TILE_GATE: return gateSwitch;
            case TILE_ULL_BASS: return ullBassBypassSwitch;
            case TILE_MEDIA_GAIN: return mediaGainUnitySwitch;
            case TILE_EXACT_MUSIC: return exactMusicSwitch;
            case TILE_EXACT_ULL: return exactUllSwitch;
            default: return null;
        }
    }

    /**
     * Shows a page scrolled to one of its controls, with the caption of its card in view, and puts
     * the focus on it. A control that is hidden or switched off leaves the focus on the nearest one.
     */
    private void revealOption(final int target, final View option) {
        showPage(target);
        final ScrollView scroll = scrolls[target];
        if (scroll == null || option == null) return;
        final android.view.ViewTreeObserver observer = scroll.getViewTreeObserver();
        observer.addOnGlobalLayoutListener(new android.view.ViewTreeObserver.OnGlobalLayoutListener() {
            @Override public void onGlobalLayout() {
                if (scroll.getViewTreeObserver().isAlive()) scroll.getViewTreeObserver().removeOnGlobalLayoutListener(this);
                if (page != target) return;
                // The page's body holds the cards; the card that holds the control is found from it.
                View body = scroll.getChildAt(0);
                int top = 0, cardTop = 0;
                boolean shown = true;
                for (View view = option; view != null && view != body; ) {
                    shown &= view.getVisibility() == View.VISIBLE;
                    top += view.getTop();
                    android.view.ViewParent up = view.getParent();
                    if (up == body) cardTop = view.getTop();
                    view = up instanceof View ? (View) up : null;
                }
                // A control near the top of its card shows the whole card, its caption included.
                if (!shown) top = 0;
                else if (top - cardTop < dp(200)) top = cardTop;
                else top -= dp(40);
                scroll.scrollTo(0, Math.max(0, top - dp(8)));
                if (!option.isInTouchMode()) {
                    View focus = option.isFocusable() && option.isEnabled() ? option
                            : android.view.FocusFinder.getInstance().findNextFocus(scroll, option, View.FOCUS_DOWN);
                    if (focus != null) focus.requestFocus();
                }
            }
        });
        scroll.requestLayout();
    }

    /** Which EQ the Equalizer page shows. The headphone one only where it is set up. */
    private void showEqOutput(boolean headphones) {
        if (systemEqPanel == null || headphoneEqPanel == null) return;
        boolean shown = headphones && usbEqConfigured(status);
        systemEqPanel.setVisibility(shown ? View.GONE : View.VISIBLE);
        headphoneEqPanel.setVisibility(shown ? View.VISIBLE : View.GONE);
        if (shown) headphoneEqPanel.refresh();
    }

    /** The page follows the output in use: USB headphones plugged in show the Headphone EQ. */
    private void followEqOutput() {
        if (eqOutputModes == null || !usbEqConfigured(status)) return;
        eqOutputModes.check(HeadphoneEqPanel.usbConnected(this) ? eqOutputHeadphones.getId() : eqOutputSpeakers.getId());
    }

    /** The option exists on this device (Pocket DMG 0708). */
    static boolean usbEqOffered(Map<String, String> status) {
        String state = status.get("usb_eq_state");
        return state != null && !"unsupported".equals(state);
    }

    /** Both of the option's files are loaded: the headphone EQ can be used. */
    private String eqModeText(int position) {
        if (position == 0) return "Recommended · Disable when applied and once per boot. Needed for Speaker EQ.";
        return eqPlainSwitch ? "Let AYA Settings control EQ." : "Fix startup behavior and let AYA Settings control EQ.";
    }

    private String eqModeHelp() {
        if (eqPlainSwitch) return "Disable AYA EQ turns AYANEO's own equaliser off when you apply and once at every "
                + "start; the app's Speaker EQ needs that. Use AYA Settings leaves the choice to AYANEO's settings. "
                + "Works as soon as you apply, without a restart.";
        return "AYANEO's own equaliser can switch itself on at startup whatever "
                + "you chose. Disable AYA EQ turns it off when you apply and once at every start; the app's Speaker "
                + "EQ needs that. Use AYA Settings repairs the startup behaviour and leaves the choice to AYANEO's "
                + "settings. Works as soon as you apply, without a restart.";
    }

    static boolean usbEqConfigured(Map<String, String> status) { return "configured".equals(status.get("usb_eq_state")); }

    /** The note under the option's switch: a selection waiting for Apply, or a restart that is still due. */
    static String usbEqNote(Map<String, String> status, boolean selected) {
        if (!usbEqOffered(status)) return "";
        if (selected != "1".equals(status.get("usb_eq_requested"))) {
            return "Headphone EQ change selected. Tap Apply selections, then restart.";
        }
        if ("pending".equals(status.get("usb_eq_state"))) return "Restart the device to finish this change.";
        return selected && usbEqConfigured(status) ? "Ready. Set the curve on the Equalizer page." : "";
    }

    private View buildEqualizer() {
        LinearLayout body = Ui.column(this);
        systemEqPanel = new SystemEqPanel(this, root, (action, result) -> {
            appendReport(action, result);
            liveDsp = liveDsp.merge(LiveDsp.parse(result.exitCode, result.output, result.timedOut));
            updateControls();
            renderTiles();
            renderFacts();
        });
        systemEqPanel.setPresetHost(new SystemEqPanel.PresetHost() {
            @Override public void askPresetName(String suggestion) {
                askName("Save preset", "Saves what the faders show, with its preamp choice. "
                        + "A preset of the same name is replaced.", suggestion, "Save",
                        name -> systemEqPanel.saveCustom(name) ? null
                                : Library.cleanName(name).isEmpty() ? "Enter a name."
                                : "The list is full. Delete a preset first.");
            }
            @Override public void managePresets() { manageEqPresets(); }
            @Override public void openEditor() { openEqEditor(); }
            @Override public void toggleSample() {
                // What the button says decides: a sample that is being closed reads "Play sample" again.
                if (systemEqPanel.samplePlaying()) stopSample(""); else startSample();
            }
        });
        systemEqPanel.setWorkingSync(this::showWorking);
        // A change waits while a speaker path the app let go of is still closing.
        systemEqPanel.setSettleWait(() -> Math.max(Sfx.settledAt(), TunePlayer.settledAt())
                - android.os.SystemClock.uptimeMillis());
        // Speakers or USB headphones: offered only where the headphone EQ is set up (Pocket DMG 0708 trial).
        eqOutputModes = Ui.segments(this);
        eqOutputSpeakers = Ui.segment(this, "Speakers");
        eqOutputHeadphones = Ui.segment(this, "USB headphones");
        Ui.addSegment(eqOutputModes, eqOutputSpeakers);
        Ui.addSegment(eqOutputModes, eqOutputHeadphones);
        Help.set(eqOutputSpeakers, "Speakers", "Shows the Speaker EQ: the curve of the built-in speakers.");
        Help.set(eqOutputHeadphones, "USB headphones", "Shows the Headphone EQ: the curve of USB headphones. "
                + "The page turns to it by itself while USB headphones are plugged in.");
        eqOutputModes.check(eqOutputSpeakers.getId());
        eqOutputModes.setVisibility(View.GONE);
        // Lined up with the cards: a card's frame ends before its shadow edge (4 dp), and cards stand 12 dp apart.
        LinearLayout.LayoutParams outputParams = new LinearLayout.LayoutParams(-1, -2);
        outputParams.setMarginEnd(Ui.dp(this, 4));
        outputParams.bottomMargin = Ui.dp(this, 12);
        body.addView(eqOutputModes, outputParams);
        body.addView(systemEqPanel, new LinearLayout.LayoutParams(-1, -2));
        headphoneEqPanel = new HeadphoneEqPanel(this, root);
        // One list of own presets for speakers and headphones: the Speaker EQ's, with its dialogs.
        headphoneEqPanel.setPresets(new HeadphoneEqPanel.Presets() {
            @Override public Library library() { return systemEqPanel.presetLibrary(); }
            @Override public void askName(String suggestion, EqSpec spec) {
                MainActivity.this.askName("Save preset", "Saves what the faders show, with its preamp choice. "
                        + "A preset of the same name is replaced.", suggestion, "Save",
                        name -> systemEqPanel.saveCustom(name, spec) ? null
                                : Library.cleanName(name).isEmpty() ? "Enter a name."
                                : "The list is full. Delete a preset first.");
            }
            @Override public void manage() { manageEqPresets(); }
        });
        systemEqPanel.setLibraryListener(headphoneEqPanel::presetsChanged);
        headphoneEqPanel.setWorkingSync(this::showWorking);
        headphoneEqPanel.setVisibility(View.GONE);
        body.addView(headphoneEqPanel, new LinearLayout.LayoutParams(-1, -2));
        eqOutputModes.setOnCheckedChangeListener((group, checked) -> showEqOutput(checked == eqOutputHeadphones.getId()));
        headphoneEqPanel.watchOutputs(this::followEqOutput);
        LinearLayout overlay = Ui.card(this);
        Ui.add(body, overlay, 12);
        overlay.addView(Ui.caption(this, "Floating route status"));
        Ui.add(overlay, Ui.label(this, "A small tile over games and players that shows which speaker path is in use "
                + "(Primary, ULL1, ULL2 or Media), what kind of stream is playing and whether the EQ can reach it. "
                + "It keeps itself up to date; drag it to move. It shows route support, not whether EQ is on.",
                13, Ui.MUTED), 8);
        LinearLayout buttons = Ui.row(this);
        showOverlayButton = Ui.button(this, "Show overlay", Ui.BUTTON_TONAL);
        showOverlayButton.setOnClickListener(v -> requestRouteOverlay());
        buttons.addView(showOverlayButton, new LinearLayout.LayoutParams(0, -2, 1));
        Button hideOverlayButton = Ui.button(this, "Hide overlay", Ui.BUTTON_QUIET);
        hideOverlayButton.setOnClickListener(v -> {
            overlayPermissionPending = false;
            stopService(new Intent(this, RouteOverlayService.class));
        });
        LinearLayout.LayoutParams hideParams = new LinearLayout.LayoutParams(0, -2, 1);
        hideParams.setMarginStart(dp(8));
        buttons.addView(hideOverlayButton, hideParams);
        Ui.add(overlay, buttons, 12);
        Switch padToggle = Ui.toggle(this, "Controller in the EQ panel");
        padToggle.setChecked(getSharedPreferences(EqPrefs.FILE, 0).getBoolean(EqPrefs.OVERLAY_CONTROLLER, false));
        padToggle.setOnCheckedChangeListener((view, on) ->
                getSharedPreferences(EqPrefs.FILE, 0).edit().putBoolean(EqPrefs.OVERLAY_CONTROLLER, on).apply());
        Ui.add(overlay, padToggle, 12);
        Ui.add(overlay, Ui.label(this, "Off: the EQ panel is touch only and the game keeps the controller. On: the "
                + "D-pad moves between the chips and faders, A picks a fader up, B closes the panel. Some games "
                + "pause or stop their sound while the panel has the controller.", 12, Ui.MUTED), 4);
        Help.set(padToggle, "Controller in the EQ panel", "Lets the overlay EQ panel take the controller while it "
                + "is open. The game gets it back when the panel closes. Some games pause or stop their sound "
                + "without the controller; the EQ can only be read and written while the game plays.");
        Help.set(showOverlayButton, "Show overlay", "Puts a small tile over games and players that names the speaker "
                + "path in use and says whether Speaker EQ can reach it. The app allows itself to draw over other "
                + "apps and to show the tile's notification through root; if that fails, Android asks as usual. Drag the tile to move it; its corner button closes it.");
        Help.set(hideOverlayButton, "Hide overlay", "Removes the floating tile and stops its checks.");

        return scrolling(body, PAGE_EQUALIZER);
    }

    private View buildTweaks() {
        LinearLayout body = Ui.column(this);
        // The page's introduction sits in a card of its own, like everything under it.
        LinearLayout intro = Ui.card(this);
        body.addView(intro, new LinearLayout.LayoutParams(-1, -2));
        intro.addView(Ui.caption(this, "Tweaks"));
        Ui.add(intro, Ui.label(this, "Saved in the app's Magisk module. Everything on this page loads at the next "
                + "restart, except the Ayaneo Equalizer card, which works as soon as you apply.", 13, Ui.MUTED), 6);

        LinearLayout dynamics = Ui.card(this);
        Ui.add(body, dynamics, 12);
        dynamics.addView(Ui.caption(this, "Software expanders"));
        Ui.add(dynamics, Ui.label(this, "Stops quiet sounds being pushed down. Applies to every app on that speaker path.",
                13, Ui.MUTED), 6);
        expanderLlDescription = Ui.label(this, "Recommended · Native Android games, RetroArch.", 13, Ui.MUTED);
        expanderLlSwitch = option(dynamics, "Primary low latency", expanderLlDescription, 8);
        Ui.addDivider(dynamics, 10);
        expanderUllDescription = Ui.label(this, "Recommended · GameNative.", 13, Ui.MUTED);
        expanderUllSwitch = option(dynamics, "Ultra-low latency / MMAP", expanderUllDescription, 0);
        Ui.addDivider(dynamics, 10);
        expanderMediaDescription = Ui.label(this, "Google Music, Poweramp. Paths depend on app audio settings.", 13, Ui.MUTED);
        expanderMediaSwitch = option(dynamics, "Media / deep buffer / offload", expanderMediaDescription, 0);
        String expanderHelp = "The factory tuning runs an expander on the speakers: it makes quiet sounds quieter "
                + "still, so soft music and footsteps fade away. On switches that expander off for this path, for "
                + "every app that uses it. Needs Apply and a restart.";
        Help.set(expanderLlSwitch, "Primary low latency", expanderHelp + " This path carries native Android games "
                + "and RetroArch.");
        Help.set(expanderUllSwitch, "Ultra-low latency / MMAP", expanderHelp + " This path is used by apps that ask "
                + "for the fastest output, such as GameNative.");
        Help.set(expanderMediaSwitch, "Media paths", expanderHelp + " These paths carry music and video players.");

        LinearLayout factory = Ui.card(this);
        Ui.add(body, factory, 12);
        factory.addView(Ui.caption(this, "Factory DSP · Experimental"));
        ullBassDescription = Ui.label(this, ullBassSummary(""), 13, Ui.MUTED);
        ullBassBypassSwitch = option(factory, "Disable ULL bass cut", ullBassDescription, 8);
        mediaGainOption = Ui.column(this);
        Ui.addDivider(mediaGainOption, 10);
        mediaGainDescription = Ui.label(this, mediaGainSummary(false), 13, Ui.MUTED);
        mediaGainUnitySwitch = option(mediaGainOption, "Remove Media volume reduction", mediaGainDescription, 0);
        factory.addView(mediaGainOption, new LinearLayout.LayoutParams(-1, -2));
        factoryDspSelectionSummary = Ui.label(this, "", 12, Ui.ACCENT);
        LinearLayout.LayoutParams summaryParams = new LinearLayout.LayoutParams(-1, -2);
        summaryParams.topMargin = dp(8);
        summaryParams.setMarginStart(dp(8));
        factory.addView(factoryDspSelectionSummary, summaryParams);
        Help.set(ullBassBypassSwitch, "Disable ULL bass cut", ullBassHelp(""));
        Help.set(mediaGainUnitySwitch, "Remove Media volume reduction", mediaGainHelp(false));
        ullBassBypassSwitch.setOnCheckedChangeListener((button, checked) -> updateControls());
        mediaGainUnitySwitch.setOnCheckedChangeListener((button, checked) -> updateControls());

        LinearLayout exact = Ui.card(this);
        Ui.add(body, exact, 12);
        exact.addView(Ui.caption(this, "Exact volume · Experimental"));
        Ui.add(exact, Ui.label(this, "Sends Android's volume to the DSP as an exact gain instead of the nearest of its "
                + "16 volume steps.", 13, Ui.MUTED), 6);
        exactMusicSwitch = option(exact, "Exact volume for music playback",
                Ui.label(this, "Stock Music app and offload players. Same steps as Media.", 13, Ui.MUTED), 8);
        Ui.addDivider(exact, 10);
        exactUllSwitch = option(exact, "Exact volume for low latency games",
                Ui.label(this, "Experimental · ULL and MMAP, such as GameNative.", 13, Ui.MUTED), 0);
        exactVolumeNote = Ui.label(this, "", 12, Ui.ACCENT);
        LinearLayout.LayoutParams exactNoteParams = new LinearLayout.LayoutParams(-1, -2);
        exactNoteParams.topMargin = dp(8);
        exactNoteParams.setMarginStart(dp(8));
        exact.addView(exactVolumeNote, exactNoteParams);
        Help.set(exactMusicSwitch, "Exact volume for music playback", EXACT_MUSIC_HELP);
        Help.set(exactUllSwitch, "Exact volume for low latency games", EXACT_ULL_HELP);
        exactMusicSwitch.setOnCheckedChangeListener((button, checked) -> updateControls());
        exactUllSwitch.setOnCheckedChangeListener((button, checked) -> updateControls());

        // A trial, Pocket DMG 0708 only: the files the headphone EQ over USB needs.
        usbEqCard = Ui.card(this);
        Ui.add(body, usbEqCard, 12);
        usbEqCard.addView(Ui.caption(this, "USB headphones · Trial"));
        usbEqSwitch = option(usbEqCard, "Headphone EQ over USB",
                Ui.label(this, "Adds a ten-band EQ for USB headphones, set on the Equalizer page. The USB output "
                        + "then runs at 24 bit instead of 32.", 13, Ui.MUTED), 8);
        usbEqNote = Ui.label(this, "", 12, Ui.ACCENT);
        LinearLayout.LayoutParams usbEqNoteParams = new LinearLayout.LayoutParams(-1, -2);
        usbEqNoteParams.topMargin = dp(8);
        usbEqNoteParams.setMarginStart(dp(8));
        usbEqCard.addView(usbEqNote, usbEqNoteParams);
        Help.set(usbEqSwitch, "Headphone EQ over USB", "A trial on the Pocket DMG. On, the app loads its sound file "
                + "with one more filter stage on the USB output, and asks for 24 bit there, because the DSP passes "
                + "the stage over at 32 bit. Needs Apply selections and a restart, like the other sound file "
                + "options. Off and a restart puts both back. The speakers are not changed by it.");
        usbEqSwitch.setOnCheckedChangeListener((button, checked) -> updateControls());
        usbEqCard.setVisibility(View.GONE);

        // Which output games that ask for low latency (MMAP) land on: the ULL or the Primary path.
        gamePathCard = Ui.card(this);
        Ui.add(body, gamePathCard, 12);
        gamePathCard.addView(Ui.caption(this, "Game audio path · Experimental"));
        gamePathDescription = Ui.label(this, "", 13, Ui.MUTED);
        Ui.add(gamePathCard, gamePathDescription, 8);
        gamePathControl = new Segmented(this, "Ultra low latency", "Low latency (Primary)");
        gamePathControl.setContentDescription("Game audio path");
        Ui.add(gamePathCard, gamePathControl, 0);
        gamePathNote = Ui.label(this, "", 12, Ui.ACCENT);
        LinearLayout.LayoutParams gamePathNoteParams = new LinearLayout.LayoutParams(-1, -2);
        gamePathNoteParams.topMargin = dp(8);
        gamePathNoteParams.setMarginStart(dp(8));
        gamePathCard.addView(gamePathNote, gamePathNoteParams);
        Help.set(gamePathControl, "Game audio path", GAME_PATH_HELP);
        gamePathControl.setListener(position -> updateControls());
        gamePathCard.setVisibility(View.GONE);

        // Themed volume bar: its own switch, in effect at once, no Apply and no restart.
        volumeBarCard = Ui.card(this);
        Ui.add(body, volumeBarCard, 12);
        volumeBarCard.addView(Ui.caption(this, "Volume bar · Experimental"));
        volumeBarSwitch = option(volumeBarCard, "Themed volume bar",
                Ui.label(this, "Optional · Shows the volume in the app's theme instead of Android's panel.", 13,
                        Ui.MUTED), 8);
        volumeBarPositionLabel = Ui.label(this, "Position", 13, Ui.MUTED);
        Ui.add(volumeBarCard, volumeBarPositionLabel, 10);
        volumeBarPosition = new Segmented(this, VolumeBar.POSITION_LABELS);
        volumeBarPosition.setContentDescription("Volume bar position");
        Ui.add(volumeBarCard, volumeBarPosition, 4);
        String savedPosition = VolumeBar.validPosition(getSharedPreferences(VolumeBar.PREFS, MODE_PRIVATE)
                .getString(VolumeBar.POSITION, null));
        for (int index = 0; index < VolumeBar.POSITIONS.length; index++) {
            if (VolumeBar.POSITIONS[index].equals(savedPosition)) volumeBarPosition.setSelection(index);
        }
        // The service reads the place at each showing: in effect at the next key press.
        volumeBarPosition.setListener(position -> getSharedPreferences(VolumeBar.PREFS, MODE_PRIVATE).edit()
                .putString(VolumeBar.POSITION, VolumeBar.POSITIONS[position]).apply());
        Help.set(volumeBarPosition, "Volume bar position", "Where the bar appears. Top and Bottom show it lying "
                + "flat, Left and Right upright and just as slim on that edge. In effect at the next volume key press.");
        volumeBarNote = Ui.label(this, "", 12, Ui.ACCENT);
        LinearLayout.LayoutParams volumeBarNoteParams = new LinearLayout.LayoutParams(-1, -2);
        volumeBarNoteParams.topMargin = dp(8);
        volumeBarNoteParams.setMarginStart(dp(8));
        volumeBarCard.addView(volumeBarNote, volumeBarNoteParams);
        volumeBarNote.setVisibility(View.GONE);
        Help.set(volumeBarSwitch, "Themed volume bar", VOLUME_BAR_HELP);
        volumeBarSwitch.setOnCheckedChangeListener((button, checked) -> {
            if (!volumeBarSetting) volumeBar(checked ? "on" : "off");
        });
        volumeBarCard.setVisibility(View.GONE);

        // Visualiser: a trial. Only its presets folder is set here; it opens from the Speaker EQ panel.
        visualiserCard = Ui.card(this);
        Ui.add(body, visualiserCard, 12);
        visualiserCard.addView(Ui.caption(this, "Visualiser · Experimental"));
        visualiserFolderLabel = Ui.label(this, "", 13, Ui.MUTED);
        Ui.add(visualiserCard, visualiserFolderLabel, 8);
        Button visualiserFolderButton = Ui.button(this, "Visualiser presets folder", Ui.BUTTON_TONAL);
        visualiserFolderButton.setOnClickListener(v -> chooseVisualiserFolder());
        Ui.add(visualiserCard, visualiserFolderButton, 10);
        Help.set(visualiserFolderButton, "Visualiser presets folder", "The folder with your MilkDrop presets "
                + "(.milk files), and their picture files if they have any. The app can read this folder and "
                + "nothing else, and deletes a preset from it only when you ask for that in the visualiser's "
                + "\"Crashed\" list. Choosing a folder keeps your favourites and hidden presets. The visualiser "
                + "opens from the Speaker EQ panel over a game.");
        // The user's own buttons that open it from anywhere, seen by the volume bar's service.
        visualiserShortcutLabel = Ui.label(this, "", 13, Ui.MUTED);
        Ui.add(visualiserCard, visualiserShortcutLabel, 12);
        Button visualiserShortcutButton = Ui.button(this, "Visualiser button combination", Ui.BUTTON_TONAL);
        visualiserShortcutButton.setOnClickListener(v -> askVisualiserShortcut());
        Ui.add(visualiserCard, visualiserShortcutButton, 10);
        Help.set(visualiserShortcutButton, "Visualiser button combination", "One controller button, or two held "
                + "together, that open the visualiser from anywhere. It works only while Themed volume bar is on, "
                + "because that is what sees the buttons. Every button still reaches the game as before, so pick "
                + "two that a game does not use together.");
        // The three lists as a file: a backup, or for another device.
        LinearLayout visualiserLists = Ui.row(this);
        Button visualiserExport = Ui.button(this, "Export lists", Ui.BUTTON_TONAL);
        visualiserExport.setOnClickListener(v -> exportVisualiserLists());
        Button visualiserImport = Ui.button(this, "Import lists", Ui.BUTTON_TONAL);
        visualiserImport.setOnClickListener(v -> importVisualiserLists());
        visualiserLists.addView(visualiserExport, new LinearLayout.LayoutParams(0, -2, 1));
        LinearLayout.LayoutParams importParams = new LinearLayout.LayoutParams(0, -2, 1);
        importParams.leftMargin = dp(8);
        visualiserLists.addView(visualiserImport, importParams);
        Ui.add(visualiserCard, visualiserLists, 10);
        Help.set(visualiserExport, "Export lists", "Saves your favourites, hidden and crashed presets as one "
                + "small text file, where you choose.");
        Help.set(visualiserImport, "Import lists", "Adds the presets of a saved lists file to your favourites, "
                + "hidden and crashed presets. Nothing is taken away.");
        // Its other settings are inside the visualiser: Start there.
        Ui.add(visualiserCard, Ui.label(this, "Its settings are inside the visualiser: press Start there.", 12, Ui.MUTED), 10);
        showVisualiserShortcut();
        showVisualiserFolder();
        visualiserCard.setVisibility(View.GONE);

        LinearLayout volume = Ui.card(this);
        Ui.add(body, volume, 12);
        volume.addView(Ui.caption(this, "Volume"));
        volumeOptionDescription = Ui.label(this, "Recommended · Smoother volume steps at low levels.", 13, Ui.MUTED);
        volumeSwitch = option(volume, "Fixed volume curve", volumeOptionDescription, 8);
        volumeModeControl = new Segmented(this, "Recommended", "Custom");
        volumeModeControl.setContentDescription("Volume curve mode");
        Ui.add(volume, volumeModeControl, 12);
        curvePreview = new VolumeCurveView(this);
        LinearLayout.LayoutParams previewParams = new LinearLayout.LayoutParams(-1, dp(58));
        previewParams.topMargin = dp(14);
        previewParams.setMarginStart(dp(4));
        previewParams.setMarginEnd(dp(4));
        volume.addView(curvePreview, previewParams);
        customCurveSummary = Ui.label(this, "", 12, Ui.MUTED);
        LinearLayout.LayoutParams curveSummaryParams = new LinearLayout.LayoutParams(-1, -2);
        curveSummaryParams.topMargin = dp(6);
        curveSummaryParams.setMarginStart(dp(4));
        volume.addView(customCurveSummary, curveSummaryParams);
        editCurveButton = Ui.button(this, "Edit custom curve", Ui.BUTTON_TONAL);
        editCurveButton.setOnClickListener(v -> editCustomCurve());
        Ui.add(volume, editCurveButton, 12);
        volumeModeControl.setListener(position -> {
            volumeMode = position == 1 ? "custom" : "recommended";
            updateControls();
        });
        Help.set(volumeSwitch, "Fixed volume curve", "Replaces the loudness of the fifteen speaker volume steps "
                + "for music and games with a curve that rises evenly, so quiet levels are easier to set. "
                + "Needs Apply and a restart.");
        Help.set(volumeModeControl, "Volume curve mode", "Recommended is the curve tested for this device. "
                + "Custom uses the levels you set with Edit custom curve.");
        Help.set(editCurveButton, "Edit custom curve", "Opens fifteen sliders, one per volume step, and your saved "
                + "curves. Android has one speaker curve for all apps and reads it at startup, so a curve cannot "
                + "belong to one audio path.");

        LinearLayout output = Ui.card(this);
        outputCard = output;
        Ui.add(body, output, 12);
        output.addView(Ui.caption(this, "Output"));
        precisionSwitch = option(output, "24-bit output",
                Ui.label(this, "Experimental · Use 24-bit audio on the primary output.", 13, Ui.MUTED), 8);
        Ui.addDivider(output, 10);
        gateSwitch = option(output, "Disable speaker idle detector",
                Ui.label(this, "Turns off the detector that mutes the speakers when it decides audio is idle.", 13, Ui.MUTED), 0);
        Help.set(precisionSwitch, "24-bit output", "Runs the primary speaker output with 24-bit samples instead of "
                + "16. Volume and gain stay as they are. Experimental: it is known to switch on, not known to "
                + "change what you hear. Needs Apply and a restart; Diagnostics can verify it during playback.");
        Help.set(gateSwitch, "Disable speaker idle detector", "Switches off the idle detection in the speaker's "
                + "mixer routes, which mutes the output when it decides nothing is playing. The amplifier's own "
                + "noise gate is a separate thing and stays. Needs Apply and a restart.");

        LinearLayout aya = Ui.card(this);
        Ui.add(body, aya, 12);
        aya.addView(Ui.caption(this, "Ayaneo Equalizer"));
        eqModeControl = new Segmented(this, "Disable AYA EQ", "Use AYA Settings");
        eqModeControl.setSelection(1);
        eqModeControl.setContentDescription("AYA equalizer mode");
        Ui.add(aya, eqModeControl, 10);
        eqModeDescription = Ui.label(this, "Fix startup behavior and let AYA Settings control EQ.", 13, Ui.MUTED);
        LinearLayout.LayoutParams modeParams = new LinearLayout.LayoutParams(-1, -2);
        modeParams.topMargin = dp(8);
        modeParams.setMarginStart(dp(4));
        aya.addView(eqModeDescription, modeParams);
        eqModeControl.setListener(position -> eqModeDescription.setText(eqModeText(position)));
        Ui.addDivider(aya, 10);
        eqPeriodicSwitch = option(aya, "Check EQ periodically",
                Ui.label(this, "Optional · Recheck your choice every 15 seconds.", 13, Ui.MUTED), 0);
        Help.set(eqModeControl, "Ayaneo Equalizer", eqModeHelp());
        Help.set(eqPeriodicSwitch, "Check EQ periodically", "Looks every 15 seconds whether the Ayaneo Equalizer "
                + "still matches your choice and corrects it. Only needed if something keeps changing it.");

        LinearLayout recovery = Ui.card(this);
        Ui.add(body, recovery, 12);
        recovery.addView(Ui.caption(this, "Recovery"));
        Ui.add(recovery, Ui.label(this, "Puts back the original configuration this app saved before its first change, "
                + "and switches Speaker EQ off. A restart may be needed.", 13, Ui.MUTED), 6);
        restoreButton = Ui.button(this, "Restore original settings", Ui.BUTTON_DANGER);
        restoreButton.setOnClickListener(v -> confirmRestore());
        Ui.add(recovery, restoreButton, 12);
        Help.set(restoreButton, "Restore original settings", "Switches the app's Magisk module off, puts back the "
                + "Ayaneo Equalizer values saved before the first change and turns Speaker EQ off. After a restart "
                + "the audio is as the firmware shipped it.");
        removeAllButton = Ui.button(this, "Remove everything", Ui.BUTTON_DANGER);
        removeAllButton.setOnClickListener(v -> confirmRemoveAll());
        Ui.add(recovery, removeAllButton, 10);
        Help.set(removeAllButton, "Remove everything", "Restore keeps the app's own files so you "
                + "can apply again later: your saved choices, the backup of the original values, the Speaker EQ "
                + "helper with its journal, and the switched-off Magisk module. Uninstalling the app does not remove "
                + "them either: they are in root folders Android does not link to the app, so a new install finds "
                + "your curve and EQ again. This button restores first, then removes all of them and offers to "
                + "uninstall the app; if you keep it, it clears its own data (presets, volume curves, choices). Only "
                + "this app's folders are touched. Restart Android afterwards.");

        // The Apply action stays in reach however far the options are scrolled.
        LinearLayout holder = Ui.column(this);
        holder.addView(scrolling(body, PAGE_TWEAKS), new LinearLayout.LayoutParams(-1, 0, 1));
        // The options stop above the bar with the gap that separates the cards, and never slide under it.
        body.setPadding(dp(16), railLayout ? 0 : dp(16), dp(16), 0);
        FrameLayout dock = new FrameLayout(this);
        dock.setPadding(dp(16), dp(12), dp(16), railLayout ? 0 : dp(12));
        LinearLayout actions = Ui.row(this);
        // The same box as the cards, shadow included, so its edges line up with theirs.
        actions.setBackground(new Ui.PixelBox(this, Ui.SURFACE, Ui.STROKE, 2, 4, false));
        actions.setPadding(dp(16), dp(10), dp(14), dp(14));
        applyNote = Ui.label(this, "Apply saves your choices. A restart loads them.", 12, Ui.MUTED);
        actions.addView(applyNote, new LinearLayout.LayoutParams(0, -2, 1));
        applyButton = Ui.button(this, "Apply selections", Ui.BUTTON_PRIMARY);
        applyButton.setOnClickListener(v -> perform("apply"));
        Help.set(applyButton, "Apply selections", "Saves every choice on this page in the app's Magisk module. "
                + "The Ayaneo Equalizer choice works at once; everything else is loaded when Android next starts, "
                + "and the app then offers to restart.");
        LinearLayout.LayoutParams applyParams = new LinearLayout.LayoutParams(-2, -2);
        applyParams.setMarginStart(dp(12));
        actions.addView(applyButton, applyParams);
        // As wide as the cards above it, which sit inside the page's own side padding.
        dock.addView(actions, new FrameLayout.LayoutParams(contentWidth - dp(32), -2, Gravity.CENTER_HORIZONTAL));
        holder.addView(dock, new LinearLayout.LayoutParams(-1, -2));
        return holder;
    }

    private View buildDiagnostics() {
        LinearLayout body = Ui.column(this);
        LinearLayout route = Ui.card(this);
        body.addView(route, new LinearLayout.LayoutParams(-1, -2));
        route.addView(Ui.caption(this, "Playback checks"));
        Ui.add(route, Ui.label(this, "Route shows which speaker path a game or music is taking, its format and "
                + "whether Speaker EQ reaches it: start the sound first. Verify tweaks needs nothing playing: it plays "
                + "the app's own sample, muted, on each speaker path and reads the DSP while it does.", 13, Ui.MUTED), 6);
        LinearLayout checkButtons = Ui.row(this);
        // The app's own blips would be found as playback, so these two buttons stay silent.
        routeButton = Ui.sound(Ui.button(this, "Check route", Ui.BUTTON_TONAL), Sfx.NONE);
        routeButton.setOnClickListener(v -> checkRoute());
        checkButtons.addView(routeButton, new LinearLayout.LayoutParams(0, -2, 1));
        verifyButton = Ui.sound(Ui.button(this, "Verify tweaks", Ui.BUTTON_TONAL), Sfx.NONE);
        verifyButton.setOnClickListener(v -> confirmVerify());
        LinearLayout.LayoutParams verifyParams = new LinearLayout.LayoutParams(0, -2, 1);
        verifyParams.setMarginStart(dp(8));
        checkButtons.addView(verifyButton, verifyParams);
        Ui.add(route, checkButtons, 12);
        Help.set(routeButton, "Check route", "Looks once at the sound that is playing right now and names the speaker "
                + "path it uses (Primary, ULL or Media), the stream's format and whether Speaker EQ can reach it. "
                + "Use it to learn which path a game uses. It reads only, and waits a few seconds for the app's "
                + "own sounds to end so it does not find those.");
        Help.set(verifyButton, "Verify tweaks", verifyHelp(""));
        Ui.addDivider(route, 12);
        route.addView(Ui.caption(this, "Route"));
        routeTitle = Ui.title(this, "Not checked", 17);
        Ui.add(route, routeTitle, 6);
        routeDetail = Ui.label(this, "", 13, Ui.MUTED);
        routeDetail.setVisibility(View.GONE);
        Ui.add(route, routeDetail, 4);
        LinearLayout.LayoutParams tweaksCaption = new LinearLayout.LayoutParams(-1, -2);
        tweaksCaption.topMargin = dp(12);
        route.addView(Ui.caption(this, "Tweaks"), tweaksCaption);
        verifyDetail = Ui.label(this, "Not verified in this session.", 13, Ui.MUTED);
        Ui.add(route, verifyDetail, 6);

        LinearLayout system = Ui.card(this);
        Ui.add(body, system, 12);
        system.addView(Ui.caption(this, "System"));
        facts = Ui.column(this);
        Ui.add(system, facts, 4);

        LinearLayout reports = Ui.card(this);
        Ui.add(body, reports, 12);
        reports.addView(Ui.caption(this, "Reports"));
        Ui.add(reports, Ui.label(this, "Everything the root backend reported in this session.", 13, Ui.MUTED), 6);
        LinearLayout logButtons = Ui.row(this);
        diagnosticsButton = Ui.button(this, "Show log", Ui.BUTTON_TONAL);
        diagnosticsButton.setOnClickListener(v -> {
            diagnosticsVisible = !diagnosticsVisible;
            diagnosticText.setVisibility(diagnosticsVisible ? View.VISIBLE : View.GONE);
            diagnosticsButton.setText(diagnosticsVisible ? "Hide log" : "Show log");
        });
        Help.set(diagnosticsButton, "Show log", "Shows everything the root backend reported since the app was opened, "
                + "word for word.");
        logButtons.addView(diagnosticsButton, new LinearLayout.LayoutParams(0, -2, 1));
        copyButton = Ui.button(this, "Copy", Ui.BUTTON_TONAL);
        copyButton.setOnClickListener(v -> copyReport());
        Help.set(copyButton, "Copy", "Copies this session's log to the clipboard.");
        LinearLayout.LayoutParams copyParams = new LinearLayout.LayoutParams(0, -2, 1);
        copyParams.setMarginStart(dp(8));
        logButtons.addView(copyButton, copyParams);
        exportButton = Ui.button(this, "Save…", Ui.BUTTON_TONAL);
        exportButton.setContentDescription("Save diagnostic report");
        exportButton.setOnClickListener(v -> exportReport());
        Help.set(exportButton, "Save log", "Saves this session's log as a text file where you choose.");
        LinearLayout.LayoutParams exportParams = new LinearLayout.LayoutParams(0, -2, 1);
        exportParams.setMarginStart(dp(8));
        logButtons.addView(exportButton, exportParams);
        Ui.add(reports, logButtons, 12);
        diagnosticText = Ui.mono(this, "", 11, Ui.MUTED);
        diagnosticText.setTextIsSelectable(true);
        diagnosticText.setPadding(dp(12), dp(10), dp(12), dp(10));
        diagnosticText.setBackground(Ui.box(this, Ui.WELL, Ui.STROKE));
        diagnosticText.setVisibility(View.GONE);
        Ui.add(reports, diagnosticText, 10);
        Ui.addDivider(reports, 12);
        Ui.add(reports, Ui.label(this, "For firmware that is not supported yet, or to report a problem: collects the "
                + "audio configuration, the audio libraries Speaker EQ depends on, the GameWindow APK, the state of "
                + "this app and this session's log into a ZIP you can share for review.", 13, Ui.MUTED), 0);
        compatibilityButton = Ui.button(this, "Export compatibility report", Ui.BUTTON_TONAL);
        compatibilityButton.setOnClickListener(v -> collectCompatibilityReport());
        Ui.add(reports, compatibilityButton, 12);
        Help.set(compatibilityButton, "Export compatibility report", "Collects what is needed to add support for a "
                + "firmware or to look into a problem: the audio configuration files, the four audio libraries "
                + "Speaker EQ depends on, the GameWindow APK, the audio service's own state, this app's settings, "
                + "your saved presets and this session's log. It changes nothing, holds no recorded sound or "
                + "account data, and is only saved where you choose.");
        TextView about = Ui.label(this, APP_NAME + " " + versionName
                + " · for Pocket DMG, Pocket EVO and Pocket S mini with Magisk root.", 12, Ui.FAINT);
        LinearLayout.LayoutParams aboutParams = new LinearLayout.LayoutParams(-1, -2);
        aboutParams.topMargin = dp(18);
        aboutParams.setMarginStart(dp(4));
        body.addView(about, aboutParams);
        return scrolling(body, PAGE_DIAGNOSTICS);
    }

    // ------------------------------------------------------------ settings

    /** A switch on the Settings page that takes effect at once. */
    private Switch setting(LinearLayout parent, String label, String description, boolean value, int topDp,
                           java.util.function.Consumer<Boolean> changed) {
        Switch toggle = option(parent, label, Ui.label(this, description, 13, Ui.MUTED), topDp);
        toggle.setChecked(value);
        toggle.setOnCheckedChangeListener((button, checked) -> {
            changed.accept(checked);
            Options.save(this);
        });
        return toggle;
    }

    private void control(LinearLayout parent, String key, String meaning) {
        LinearLayout line = new LinearLayout(this);
        TextView name = Ui.label(this, key, 13, Ui.ACCENT);
        name.setTypeface(Ui.font(this, true));
        line.addView(name, new LinearLayout.LayoutParams(dp(74), -2));
        line.addView(Ui.label(this, meaning, 13, Ui.TEXT), new LinearLayout.LayoutParams(0, -2, 1));
        Ui.add(parent, line, 8);
    }

    private View buildSettings() {
        LinearLayout body = Ui.column(this);
        LinearLayout look = Ui.card(this);
        body.addView(look, new LinearLayout.LayoutParams(-1, -2));
        look.addView(Ui.caption(this, "Theme"));
        themeButton = Ui.button(this, Ui.palette().name, Ui.BUTTON_TONAL);
        // A sample of the theme's colour next to its name.
        GradientDrawable sample = new GradientDrawable();
        sample.setColor(Ui.ACCENT);
        sample.setStroke(dp(2), Ui.BACKGROUND);
        sample.setSize(dp(16), dp(16));
        themeButton.setCompoundDrawablesRelativeWithIntrinsicBounds(sample, null, null, null);
        themeButton.setCompoundDrawablePadding(dp(10));
        themeButton.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        themeButton.setContentDescription("Theme: " + Ui.palette().name + ". Choose another");
        themeButton.setOnClickListener(v -> chooseTheme());
        Ui.add(look, themeButton, 8);
        Help.set(themeButton, "Theme", "Chooses the colours of the whole app. It changes the look only: no audio "
                + "setting is touched and the device is not checked again.");
        // Text colour, below Themes (owner, 2026-12-11): white text reads badly on some themes.
        Ui.add(look, Ui.label(this, "Text colour", 13, Ui.TEXT), 14);
        RadioGroup textModes = Ui.segments(this);
        RadioButton[] textChoices = new RadioButton[Palette.TEXT_MODES.length];
        for (int index = 0; index < textChoices.length; index++) {
            textChoices[index] = Ui.segment(this, Palette.TEXT_MODE_NAMES[index]);
            Ui.addSegment(textModes, textChoices[index]);
            if (Palette.TEXT_MODES[index].equals(Ui.textMode())) textModes.check(textChoices[index].getId());
        }
        textModes.setOnCheckedChangeListener((group, checked) -> {
            for (int index = 0; index < textChoices.length; index++) {
                if (textChoices[index].getId() != checked || Palette.TEXT_MODES[index].equals(Ui.textMode())) continue;
                if (busy) {
                    // The rebuilt screen would lose the running step's result: back to the saved choice.
                    for (int saved = 0; saved < textChoices.length; saved++) {
                        if (Palette.TEXT_MODES[saved].equals(Ui.textMode())) group.check(textChoices[saved].getId());
                    }
                    notice("A step is still running. Choose again when it has finished.");
                    return;
                }
                Sfx.play(Sfx.APPLY);
                Ui.saveTextMode(this, Palette.TEXT_MODES[index]);
                showThemeRow = true;
                showTextRow = true;
                keepStatus = !busy && !routeChecking;
                recreate();
            }
        });
        Ui.add(look, textModes, 6);
        Help.set(textModes, "Text colour", "Tinted, the default, draws the text toward the theme's colour, softer "
                + "than white. White is the text of earlier versions. High contrast uses pure white text and lighter "
                + "secondary text. Every choice stays readable on every theme.");
        if (showThemeRow) {
            // After a change of theme, come back to the button with a gamepad.
            showThemeRow = false;
            View back = themeButton;
            if (showTextRow) {
                for (RadioButton choice : textChoices) if (choice.isChecked()) back = choice;
            }
            showTextRow = false;
            // onCreate gives it the focus before the first draw, so the rail's first entry never
            // takes it (the focus jumped to the rail and back); this is the fallback.
            rebuildFocus = back;
            final View target = back;
            target.post(() -> { if (!target.isInTouchMode() && !target.isFocused()) target.requestFocus(); });
        }

        LinearLayout pad = Ui.card(this);
        Ui.add(body, pad, 12);
        pad.addView(Ui.caption(this, "Controller"));
        Switch sounds = setting(pad, "Navigation sounds", "Blips for moving, sliders, apply and cancel. "
                + "They follow the media volume.", Options.sounds, 8, value -> {
                    Options.sounds = value;
                    if (value) Sfx.start(this); else Sfx.stop();
                });
        Help.set(sounds, "Navigation sounds", "Plays a short sound when you move with the D-pad, change a slider, "
                + "apply or cancel, at the media volume. While they are on, the app keeps the speaker's Primary "
                + "path open with silence for as long as it is on screen, so its sounds do not make that path start "
                + "and stop, which the Speaker EQ cannot work through. The floating tile shows that path while "
                + "this app is open. The route check lets it close first, and so does a Media sample.");
        Ui.addDivider(pad, 10);
        Switch hints = setting(pad, "Explain with Y", "Y, or a long press on the screen, opens a short explanation of a control.",
                Options.hints, 0, value -> Options.hints = value);
        Help.set(hints, "Explain with Y", "With this on, pressing Y on a control, or holding a finger on it, opens a window "
                + "like this one that says what the control does and when it takes effect. Off makes both do nothing.");
        Ui.addDivider(pad, 10);
        Switch free = setting(pad, "Free navigation", "Off: the D-pad stays inside the page, A opens a page and B "
                + "goes back to the menu. On: left and right also cross between the menu and the page.",
                Options.freeNavigation, 0, value -> Options.freeNavigation = value);
        Help.set(free, "Free navigation", "Off keeps the menu and the page apart: the D-pad never leaves the area "
                + "you are in, A on the menu opens a page at its top and B returns to the menu. On also lets left "
                + "and right move between the two. B and the shoulder buttons work the same either way.");

        LinearLayout controls = Ui.card(this);
        Ui.add(body, controls, 12);
        controls.addView(Ui.caption(this, "Controls"));
        control(controls, "D-PAD", "Move between controls. Left and right stay in their row.");
        control(controls, "A", "Open a page from the menu, press a button, flip a switch, pick up or put down a slider.");
        control(controls, "B", "Back to the menu, put down a slider, close a window. From the menu: leave the app, after asking.");
        control(controls, "Y", "Explain the control in focus.");
        control(controls, "L1 · R1", "Previous and next page, from anywhere.");
        control(controls, "SLIDERS", "A picks one up, then left and right change it. EQ faders use up and down.");
        Ui.add(controls, Ui.label(this, "The same in both controller modes, AYANEO and Xbox.", 12, Ui.FAINT), 10);
        // The card is a stop for the D-pad, so focus never stays behind on a switch that has scrolled out of view.
        StateListDrawable controlsFrame = new StateListDrawable();
        controlsFrame.addState(new int[]{android.R.attr.state_focused}, new Ui.PixelBox(this, Ui.SURFACE, Ui.ACCENT, 2, 4, false));
        controlsFrame.addState(new int[]{}, new Ui.PixelBox(this, Ui.SURFACE, Ui.STROKE, 2, 4, false));
        int left = controls.getPaddingLeft(), top = controls.getPaddingTop();
        int right = controls.getPaddingRight(), bottom = controls.getPaddingBottom();
        controls.setBackground(controlsFrame);
        controls.setPadding(left, top, right, bottom);
        controls.setFocusable(true);
        controls.setContentDescription("Controls: D-pad moves, A selects, B goes back, Y explains, L1 and R1 change page");
        Help.set(controls, "Controls", "What each button does in this app. Sliders are picked up with A first, so the "
                + "D-pad can pass over them without changing anything.");

        LinearLayout share = Ui.card(this);
        Ui.add(body, share, 12);
        share.addView(Ui.caption(this, "Share presets and settings"));
        Ui.add(share, Ui.label(this, "Your own EQ presets, volume curves and the app's settings as a small text "
                + "file, to keep or to give to someone else. Export asks which ones. Importing adds to your lists "
                + "and replaces nothing; settings in a file are used only if you say so.",
                13, Ui.MUTED), 6);
        LinearLayout shareButtons = Ui.row(this);
        Button exportPresets = Ui.button(this, "Export…", Ui.BUTTON_TONAL);
        exportPresets.setContentDescription("Export presets, volume curves and app settings you choose");
        exportPresets.setOnClickListener(v -> exportPresets());
        shareButtons.addView(exportPresets, new LinearLayout.LayoutParams(0, -2, 1));
        Button importPresets = Ui.button(this, "Import…", Ui.BUTTON_TONAL);
        importPresets.setContentDescription("Import presets, volume curves and app settings from a file");
        importPresets.setOnClickListener(v -> importPresets());
        LinearLayout.LayoutParams importParams = new LinearLayout.LayoutParams(0, -2, 1);
        importParams.setMarginStart(dp(8));
        shareButtons.addView(importPresets, importParams);
        Ui.add(share, shareButtons, 12);
        Help.set(exportPresets, "Export presets", "Shows your named EQ presets and volume curves, lets you pick "
                + "one or several, and writes those to a text file where you choose. The built-in presets are not "
                + "included; every copy of the app has them. \"App settings\" adds how the app looks and behaves: "
                + "theme, text colour, the Settings page's switches, Delay EQ writes, the bars' level and "
                + "Bars follow volume, and the update check. \"Tweaks choices\" adds what is set on the Tweaks page; "
                + "that part loads only on the same device and firmware.");
        Help.set(importPresets, "Import presets", "Reads a file made with Export and adds its EQ presets and volume "
                + "curves to yours. A setting you already have is skipped, and a name that is taken gets a number. "
                + "Importing changes no sound: a preset only takes effect when you choose it.");

        buildUpdates(body);

        // A thank-you card. The scene plays by itself; a press asks first and opens nothing on its own.
        KofiView kofi = new KofiView(this);
        kofi.setContentDescription("Ko-fi coffee shop. Asks whether to open the developer's Ko-fi page");
        kofi.setOnClickListener(v -> askKofi());
        Ui.add(body, kofi, 12);
        Help.set(kofi, "Ko-fi", "A way to say thanks to the developer with a coffee. A press asks first; "
                + "only Caffeine unlocked opens the Ko-fi page, in your browser. The app itself sends nothing for it.");

        TextView about = Ui.label(this, APP_NAME + (versionName.isEmpty() ? "" : " " + versionName), 12, Ui.FAINT);
        LinearLayout.LayoutParams aboutParams = new LinearLayout.LayoutParams(-1, -2);
        aboutParams.topMargin = dp(18);
        aboutParams.setMarginStart(dp(4));
        body.addView(about, aboutParams);
        return scrolling(body, PAGE_SETTINGS);
    }

    static final String EXACT_MUSIC_HELP = "Direct PCM and compressed offload, the outputs of the stock Music app "
            + "and of offload players, set their volume by picking one of 16 DSP volume steps, rounding up. So "
            + "low and middle volume steps play louder there than in other apps. On sends Android's exact volume "
            + "to the DSP instead, so music follows the same volume steps as Media and normal games. Primary, "
            + "deep buffer and low latency are not changed. Experimental. Needs Apply and a restart, also to "
            + "switch it off again.";
    static final String EXACT_ULL_HELP = "Ultra-low-latency and MMAP output, used by apps that ask for the "
            + "fastest path such as GameNative, uses the same 16 DSP volume steps. On sends Android's exact volume "
            + "instead. Those games can then be quieter at low and middle volume steps; the top step stays the "
            + "same. On the Pocket DMG, EVO, S mini and ACE it also loads a speaker calibration that keeps a "
            + "game coming back from the background from popping. "
            + "Experimental. Needs Apply and a restart, also to switch it off again.";

    static final String GAME_PATH_HELP = "Games that ask for the fastest output, such as GameNative, use the "
            + "low latency (MMAP) output. The Pocket DMG 0708 and EVO firmware connect it to the speaker, so those "
            + "games play on the Ultra low latency (ULL) path; the DMG 0303 and S mini firmware do not, so they "
            + "play on the Primary path. This choice changes only that connection, in the audio policy file: "
            + "levels, the 24-bit option and every other app are kept. The firmware's own choice is selected by "
            + "default. Experimental. Needs Apply and a restart, also to change it back.";

    /** "ull" or "primary": what the device ships, from the backend, or null before a check. */
    static final String VOLUME_BAR_HELP = "Replaces Android's volume panel with a bar in the app's theme: one block "
            + "for each step, with the current step's number in its block. For this the app runs a small Android "
            + "accessibility service. Android hands that service every key press; it acts on volume up and "
            + "volume down only, passes every other key on unchanged and stores nothing. It reads no screen "
            + "content. AYA GameWindow's own service stays as it is. With the screen off, during calls and when "
            + "the switch is off, the keys work the stock way. A tap on the EQ block at the end of the bar, "
            + "or both volume keys pressed together, opens the Speaker EQ panel over what is on screen. There, a tap on i beside On shows what is playing. "
            + "On the Pocket DMG the dial is GameWindow's and not a volume key: the bar shows whenever the volume "
            + "changes, always on the right over GameWindow's own indicator, and the EQ block is the way to the panel. "
            + "Works at once, without Apply or a restart. "
            + "Restore and Remove everything switch it off. Before installing an update from a file, switch "
            + "the bar off.";

    /** Only the devices whose volume panel and key handling were read: VolumeBar.offeredOn. */
    static boolean volumeBarOffered(Map<String, String> status) {
        return "1".equals(status.get("supported")) && "1".equals(status.get("root"))
                && VolumeBar.offeredOn(status.get("device_profile"));
    }

    /**
     * Not while the volume bar is being switched: a switch-on still running would put the bar
     * back after Restore or Remove everything had taken it out.
     */
    private void updateRecoveryButtons() {
        restoreButton.setEnabled(!busy && !volumeBarBusy && "1".equals(status.get("root"))
                && "1".equals(status.get("can_restore")));
        removeAllButton.setEnabled(!busy && !volumeBarBusy && "1".equals(status.get("root")));
    }

    /** The device alone, root or not: what the service itself goes by. */
    static boolean volumeBarDevice(Map<String, String> status) {
        return "1".equals(status.get("supported")) && VolumeBar.offeredOn(status.get("device_profile"));
    }

    /** Shown where it is offered, and anywhere the service is still switched on, so it can go off. */
    static boolean volumeBarShown(boolean offered, boolean listed) {
        return offered || listed;
    }

    /**
     * Reads or changes the switch. On: the component is enabled, then root adds it to Android's list.
     * Off: the component is disabled first, which needs no root and stops the service on any device
     * and firmware; root then takes the entry out of the list. The switch shows what Android has.
     */
    /** The theme last named to the backend for the wheel strip, in this run of the app. */
    private static String wheelStripThemeSent;

    /**
     * Pocket DMG: GameWindow's wheel strip and picker follow the app's theme. Named once per theme
     * and run of the app, in the background; nothing is shown, whatever the answer.
     */
    private void wheelStripTheme() {
        final String theme = Ui.palette().id;
        if (theme.equals(wheelStripThemeSent)) return;
        wheelStripThemeSent = theme;
        new Thread(() -> {
            try { root.wheelStripTheme(theme); } catch (RuntimeException ignored) { }
        }, "wheel-strip-theme").start();
    }

    private void volumeBar(String action) {
        volumeBarBusy = true;
        volumeBarSwitch.setEnabled(false);
        updateRecoveryButtons();
        final boolean automatic = volumeBarAutomatic;
        volumeBarAutomatic = false;
        final android.content.SharedPreferences prefs = getSharedPreferences(VolumeBar.PREFS, MODE_PRIVATE);
        VolumeBarService.restoreComponent(this);
        if ("off".equals(action)) {
            // Stops the service before root is asked, so off works without root too.
            VolumeBarService.stopRunning();
            prefs.edit().putBoolean(VolumeBar.WANTED, false).apply();
        }
        new Thread(() -> {
            // The entry is written only once Android knows the service; before that Android removes it.
            final boolean unknown = "on".equals(action) && !VolumeBarService.awaitKnown(MainActivity.this);
            RootClient.Result result = unknown ? null : root.volumeBar(action);
            Map<String, String> answer = unknown ? new LinkedHashMap<String, String>() : parseStatus(result.output);
            boolean ok = !unknown && result.exitCode == 0 && "1".equals(answer.get("success"));
            boolean listed = ok && "1".equals(answer.get("volume_bar"));
            // Root worked and Android said no: a different advice than for missing root.
            String error = answer.get("error");
            final boolean refused = !ok && error != null && error.startsWith("Android ");
            runOnUiThread(() -> {
                volumeBarBusy = false;
                if (isFinishing() || isDestroyed()) return;
                updateRecoveryButtons();
                if (ok && "status".equals(action) && !listed && !volumeBarRetried
                        && prefs.getBoolean(VolumeBar.WANTED, false) && volumeBarOffered(status)) {
                    // The bar was on and Android dropped it (an update installed from a file does
                    // that on Android 14). Once per opening of the app; a refusal then shows as off.
                    volumeBarRetried = true;
                    volumeBarAutomatic = true;
                    volumeBar("on");
                    return;
                }
                // The automatic try was refused: it is not made again at the next opening. Every
                // refused try is another entry Android removes. The switch brings it back.
                if (automatic && !(ok && listed)) prefs.edit().putBoolean(VolumeBar.WANTED, false).apply();
                if (ok) {
                    if ("on".equals(action) && listed) prefs.edit().putBoolean(VolumeBar.WANTED, true).apply();
                    volumeBarNote.setVisibility(View.GONE);
                } else if ("off".equals(action) && !VolumeBarService.listed(this)) {
                    // Root did not answer, but the service took its own entry out: nothing is left over.
                    volumeBarNote.setVisibility(View.GONE);
                } else {
                    volumeBarNote.setText("off".equals(action)
                            ? "The bar is off. Its entry in Android's list could not be removed; check that root is allowed."
                            : unknown ? VOLUME_BAR_UNKNOWN
                            : refused ? VOLUME_BAR_REFUSED
                            : "The volume bar could not be switched. Check that root is allowed.");
                    volumeBarNote.setVisibility(View.VISIBLE);
                }
                volumeBarKnown = ok || !"status".equals(action);
                volumeBarSetting = true;
                volumeBarSwitch.setChecked(ok ? listed
                        : "status".equals(action) && volumeBarSwitch.isChecked());
                volumeBarSetting = false;
                if (ok || !"status".equals(action)) updateControls();
            });
        }, "volume-bar").start();
    }

    static String gamePathFactory(Map<String, String> status) {
        String factory = status.get("game_path_factory");
        return "ull".equals(factory) || "primary".equals(factory) ? factory : null;
    }

    static String gamePathSummary(String factory, String device) {
        if ("fitelite".equals(device) || "s2pro".equals(device)) {
            return "ull".equals(factory)
                    ? "Native Android games, GameNative, RetroArch · This firmware: Ultra low latency."
                    : "Native Android games, GameNative, RetroArch · This firmware: Low latency (Primary).";
        }
        return gamePathSummary(factory);
    }

    static String gamePathSummary(String factory) {
        return "ull".equals(factory)
                ? "GameNative and other MMAP games · This firmware: Ultra low latency."
                : "GameNative and other MMAP games · This firmware: Low latency (Primary).";
    }

    /** The note under the game path choice: a selection waiting for Apply, or a restart. */
    static String gamePathNote(Map<String, String> status, String selected) {
        if (gamePathFactory(status) == null) return "";
        String requested = status.get("game_path_requested");
        if (requested != null && !requested.equals(selected)) {
            return "Game path change selected. Tap Apply selections, then restart.";
        }
        String state = status.get("game_path_state");
        if ("pending".equals(state)) return "Restart to load the game path change.";
        if ("unknown".equals(state)) return "The audio policy file is not one this app knows.";
        return "";
    }

    private String selectedGamePath() { return gamePathControl.getSelectedItemPosition() == 0 ? "ull" : "primary"; }

    /** The note under the exact-volume switches: why they are unavailable, or a selection waiting for Apply. */
    static String exactVolumeNote(Map<String, String> status, boolean music, boolean ull) {
        if (!"1".equals(status.get("exact_volume_supported"))) {
            if (!status.containsKey("exact_volume_supported")) return "";
            String reason = status.get("exact_volume_reason");
            return "Not available here: " + (reason == null || reason.isEmpty()
                    ? "unknown audio configuration." : reason + ".");
        }
        boolean draft = music != "1".equals(status.get("exact_volume_music_requested"))
                || ull != "1".equals(status.get("exact_volume_ull_requested"));
        return draft ? "Exact volume changes selected. Tap Apply selections, then restart." : "";
    }

    /** One Diagnostics line for both switches. */
    static String exactVolumeFact(Map<String, String> status) {
        if (!"1".equals(status.get("exact_volume_supported"))) {
            return status.containsKey("exact_volume_supported") ? "Not available" : "Not checked";
        }
        return "Music: " + exactVolumeState(status.get("exact_volume_music_state"))
                + " · Low latency games: " + exactVolumeState(status.get("exact_volume_ull_state"));
    }

    private static String exactVolumeState(String state) {
        if (state == null) return "not checked";
        switch (state) {
            case "configured": return "on, loaded";
            case "original": return "off";
            case "pending": return "restart needed";
            case "unsupported": return "not available";
            default: return "unknown";
        }
    }

    private Switch option(LinearLayout parent, String label, TextView description, int topDp) {
        Switch toggle = Ui.toggle(this, label);
        Ui.add(parent, toggle, topDp);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMarginStart(dp(8));
        params.setMarginEnd(dp(72));
        parent.addView(description, params);
        return toggle;
    }

    // ------------------------------------------------------- overview tiles

    private static int levelOf(String state) {
        switch (state) {
            case "pending":
            case "format_mismatch": return LEVEL_ATTENTION;
            case "configured":
            case "fixed_verified":
            case "custom_configured":
            case "custom_verified":
            case "firmware_fixed":
            case "firmware_fixed_verified":
            case "configured_off":
            case "off_clock_verified":
            case "verified_pcm24": return LEVEL_ACTIVE;
            default: return LEVEL_NEUTRAL;
        }
    }

    private void setTile(int index, String text, int level) {
        // A restart is not what a tweak waits for when the module no longer holds the saved choices.
        if (savedNotLoaded(status)) {
            text = text.replace("Waiting for restart", "Saved, not loaded").replace(" · Restart required", " · Not loaded");
        }
        tileValues[index].setText(text);
        Ui.tintDot(tileDots[index], level == LEVEL_ATTENTION ? Ui.WARNING : level == LEVEL_ACTIVE ? Ui.ACCENT : Ui.IDLE);
        tileViews[index].setContentDescription(tileLabels[index].getText() + ": " + text);
    }

    /** The Overview notice and the mark on the Equalizer entry, while the Speaker EQ needs the user. */
    private void showEqAttention() {
        String said = systemEqPanel == null ? null : systemEqPanel.attention();
        if (eqAttention != null) {
            eqAttention.setVisibility(said == null ? View.GONE : View.VISIBLE);
            if (said != null) eqAttentionText.setText(said + ". Open the Equalizer page to put it right.");
        }
        ImageView icon = navigationIcons[PAGE_EQUALIZER];
        if (icon != null) {
            int[][] selection = {{android.R.attr.state_selected}, {}};
            icon.setImageTintList(new ColorStateList(selection, said == null ? new int[]{Ui.ACCENT, Ui.MUTED}
                    : new int[]{Ui.WARNING, Ui.WARNING}));
            navigation[PAGE_EQUALIZER].setContentDescription(PAGE_NAMES[PAGE_EQUALIZER] + " page"
                    + (said == null ? "" : ", needs attention"));
        }
    }

    private void renderTiles() {
        showEqAttention();
        if (tileGrid == null) return;
        boolean known = status.containsKey("root");
        tilesHint.setVisibility(known ? View.GONE : View.VISIBLE);
        tileGrid.setVisibility(known ? View.VISIBLE : View.GONE);
        if (systemEqPanel != null) {
            int eqLevel = systemEqPanel.stateLevel();
            setTile(TILE_SPEAKER_EQ, systemEqPanel.tileText(), eqLevel == SystemEqPanel.LEVEL_ATTENTION
                    ? LEVEL_ATTENTION : eqLevel == SystemEqPanel.LEVEL_ON ? LEVEL_ACTIVE : LEVEL_NEUTRAL);
        }
        if (!known) return;
        setTile(TILE_AYA_EQ, eqDescription(value("eq_state", "unknown")), LEVEL_NEUTRAL);
        String volume = value("volume_state", "unknown");
        setTile(TILE_VOLUME, volumeDescription(volume), levelOf(volume));
        String precision = value("precision_state", "unknown");
        setTile(TILE_PRECISION, precisionDescription(precision), levelOf(precision));
        String primary = value("expander_ll_state", value("expander_state", "unknown"));
        LiveDsp.Reading primaryLive = liveDsp.expander(LiveDsp.EXPANDER_PRIMARY);
        setTile(TILE_EXPANDER_LL, expanderDescription(primary, primaryLive), factoryDspLevel(primary, primaryLive));
        String mmap = value("expander_ull_state", "unknown");
        LiveDsp.Reading mmapLive = liveDsp.expander(LiveDsp.EXPANDER_ULL);
        setTile(TILE_EXPANDER_ULL, expanderDescription(mmap, mmapLive), factoryDspLevel(mmap, mmapLive));
        String media = value("expander_media_state", "unknown");
        LiveDsp.Reading mediaLive = liveDsp.expander(LiveDsp.EXPANDER_MEDIA);
        setTile(TILE_EXPANDER_MEDIA, expanderDescription(media, mediaLive), factoryDspLevel(media, mediaLive));
        String gate = value("gate_state", "unknown");
        setTile(TILE_GATE, gateDescription(gate), levelOf(gate));
        String bass = value("ull_bass_bypass_state", "unknown");
        setTile(TILE_ULL_BASS, factoryDspDescription(bass, "1".equals(status.get("ull_bass_bypass_requested")), "bypass",
                liveDsp.ullBass(), false), factoryDspLevel(bass, liveDsp.ullBass()));
        boolean mediaGain = mediaGainUnitySupported(status);
        tileViews[TILE_MEDIA_GAIN].setVisibility(mediaGain ? View.VISIBLE : View.INVISIBLE);
        if (mediaGain) {
            String gain = value("media_gain_unity_state", "unknown");
            // The helper reads the Media Gain module, and the pregain on the DMG and the S mini (its game stage).
            setTile(TILE_MEDIA_GAIN, factoryDspDescription(gain,
                    "1".equals(status.get("media_gain_unity_requested")), "0 dB", liveDsp.mediaGain(),
                    liveDsp.mediaGainPartial()),
                    factoryDspLevel(gain, liveDsp.mediaGain()));
        }
        String exactMusic = value("exact_volume_music_state", "unknown");
        setTile(TILE_EXACT_MUSIC, exactVolumeDescription(status, "exact_volume_music_state"), levelOf(exactMusic));
        String exactUll = value("exact_volume_ull_state", "unknown");
        setTile(TILE_EXACT_ULL, exactVolumeDescription(status, "exact_volume_ull_state"), levelOf(exactUll));
    }

    // ---------------------------------------------------------- diagnostics

    private void fact(String name, String text, int color) {
        LinearLayout line = new LinearLayout(this);
        line.addView(Ui.label(this, name, 13, Ui.MUTED), new LinearLayout.LayoutParams(0, -2, 2));
        TextView shown = Ui.label(this, text, 13, color);
        line.addView(shown, new LinearLayout.LayoutParams(0, -2, 3));
        Ui.add(facts, line, 8);
    }

    private static String readable(String raw) {
        if (raw == null || raw.isEmpty()) return "Not checked";
        String spaced = raw.replace('_', ' ');
        return Character.toUpperCase(spaced.charAt(0)) + spaced.substring(1);
    }

    /** A plain summary of what the app knows, so a screenshot is enough for a bug report. */
    private void renderFacts() {
        if (facts == null) return;
        facts.removeAllViews();
        fact("App", APP_NAME + (versionName.isEmpty() ? "" : " " + versionName), Ui.TEXT);
        boolean known = status.containsKey("root");
        String firmware = value("firmware", "");
        fact("Device", known ? value("device_label", "Not recognised") : "Not checked", Ui.TEXT);
        fact("Firmware", firmware.isEmpty() ? "Not checked" : firmware
                + (value("firmware_profile", "").isEmpty() ? "" : " · profile " + status.get("firmware_profile"))
                + ("1".equals(status.get("firmware_testing")) ? " · testing" : ""), Ui.TEXT);
        fact("Supported", !known ? "Not checked" : "1".equals(status.get("supported")) ? "Yes"
                : "No" + (value("support_reason", "").isEmpty() ? "" : " · " + status.get("support_reason")),
                known && !"1".equals(status.get("supported")) ? Ui.ACCENT : Ui.TEXT);
        fact("Root", !known ? "Not checked" : "1".equals(status.get("root")) ? "Granted" : "Not granted",
                known && !"1".equals(status.get("root")) ? Ui.ACCENT : Ui.TEXT);
        fact("Magisk", !known ? "Not checked" : "1".equals(status.get("magisk")) ? "Found" : "Not found",
                known && !"1".equals(status.get("magisk")) ? Ui.ACCENT : Ui.TEXT);
        // The module is only written again when one of its scripts changed, so its own version label in
        // Magisk can be older than the app. Say here that it is the one this version would write.
        fact("Audio module", readable(status.get("module"))
                + ("1".equals(status.get("module_current")) ? " \u00b7 same as this version" : ""), Ui.TEXT);
        fact("Restart needed", !known ? "Not checked" : savedNotLoaded(status) ? "Apply selections first"
                : "1".equals(status.get("reboot_required")) ? "Yes" : "No",
                "1".equals(status.get("reboot_required")) ? Ui.ACCENT : Ui.TEXT);
        fact("Ayaneo Equalizer", known ? eqDescription(value("eq_state", "unknown")) : "Not checked", Ui.TEXT);
        fact("Live DSP read", liveDsp.summary(), Ui.TEXT);
        fact("Exact volume", exactVolumeFact(status), Ui.TEXT);
        if (gamePathFactory(status) != null) {
            fact("Game audio path", gamePathFact(status), Ui.TEXT);
        }
        if (systemEqPanel != null) {
            fact("Speaker EQ", systemEqPanel.stateText(),
                    systemEqPanel.stateLevel() == SystemEqPanel.LEVEL_ATTENTION ? Ui.ACCENT : Ui.TEXT);
        }
        SharedPreferences eq = getSharedPreferences(EqPrefs.FILE, 0);
        String outcome = eq.getString(EqPrefs.LAST_OUTCOME, "");
        long time = eq.getLong(EqPrefs.LAST_TIME, 0);
        String restore = !eq.getBoolean(EqPrefs.RESTORE_ON_BOOT, true) ? "Switched off in Equalizer"
                : outcome.isEmpty() || time <= 0 ? "No restart restore has run yet"
                : EqPrefs.describeBootRestore(outcome) + " · "
                + new SimpleDateFormat("d MMM HH:mm", Locale.UK).format(new Date(time))
                + " · " + eq.getInt(EqPrefs.LAST_ATTEMPTS, 0) + (eq.getInt(EqPrefs.LAST_ATTEMPTS, 0) == 1 ? " attempt" : " attempts");
        fact("EQ after restart", restore, EqPrefs.bootRestoreNeedsAttention(outcome)
                && eq.getBoolean(EqPrefs.RESTORE_ON_BOOT, true) ? Ui.ACCENT : Ui.TEXT);
    }

    /** Says what Verify tweaks will do before it starts: it plays something, if silently. */
    private void confirmVerify() {
        if (busy || verifyRunning) return;
        LinearLayout body = dialogBody("Verify tweaks",
                "The app plays its own sample on the Primary, ULL and Media speaker paths, about 4 seconds each. "
                + "The sample is muted, so you will hear nothing: a check needs the path open, not the sound.");
        Ui.add(body, Ui.label(this, "While each path plays, the app reads the speaker's DSP and confirms the tweaks "
                + "from the Tweaks page. Nothing is changed. It takes about 20 seconds; keep headphones unplugged.",
                13, Ui.MUTED), 8);
        Button start = Ui.sound(Ui.button(this, "Start", Ui.BUTTON_PRIMARY), Sfx.NONE);
        Button cancel = Ui.cancel(this, "Cancel");
        Ui.add(body, dialogActions(start, cancel), 16);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        start.setOnClickListener(v -> {
            dialog.dismiss();
            perform("verify");
        });
        cancel.setOnClickListener(v -> dialog.dismiss());
        present(dialog, 440);
    }

    /** What the guided check found on each path, for the Diagnostics page. Written by the worker. */
    private volatile String guidedPaths = "";
    /** A sample is kept open this long, so the Speaker EQ worker never sees its path close mid-write. */
    private static final long GUIDED_STEP_MS = 4500;

    /**
     * Runs on a worker thread. Plays the silent sample on each speaker path in turn and reads the
     * DSP during each; the tweaks check runs while Primary plays. Returns that check's answer.
     */
    private RootClient.Result guidedChecks() {
        final int[] paths = {TunePlayer.PRIMARY, TunePlayer.ULL, TunePlayer.MEDIA};
        StringBuilder found = new StringBuilder();
        RootClient.Result tweaks = null;
        // The ULL check plays the real tune muted: make it now, so that no step waits for it.
        TunePlayer.prepare();
        for (int step = 0; step < paths.length; step++) {
            final int path = paths[step];
            final String name = SAMPLE_PATHS[path];
            final String progress = "Checking " + name + " (" + (step + 1) + "/3)… The sample plays muted.";
            runOnUiThread(() -> { if (verifyRunning) verifyDetail.setText(progress); });
            if (path == TunePlayer.MEDIA) {
                // Media opening beside a Primary output that is still closing changes the speaker's format.
                long wait = TunePlayer.settledAt() - android.os.SystemClock.uptimeMillis();
                if (wait > 0) pause(Math.min(wait, 5000));
            }
            final java.util.concurrent.atomic.AtomicBoolean failed = new java.util.concurrent.atomic.AtomicBoolean();
            long started = android.os.SystemClock.uptimeMillis();
            TunePlayer.startSilent(path, () -> failed.set(true));
            pause(1500);
            String line;
            if (failed.get() || !TunePlayer.alive()) {
                line = name + ": the sample could not be played on this path.";
            } else {
                final String played = TunePlayer.describe();
                RootClient.Result eq = root.inspectSystemEq();
                for (int again = 0; again < 3 && audioBusy(eq); again++) {
                    pause(1000);
                    eq = root.inspectSystemEq();
                }
                if (path == TunePlayer.PRIMARY) tweaks = root.run("verify");
                line = LiveDsp.guidedLine(path, eq.timedOut, eq.output, status.get("device_profile"));
                final RootClient.Result read = eq;
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed()) return;
                    appendReport("verify_sample · " + name + " · " + played, read);
                    liveDsp = liveDsp.merge(LiveDsp.parse(read.exitCode, read.output, read.timedOut));
                    renderTiles();
                    renderFacts();
                });
            }
            found.append(found.length() == 0 ? "" : "\n").append(line);
            long left = started + GUIDED_STEP_MS - android.os.SystemClock.uptimeMillis();
            if (left > 0) pause(left);
            TunePlayer.stop();
        }
        guidedPaths = found.toString();
        runOnUiThread(() -> { if (verifyRunning) verifyDetail.setText("Reading the tweaks…"); });
        return tweaks != null ? tweaks : root.run("verify");
    }

    /**
     * Runs on a worker thread before a playback check. The app's own sounds are playback too,
     * so they are held back and the last one is given time to leave the speaker output.
     */
    private static void awaitQuiet() {
        Sfx.mute(true);
        // A sample that was stopped for this check is closed a moment later; wait for that first.
        for (int tries = 0; tries < 40 && TunePlayer.playing(); tries++) pause(250);
        long wait = Math.max(Sfx.quietAt(), TunePlayer.quietAt()) - android.os.SystemClock.uptimeMillis();
        if (wait > 0) pause(Math.min(wait, 5000));
    }

    private static void pause(long milliseconds) {
        try {
            Thread.sleep(milliseconds);
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
        }
    }

    private static boolean audioBusy(RootClient.Result result) {
        return "1".equals(parseStatus(result.output).get("operation_busy"));
    }

    /**
     * One read-only look at the speaker path in use right now. It takes its turn after any other
     * check, and tries again by itself when the audio backend is busy for a moment, so one check
     * never locks out the next.
     */
    private void checkRoute() {
        if (routeChecking) return;
        routeChecking = true;
        stopSample("Stopped for the route check.");
        routeTitle.setText("Checking speaker route…");
        routeTitle.setTextColor(Ui.TEXT);
        routeDetail.setText(Math.max(Sfx.quietAt(), TunePlayer.quietAt()) > android.os.SystemClock.uptimeMillis()
                ? "Waiting a few seconds for the app's own sounds to end, so they are not found as playback."
                : "Allow root access in Magisk if prompted.");
        routeDetail.setVisibility(View.VISIBLE);
        updateControls();
        worker.execute(() -> {
            awaitQuiet();
            RootClient.Result attempt = root.inspectRoute();
            for (int again = 0; again < 4 && audioBusy(attempt); again++) {
                pause(1500);
                attempt = root.inspectRoute();
            }
            final RootClient.Result result = attempt;
            final RouteOverlayStatus found = RouteOverlayStatus.parse(result.exitCode, result.output, result.timedOut);
            runOnUiThread(() -> {
                Sfx.mute(false);
                if (isFinishing() || isDestroyed()) return;
                routeChecking = false;
                appendReport("route_check", result);
                if (found.state == RouteOverlayStatus.State.BUSY) {
                    routeTitle.setText("Audio is busy");
                    routeTitle.setTextColor(Ui.ACCENT);
                    routeDetail.setText("Another audio operation was still running after several tries. "
                            + "Check the route again in a moment.");
                } else {
                    routeTitle.setText(found.title);
                    // The theme's own colour when Speaker EQ reaches the path; the wording says the rest.
                    routeTitle.setTextColor(found.state == RouteOverlayStatus.State.SUPPORTED ? Ui.ACCENT : Ui.TEXT);
                    routeDetail.setText(found.detail.replace("Tap to retry", "Check again to retry")
                            .replace("tap to retry", "check again to retry"));
                }
                routeDetail.setVisibility(routeDetail.getText().length() == 0 ? View.GONE : View.VISIBLE);
                updateControls();
            });
        });
    }

    /** What "Verify tweaks" found, in plain words, for the Diagnostics page. */
    private String verifySummaryOf(RootClient.Result result, Map<String, String> parsed) {
        if (result.timedOut) return "The check took too long. Verify again.";
        if ("1".equals(parsed.get("operation_busy"))) {
            return "Another audio operation was still running after several tries. Verify again in a moment.";
        }
        if (result.exitCode != 0 || !"1".equals(parsed.get("success"))) {
            return "The check did not complete. " + parsed.getOrDefault("error", "Show the log for the details.");
        }
        String gate = value("gate_state", "unknown");
        return verifyTweakLines(status, systemEqPanel == null ? null : systemEqPanel.stateText(), liveDsp.summary())
                + (guidedPaths.isEmpty() ? "" : "\n" + guidedPaths)
                + "\nChecked at " + new SimpleDateFormat("HH:mm:ss", Locale.UK).format(new Date()) + "."
                + ("idle".equals(gate) ? "\nNo speaker playback was found. Unplug headphones and verify again." : "");
    }

    /**
     * The tweak lines of the Verify tweaks result. Options a device does not have (24-bit output and
     * the idle detector on the FIT Elite) are left out rather than listed as not applicable.
     */
    static String verifyTweakLines(Map<String, String> status, String speakerEq, String live) {
        StringBuilder lines = new StringBuilder();
        if (speakerEq != null) lines.append("Speaker EQ: ").append(speakerEq).append('\n');
        if (precisionSupported(status)) {
            lines.append("24-bit output: ").append(precisionDescription(valueOf(status, "precision_state"))).append('\n');
        }
        if (gateSupported(status)) {
            lines.append("Idle detector: ").append(gateDescription(valueOf(status, "gate_state"))).append('\n');
        }
        lines.append("Volume curve: ").append(volumeDescription(valueOf(status, "volume_state"))).append('\n');
        lines.append("Exact volume: ").append(exactVolumeFact(status)).append('\n');
        if (gamePathFactory(status) != null) lines.append("Game audio path: ").append(gamePathFact(status)).append('\n');
        // The live DSP read, one tweak per line.
        lines.append(String.join("\n", live.split(" · ")));
        return lines.toString();
    }

    private static String valueOf(Map<String, String> status, String key) {
        String value = status.get(key);
        return value == null || value.isEmpty() ? "unknown" : value;
    }

    static String gamePathFact(Map<String, String> status) {
        return ("ull".equals(status.get("game_path_mounted")) ? "Ultra low latency"
                : "primary".equals(status.get("game_path_mounted")) ? "Low latency (Primary)" : "Unknown")
                + " · " + readable(valueOf(status, "game_path_state"));
    }

    private void copyReport() {
        if (report.isEmpty()) return;
        ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        if (clipboard == null) return;
        try {
            clipboard.setPrimaryClip(ClipData.newPlainText(APP_NAME + " diagnostics", report));
            // From Android 13 the system shows its own confirmation of a copy.
            if (Build.VERSION.SDK_INT < 33) notice("Diagnostic log copied.");
        } catch (RuntimeException tooLarge) {
            notice("The log is too large to copy. Use Save instead.");
        }
    }

    // ------------------------------------------------------- volume curve

    private String recommendedVolumeCurve() {
        return recommendedVolumeCurve(status.get("device_profile"));
    }

    /** The S mini's, FIT Elite's, ACE's and S2 Pro's are the curves their firmware already ships; the app does not replace them. */
    static String recommendedVolumeCurve(String device) {
        return "evo".equals(device)
                ? "-56,-52,-48,-44,-40,-36,-32,-28,-24,-20,-16,-12,-8,-4,0"
                : "smini".equals(device)
                ? "-44,-40,-34,-28,-24,-20,-16,-12,-8,-6,-4.8,-3.6,-1.8,-0.8,0"
                : "fitelite".equals(device)
                ? "-46,-32,-25.14,-20,-15.92,-12.29,-9.83,-7.93,-6.01,-4.53,-3.47,-2.34,-1.2,-0.5,0"
                : "ace".equals(device)
                ? "-45,-38.5,-28.57,-20,-13.67,-10.43,-8.57,-7.21,-5.66,-4.53,-3.53,-2.56,-1.6,-0.8,0"
                : "s2pro".equals(device)
                ? "-46,-32,-25.14,-20,-15.92,-12.29,-9.83,-7.93,-6.01,-4.53,-3.53,-2.56,-1.6,-0.8,0"
                : "-53.26,-46.63,-40,-36.55,-32.53,-28.5,-25.05,-21.03,-17,-14.45,-11.48,-8.5,-5.95,-2.98,0";
    }

    /** Quarter-decibel units shown without trailing zeros, as the backend accepts them. */
    static String quarterDb(int quarters) {
        if (quarters == 0) return "0";
        String text = String.format(Locale.US, "%.2f", quarters / 4.0);
        while (text.endsWith("0")) text = text.substring(0, text.length() - 1);
        return text.endsWith(".") ? text.substring(0, text.length() - 1) : text;
    }

    /**
     * Fifteen sliders, one per volume step. A level that is not moved keeps the
     * exact text it had; a moved level snaps to 0.25 dB and stays between its
     * neighbours, so the curve always rises.
     */
    private void editCustomCurve() {
        if (busy) return;
        final int steps = 15;
        final int floor = -96 * 4;
        final int[] quarters = new int[steps];
        final String[] exact = new String[steps];
        final SeekBar[] bars = new SeekBar[steps];
        final TextView[] shown = new TextView[steps];
        final boolean[] filling = {false};
        final Runnable[] mark = {null};
        final int[] selected = {steps - 1};
        final boolean[] keepShape = {false};
        // The curve as it was when the step in use was picked up: Keep shape scales from it.
        final int[] base = new int[steps];
        final int[] baseStep = {-1};
        final TextView stepLine = Ui.label(this, "", 13, Ui.TEXT);
        final Runnable redraw = () -> {
            for (int index = 0; index < steps; index++) {
                // Whole decibels fit under a fader; the line under the faders has the exact level.
                shown[index].setText(String.valueOf(Math.round(quarters[index] / 4f)).replace('-', '−'));
                shown[index].setTextColor(index == selected[0] ? Ui.ACCENT : Ui.MUTED);
            }
            int step = selected[0];
            stepLine.setText("Step " + (step + 1) + ": " + (exact[step] != null ? exact[step]
                    : quarterDb(quarters[step])).replace('-', '−') + " dB");
            if (mark[0] != null) mark[0].run();
        };
        final java.util.function.Consumer<String> fill = curve -> {
            String[] levels = curve.split(",", -1);
            filling[0] = true;
            for (int index = 0; index < steps; index++) {
                exact[index] = levels[index];
                quarters[index] = Math.max(floor, Math.min(0, Math.round(Float.parseFloat(levels[index]) * 4)));
                bars[index].setProgress(quarters[index] - floor);
            }
            filling[0] = false;
            baseStep[0] = -1;
            redraw.run();
        };

        LinearLayout body = dialogBody("Custom volume curve", "Each step must be louder than the one before. "
                + "Gamepad: A picks up a fader, then ↑ ↓.");
        // Fifteen faders side by side, so the whole curve is in view and can be read as a shape.
        LinearLayout bank = Ui.row(this);
        for (int index = 0; index < steps; index++) {
            final int step = index;
            LinearLayout column = Ui.column(this);
            column.setGravity(Gravity.CENTER_HORIZONTAL);
            shown[index] = Ui.label(this, "", 10, Ui.MUTED);
            shown[index].setGravity(Gravity.CENTER);
            shown[index].setSingleLine(true);
            column.addView(shown[index], new LinearLayout.LayoutParams(-1, -2));
            BandSlider bar = new BandSlider(this);
            bar.setMax(-floor);
            bar.setMeter(24);
            bar.setContentDescription("Step " + (index + 1) + " volume in decibels");
            bars[index] = bar;
            column.addView(bar, new LinearLayout.LayoutParams(-1, 0, 1));
            TextView number = Ui.label(this, String.valueOf(index + 1), 10, Ui.MUTED);
            number.setGravity(Gravity.CENTER);
            column.addView(number, new LinearLayout.LayoutParams(-1, -2));
            bank.addView(column, new LinearLayout.LayoutParams(0, -1, 1));
            Help.set(bar, "Step " + (index + 1), "The level of volume step " + (index + 1) + " in decibels. Drag the "
                    + "cap, or press A and use up and down. With Keep shape on, the steps between this one and "
                    + "the first and the last step move with it in proportion.");
            bar.setOnFocusChangeListener((view, focused) -> {
                if (!focused || selected[0] == step) return;
                selected[0] = step;
                redraw.run();
            });
            bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
                @Override public void onProgressChanged(SeekBar view, int progress, boolean fromUser) {
                    if (filling[0]) return;
                    selected[0] = step;
                    int wanted = progress + floor;
                    if (keepShape[0]) {
                        if (baseStep[0] != step) {
                            System.arraycopy(quarters, 0, base, 0, steps);
                            baseStep[0] = step;
                        }
                        int[] next = VolumeCurve.reshape(base, step, wanted, floor);
                        filling[0] = true;
                        for (int other = 0; other < steps; other++) {
                            if (next[other] != quarters[other]) {
                                quarters[other] = next[other];
                                exact[other] = null;
                            }
                            if (bars[other].getProgress() != next[other] - floor) bars[other].setProgress(next[other] - floor);
                        }
                        filling[0] = false;
                        redraw.run();
                        return;
                    }
                    baseStep[0] = -1;
                    int lowest = step == 0 ? floor : quarters[step - 1] + 1;
                    int highest = step == steps - 1 ? 0 : quarters[step + 1] - 1;
                    int allowed = lowest > highest ? quarters[step] : Math.max(lowest, Math.min(highest, wanted));
                    if (allowed != wanted) {
                        view.setProgress(allowed - floor);
                        return;
                    }
                    if (wanted != quarters[step]) {
                        quarters[step] = wanted;
                        exact[step] = null;
                    }
                    redraw.run();
                }
                @Override public void onStartTrackingTouch(SeekBar view) {
                    selected[0] = step;
                    redraw.run();
                }
                @Override public void onStopTrackingTouch(SeekBar view) { }
            });
        }
        // The faders take the height that is left, so Keep shape and the buttons under them always show.
        LinearLayout.LayoutParams bankParams = new LinearLayout.LayoutParams(-1, 0, 1);
        bankParams.topMargin = dp(10);
        body.addView(bank, bankParams);
        // The step in use: its exact level, a quarter decibel down or up, and Keep shape.
        LinearLayout controls = Ui.row(this);
        controls.addView(stepLine, new LinearLayout.LayoutParams(0, -2, 1));
        Button lower = Ui.chip(this, "−");
        lower.setContentDescription("Selected step quieter by 0.25 decibels");
        lower.setPadding(0, 0, 0, 0);
        controls.addView(lower, new LinearLayout.LayoutParams(dp(40), dp(40)));
        Button higher = Ui.chip(this, "+");
        higher.setContentDescription("Selected step louder by 0.25 decibels");
        higher.setPadding(0, 0, 0, 0);
        LinearLayout.LayoutParams higherParams = new LinearLayout.LayoutParams(dp(40), dp(40));
        higherParams.setMarginStart(dp(6));
        controls.addView(higher, higherParams);
        Switch keep = Ui.toggle(this, "Keep shape");
        LinearLayout.LayoutParams keepParams = new LinearLayout.LayoutParams(-2, -2);
        keepParams.setMarginStart(dp(16));
        controls.addView(keep, keepParams);
        Ui.add(body, controls, 8);
        lower.setOnClickListener(v -> bars[selected[0]].setProgress(bars[selected[0]].getProgress() - 1));
        higher.setOnClickListener(v -> bars[selected[0]].setProgress(bars[selected[0]].getProgress() + 1));
        keep.setOnCheckedChangeListener((button, checked) -> {
            keepShape[0] = checked;
            baseStep[0] = -1;
        });
        Help.set(keep, "Keep shape", "On: moving a step moves the steps between it and the first and the last "
                + "step with it, in proportion, so the curve keeps its shape. Lower step 15 and every step above "
                + "step 1 comes down by its share; step 1 stays. Off: each step moves alone.");
        String initialCurve;
        try {
            initialCurve = RootClient.validateVolumeCurve(customVolumeCurve);
        } catch (IllegalArgumentException unused) {
            initialCurve = recommendedVolumeCurve();
        }
        fill.accept(initialCurve);
        // Saved curves: one tap loads a curve into the sliders. Nothing is applied until "Use curve".
        final SharedPreferences curveStore = getSharedPreferences("volume_curves", MODE_PRIVATE);
        final Library curves = Library.parse(curveStore.getString("curves", ""), MainActivity::canonicalCurve);
        final java.util.function.Supplier<String> current = () -> {
            StringBuilder csv = new StringBuilder();
            for (int index = 0; index < steps; index++) {
                if (csv.length() > 0) csv.append(',');
                csv.append(exact[index] != null ? exact[index] : quarterDb(quarters[index]));
            }
            return csv.toString();
        };
        final LinearLayout chipRow = Ui.flow(this);
        final java.util.List<Button> saved = new java.util.ArrayList<>();
        final Button recommended = Ui.chip(this, "Recommended");
        final Button save = Ui.chip(this, "+ Save");
        save.setContentDescription("Save this curve under a name");
        final Button delete = Ui.chip(this, "Delete");
        delete.setContentDescription("Delete the selected saved curve");
        final String recommendedCurve = canonicalCurve(recommendedVolumeCurve());
        mark[0] = () -> {
            String now = canonicalCurve(current.get());
            int chosen = now == null ? -1 : curves.find(now);
            recommended.setSelected(now != null && now.equals(recommendedCurve));
            for (int index = 0; index < saved.size(); index++) saved.get(index).setSelected(index == chosen);
            delete.setEnabled(chosen >= 0);
        };
        final Runnable[] rebuild = {null};
        rebuild[0] = () -> {
            chipRow.removeAllViews();
            saved.clear();
            chipRow.addView(recommended);
            for (int index = 0; index < curves.size(); index++) {
                final String curve = curves.value(index);
                Button chip = Ui.chip(this, curves.name(index));
                chip.setContentDescription(curves.name(index) + ", saved volume curve");
                chip.setOnClickListener(v -> fill.accept(curve));
                chipRow.addView(chip);
                saved.add(chip);
            }
            chipRow.addView(save);
            chipRow.addView(delete);
            mark[0].run();
        };
        recommended.setOnClickListener(v -> fill.accept(recommendedVolumeCurve()));
        save.setOnClickListener(v -> {
            final String curve = canonicalCurve(current.get());
            int chosen = curve == null ? -1 : curves.find(curve);
            String suggestion = chosen >= 0 ? curves.name(chosen) : "";
            for (int number = 1; suggestion.isEmpty() && number <= Library.MAX_ENTRIES + 1; number++) {
                if (curves.indexOf("Curve " + number) < 0) suggestion = "Curve " + number;
            }
            askName("Save volume curve", "A curve of the same name is replaced.", suggestion, "Save", name -> {
                if (curve == null) return "This curve is not valid yet.";
                if (!curves.put(name, curve)) {
                    return Library.cleanName(name).isEmpty() ? "Enter a name." : "The list is full. Delete a curve first.";
                }
                curveStore.edit().putString("curves", curves.encode()).apply();
                rebuild[0].run();
                return null;
            });
        });
        delete.setOnClickListener(v -> {
            String now = canonicalCurve(current.get());
            int chosen = now == null ? -1 : curves.find(now);
            if (chosen < 0) return;
            curves.remove(chosen);
            curveStore.edit().putString("curves", curves.encode()).apply();
            rebuild[0].run();
            save.requestFocus();
        });
        rebuild[0].run();
        LinearLayout.LayoutParams chipsParams = new LinearLayout.LayoutParams(-1, -2);
        chipsParams.topMargin = dp(10);
        body.addView(chipRow, 2, chipsParams);

        Button use = Ui.button(this, "Use curve", Ui.BUTTON_PRIMARY);
        Button cancel = Ui.cancel(this, "Cancel");
        TextView problem = Ui.label(this, "", 13, Ui.ACCENT);
        problem.setVisibility(View.GONE);
        Ui.add(body, problem, 6);
        Ui.add(body, dialogActions(use, cancel), 12);
        AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        cancel.setOnClickListener(v -> dialog.dismiss());
        use.setOnClickListener(v -> {
            try {
                customVolumeCurve = RootClient.validateVolumeCurve(current.get());
            } catch (IllegalArgumentException error) {
                problem.setText(error.getMessage());
                problem.setVisibility(View.VISIBLE);
                return;
            }
            volumeMode = "custom";
            volumeModeControl.setSelection(1);
            updateControls();
            dialog.dismiss();
            notice(volumeSwitch.isChecked() ? "Curve ready. Tap Apply selections."
                    : "Curve ready. Enable Fixed volume curve and tap Apply selections.");
        });
        present(dialog, 640);
        // The whole height of the screen: the faders fill what the rest of the dialog leaves.
        if (dialog.getWindow() != null) {
            int screen = getResources().getDisplayMetrics().widthPixels;
            dialog.getWindow().setLayout(Math.min(dp(640), screen - dp(24)), -1);
        }
    }

    /** A volume curve in the backend's own spelling, or null when it is not a valid curve. */
    private static String canonicalCurve(String curve) {
        try {
            return RootClient.validateVolumeCurve(curve);
        } catch (IllegalArgumentException invalid) {
            return null;
        }
    }

    /**
     * Controls are switched off while the root backend works, and a control that is switched off
     * loses focus. With a gamepad that would throw the user back to the navigation after every
     * action, so the control that was in use gets focus back as soon as it is usable again.
     */
    private void keepGamepadFocus(View window) {
        final View[] current = {null};
        final View[] lost = {null};
        window.getViewTreeObserver().addOnGlobalFocusChangeListener((before, after) -> {
            // A control that is switched off has already dropped focus by the time this runs,
            // so the view that had focus is remembered here and not taken from "before".
            View previous = current[0];
            current[0] = after;
            if (previous != null && previous != after && !previous.isEnabled()) lost[0] = previous;
            else if (previous != null) lost[0] = null; // The user moved on by themselves.
        });
        window.getViewTreeObserver().addOnPreDrawListener(() -> {
            View wanted = lost[0];
            if (wanted != null && wanted.isEnabled()) {
                lost[0] = null;
                if (wanted.isShown() && !window.isInTouchMode()) wanted.requestFocus();
            }
            return true;
        });
    }

    /** Shows a short message at the bottom of the app for a few seconds. */
    private void notice(String message) {
        if (noticeView == null || message == null || message.isEmpty()) return;
        noticeView.removeCallbacks(hideNotice);
        noticeView.setText(message);
        noticeView.setVisibility(View.VISIBLE);
        noticeView.postDelayed(hideNotice, 3000 + Math.min(4000, message.length() * 45L));
    }

    // ------------------------------------------------------------- dialogs

    /** The inside of a dialog: a title, an optional note, then whatever the caller adds. */
    private LinearLayout dialogBody(String title, String note) {
        LinearLayout body = Ui.column(this);
        // The box is the panel itself; its right and bottom edges carry the shadow.
        body.setBackground(new Ui.PixelBox(this, Ui.SURFACE, Ui.STROKE, 2, 4, false));
        body.setPadding(dp(20), dp(16), dp(24), dp(20));
        body.addView(Ui.title(this, title, 19), new LinearLayout.LayoutParams(-1, -2));
        if (note != null && !note.isEmpty()) Ui.add(body, Ui.label(this, note, 13, Ui.MUTED), 6);
        return body;
    }

    /** Shows a dialog built with {@link #dialogBody}: no system frame, and no wider than the screen allows. */
    private void present(AlertDialog dialog, int widthDp) {
        // The same D-pad rules and the Y explanation as in the main window; B closes, as Back does.
        dialog.setOnKeyListener((shown, code, event) -> dialog.getWindow() != null
                && Pad.dispatch(dialog.getWindow(), event, dialogHost));
        dialog.setOnCancelListener(shown -> Sfx.play(Sfx.CANCEL));
        Sfx.play(Sfx.OPEN);
        dialog.show();
        android.view.Window window = dialog.getWindow();
        if (window == null) return;
        window.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
        int screen = getResources().getDisplayMetrics().widthPixels;
        window.setLayout(Math.min(dp(widthDp), screen - dp(24)), -2);
    }

    /** The pop-up that Y opens: what the control in focus does, and when it takes effect. */
    @Override public void explain(String title, String text) {
        if (explainDialog != null && explainDialog.isShowing()) explainDialog.dismiss();
        LinearLayout body = dialogBody(title, null);
        Ui.add(body, Ui.label(this, text, 15, Ui.TEXT), 10);
        Ui.add(body, Ui.label(this, "Y or a long press explains a control. Settings can switch this off.", 12, Ui.FAINT), 12);
        Button close = Ui.sound(Ui.button(this, "Got it", Ui.BUTTON_TONAL), Sfx.BACK);
        LinearLayout actions = Ui.row(this);
        actions.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        actions.addView(close, new LinearLayout.LayoutParams(-2, -2));
        Ui.add(body, actions, 12);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        close.setOnClickListener(v -> dialog.dismiss());
        explainDialog = dialog;
        present(dialog, 440);
    }

    /** A result to read at leisure: centred, in the theme's text colour, closed with OK. */
    private void showResult(String title, String text) {
        LinearLayout body = dialogBody(title, null);
        Ui.add(body, Ui.label(this, text, 15, Ui.TEXT), 10);
        Button ok = Ui.sound(Ui.button(this, "OK", Ui.BUTTON_PRIMARY), Sfx.BACK);
        LinearLayout actions = Ui.row(this);
        actions.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        actions.addView(ok, new LinearLayout.LayoutParams(-2, -2));
        Ui.add(body, actions, 14);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        ok.setOnClickListener(v -> dialog.dismiss());
        present(dialog, 440);
        ok.post(ok::requestFocus);
    }

    /** Asked before the app is left with B or Back from the menu. */
    private void confirmExit() {
        if (exitDialog != null && exitDialog.isShowing()) return;
        LinearLayout body = dialogBody("Leave the app?", "Speaker EQ and your saved tweaks keep working after you leave.");
        Button leave = Ui.sound(Ui.button(this, "Exit", Ui.BUTTON_PRIMARY), Sfx.BACK);
        Button stay = Ui.cancel(this, "Stay");
        Ui.add(body, dialogActions(leave, stay), 16);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        leave.setOnClickListener(v -> {
            dialog.dismiss();
            finish();
        });
        stay.setOnClickListener(v -> dialog.dismiss());
        exitDialog = dialog;
        present(dialog, 380);
    }

    // ------------------------------------------------------------- updates

    private void buildUpdates(LinearLayout body) {
        LinearLayout card = Ui.card(this);
        Ui.add(body, card, 12);
        card.addView(Ui.caption(this, "Updates"));
        updateStatus = Ui.label(this, updateIdleText(), 13, Ui.MUTED);
        Ui.add(card, updateStatus, 6);
        updateButton = Ui.button(this, "Check for updates", Ui.BUTTON_TONAL);
        updateButton.setContentDescription("Check GitHub for a newer release of " + APP_NAME);
        updateButton.setOnClickListener(v -> checkForUpdate());
        Ui.add(card, updateButton, 10);
        Help.set(updateButton, "Check for updates", "Asks GitHub for the latest full release of " + APP_NAME
                + ". Drafts and pre-releases are skipped. When it is newer, you see its notes and can download "
                + "it. The download is installed only when its checksum, package name and the developer's "
                + "signature match, and only after you confirm. Nothing about you or the device is sent.");
        Ui.addDivider(card, 10);
        updateNotifySwitch = option(card, "Notify me about updates", Ui.label(this, "Once a day, one notification "
                + "when a new release is out. Nothing is downloaded by itself.", 13, Ui.MUTED), 0);
        updateNotifySwitch.setChecked(UpdateClient.notifyEnabled(this));
        updateNotifySwitch.setOnCheckedChangeListener((button, checked) -> setUpdateNotify(checked));
        Help.set(updateNotifySwitch, "Notify me about updates", "Off by default. On, Android runs a check "
                + "once a day at the hour chosen below, when the device is online, and shows one notification for each new version. "
                + "Opening it brings you here. Nothing is downloaded or installed without you.");
        LinearLayout hourRow = Ui.row(this);
        hourRow.addView(Ui.label(this, "Daily check at", 13, Ui.TEXT), new LinearLayout.LayoutParams(0, -2, 1));
        final TextView hourValue = Ui.label(this, Updates.hourLabel(UpdateClient.checkHour(this)), 13, Ui.ACCENT);
        hourRow.addView(hourValue, new LinearLayout.LayoutParams(-2, -2));
        Ui.add(card, hourRow, 10);
        final SeekBar hour = Ui.slider(this, 23, false);
        hour.setProgress(UpdateClient.checkHour(this));
        hour.setContentDescription("Daily update check at " + Updates.hourLabel(UpdateClient.checkHour(this)));
        Ui.add(card, hour, 0);
        hour.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar view, int progress, boolean fromUser) {
                hourValue.setText(Updates.hourLabel(progress));
                view.setContentDescription("Daily update check at " + Updates.hourLabel(progress));
                if (!fromUser) return;
                UpdateClient.prefs(MainActivity.this).edit().putInt(UpdateClient.CHECK_HOUR, progress).apply();
                if (!UpdateClient.notifyEnabled(MainActivity.this)) return;
                try {
                    UpdateClient.schedule(MainActivity.this, true);
                } catch (RuntimeException refused) {
                    notice("Android refused the daily check.");
                }
            }
            @Override public void onStartTrackingTouch(SeekBar view) { }
            @Override public void onStopTrackingTouch(SeekBar view) { }
        });
        Help.set(hour, "Daily check at", "The hour of the day, on this device's clock, at which the daily check "
                + "runs while \"Notify me about updates\" is on. Android starts it once the device is awake and "
                + "online after that hour. Gamepad: A picks the slider up, then left and right change it.");
        // Hidden until a long press on the installed version line above (2026-12-24), and off until switched on.
        final LinearLayout testBuilds = Ui.column(this);
        Ui.addDivider(testBuilds, 10);
        final Switch testBuildsSwitch = option(testBuilds, "Test builds", Ui.label(this, "Check for updates also offers "
                + "the development build, which may have faults. Not recommended.", 13, Ui.MUTED), 0);
        testBuildsSwitch.setChecked(UpdateClient.testBuilds(this));
        testBuildsSwitch.setOnCheckedChangeListener((button, checked) -> {
            UpdateClient.prefs(this).edit().putBoolean(UpdateClient.TEST_BUILDS, checked).apply();
            if (!updateBusy) updateStatus.setText(updateIdleText());
        });
        Help.set(testBuildsSwitch, "Test builds", "Off by default. On, \"Check for updates\" also looks at the "
                + "development build on GitHub and offers it when it is newer than the latest full release. "
                + "A development build may have faults. It is checked like any update before it is installed. "
                + "A long press on the installed version line hides this switch again and turns it off.");
        testBuilds.setVisibility(UpdateClient.testBuildsShown(this) ? View.VISIBLE : View.GONE);
        card.addView(testBuilds, new LinearLayout.LayoutParams(-1, -2));
        updateStatus.setOnLongClickListener(view -> {
            boolean shown = !UpdateClient.testBuildsShown(this);
            UpdateClient.prefs(this).edit().putBoolean(UpdateClient.TEST_BUILDS_SHOWN, shown).apply();
            // Hidden again means off again, and it is off whenever it comes into view: a choice stored
            // before the switch existed (0.11.1 turned test builds on by the long press alone) must not
            // act behind a switch that is drawn off.
            testBuildsSwitch.setChecked(false);
            UpdateClient.prefs(this).edit().putBoolean(UpdateClient.TEST_BUILDS, false).apply();
            testBuilds.setVisibility(shown ? View.VISIBLE : View.GONE);
            if (!updateBusy) {
                updateStatus.setText(shown
                        ? "Brilliant, you found the hidden switch. It turns on development builds, which may have faults. Not recommended."
                        : "Development builds are now disabled and the switch is hidden again.");
            }
            return true;
        });
        updateControlsEnabled();
    }

    private String updateIdleText() {
        return "Installed: " + (versionName.isEmpty() ? "unknown" : versionName)
                + ". The app contacts GitHub only when you check, or once a day with notifications on."
                + (UpdateClient.testBuilds(this) ? " Test builds: on." : "");
    }


    private void updateControlsEnabled() {
        if (updateButton != null) updateButton.setEnabled(!updateBusy);
    }

    private void setUpdateBusy(boolean busy, String message) {
        updateBusy = busy;
        if (updateStatus != null && message != null) {
            updateStatus.setText(message);
            updateStatus.setTextColor(busy ? Ui.MUTED : Ui.ACCENT);
        }
        updateControlsEnabled();
    }

    private void setUpdateNotify(boolean enabled) {
        UpdateClient.prefs(this).edit().putBoolean(UpdateClient.NOTIFY, enabled).apply();
        if (enabled && Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            // Asked only now, when the person wants the notification.
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, UPDATE_NOTIFICATION_PERMISSION);
        }
        try {
            UpdateClient.schedule(this, enabled);
        } catch (RuntimeException refused) {
            notice("Android refused the daily check.");
        }
    }

    private final UpdateClient.Listener updateListener = (success, message) -> runOnUiThread(() -> {
        if (updateStatus != null) setUpdateBusy(false, message);
    });

    private void checkForUpdate() {
        if (updateBusy) return;
        setUpdateBusy(true, "Asking GitHub for the latest release…");
        final String installed = versionName;
        updateWorker.execute(() -> {
            Updates.Release found = null;
            String problem = null;
            try {
                found = UpdateClient.latest(installed, UpdateClient.testBuilds(this));
            } catch (java.io.IOException | RuntimeException failed) {
                problem = failed.getMessage() == null || failed instanceof java.net.UnknownHostException
                        ? "GitHub could not be reached. Check the connection." : failed.getMessage();
            }
            final Updates.Release release = found;
            final String error = problem;
            runOnUiThread(() -> {
                if (isFinishing()) return;
                if (error != null) {
                    setUpdateBusy(false, "Could not check: " + error);
                } else if (release == null) {
                    setUpdateBusy(false, "You have the latest version (" + installed + ").");
                } else {
                    setUpdateBusy(false, "Version " + release.version + " is available.");
                    offerUpdate(release);
                }
            });
        });
    }

    /** The new version and its notes, from the release on GitHub. */
    private void offerUpdate(Updates.Release release) {
        LinearLayout body = dialogBody("Version " + release.version + " is available",
                "Installed: " + versionName + ". " + release.title + ", from GitHub.");
        String notes = Updates.shortNotes(release.notes, 900);
        if (!notes.isEmpty()) {
            ScrollView scroll = new ScrollView(this);
            scroll.setFocusable(false);
            TextView text = Ui.label(this, notes, 13, Ui.TEXT);
            scroll.addView(text, new ScrollView.LayoutParams(-1, -2));
            LinearLayout.LayoutParams scrollParams = new LinearLayout.LayoutParams(-1, notes.length() > 360 ? dp(190) : -2);
            scrollParams.topMargin = dp(10);
            body.addView(scroll, scrollParams);
        }
        Button download = Ui.button(this, "Download and install", Ui.BUTTON_PRIMARY);
        Button later = Ui.cancel(this, "Later");
        Ui.add(body, dialogActions(download, later), 16);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        Help.set(download, "Download and install", "Downloads the APK and SHA256SUMS of this release and checks "
                + "them. You are asked once more before anything is installed.");
        download.setOnClickListener(v -> {
            dialog.dismiss();
            downloadUpdate(release);
        });
        later.setOnClickListener(v -> dialog.dismiss());
        present(dialog, 460);
    }

    private void downloadUpdate(Updates.Release release) {
        if (updateBusy) return;
        setUpdateBusy(true, "Downloading " + release.version + "…");
        updateWorker.execute(() -> {
            UpdateClient.Verified found = null;
            String problem = null;
            try {
                found = UpdateClient.download(this, release, (bytes, total) -> runOnUiThread(() -> {
                    if (updateBusy && total > 0) {
                        updateStatus.setText("Downloading " + release.version + "… " + (bytes * 100 / total) + "%");
                    }
                }));
            } catch (java.io.IOException | RuntimeException failed) {
                problem = failed.getMessage() == null ? "The download failed." : failed.getMessage();
            }
            final UpdateClient.Verified verified = found;
            final String error = problem;
            runOnUiThread(() -> {
                if (isFinishing()) return;
                if (verified == null) setUpdateBusy(false, "Not installed: " + error);
                else confirmUpdate(verified);
            });
        });
    }

    private void confirmUpdate(UpdateClient.Verified verified) {
        setUpdateBusy(true, "Downloaded and checked " + verified.version + ".");
        LinearLayout body = dialogBody("Install version " + verified.version + "?",
                "The checksum from the release's SHA256SUMS, the package name and the developer's signature "
                + "all match. The app closes while it installs and opens again. Your settings and the "
                + "Magisk module stay as they are.");
        Button install = Ui.button(this, "Install", Ui.BUTTON_PRIMARY);
        Button cancel = Ui.cancel(this, "Cancel");
        Ui.add(body, dialogActions(install, cancel), 16);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        final boolean[] chosen = {false};
        install.setOnClickListener(v -> {
            chosen[0] = true;
            dialog.dismiss();
            installUpdate(verified);
        });
        cancel.setOnClickListener(v -> dialog.dismiss());
        dialog.setOnDismissListener(shown -> {
            if (chosen[0]) return;
            UpdateClient.clear(this);
            setUpdateBusy(false, "Update not installed.");
        });
        present(dialog, 440);
    }

    /** Root installs without another question; when that fails, Android's own installer asks. */
    private void installUpdate(UpdateClient.Verified verified) {
        setUpdateBusy(true, "Installing " + verified.version + "… The app closes and opens again.");
        updateWorker.execute(() -> {
            RootClient.Result result = root.installUpdate(verified.apk, verified.sha256);
            Map<String, String> answer = parseStatus(result.output);
            if (result.exitCode == 0 && "ok".equals(answer.get("install"))) {
                runOnUiThread(() -> setUpdateBusy(false, "Installed. Opening the new version…"));
                return;
            }
            String reason = answer.get("error");
            String fallback = null;
            try {
                UpdateClient.installWithAndroid(this, verified.apk);
            } catch (java.io.IOException | RuntimeException failed) {
                fallback = failed.getMessage() == null ? "Android's installer could not be started." : failed.getMessage();
                UpdateClient.clear(this);
            }
            final String rootReason = reason == null || reason.isEmpty() ? "root install failed" : reason;
            final String error = fallback;
            runOnUiThread(() -> {
                if (error == null) {
                    setUpdateBusy(false, "Root install did not work (" + rootReason + "). Android's installer asks next.");
                } else {
                    setUpdateBusy(false, "Not installed: " + rootReason + ". " + error);
                }
            });
        });
    }

    /** The question behind the coffee shop card. The page is opened only by its first button. */
    private void askKofi() {
        LinearLayout body = dialogBody("Saved your sanity?", "Ko-fi?");
        Button open = Ui.button(this, "Caffeine unlocked", Ui.BUTTON_PRIMARY);
        Button stay = Ui.cancel(this, "Stay decaf");
        Ui.add(body, dialogActions(open, stay), 16);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        open.setOnClickListener(v -> {
            dialog.dismiss();
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(KOFI_PAGE)));
            } catch (android.content.ActivityNotFoundException | SecurityException error) {
                notice("Nothing on this device opens web pages. The page is " + KOFI_PAGE.substring(8));
            }
        });
        stay.setOnClickListener(v -> dialog.dismiss());
        present(dialog, 380);
    }

    /** After a successful Apply or Restore that needs one: restart now, or later from the Overview page. */
    private void offerRestart(boolean restored) {
        LinearLayout body = dialogBody(restored ? "Original settings saved" : "Settings saved",
                "They load when Android starts. Restart now, or later from the Overview page. "
                + "Close your game first: a restart does not save it for you.");
        Button now = Ui.button(this, "Restart now", Ui.BUTTON_PRIMARY);
        Button later = Ui.cancel(this, "Later");
        Ui.add(body, dialogActions(now, later), 16);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        now.setOnClickListener(v -> {
            dialog.dismiss();
            perform("reboot");
        });
        later.setOnClickListener(v -> dialog.dismiss());
        present(dialog, 420);
    }

    /** Asked before Remove everything: what goes, what stays, and that a restart follows. */
    private void confirmRestore() {
        if (busy) return;
        LinearLayout body = dialogBody("Restore original settings?",
                "The app's Magisk module is switched off, the original equalizer settings are put back and Speaker EQ "
                + "is switched off. Your choices on the Tweaks page go back to off. Presets and volume curves are kept.");
        Ui.add(body, Ui.label(this, "A restart may be needed. You can set everything again afterwards.", 13, Ui.ACCENT), 8);
        Button restore = Ui.button(this, "Restore", Ui.BUTTON_DANGER);
        Button cancel = Ui.cancel(this, "Cancel");
        Ui.add(body, dialogActions(restore, cancel), 16);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        restore.setOnClickListener(v -> {
            if (volumeBarBusy) return;
            dialog.dismiss();
            perform("restore");
        });
        cancel.setOnClickListener(v -> dialog.dismiss());
        present(dialog, 460);
    }

    private void confirmRemoveAll() {
        if (busy) return;
        LinearLayout body = dialogBody("Remove everything?",
                "First the original settings are restored, as with Restore. Then the app removes everything it "
                + "placed on this device: its Magisk module, your saved choices, the backups, the Speaker EQ helper "
                + "and its journal. Last it offers to uninstall the app; if you keep it, it clears its own data, including your presets and volume curves, and closes.");
        Ui.add(body, Ui.label(this, "Export your presets first if you want to keep them. This cannot be undone. "
                + "Restart Android afterwards.", 13, Ui.ACCENT), 8);
        Button remove = Ui.button(this, "Remove everything", Ui.BUTTON_DANGER);
        Button cancel = Ui.cancel(this, "Cancel");
        Ui.add(body, dialogActions(remove, cancel), 16);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        remove.setOnClickListener(v -> {
            if (volumeBarBusy) return;
            dialog.dismiss();
            stopSample("Stopped to remove everything.");
            stopService(new Intent(this, RouteOverlayService.class));
            perform("remove-all");
        });
        cancel.setOnClickListener(v -> dialog.dismiss());
        present(dialog, 460);
        cancel.post(cancel::requestFocus);
    }

    /** The root side is gone; the app's own data goes last, which also closes the app. */
    private void finishRemoveAll() {
        LinearLayout body = dialogBody("Everything removed",
                "The module is switched off and Magisk deletes it at the next start. Settings, backups and the "
                + "Speaker EQ helper are gone. Uninstall the app now, or keep it: then it clears its own data "
                + "and closes. Restart Android afterwards to unload the audio files.");
        Button uninstall = Ui.button(this, "Uninstall app", Ui.BUTTON_PRIMARY);
        Button keep = Ui.cancel(this, "Keep app");
        Ui.add(body, dialogActions(uninstall, keep), 16);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).setCancelable(false).create();
        uninstall.setOnClickListener(v -> {
            dialog.dismiss();
            // Android asks to confirm. Uninstalling takes the app's data with it; if it is cancelled,
            // the data is cleared when the app is back on screen.
            clearDataOnReturn = true;
            // Kept on disk too: Android may recreate this screen while its confirmation is open.
            getSharedPreferences(EqPrefs.FILE, 0).edit().putBoolean(CLEAR_ON_RETURN, true).commit();
            try {
                startActivity(new Intent(Intent.ACTION_DELETE, Uri.parse("package:" + getPackageName())));
            } catch (RuntimeException unavailable) {
                clearOwnData();
            }
        });
        keep.setOnClickListener(v -> {
            dialog.dismiss();
            clearOwnData();
        });
        present(dialog, 460);
    }

    /** Set when the uninstall was offered after Remove everything; see {@link #finishRemoveAll}. */
    private boolean clearDataOnReturn;
    private static final String CLEAR_ON_RETURN = "clear_data_on_return";

    private void clearOwnData() {
        android.app.ActivityManager manager = (android.app.ActivityManager) getSystemService(ACTIVITY_SERVICE);
        if (manager == null || !manager.clearApplicationUserData()) {
            notice("The app's own data could not be cleared. Clear it in Android's app settings.");
        }
    }

    /** The main action on the left and the way out on the right, both inside the dialog. */
    private LinearLayout dialogActions(Button main, Button last) {
        LinearLayout row = Ui.row(this);
        row.addView(main, new LinearLayout.LayoutParams(-2, -2));
        row.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        row.addView(last, new LinearLayout.LayoutParams(-2, -2));
        return row;
    }

    /** Asks for a name. {@code accept} returns null once the name has been used, or says why it cannot be. */
    private void askName(String title, String note, String initial, String action,
                         java.util.function.Function<String, String> accept) {
        LinearLayout body = dialogBody(title, note);
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setText(initial);
        input.setSelectAllOnFocus(true);
        input.setTypeface(Ui.font(this, false));
        input.setTextSize(Ui.sized(17));
        input.setTextColor(Ui.TEXT);
        input.setHint("Name");
        input.setHintTextColor(Ui.FAINT);
        input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(Library.MAX_NAME)});
        input.setImeOptions(EditorInfo.IME_ACTION_DONE);
        input.setBackground(Ui.focusable(this, Ui.WELL, Ui.STROKE, 0));
        Ui.tint(input);
        input.setPadding(dp(12), dp(10), dp(12), dp(10));
        input.setContentDescription(title + ", name");
        Ui.add(body, input, 12);
        TextView problem = Ui.label(this, "", 13, Ui.ACCENT);
        problem.setVisibility(View.GONE);
        Ui.add(body, problem, 6);
        Button confirm = Ui.button(this, action, Ui.BUTTON_PRIMARY);
        Button cancel = Ui.cancel(this, "Cancel");
        Ui.add(body, dialogActions(confirm, cancel), 14);
        AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        Runnable submit = () -> {
            String refusal = accept.apply(input.getText().toString());
            if (refusal == null) {
                dialog.dismiss();
                return;
            }
            problem.setText(refusal);
            problem.setVisibility(View.VISIBLE);
        };
        confirm.setOnClickListener(v -> submit.run());
        cancel.setOnClickListener(v -> dialog.dismiss());
        input.setOnEditorActionListener((view, id, event) -> {
            submit.run();
            return true;
        });
        present(dialog, 380);
    }

    /** Rename or delete the user's own EQ presets. */
    private void manageEqPresets() {
        LinearLayout body = dialogBody("Your presets", "Saved on this device. Deleting one changes no sound.");
        ScrollView scroll = new ScrollView(this);
        scroll.setFocusable(false);
        LinearLayout rows = Ui.column(this);
        scroll.addView(rows, new ScrollView.LayoutParams(-1, -2));
        LinearLayout.LayoutParams scrollParams = new LinearLayout.LayoutParams(-1, -2, 1);
        scrollParams.topMargin = dp(8);
        body.addView(scroll, scrollParams);
        Button done = Ui.button(this, "Done", Ui.BUTTON_PRIMARY);
        LinearLayout actions = Ui.row(this);
        actions.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        actions.addView(done, new LinearLayout.LayoutParams(-2, -2));
        Ui.add(body, actions, 14);
        AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        done.setOnClickListener(v -> dialog.dismiss());
        final Runnable[] rebuild = {null};
        rebuild[0] = () -> {
            rows.removeAllViews();
            Library library = systemEqPanel.presetLibrary();
            if (library.size() == 0) {
                dialog.dismiss();
                return;
            }
            for (int index = 0; index < library.size(); index++) {
                final int entry = index;
                final String name = library.name(index);
                LinearLayout line = Ui.row(this);
                line.addView(Ui.label(this, name, 16, Ui.TEXT), new LinearLayout.LayoutParams(0, -2, 1));
                Button rename = Ui.chip(this, "Rename");
                rename.setContentDescription("Rename " + name);
                rename.setOnClickListener(v -> askName("Rename preset", "", name, "Rename", wanted -> {
                    if (!systemEqPanel.renameCustom(entry, wanted)) return "That name is empty or already used.";
                    rebuild[0].run();
                    return null;
                }));
                line.addView(rename, new LinearLayout.LayoutParams(-2, -2));
                Button remove = Ui.chip(this, "Delete");
                remove.setContentDescription("Delete " + name);
                remove.setOnClickListener(v -> {
                    systemEqPanel.deleteCustom(entry);
                    rebuild[0].run();
                    done.requestFocus();
                });
                LinearLayout.LayoutParams removeParams = new LinearLayout.LayoutParams(-2, -2);
                removeParams.setMarginStart(dp(8));
                line.addView(remove, removeParams);
                Ui.add(rows, line, index == 0 ? 0 : 8);
            }
        };
        rebuild[0].run();
        if (systemEqPanel.presetLibrary().size() > 0) present(dialog, 440);
    }

    private void perform(final String action) {
        if (busy) return;
        if ("apply".equals(action)) {
            try {
                RootClient.volumeCurveArguments(volumeMode, customVolumeCurve);
            } catch (IllegalArgumentException error) {
                notice("Edit the custom curve before applying. " + error.getMessage());
                return;
            }
        }
        final boolean volume = volumeSwitch.isChecked();
        final String selectedVolumeMode = volumeMode;
        final String selectedCustomCurve = customVolumeCurve;
        final boolean gate = gateSwitch.isChecked();
        final boolean precision = precisionSwitch.isChecked();
        final boolean periodicEq = eqPeriodicSwitch.isChecked();
        final boolean expanderLl = expanderLlSwitch.isChecked();
        final boolean expanderUll = expanderUllSwitch.isChecked();
        final boolean expanderMedia = expanderMediaSwitch.isChecked();
        final boolean ullBassBypass = ullBassBypassSwitch.isChecked();
        final boolean mediaGainUnity = mediaGainUnitySupported(status) && mediaGainUnitySwitch.isChecked();
        final boolean exactSupported = "1".equals(status.get("exact_volume_supported"));
        final boolean exactMusic = exactSupported && exactMusicSwitch.isChecked();
        final boolean exactUll = exactSupported && exactUllSwitch.isChecked();
        // Before the first check the backend keeps its saved (or the firmware's) path.
        final String gamePath = gamePathFactory(status) != null ? selectedGamePath() : null;
        final boolean usbEq = usbEqOffered(status) && usbEqSwitch.isChecked();
        final String eqMode = eqModeControl.getSelectedItemPosition() == 0 ? "off" : "aya";
        busy = true;
        headline.setText("apply".equals(action) ? "Saving your audio settings…"
                : "restore".equals(action) ? "Restoring original settings…"
                : "remove-all".equals(action) ? "Restoring, then removing everything…"
                : "reboot".equals(action) ? "Restarting device…" : "Checking this device…");
        headline.setTextColor(Ui.TEXT);
        setExplanation("reboot".equals(action) ? "The device will restart now."
                : "Waiting for the root check. Allow access in Magisk if prompted.");
        updateControls();
        final boolean verifying = "verify".equals(action);
        if (verifying) {
            verifyRunning = true;
            stopSample("Stopped for the playback check.");
            guidedPaths = "";
            verifyDetail.setText(Math.max(Sfx.quietAt(), TunePlayer.quietAt()) > android.os.SystemClock.uptimeMillis()
                    ? "Waiting a few seconds for the app's own sounds to end, so they are not found as playback."
                    : "Starting…");
            updateControls();
        }
        worker.execute(() -> {
            if (verifying) awaitQuiet();
            RootClient.Result attempt = "apply".equals(action)
                    ? root.apply(volume, gate, eqMode, precision,
                            expanderLl, expanderUll, expanderMedia, periodicEq,
                            selectedVolumeMode, selectedCustomCurve,
                            ullBassBypass, mediaGainUnity, exactMusic, exactUll, gamePath, usbEq)
                    : verifying ? guidedChecks() : root.run(action);
            // A check that found the audio backend busy for a moment tries again by itself.
            for (int again = 0; verifying && again < 4 && audioBusy(attempt); again++) {
                // Each path's sample has been closed by now; this repeats only the tweaks read.
                pause(1500);
                attempt = root.run(action);
            }
            final RootClient.Result result = attempt;
            // RootClient refuses every later command once the folders are gone.
            final boolean removedAll = "remove-all".equals(action) && RootClient.removedEverything();
            runOnUiThread(() -> {
                if (verifying) Sfx.mute(false);
                if (isFinishing() || isDestroyed()) return;
                busy = false;
                verifyRunning = false;
                Map<String, String> parsed = parseStatus(result.output);
                status.remove("success");
                status.remove("error");
                status.remove("operation_busy");
                if (parsed.containsKey("root")) {
                    status.clear();
                    status.putAll(parsed);
                } else {
                    // A backend error is distinct from su refusing to start the command.
                    // Preserve the last inspection for recovery until the user refreshes.
                    if (result.exitCode != 0 && !parsed.containsKey("success")) status.clear();
                    status.putAll(parsed);
                }
                appendReport(action, result);
                boolean succeeded = result.exitCode == 0 && "1".equals(parsed.get("success"));
                boolean restoring = "restore".equals(action) || "remove-all".equals(action);
                if (succeeded && (!configurationLoaded || "apply".equals(action) || restoring)) {
                    readRequestedSelections(action);
                }
                if (succeeded && restoring) {
                    // The themed volume bar goes off with the rest: the backend took its entry out of
                    // Android's list, and a service still running is stopped here (no root needed).
                    VolumeBarService.stopRunning();
                    getSharedPreferences(VolumeBar.PREFS, MODE_PRIVATE).edit()
                            .putBoolean(VolumeBar.WANTED, false).apply();
                    volumeBarKnown = false;
                    volumeBarSetting = true;
                    volumeBarSwitch.setChecked(false);
                    volumeBarSetting = false;
                    // Original settings include no speaker EQ after the next restart.
                    getSharedPreferences(EqPrefs.FILE, 0).edit().putBoolean(EqPrefs.ON_INTENT, false).apply();
                }
                renderStatus(action, result);
                if (verifying) {
                    verifySummary = verifySummaryOf(result, parsed);
                    verifyDetail.setText(verifySummary);
                }
                updateControls();
                if (systemEqPanel != null && !removedAll && !"1".equals(parsed.get("operation_busy"))) systemEqPanel.refresh();
                if ("remove-all".equals(action)) {
                    if (!succeeded) notice(headline.getText() + ". " + explanation.getText());
                    else if ("1".equals(parsed.get("removed"))) finishRemoveAll();
                    else offerRestart(true);
                } else if ("apply".equals(action) || "restore".equals(action)) {
                    // The result is shown on the Overview page; say it here too, where the button is.
                    if (!succeeded) notice(headline.getText() + ". " + explanation.getText());
                    else if ("1".equals(status.get("reboot_required"))) offerRestart("restore".equals(action));
                    else notice("restore".equals(action) ? "Original settings restored." : "Applied. No restart is needed.");
                }
            });
        });
    }

    static Map<String, String> parseStatus(String output) {
        Map<String, String> values = new LinkedHashMap<>();
        for (String line : output.split("\\r?\\n")) {
            int separator = line.indexOf('=');
            if (separator <= 0) continue;
            String key = line.substring(0, separator).trim();
            if (key.matches("[a-z][a-z0-9_]*")) {
                values.put(key, line.substring(separator + 1).trim());
            }
        }
        return values;
    }

    private void readRequestedSelections(String action) {
        if (status.containsKey("volume_custom_curve")) {
            customVolumeCurve = value("volume_custom_curve", "");
        }
        if (status.containsKey("volume_mode")) {
            volumeMode = "custom".equals(status.get("volume_mode")) ? "custom" : "recommended";
            volumeModeControl.setSelection("custom".equals(volumeMode) ? 1 : 0);
        }
        if (status.containsKey("precision_requested")) {
            precisionSwitch.setChecked("1".equals(status.get("precision_requested")));
        }
        if (status.containsKey("eq_periodic_requested")) {
            eqPeriodicSwitch.setChecked("1".equals(status.get("eq_periodic_requested")));
        }
        if (status.containsKey("expander_ll_requested") || status.containsKey("expander_requested")) {
            expanderLlSwitch.setChecked("1".equals(value("expander_ll_requested",
                    value("expander_requested", "0"))));
        }
        if (status.containsKey("expander_ull_requested")) {
            expanderUllSwitch.setChecked("1".equals(status.get("expander_ull_requested")));
        }
        if (status.containsKey("expander_media_requested")) {
            expanderMediaSwitch.setChecked("1".equals(status.get("expander_media_requested")));
        }
        if (status.containsKey("ull_bass_bypass_requested")) {
            ullBassBypassSwitch.setChecked("1".equals(status.get("ull_bass_bypass_requested")));
        }
        if (status.containsKey("media_gain_unity_requested")) {
            mediaGainUnitySwitch.setChecked("1".equals(status.get("media_gain_unity_requested")));
        }
        if (status.containsKey("exact_volume_music_requested")) {
            exactMusicSwitch.setChecked("1".equals(status.get("exact_volume_music_requested")));
        }
        if (status.containsKey("exact_volume_ull_requested")) {
            exactUllSwitch.setChecked("1".equals(status.get("exact_volume_ull_requested")));
        }
        if (status.containsKey("usb_eq_requested")) usbEqSwitch.setChecked("1".equals(status.get("usb_eq_requested")));
        if (status.containsKey("game_path_requested")) {
            gamePathControl.setSelection("primary".equals(status.get("game_path_requested")) ? 1 : 0);
        }
        // A first inspection describes the untouched device, not the recommended selections.
        if ("absent".equals(value("module", "absent"))
                && !"apply".equals(action) && !"restore".equals(action) && !"remove-all".equals(action)) {
            if ("1".equals(status.get("root"))) configurationLoaded = true;
            return;
        }
        if (status.containsKey("volume_requested")) {
            volumeSwitch.setChecked("1".equals(status.get("volume_requested")));
        }
        if (status.containsKey("gate_requested")) {
            gateSwitch.setChecked("1".equals(status.get("gate_requested")));
        }
        String desired = value("eq_desired", value("eq_mode", ""));
        if ("off".equals(desired) || "aya".equals(desired)) {
            eqModeControl.setSelection("off".equals(desired) ? 0 : 1);
        }
        if ("1".equals(status.get("root"))) configurationLoaded = true;
    }

    private void renderStatus(String action, RootClient.Result result) {
        boolean failed = result.exitCode != 0 || "0".equals(status.get("success"));
        boolean precisionMismatch = "format_mismatch".equals(status.get("precision_state"));
        String firmware = value("firmware", "");
        String deviceLabel = value("device_label", "");
        String device = firmware.isEmpty() ? deviceLabel
                : (deviceLabel.isEmpty() ? "Firmware" : deviceLabel) + " · " + firmware
                + ("1".equals(status.get("firmware_testing")) ? " · Testing" : "");
        deviceLine.setText(device.isEmpty() ? "Device not identified" : device);
        String message;
        String detail;
        if (result.timedOut) {
            message = "The check took too long";
            detail = "Refresh to confirm the device state before trying the operation again.";
        } else if ("1".equals(status.get("operation_busy")) && "0".equals(status.get("success"))) {
            message = "Another audio operation is busy";
            detail = "This operation did not start. Your selections are kept. Tap Refresh to check again.";
        } else if ("0".equals(status.get("root"))
                || (!status.containsKey("root") && failed && !status.containsKey("success"))) {
            message = "Root access is needed";
            detail = "Grant " + APP_NAME + " root access in Magisk, then tap Refresh."
                    + (status.containsKey("error") ? "\n" + status.get("error") : "");
        } else if ("remove-all".equals(action) && !failed) {
            boolean removed = "1".equals(status.get("removed"));
            message = removed ? "Everything removed. Restart required." : "Original settings saved. Restart required.";
            detail = removed ? "Everything this app placed on the device was removed. Restart Android to unload "
                    + "the audio files; Magisk deletes the module then."
                    : "The quiet speaker profile is still loaded. Restart Android, then use Remove everything again.";
        } else if ("restore".equals(action) && !failed) {
            message = "1".equals(status.get("reboot_required"))
                    ? "Original settings saved. Restart required." : "Original settings restored";
            detail = "The original configuration saved by this app has been restored."
                    + ("1".equals(status.get("reboot_required"))
                    ? " Restart to finish restoring the audio configuration." : "");
        } else if ("0".equals(status.get("supported"))) {
            message = "This device is not supported";
            detail = value("error", value("support_reason", "This firmware has not been verified for these audio changes."));
            detail += " Use Export compatibility report in Diagnostics to help check support.";
            if ("1".equals(status.get("can_restore"))) {
                detail += " You can still restore the original configuration saved by this app.";
            }
        } else if ("0".equals(status.get("magisk"))) {
            message = "Magisk is required";
            detail = "Root is available, but Magisk is needed to install the persistent audio configuration.";
        } else if (failed) {
            message = "The operation did not complete";
            detail = value("error", "Open Diagnostics for the details, then refresh the current state.");
        } else if ("0".equals(status.get("module_current"))) {
            // Before "not loaded": after an update that is the reason the files differ, not a lost module.
            message = "The app was updated. Apply and restart.";
            detail = updateReason(status);
        } else if (savedNotLoaded(status)) {
            message = "Saved tweaks are not loaded";
            detail = notLoadedReason(status);
        } else if ("1".equals(status.get("reboot_required"))) {
            message = "Settings saved. Restart required.";
            detail = "The saved configuration will take effect after a restart.";
        } else if ("reboot".equals(action)) {
            message = "Restart requested";
            detail = "Open " + APP_NAME + " after the device starts to check the configuration.";
        } else if (precisionMismatch) {
            message = "24-bit output mismatch";
            detail = "The active output does not match the requested 24-bit configuration. Open Diagnostics for the detected format.";
        } else if (!status.containsKey("root")) {
            message = "Could not read device status";
            detail = "Open Diagnostics for details, then tap Refresh.";
        } else {
            message = "apply".equals(action) ? "Audio settings applied" : "Audio configuration checked";
            // Nothing more to say when the check found everything as expected.
            detail = "";
        }
        boolean attention = failed || "0".equals(status.get("supported"))
                || "0".equals(status.get("magisk")) || precisionMismatch || "0".equals(status.get("module_current"));
        headline.setText(message);
        headline.setTextColor(attention ? Ui.ACCENT : Ui.TEXT);
        statusLevel = attention || "1".equals(status.get("reboot_required")) ? LEVEL_ATTENTION
                : status.containsKey("root") ? LEVEL_ACTIVE : LEVEL_NEUTRAL;
        if ("1".equals(status.get("media_muted_for_gain_return"))) {
            detail += " Media was muted to avoid a sudden increase when normal speaker gain returns.";
        }
        setExplanation(detail.trim());
        renderTiles();
        renderFacts();
    }

    // Short state names for the overview. "Set" means present in the loaded
    // configuration; only states the backend verified during playback say so.
    private static String volumeDescription(String state) {
        switch (state) {
            case "original": return "Original curve";
            case "configured": return "Fixed curve set";
            case "fixed_verified": return "Fixed curve · verified";
            case "custom_configured": return "Custom curve set";
            case "custom_verified": return "Custom curve · verified";
            case "firmware_fixed":
            case "firmware_fixed_verified": return "Built into this firmware";
            case "pending": return "Waiting for restart";
            default: return "Not verified";
        }
    }

    private static String gateDescription(String state) {
        switch (state) {
            case "unsupported": return "Not applicable to this device";
            case "original": return "Original";
            case "configured_off": return "Off · set successfully";
            case "off_clock_verified": return "Off · verified";
            case "clock_on": return "Detector clock is on";
            case "idle": return "Idle · check during playback";
            default: return "Not verified";
        }
    }

    private static String precisionDescription(String state) {
        switch (state) {
            case "unsupported": return "Not applicable to this device";
            case "original": return "Original";
            case "configured": return "24-bit set";
            case "pending": return "Waiting for restart";
            case "verified_pcm24": return "24-bit · verified in playback";
            case "format_mismatch": return "Playback is not 24-bit";
            default: return "Not verified";
        }
    }

    /** The loaded file, then what the Speaker EQ helper last read of the path's expander during playback. */
    static String expanderDescription(String state, LiveDsp.Reading live) {
        switch (state) {
            case "original":
                if (live == LiveDsp.Reading.ACTIVE) return "Set, but the DSP disagrees";
                return live == LiveDsp.Reading.FACTORY ? "Original · read from DSP" : "Original";
            case "configured":
                if (live == LiveDsp.Reading.FACTORY) return "Set, but the DSP disagrees";
                return live == LiveDsp.Reading.ACTIVE ? "Off · read from DSP" : "Off · set successfully";
            case "pending": return "Waiting for restart";
            default: return "Not verified";
        }
    }

    /** An exact-volume tile: the loaded resource manager file, or why the switch is not available. */
    static String exactVolumeDescription(Map<String, String> status, String key) {
        if (!"1".equals(status.get("exact_volume_supported"))) {
            return status.containsKey("exact_volume_supported") ? "Not available here" : "Not verified";
        }
        String state = status.get(key);
        if (state == null) return "Not verified";
        switch (state) {
            case "original": return "Original";
            case "configured": return "On · set successfully";
            case "pending": return "Waiting for restart";
            case "unsupported": return "Not available here";
            default: return "Not verified";
        }
    }

    private static String eqDescription(String state) {
        if ("off".equals(state)) return "Inactive";
        if ("on".equals(state)) return "Active";
        return "Not verified";
    }

    /** The device has a Media level option and its backend offers it: every known device. */
    static boolean mediaGainUnitySupported(Map<String, String> values) {
        return knownDevice(values.get("device_profile"))
                && "1".equals(values.get("media_gain_unity_supported"));
    }

    /** Only the FIT Elite's backend reports the speaker mixer options (idle detector) as absent. */
    static boolean gateSupported(Map<String, String> values) {
        return !("fitelite".equals(values.get("device_profile")) && "0".equals(values.get("mixer_supported")));
    }

    /** Only the FIT Elite's backend reports the 24-bit option as absent. */
    static boolean precisionSupported(Map<String, String> values) {
        return !("fitelite".equals(values.get("device_profile")) && "0".equals(values.get("precision_supported")));
    }

    /** The devices the app has calibration files for. */
    static boolean knownDevice(String device) {
        return "evo".equals(device) || "dmg".equals(device) || "smini".equals(device) || "fitelite".equals(device)
                || "ace".equals(device) || "s2pro".equals(device) || "ds".equals(device);
    }

    /** On the S mini the bass switch also takes the factory bass cut off the game (Primary) path. */
    static String ullBassSummary(String device) {
        if ("fitelite".equals(device)) return "Removes the factory bass cut of the low latency (Primary) path.";
        if ("s2pro".equals(device)) {
            return "Removes the factory bass cut for games and the whole factory tuning filter of the Media path.";
        }
        return "smini".equals(device)
                ? "Removes the factory bass cut on ultra-low-latency audio and on the game path."
                : "Removes the factory bass cut on both speakers for ultra-low-latency audio.";
    }

    /** On the FIT Elite the switch removes the Primary high-pass: ULL has no filter there. */
    static String ullBassTitle(String device) {
        if ("s2pro".equals(device)) return "Disable factory cuts";
        return "fitelite".equals(device) ? "Disable Primary bass cut" : "Disable ULL bass cut";
    }

    /** The FIT Elite has no ULL bass cut, no 24-bit output and no idle detector: those are not named there. */
    static String verifyHelp(String device) {
        String checks = "fitelite".equals(device)
                ? "the expanders, the Primary bass and Media volume changes and the volume curve"
                : "the expanders, the ULL bass and Media volume changes, 24-bit output, the idle detector and the "
                        + "volume curve";
        return "Plays the app's sample, muted, on the Primary, ULL and Media speaker paths in turn, and checks "
                + "during each that the tweaks from the Tweaks page are really in effect: " + checks
                + ". It reads only. The results also appear on the Overview page.";
    }

    static String ullBassTileName(String device) {
        if ("s2pro".equals(device)) return "Factory cuts";
        return "fitelite".equals(device) ? "Primary bass cut" : TILE_NAMES[TILE_ULL_BASS];
    }

    static String ullBassTileHelp(String device) {
        if ("s2pro".equals(device)) return "The factory bass cuts for games and the tuning filter of the Media path.";
        return "fitelite".equals(device) ? "The factory bass cut on the low latency (Primary) path."
                : TILE_HELP[TILE_ULL_BASS];
    }

    static String ullBassHelp(String device) {
        if ("fitelite".equals(device)) {
            return "On this device ultra-low-latency audio, which games use, has no bass cut. The low latency "
                    + "(Primary) path, used by system sounds, some apps, and games when the game path is set to "
                    + "Primary, has a factory high-pass filter: about −12 dB at 200 Hz and −35 dB at 30 Hz. On takes "
                    + "it away. Experimental: start at a low volume. Needs Apply and a restart, also to switch it "
                    + "off again.";
        }
        if ("s2pro".equals(device)) {
            return "The factory tuning removes bass on ultra-low-latency audio, which games use, cuts about 8 dB "
                    + "below 250 Hz on the low latency (Primary) path, and runs the Media path, which music and "
                    + "video players use, through a tuning filter: about 8 dB less below 250 Hz, dips near 500 Hz "
                    + "and 1 kHz, a 6 dB notch at 4 kHz and 8 dB less above 8 kHz. On takes all of it away, so the "
                    + "speakers play flat and the Speaker EQ does the shaping. Experimental: much more bass and "
                    + "treble, so start at a low volume. Needs Apply and a restart, also to switch it off again.";
        }
        return "smini".equals(device)
                ? "The factory tuning removes bass on ultra-low-latency audio, and on the game path (native "
                        + "Android games, RetroArch) it cuts about 10 dB below 300 Hz. On takes both cuts away, so "
                        + "those apps sound as full as music. Experimental: games get much more bass, so start at a "
                        + "low volume. Needs Apply and a restart, also to switch it off again."
                : "The factory tuning removes bass on ultra-low-latency audio, on both speakers. On takes that cut "
                        + "away, so those apps sound as full as the others. Experimental. Needs Apply and a restart, "
                        + "also to switch it off again.";
    }

    static String mediaGainSummary(String device) {
        if ("fitelite".equals(device)) {
            return "Removes the factory −3.5 dB reduction of the Media path and −6 dB of the low latency path.";
        }
        if ("ace".equals(device)) return "Removes the factory −1 dB reduction of the Media paths.";
        if ("s2pro".equals(device)) return "Removes the factory −4.5 dB reduction of the Media path.";
        if ("ds".equals(device)) return "Removes the factory −5.5 dB reduction of the Media path.";
        return "smini".equals(device)
                ? "Removes the factory −3 dB reduction of the Media path and −6 dB of the game path."
                : mediaGainSummary("dmg".equals(device));
    }

    static String mediaGainHelp(String device) {
        if ("fitelite".equals(device)) {
            return "The factory tuning plays the Media path, which music and video players use, through a −3.5 dB "
                    + "gain block, and the low latency (Primary) path through a −6 dB filter pregain. On sets both "
                    + "to 0 dB, so they are louder at the same volume step. Games on ultra-low latency are not "
                    + "changed. Experimental: it is there to be listened to, at high volume as well. Needs Apply "
                    + "and a restart, also to switch it off again.";
        }
        if ("ace".equals(device)) {
            return "The factory tuning plays the Media paths, which music and video players use, through a −1 dB "
                    + "gain block. On sets it to 0 dB, so music is slightly louder at the same volume step. "
                    + "Experimental. Needs Apply and a restart, also to switch it off again.";
        }
        if ("s2pro".equals(device)) {
            return "The factory tuning plays the Media path, which music and video players use, through a −4.5 dB "
                    + "gain block. On sets it to 0 dB, so music is louder at the same volume step. Games are not "
                    + "changed. Experimental: it is there to be listened to, at high volume as well. Needs Apply "
                    + "and a restart, also to switch it off again.";
        }
        if ("ds".equals(device)) {
            return "The factory tuning plays the Media path, which music and video players use, through a −5.5 dB "
                    + "gain block. On sets it to 0 dB, so music is louder at the same volume step. Games are not "
                    + "changed. Experimental: it is there to be listened to, at high volume as well. Needs Apply "
                    + "and a restart, also to switch it off again.";
        }
        return "smini".equals(device)
                ? "The factory tuning plays the Media path, which music and video players use, through a −3 dB "
                        + "gain block, and the game path (native Android games, RetroArch) through a −6 dB filter "
                        + "pregain. On sets both to 0 dB, so music and games are louder at the same volume step. "
                        + "Experimental: it is there to be listened to, at high volume as well. Needs Apply and a "
                        + "restart, also to switch it off again."
                : mediaGainHelp("dmg".equals(device));
    }

    /** What the Media volume switch removes; the two devices are tuned differently. */
    static String mediaGainSummary(boolean dmg) {
        return dmg ? "Removes the factory −4 dB and −6 dB reductions of the Media path."
                : "Removes the factory −10 / −4 / −3 dB overall reductions.";
    }

    static String mediaGainHelp(boolean dmg) {
        return dmg
                ? "The factory tuning plays the Media path, which music and video players use, about 10 dB below "
                        + "games: a −4 dB gain block and a −6 dB pregain in its filter stage. On sets both to 0 dB, "
                        + "so Media is as loud as the other paths at the same volume step. Experimental: it is "
                        + "there to be listened to, at high volume as well. Needs Apply and a restart, also to "
                        + "switch it off again."
                : "The factory tuning lowers the media paths by 10, 4 and 3 dB. On sets them to 0 dB, so music "
                        + "is louder at the same volume step. Experimental. Needs Apply and a restart.";
    }

    /**
     * What the one button of the Overview box does: "apply_restart" after an app update, "apply"
     * when the module no longer holds the saved tweaks, "reboot" when a restart loads them, and
     * "inspect" (Refresh) when nothing is owed or the device cannot take the step.
     */
    static String overviewAction(Map<String, String> values) {
        boolean root = "1".equals(values.get("root"));
        boolean eligible = root && "1".equals(values.get("supported")) && "1".equals(values.get("magisk"));
        if (eligible && "0".equals(values.get("module_current"))) return "apply_restart";
        if (eligible && savedNotLoaded(values)) return "apply";
        if (root && "1".equals(values.get("reboot_required")) && !savedNotLoaded(values)
                && !"0".equals(values.get("module_current"))) return "reboot";
        return "inspect";
    }

    /** Why Apply and restart is needed after an update, with the 0.8.1 calibration change named when it is the cause. */
    static String updateReason(Map<String, String> values) {
        String reason = "Your tweaks still run with the files of the previous version. This version writes them "
                + "differently, so a restart alone does not load them.";
        try {
            int mounted = Integer.parseInt(String.valueOf(values.get("expander_mounted_mask")));
            int desired = Integer.parseInt(String.valueOf(values.get("expander_desired_mask")));
            if ((mounted & 32) == 0 && (desired & 32) != 0) {
                reason += " Exact volume for low latency games now also loads a speaker calibration that stops the "
                        + "pop when a game comes back from the background.";
            }
        } catch (NumberFormatException unknown) {
            // No masks in the status: the general reason stands.
        }
        return reason + " Apply and restart writes your saved choices again, then this box offers the restart.";
    }

    /** The applied module still carries the backend or start-up scripts of an older build. */
    private static boolean moduleOutdated(Map<String, String> status) {
        return "0".equals(status.get("module_current"));
    }

    /**
     * True when the loaded audio files differ from the saved choices although nothing was applied
     * since the device started. A restart has not loaded them, and another will not: the app's
     * Magisk module does not hold them any more.
     */
    static boolean savedNotLoaded(Map<String, String> values) {
        return "1".equals(values.get("reboot_required")) && "1".equals(values.get("saved_not_loaded"));
    }

    /** Why the saved tweaks are not loaded, and what brings them back. */
    static String notLoadedReason(Map<String, String> values) {
        String module = String.valueOf(values.get("module"));
        String cause = "absent".equals(module) ? "The app's Magisk module is missing"
                : "disabled".equals(module) ? "The app's Magisk module is switched off or marked for removal in Magisk"
                : "conflict".equals(module) ? "Another module uses this app's module name"
                : "The app's Magisk module does not hold your saved tweaks; it was changed or replaced, for "
                + "example by the stock starter module";
        return cause + ", so a restart cannot load them. Press Apply selections to write them again, then restart.";
    }

    /**
     * Saved choice, then what is known of the running DSP. "Active" needs a readback of the
     * filter stage by the Speaker EQ helper during playback on that path; without one the tile
     * says the file is loaded and not verified live. partial: the readback covers one part of
     * the switch only (the DMG Media pregain, not its gain block).
     */
    static String factoryDspDescription(String state, boolean requested, String changedLabel,
                                        LiveDsp.Reading live, boolean partial) {
        // What is loaded first, in plain words; the saved choice only when it is not the loaded one.
        String changed = Character.toUpperCase(changedLabel.charAt(0)) + changedLabel.substring(1);
        String read = partial ? "part read from DSP" : "read from DSP";
        switch (state) {
            case "original":
                if (live == LiveDsp.Reading.ACTIVE) return "Factory · set, but the DSP disagrees";
                return "Factory" + (live == LiveDsp.Reading.FACTORY ? " · " + read : "")
                        + (requested ? " · " + changedLabel + " saved, not loaded" : "");
            case "configured":
                if (live == LiveDsp.Reading.FACTORY) return changed + " · set, but the DSP disagrees";
                return changed + (live == LiveDsp.Reading.ACTIVE ? " · " + read : " · set successfully")
                        + (requested ? "" : " · factory saved, not loaded");
            case "pending": return (requested ? changed : "Factory") + " · Restart required";
            default: return "Not verified";
        }
    }

    /** A readback that contradicts the loaded file needs attention; otherwise the file's level. */
    static int factoryDspLevel(String state, LiveDsp.Reading live) {
        if ("original".equals(state) && live == LiveDsp.Reading.ACTIVE
                || "configured".equals(state) && live == LiveDsp.Reading.FACTORY) return LEVEL_ATTENTION;
        return levelOf(state);
    }

    /**
     * The faders of the app's mark move while a request to the device is running: reading or
     * changing the Speaker EQ or the Headphone EQ, applying tweaks, a check. The mark is in the menu, and in the
     * full-screen editor while that is open.
     */
    private void showWorking() {
        boolean working = busy || (systemEqPanel != null && systemEqPanel.working())
                || (headphoneEqPanel != null && headphoneEqPanel.working());
        if (railMark != null) railMark.setWorking(working);
        if (editorMark != null) editorMark.setWorking(working);
    }

    private void updateControls() {
        showWorking();
        if (inspectButton == null) return;
        boolean eligible = "1".equals(status.get("root"))
                && "1".equals(status.get("supported")) && "1".equals(status.get("magisk"));
        progress.setVisibility(busy ? View.VISIBLE : View.GONE);
        statusDot.setVisibility(busy ? View.GONE : View.VISIBLE);
        Ui.tintDot(statusDot, statusLevel == LEVEL_ATTENTION ? Ui.WARNING
                : statusLevel == LEVEL_ACTIVE ? Ui.ACCENT : Ui.IDLE);
        inspectButton.setEnabled(!busy);
        if (showOverlayButton != null) showOverlayButton.setEnabled("1".equals(status.get("root")));
        // A check in progress keeps its button, and with it the gamepad's place on the page; a second press does nothing.
        routeButton.setText(routeChecking ? "Checking…" : "Check route");
        verifyButton.setText(verifyRunning ? "Verifying…" : "Verify tweaks");
        verifyButton.setEnabled(verifyRunning || (!busy && "1".equals(status.get("root"))));
        // Only with the saved selections read: otherwise Apply would send the switches' defaults.
        applyButton.setEnabled(!busy && eligible && configurationLoaded);
        updateRecoveryButtons();
        boolean firmwareVolumeCurve = "1".equals(status.get("volume_builtin"));
        boolean customCurve = "custom".equals(volumeMode);
        boolean evo = "evo".equals(status.get("device_profile"));
        boolean smini = "smini".equals(status.get("device_profile"));
        boolean fit = "fitelite".equals(status.get("device_profile"));
        // Pocket DS: games play on the Primary path at the factory, as on the DMG 0303 and the S mini.
        boolean ds = "ds".equals(status.get("device_profile"));
        if (eqPlainSwitch != ds) {
            eqPlainSwitch = ds;
            eqModeDescription.setText(eqModeText(eqModeControl.getSelectedItemPosition()));
            Help.set(eqModeControl, "Ayaneo Equalizer", eqModeHelp());
        }
        // S2 Pro: games open the ultra-low-latency path at the factory, as on the FIT Elite.
        boolean ullGames = fit || "s2pro".equals(status.get("device_profile"));
        if (customCurve && customVolumeCurve.isEmpty() && knownDevice(status.get("device_profile"))) {
            customVolumeCurve = recommendedVolumeCurve();
        }
        if (firmwareVolumeCurve && !customCurve) volumeSwitch.setChecked(false);
        volumeSwitch.setEnabled(!busy && (!firmwareVolumeCurve || customCurve));
        volumeOptionDescription.setText(customCurve
                ? "Your own speaker levels. Step 0 stays muted."
                : firmwareVolumeCurve
                ? "Already provided by this firmware."
                : evo ? "Recommended · Quieter first step; even 4 dB steps from −56 to 0 dB."
                : "Recommended · Smoother volume steps at low levels.");
        volumeModeControl.setEnabled(!busy);
        editCurveButton.setEnabled(!busy);
        String shownCurve = customCurve ? customVolumeCurve : recommendedVolumeCurve();
        String[] curveLevels = shownCurve.split(",", -1);
        curvePreview.setCurve(curveLevels.length == 15 ? shownCurve : "");
        curvePreview.setDimmed(!volumeSwitch.isChecked());
        customCurveSummary.setText(curveLevels.length == 15
                ? "Step 1: " + curveLevels[0].replace('-', '−') + " dB · Step 15: "
                        + curveLevels[14].replace('-', '−') + " dB"
                        + (firmwareVolumeCurve && !customCurve ? " · built into this firmware" : "")
                : "Choose Edit custom curve to set your levels.");
        expanderLlDescription.setText(ullGames
                ? "System sounds and apps using low latency output."
                : evo || smini
                ? "Native Android games, RetroArch. Covers fallback processing; volume profiles already disable it."
                : "Recommended · Native Android games, RetroArch.");
        expanderUllDescription.setText(ullGames
                ? "Recommended · Native Android games, GameNative, RetroArch."
                : "0303".equals(status.get("firmware_profile")) || smini || ds
                ? "For apps using ultra-low-latency output."
                : evo ? "GameNative. Paths depend on app audio settings."
                : "Recommended · GameNative.");
        expanderMediaDescription.setText(evo
                ? "Google Music, Poweramp. Covers all three media paths."
                : "Google Music, Poweramp. Paths depend on app audio settings.");
        boolean gateSupported = gateSupported(status);
        boolean precisionSupported = precisionSupported(status);
        if (!gateSupported) gateSwitch.setChecked(false);
        if (!precisionSupported) precisionSwitch.setChecked(false);
        gateSwitch.setEnabled(!busy && gateSupported);
        precisionSwitch.setEnabled(!busy && precisionSupported);
        outputCard.setVisibility(gateSupported || precisionSupported ? View.VISIBLE : View.GONE);
        eqPeriodicSwitch.setEnabled(!busy);
        expanderLlSwitch.setEnabled(!busy);
        expanderUllSwitch.setEnabled(!busy);
        expanderMediaSwitch.setEnabled(!busy);
        ullBassBypassSwitch.setEnabled(!busy && eligible && knownDevice(status.get("device_profile")));
        boolean mediaGainSupported = mediaGainUnitySupported(status);
        String mediaDevice = status.get("device_profile");
        mediaGainDescription.setText(mediaGainSummary(mediaDevice));
        ullBassDescription.setText(ullBassSummary(mediaDevice));
        ullBassBypassSwitch.setText(ullBassTitle(mediaDevice));
        Help.set(ullBassBypassSwitch, ullBassTitle(mediaDevice), ullBassHelp(mediaDevice));
        if (verifyButton != null) Help.set(verifyButton, "Verify tweaks", verifyHelp(mediaDevice));
        if (tileLabels[TILE_ULL_BASS] != null) {
            tileLabels[TILE_ULL_BASS].setText(ullBassTileName(mediaDevice));
            Help.set(tileViews[TILE_ULL_BASS], ullBassTileName(mediaDevice), ullBassTileHelp(mediaDevice)
                    + " A opens the page where it is set.");
        }
        Help.set(mediaGainUnitySwitch, "Remove Media volume reduction", mediaGainHelp(mediaDevice));
        mediaGainOption.setVisibility(mediaGainSupported ? View.VISIBLE : View.GONE);
        mediaGainUnitySwitch.setEnabled(!busy && eligible && mediaGainSupported);
        boolean factoryDspDraft = ullBassBypassSwitch.isChecked()
                != "1".equals(status.get("ull_bass_bypass_requested"))
                || (mediaGainSupported && mediaGainUnitySwitch.isChecked()
                    != "1".equals(status.get("media_gain_unity_requested")));
        factoryDspSelectionSummary.setText("Factory DSP changes selected. Tap Apply selections, then restart.");
        factoryDspSelectionSummary.setVisibility(factoryDspDraft ? View.VISIBLE : View.GONE);
        boolean exactSupported = "1".equals(status.get("exact_volume_supported"));
        exactMusicSwitch.setEnabled(!busy && eligible && exactSupported);
        exactUllSwitch.setEnabled(!busy && eligible && exactSupported);
        String exactNote = exactVolumeNote(status, exactMusicSwitch.isChecked(), exactUllSwitch.isChecked());
        exactVolumeNote.setText(exactNote);
        exactVolumeNote.setVisibility(exactNote.isEmpty() ? View.GONE : View.VISIBLE);
        usbEqCard.setVisibility(usbEqOffered(status) ? View.VISIBLE : View.GONE);
        usbEqSwitch.setEnabled(!busy && eligible && usbEqOffered(status));
        String usbEqSaid = usbEqNote(status, usbEqSwitch.isChecked());
        usbEqNote.setText(usbEqSaid);
        usbEqNote.setVisibility(usbEqSaid.isEmpty() ? View.GONE : View.VISIBLE);
        // Offered on the S2 Pro and the S mini. Anywhere else the card shows only while the service is switched on
        // (after a firmware or GameWindow update, say), and then only to switch it off.
        boolean volumeBarOffered = volumeBarOffered(status);
        boolean volumeBarListed = VolumeBarService.listed(this);
        // The service works only where the app has seen a device the bar is offered on.
        if (status.get("device_profile") != null) {
            // The visualiser trial: offered where the backend names a device it is tried on.
            boolean visualiser = VisualiserEngine.onTrial(status.get("device_profile"));
            android.content.SharedPreferences eqPrefs = getSharedPreferences(EqPrefs.FILE, MODE_PRIVATE);
            // The overlay service reads this: whether the Headphone EQ's two files are loaded.
            if (eqPrefs.getBoolean(HeadphoneEqPanel.READY, false) != usbEqConfigured(status)) {
                eqPrefs.edit().putBoolean(HeadphoneEqPanel.READY, usbEqConfigured(status)).apply();
            }
            if (eqPrefs.getBoolean(VisualiserEngine.TRIAL, false) != visualiser) {
                eqPrefs.edit().putBoolean(VisualiserEngine.TRIAL, visualiser).apply();
            }
            visualiserCard.setVisibility(visualiser ? View.VISIBLE : View.GONE);
            // The Headphone EQ: its choice on the Equalizer page shows once both of its files are loaded.
            boolean headphoneEq = usbEqConfigured(status);
            if (eqOutputModes != null && (eqOutputModes.getVisibility() == View.VISIBLE) != headphoneEq) {
                eqOutputModes.setVisibility(headphoneEq ? View.VISIBLE : View.GONE);
                if (headphoneEq) followEqOutput(); else eqOutputModes.check(eqOutputSpeakers.getId());
                showEqOutput(headphoneEq && eqOutputModes.getCheckedRadioButtonId() == eqOutputHeadphones.getId());
            }
            android.content.SharedPreferences bar = getSharedPreferences(VolumeBar.PREFS, MODE_PRIVATE);
            boolean device = volumeBarDevice(status);
            if (bar.getBoolean(VolumeBar.OFFERED, false) != device) bar.edit().putBoolean(VolumeBar.OFFERED, device).apply();
            // The Pocket DMG's dial: the service follows the volume there and keeps the bar on the right.
            boolean dial = device && VolumeBar.dial(status.get("device_profile"));
            if (bar.getBoolean(VolumeBar.DIAL, false) != dial) bar.edit().putBoolean(VolumeBar.DIAL, dial).apply();
            boolean twoScreens = device && VolumeBar.twoScreens(status.get("device_profile"));
            if (bar.getBoolean(VolumeBar.TWO_SCREENS, false) != twoScreens) bar.edit().putBoolean(VolumeBar.TWO_SCREENS, twoScreens).apply();
            volumeBarDial = dial;
            showVolumeBarPosition();
            if (dial) wheelStripTheme();
        }
        volumeBarCard.setVisibility(volumeBarShown(volumeBarOffered, volumeBarListed) ? View.VISIBLE : View.GONE);
        volumeBarSwitch.setEnabled(!busy && !volumeBarBusy
                && (volumeBarOffered ? volumeBarKnown : volumeBarSwitch.isChecked()));
        volumeBarPosition.setEnabled(volumeBarOffered);
        if (!volumeBarOffered && !volumeBarBusy) {
            volumeBarSetting = true;
            volumeBarSwitch.setChecked(volumeBarListed);
            volumeBarSetting = false;
        }
        if (volumeBarOffered && !volumeBarKnown && !volumeBarBusy && !busy
                && volumeBarNote.getVisibility() != View.VISIBLE) volumeBar("status");
        String gameFactory = gamePathFactory(status);
        gamePathCard.setVisibility(gameFactory != null ? View.VISIBLE : View.GONE);
        if (gameFactory != null) gamePathDescription.setText(gamePathSummary(gameFactory, status.get("device_profile")));
        gamePathControl.setEnabled(!busy && eligible && gameFactory != null);
        String gameNote = gamePathNote(status, selectedGamePath());
        gamePathNote.setText(gameNote);
        gamePathNote.setVisibility(gameNote.isEmpty() ? View.GONE : View.VISIBLE);
        eqModeControl.setEnabled(!busy);
        exportButton.setEnabled(!busy && !report.isEmpty());
        copyButton.setEnabled(!report.isEmpty());
        compatibilityButton.setEnabled(!busy);
        // One box: the status block's button is the next step, in place of Refresh.
        String next = overviewAction(status);
        boolean act = !"inspect".equals(next);
        inspectButton.setText("apply_restart".equals(next) ? "Apply and restart" : "apply".equals(next) ? "Apply selections"
                : "reboot".equals(next) ? "Restart device now" : "Refresh");
        // A step that is owed shows in the accent colour (the button's chosen look); Refresh stays plain.
        inspectButton.setSelected(act);
        inspectButton.setEnabled(!busy);
        Help.set(inspectButton, String.valueOf(inspectButton.getText()), "apply_restart".equals(next) ? HELP_APPLY_RESTART
                : "apply".equals(next) ? HELP_APPLY_AGAIN : "reboot".equals(next) ? HELP_RESTART : HELP_REFRESH);
    }

    private void appendReport(String action, RootClient.Result result) {
        String stamp = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss Z", Locale.UK).format(new Date());
        report += (report.isEmpty() ? APP_NAME + " " + versionName + " diagnostic report\n" : "\n")
                + stamp + " · " + action + " · exit " + result.exitCode + "\n" + result.output + "\n";
        if (report.length() > 160000) {
            report = "[Earlier report entries omitted]\n" + report.substring(report.length() - 160000);
        }
        diagnosticText.setText(report);
        if (copyButton != null) copyButton.setEnabled(true);
    }

    private void exportReport() {
        pendingExport = report;
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("text/plain");
        String stamp = new SimpleDateFormat("yyyyMMdd-HHmm", Locale.UK).format(new Date());
        intent.putExtra(Intent.EXTRA_TITLE, "ayaneo-audio-tweaks-" + stamp + ".txt");
        try {
            startActivityForResult(intent, EXPORT_REPORT);
        } catch (android.content.ActivityNotFoundException error) {
            notice("No document picker is available on this device.");
        }
    }

    private void collectCompatibilityReport() {
        if (busy) return;
        busy = true;
        final CharSequence previousHeadline = headline.getText();
        final CharSequence previousExplanation = explanation.getText();
        final int previousColor = headline.getCurrentTextColor();
        stopSample("Stopped for the report.");
        headline.setText("Collecting compatibility report…");
        headline.setTextColor(Ui.TEXT);
        setExplanation("Preparing firmware and audio files for export.");
        // The button is pressed on Diagnostics, where the Overview headline cannot be seen.
        compatibilityButton.setText("Collecting… about a minute");
        updateControls();
        // The app's own side of the report. Settings and presets are read here, on the main thread.
        final Map<String, String> extras = new LinkedHashMap<>();
        extras.put("settings.txt", describeSettings());
        extras.put("presets.txt", PresetFile.write(systemEqPanel.presetLibrary(), volumeCurves(), Build.MODEL, Build.DISPLAY));
        final String sessionLog = report;
        worker.execute(() -> {
            // The same read-only checks the buttons run, so the report shows the state it was made in.
            awaitQuiet();
            extras.put("status.txt", root.run("inspect").output);
            extras.put("speaker-eq.txt", root.inspectSystemEq().output);
            extras.put("route.txt", root.inspectRoute().output);
            extras.put("session-log.txt", sessionLog);
            RootClient.CollectionResult collection = root.collectCompatibility(extras);
            runOnUiThread(() -> {
                Sfx.mute(false);
                if (isFinishing() || isDestroyed()) {
                    if (collection.archive != null) collection.archive.delete();
                    return;
                }
                busy = false;
                headline.setText(previousHeadline);
                headline.setTextColor(previousColor);
                setExplanation(previousExplanation);
                compatibilityButton.setText("Export compatibility report");
                appendReport("compatibility", collection.result);
                updateControls();
                if (collection.archive == null) {
                    Map<String, String> details = parseStatus(collection.result.output);
                    notice(details.getOrDefault("error",
                            "Could not collect the report. Allow root access and check Diagnostics."));
                    return;
                }
                File previous = pendingCompatibilityFile();
                if (previous != null) previous.delete();
                pendingCompatibility = collection.archive.getName();
                Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType("application/zip");
                String stamp = new SimpleDateFormat("yyyyMMdd-HHmm", Locale.UK).format(new Date());
                intent.putExtra(Intent.EXTRA_TITLE, "Ayaneo-Audio-Tweaks-compatibility-" + stamp + ".zip");
                try {
                    startActivityForResult(intent, EXPORT_COMPATIBILITY);
                    if ("1".equals(parseStatus(collection.result.output).get("compatibility_partial"))) {
                        notice("Some items were unavailable; details are included in the report.");
                    }
                } catch (android.content.ActivityNotFoundException error) {
                    collection.archive.delete();
                    pendingCompatibility = "";
                    notice("No document picker is available on this device.");
                }
            });
        });
    }

    /** The app's own settings as text, for the compatibility report. Nothing here identifies the user. */
    private String describeSettings() {
        StringBuilder text = new StringBuilder();
        text.append("app_version=").append(versionName).append('\n');
        text.append("theme=").append(Ui.palette().id).append('\n');
        text.append("sounds=").append(Options.sounds ? 1 : 0).append('\n');
        text.append("explain_with_y=").append(Options.hints ? 1 : 0).append('\n');
        text.append("free_navigation=").append(Options.freeNavigation ? 1 : 0).append('\n');
        DisplayMetrics metrics = getResources().getDisplayMetrics();
        text.append("screen=").append(metrics.widthPixels).append('x').append(metrics.heightPixels)
                .append(" density ").append(metrics.densityDpi).append('\n');
        text.append("overlay_permission=").append(Settings.canDrawOverlays(this) ? 1 : 0).append('\n');
        android.os.PowerManager power = (android.os.PowerManager) getSystemService(POWER_SERVICE);
        text.append("battery_optimised=").append(power != null
                && power.isIgnoringBatteryOptimizations(getPackageName()) ? 0 : 1).append('\n');
        text.append("\n[speaker eq]\n");
        // The saved Speaker EQ choices: numbers and switches only.
        java.util.TreeMap<String, Object> saved = new java.util.TreeMap<>(getSharedPreferences(EqPrefs.FILE, 0).getAll());
        for (Map.Entry<String, Object> entry : saved.entrySet()) {
            String value = String.valueOf(entry.getValue()).replace('\n', ' ').replace('\t', ' ');
            if (value.length() > 400) value = value.substring(0, 400) + "…";
            text.append(entry.getKey()).append('=').append(value).append('\n');
        }
        return text.toString();
    }

    // ------------------------------------------------------ sharing presets

    private Library volumeCurves() {
        return Library.parse(getSharedPreferences("volume_curves", MODE_PRIVATE).getString("curves", ""),
                MainActivity::canonicalCurve);
    }

    private static String count(int number, String one, String many) {
        return number + " " + (number == 1 ? one : many);
    }

    /** Asks which of the user's EQ presets and volume curves go into the file, then asks where to save it. */
    private void exportPresets() {
        final Library eq = systemEqPanel.presetLibrary();
        final Library curves = volumeCurves();
        LinearLayout body = dialogBody("Export", "Choose what goes into the file.");
        ScrollView scroll = new ScrollView(this);
        scroll.setFocusable(false);
        LinearLayout grid = Ui.column(this);
        scroll.addView(grid, new ScrollView.LayoutParams(-1, -2));
        LinearLayout.LayoutParams scrollParams = new LinearLayout.LayoutParams(-1, -2, 1);
        scrollParams.topMargin = dp(4);
        body.addView(scroll, scrollParams);
        final TextView chosenLine = Ui.label(this, "Nothing chosen yet.", 13, Ui.MUTED);
        Ui.add(body, chosenLine, 10);
        final Button export = Ui.button(this, "Export…", Ui.BUTTON_PRIMARY);
        Button cancel = Ui.cancel(this, "Cancel");
        Ui.add(body, dialogActions(export, cancel), 12);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        cancel.setOnClickListener(v -> dialog.dismiss());
        final Button[][] chips = {new Button[eq.size()], new Button[curves.size()]};
        final Button appSettings = Ui.chip(this, "App settings");
        final Button tweakChoices = Ui.chip(this, "Tweaks choices");
        // The page's choices are real only once the device has been checked and is a supported one.
        // A custom volume mode without a finished curve cannot be passed on.
        final boolean tweaksKnown = configurationLoaded && "1".equals(status.get("supported")) && !busy
                && (!"custom".equals(volumeMode) || canonicalCurve(customVolumeCurve) != null);
        final Runnable count = () -> {
            int presets = 0, levels = 0;
            for (Button chip : chips[0]) if (chip.isSelected()) presets++;
            for (Button chip : chips[1]) if (chip.isSelected()) levels++;
            String lists = count(presets, "EQ preset", "EQ presets") + " and " + count(levels, "volume curve", "volume curves");
            chosenLine.setText(presets + levels == 0
                    ? appSettings.isSelected() && tweakChoices.isSelected() ? "The app settings and the Tweaks choices chosen."
                    : appSettings.isSelected() ? "The app settings chosen."
                    : tweakChoices.isSelected() ? "The Tweaks choices chosen." : "Nothing chosen yet."
                    : lists + (appSettings.isSelected() ? ", the app settings" : "")
                    + (tweakChoices.isSelected() ? ", the Tweaks choices" : "") + " chosen.");
            chosenLine.setTextColor(Ui.MUTED);
        };
        final int perRow = 2;
        View first = null;
        for (int group = 0; group < 2; group++) {
            Library library = group == 0 ? eq : curves;
            if (library.size() == 0) continue;
            Ui.add(grid, Ui.caption(this, group == 0 ? "EQ presets" : "Volume curves"), 12);
            LinearLayout line = null;
            for (int index = 0; index < library.size(); index++) {
                final String name = library.name(index);
                final boolean curve = group == 1;
                if (index % perRow == 0) {
                    line = Ui.row(this);
                    Ui.add(grid, line, 8);
                }
                final Button chip = Ui.chip(this, name);
                chip.setSingleLine(true);
                chip.setEllipsize(android.text.TextUtils.TruncateAt.END);
                chip.setContentDescription(name + (curve ? ", volume curve" : ", EQ preset") + ", not chosen");
                chip.setOnClickListener(v -> {
                    chip.setSelected(!chip.isSelected());
                    chip.setContentDescription(name + (curve ? ", volume curve" : ", EQ preset")
                            + (chip.isSelected() ? ", chosen" : ", not chosen"));
                    count.run();
                });
                Help.set(chip, name, (curve ? "One of your volume curves." : "One of your EQ presets.")
                        + " Press A to put it in the file or take it out again; a chosen one is filled in.");
                chips[group][index] = chip;
                if (first == null) first = chip;
                LinearLayout.LayoutParams chipParams = new LinearLayout.LayoutParams(0, -2, 1);
                if (index % perRow > 0) chipParams.setMarginStart(dp(8));
                line.addView(chip, chipParams);
            }
            for (int place = library.size() % perRow; line != null && place > 0 && place < perRow; place++) {
                LinearLayout.LayoutParams gap = new LinearLayout.LayoutParams(0, 1, 1);
                gap.setMarginStart(dp(8));
                line.addView(new View(this), gap);
            }
        }
        Ui.add(grid, Ui.caption(this, "This app"), 12);
        LinearLayout settingsLine = Ui.row(this);
        Ui.add(grid, settingsLine, 8);
        appSettings.setContentDescription("App settings, not chosen");
        appSettings.setOnClickListener(v -> {
            appSettings.setSelected(!appSettings.isSelected());
            appSettings.setContentDescription("App settings" + (appSettings.isSelected() ? ", chosen" : ", not chosen"));
            count.run();
        });
        Help.set(appSettings, "App settings", "How the app looks and behaves: theme, text colour, Navigation sounds, "
                + "Explain with Y, Free navigation, Delay EQ writes, switching the EQ back on after a restart, "
                + "Controller in the EQ panel, the bars' level and Bars follow volume, and the update check with its "
                + "hour. Not part of it: the Tweaks page's choices, which have their own entry beside this one, "
                + "whether the Speaker EQ and the bars are on, and anything about you or the device. Press A to put it in the file or take it out again.");
        settingsLine.addView(appSettings, new LinearLayout.LayoutParams(0, -2, 1));
        LinearLayout.LayoutParams settingsGap = new LinearLayout.LayoutParams(0, -2, 1);
        settingsGap.setMarginStart(dp(8));
        tweakChoices.setEnabled(tweaksKnown);
        tweakChoices.setContentDescription("Tweaks choices, not chosen");
        tweakChoices.setOnClickListener(v -> {
            tweakChoices.setSelected(!tweakChoices.isSelected());
            tweakChoices.setContentDescription("Tweaks choices" + (tweakChoices.isSelected() ? ", chosen" : ", not chosen"));
            count.run();
        });
        Help.set(tweakChoices, "Tweaks choices", "What is set on the Tweaks page right now, for this device and "
                + "firmware only: the file names both, and the app loads these choices only where both are the same. "
                + "On any other device or firmware they are refused. Loading them only sets the page's controls; "
                + "nothing changes until Apply selections and a restart. Not available until the device has been "
                + "checked, or on a device the app does not support.");
        settingsLine.addView(tweakChoices, settingsGap);
        if (first == null) first = appSettings;
        export.setOnClickListener(v -> {
            Library chosenEq = SystemEqPanel.parsePresets("");
            Library chosenCurves = Library.parse("", MainActivity::canonicalCurve);
            for (int index = 0; index < chips[0].length; index++) {
                if (chips[0][index].isSelected()) chosenEq.put(eq.name(index), eq.value(index));
            }
            for (int index = 0; index < chips[1].length; index++) {
                if (chips[1][index].isSelected()) chosenCurves.put(curves.name(index), curves.value(index));
            }
            if (chosenEq.size() + chosenCurves.size() == 0 && !appSettings.isSelected() && !tweakChoices.isSelected()) {
                chosenLine.setText("Choose at least one preset or curve, or settings, first.");
                chosenLine.setTextColor(Ui.ACCENT);
                return;
            }
            dialog.dismiss();
            // One chosen entry gives the file its name.
            String only = chosenEq.size() + chosenCurves.size() == 0 ? "settings"
                    : chosenEq.size() + chosenCurves.size() != 1 ? ""
                    : chosenEq.size() == 1 ? chosenEq.name(0) : chosenCurves.name(0);
            savePresetFile(PresetFile.write(chosenEq, chosenCurves, Build.MODEL, Build.DISPLAY,
                    appSettings.isSelected() ? AppSettings.encode(currentSettings()) : "",
                    tweakChoices.isSelected() ? AppSettings.encodeTweaks(currentTweaks(), MainActivity::canonicalCurve) : ""),
                    only);
        });
        present(dialog, 460);
        final View start = first;
        if (start != null) start.post(() -> { if (!start.isInTouchMode()) start.requestFocus(); });
    }

    private void savePresetFile(String contents, String only) {
        pendingPresets = contents;
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("text/plain");
        String label = only.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]+", "-").replaceAll("^-+|-+$", "");
        String stamp = new SimpleDateFormat("yyyyMMdd", Locale.UK).format(new Date());
        intent.putExtra(Intent.EXTRA_TITLE, "ayaneo-audio-" + (label.isEmpty() ? "presets" : label) + "-" + stamp + ".txt");
        try {
            startActivityForResult(intent, EXPORT_PRESETS);
        } catch (android.content.ActivityNotFoundException error) {
            notice("No document picker is available on this device.");
        }
    }

    private LinearLayout visualiserCard;
    private LinearLayout usbEqCard;
    private Switch usbEqSwitch;
    private TextView usbEqNote;
    private HeadphoneEqPanel headphoneEqPanel;
    private android.widget.RadioGroup eqOutputModes;
    private android.widget.RadioButton eqOutputSpeakers;
    private android.widget.RadioButton eqOutputHeadphones;
    private TextView visualiserFolderLabel;

    private void showVisualiserFolder() {
        android.net.Uri folder = VisualiserPresets.folder(this);
        visualiserFolderLabel.setText(folder == null ? "No folder chosen. The visualiser shows its built-in picture."
                : "Presets from: " + VisualiserPresets.folderName(folder));
    }

    private TextView visualiserShortcutLabel;

    private void showVisualiserShortcut() {
        int[] codes = VisualiserShortcut.parse(getSharedPreferences(EqPrefs.FILE, MODE_PRIVATE).getString(VisualiserShortcut.KEY, ""));
        visualiserShortcutLabel.setText(codes.length == 0 ? "No button combination. The visualiser opens from the Speaker EQ panel."
                : "Opens with: " + VisualiserShortcut.label(codes) + " (while Themed volume bar is on)");
    }

    /** Asks for the buttons: what is held when the first one is let go is kept. */
    private void askVisualiserShortcut() {
        LinearLayout body = dialogBody("Visualiser button combination",
                "Hold one controller button, or two together, then let go. Tap None for no combination.");
        final TextView held = Ui.label(this, "Waiting for a button…", 15, Ui.ACCENT);
        Ui.add(body, held, 12);
        Button none = Ui.button(this, "None", Ui.BUTTON_TONAL);
        Button cancel = Ui.cancel(this, "Cancel");
        LinearLayout actions = Ui.row(this);
        actions.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        actions.addView(none, new LinearLayout.LayoutParams(-2, -2));
        LinearLayout.LayoutParams cancelParams = new LinearLayout.LayoutParams(-2, -2);
        cancelParams.leftMargin = dp(8);
        actions.addView(cancel, cancelParams);
        Ui.add(body, actions, 14);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        final java.util.Set<Integer> pressed = new java.util.TreeSet<>();
        none.setOnClickListener(v -> { saveVisualiserShortcut(""); dialog.dismiss(); });
        cancel.setOnClickListener(v -> dialog.dismiss());
        dialog.setOnDismissListener(shown -> VisualiserShortcut.capturing = false);
        present(dialog, 440);
        VisualiserShortcut.capturing = true;
        // Every controller button is the answer here, so none of them moves the focus or presses a button.
        dialog.setOnKeyListener((shown, code, event) -> {
            if (!VisualiserShortcut.allowed(code)) return false;
            if (event.getAction() == android.view.KeyEvent.ACTION_DOWN) {
                if (pressed.size() < VisualiserShortcut.MOST) pressed.add(code);
                int[] codes = new int[pressed.size()];
                int at = 0;
                for (int one : pressed) codes[at++] = one;
                held.setText(VisualiserShortcut.label(codes));
            } else if (event.getAction() == android.view.KeyEvent.ACTION_UP && !pressed.isEmpty()) {
                saveVisualiserShortcut(VisualiserShortcut.store(pressed));
                dialog.dismiss();
            }
            return true;
        });
    }

    private void saveVisualiserShortcut(String stored) {
        getSharedPreferences(EqPrefs.FILE, MODE_PRIVATE).edit().putString(VisualiserShortcut.KEY, stored).apply();
        showVisualiserShortcut();
        int[] codes = VisualiserShortcut.parse(stored);
        notice(codes.length == 0 ? "No button combination for the visualiser."
                : "The visualiser opens with " + VisualiserShortcut.label(codes) + ".");
    }

    private void exportVisualiserLists() {
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("text/plain");
        intent.putExtra(Intent.EXTRA_TITLE, "Ayaneo-Audio-Tweaks-visualiser-lists.txt");
        try {
            startActivityForResult(intent, VISUALISER_LISTS_EXPORT);
        } catch (android.content.ActivityNotFoundException error) {
            notice("No document picker is available on this device.");
        }
    }

    private void importVisualiserLists() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("text/plain");
        try {
            startActivityForResult(intent, VISUALISER_LISTS_IMPORT);
        } catch (android.content.ActivityNotFoundException error) {
            notice("No document picker is available on this device.");
        }
    }

    private java.util.Set<String> visualiserList(String key) {
        return new java.util.HashSet<>(getSharedPreferences(EqPrefs.FILE, MODE_PRIVATE).getStringSet(key, new java.util.HashSet<>()));
    }

    private void finishVisualiserListsExport(Uri destination) {
        final String text = VisualiserPresets.listsText(visualiserList(VisualiserPresets.FAVOURITES),
                visualiserList(VisualiserPresets.HIDDEN), visualiserList(VisualiserPresets.SKIPPED));
        worker.execute(() -> {
            String message;
            try (OutputStream output = getContentResolver().openOutputStream(destination, "wt")) {
                if (output == null) throw new java.io.IOException("No output stream");
                output.write(text.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                message = "Visualiser lists saved.";
            } catch (java.io.IOException | RuntimeException failed) {
                message = "The lists could not be saved there.";
            }
            final String shown = message;
            runOnUiThread(() -> notice(shown));
        });
    }

    private void finishVisualiserListsImport(Uri source) {
        worker.execute(() -> {
            String text = null;
            try (InputStream input = getContentResolver().openInputStream(source)) {
                if (input != null) {
                    java.io.ByteArrayOutputStream bytes = new java.io.ByteArrayOutputStream();
                    byte[] buffer = new byte[16384];
                    int count;
                    while ((count = input.read(buffer)) != -1 && bytes.size() <= VisualiserPresets.LISTS_BYTES_MOST) bytes.write(buffer, 0, count);
                    if (bytes.size() <= VisualiserPresets.LISTS_BYTES_MOST) text = new String(bytes.toByteArray(), java.nio.charset.StandardCharsets.UTF_8);
                }
            } catch (java.io.IOException | RuntimeException failed) {
                text = null;
            }
            final String read = text;
            runOnUiThread(() -> {
                java.util.Set<String> favourites = visualiserList(VisualiserPresets.FAVOURITES), hidden = visualiserList(VisualiserPresets.HIDDEN),
                        crashed = visualiserList(VisualiserPresets.SKIPPED);
                int lines = VisualiserPresets.addLists(read, favourites, hidden, crashed);
                if (lines < 0) {
                    notice("This is not a visualiser lists file.");
                    return;
                }
                getSharedPreferences(EqPrefs.FILE, MODE_PRIVATE).edit().putStringSet(VisualiserPresets.FAVOURITES, favourites)
                        .putStringSet(VisualiserPresets.HIDDEN, hidden).putStringSet(VisualiserPresets.SKIPPED, crashed).apply();
                notice(lines + " presets read from the lists file.");
            });
        });
    }

    private void chooseVisualiserFolder() {
        try {
            startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), VISUALISER_FOLDER);
        } catch (android.content.ActivityNotFoundException error) {
            notice("No document picker is available on this device.");
        }
    }

    /**
     * The chosen folder is kept across restarts, to read and, for deleting a crashed preset on the
     * user's own press, to write; the one chosen before is given back. The user's lists stay: they
     * name presets by their place inside the folder.
     */
    private void finishVisualiserFolder(android.net.Uri chosen) {
        android.net.Uri before = VisualiserPresets.folder(this);
        try {
            getContentResolver().takePersistableUriPermission(chosen, Intent.FLAG_GRANT_READ_URI_PERMISSION);
        } catch (SecurityException refused) {
            notice("This folder cannot be kept. Choose another one.");
            return;
        }
        try {
            getContentResolver().takePersistableUriPermission(chosen, Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        } catch (SecurityException readOnly) {
            // A folder that may only be read: the visualiser then says that it cannot delete there.
        }
        if (before != null && !before.equals(chosen)) {
            try {
                getContentResolver().releasePersistableUriPermission(before,
                        Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            } catch (SecurityException gone) {
                // Already given back.
            }
        }
        getSharedPreferences(EqPrefs.FILE, MODE_PRIVATE).edit().putString(VisualiserPresets.FOLDER, chosen.toString())
                .remove(VisualiserPresets.LAST).remove(VisualiserPresets.LOADING).apply();
        showVisualiserFolder();
    }

    private void importPresets() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*"); // Some file apps do not know a shared .txt as text.
        intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"text/*", "application/octet-stream"});
        try {
            startActivityForResult(intent, IMPORT_PRESETS);
        } catch (android.content.ActivityNotFoundException error) {
            notice("No document picker is available on this device.");
        }
    }

    private void finishPresetExport(final Uri destination) {
        final String contents = pendingPresets;
        pendingPresets = "";
        worker.execute(() -> {
            String message;
            try (OutputStream output = getContentResolver().openOutputStream(destination, "wt")) {
                if (output == null) throw new java.io.IOException("No output stream");
                output.write(contents.getBytes(StandardCharsets.UTF_8));
                message = "File saved. Share it with anyone who uses this app.";
            } catch (Exception error) {
                message = "Could not save the presets: " + error.getMessage();
            }
            final String toast = message;
            runOnUiThread(() -> {
                if (!isFinishing() && !isDestroyed()) notice(toast);
            });
        });
    }

    private void finishPresetImport(final Uri source) {
        worker.execute(() -> {
            String text = null;
            try (InputStream input = getContentResolver().openInputStream(source)) {
                if (input == null) throw new java.io.IOException("No input stream");
                java.io.ByteArrayOutputStream read = new java.io.ByteArrayOutputStream();
                byte[] buffer = new byte[8192];
                int length;
                // One byte more than a preset file may hold shows that the file is something else.
                while (read.size() <= PresetFile.MAX_LENGTH && (length = input.read(buffer)) != -1) read.write(buffer, 0, length);
                text = new String(read.toByteArray(), StandardCharsets.UTF_8);
            } catch (Exception error) {
                text = null;
            }
            final String[] sections = PresetFile.read(text);
            final String[] origin = PresetFile.source(text);
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                if (sections == null) {
                    showResult("Import presets", "That file is not a preset file from this app.");
                    return;
                }
                int[] eq = systemEqPanel.mergeCustom(SystemEqPanel.parsePresets(sections[0]));
                Library curves = volumeCurves();
                int[] volume = PresetFile.merge(curves, Library.parse(sections[1], MainActivity::canonicalCurve));
                if (volume[0] > 0) {
                    getSharedPreferences("volume_curves", MODE_PRIVATE).edit().putString("curves", curves.encode()).apply();
                }
                int added = eq[0] + volume[0], present = eq[1] + volume[1], refused = eq[2] + volume[2];
                final Map<String, String> settings = AppSettings.parse(sections[2]);
                Map<String, String> fileTweaks = AppSettings.parseTweaks(sections[3], MainActivity::canonicalCurve);
                String tweakNote = "";
                if (!sections[3].isEmpty() && fileTweaks.isEmpty()) {
                    tweakNote = " The file's Tweaks choices were left out: that part is damaged.";
                } else if (!fileTweaks.isEmpty() && !AppSettings.sameDevice(origin, Build.MODEL, Build.DISPLAY)) {
                    tweakNote = " The file's Tweaks choices were left out: they load only on the device and firmware "
                            + "they were made on" + (origin == null ? "." : " (" + origin[0] + ", firmware " + origin[1] + ").");
                    fileTweaks = new LinkedHashMap<>();
                } else if (!fileTweaks.isEmpty() && (busy || !configurationLoaded || !"1".equals(status.get("supported")))) {
                    tweakNote = " The file's Tweaks choices were left out: the device has not been checked yet. "
                            + "Press Refresh on Overview, then import the file again.";
                    fileTweaks = new LinkedHashMap<>();
                }
                final Map<String, String> tweaks = fileTweaks;
                if (added + present + refused == 0 && settings.isEmpty() && tweaks.isEmpty() && tweakNote.isEmpty()) {
                    showResult("Import presets", "The file holds no presets or settings this app can use.");
                    return;
                }
                String lists = added + present + refused == 0 ? "The file holds no presets."
                        : "Imported " + count(eq[0], "EQ preset", "EQ presets") + " and "
                        + count(volume[0], "volume curve", "volume curves")
                        + PresetFile.importSource(origin, Build.MODEL, Build.DISPLAY)
                        + (present > 0 ? " " + present + " already there." : "")
                        + (refused > 0 ? " " + refused + " left out: the list is full (24)." : "");
                lists += tweakNote;
                if (settings.isEmpty() && tweaks.isEmpty()) showResult("Presets imported", lists);
                else askImportedSettings(lists, settings, tweaks);
            });
        });
    }

    /** The app's own settings as a preset file carries them. */
    private Map<String, String> currentSettings() {
        Map<String, String> settings = new java.util.LinkedHashMap<>();
        SharedPreferences eq = getSharedPreferences(EqPrefs.FILE, MODE_PRIVATE);
        settings.put(AppSettings.THEME, Ui.palette().id);
        settings.put(AppSettings.TEXT, Ui.textMode());
        settings.put(AppSettings.SOUNDS, Options.sounds ? "1" : "0");
        settings.put(AppSettings.HINTS, Options.hints ? "1" : "0");
        settings.put(AppSettings.FREE_NAVIGATION, Options.freeNavigation ? "1" : "0");
        settings.put(AppSettings.WRITE_DELAY, String.valueOf(EqPrefs.writeDelaySeconds(eq)));
        settings.put(AppSettings.RESTORE_ON_BOOT, eq.getBoolean(EqPrefs.RESTORE_ON_BOOT, true) ? "1" : "0");
        settings.put(AppSettings.OVERLAY_CONTROLLER, eq.getBoolean(EqPrefs.OVERLAY_CONTROLLER, false) ? "1" : "0");
        settings.put(AppSettings.BARS_LEVEL, String.valueOf(Spectrum.trim(this)));
        settings.put(AppSettings.BARS_FOLLOW, Spectrum.followsVolume(this) ? "1" : "0");
        settings.put(AppSettings.UPDATE_NOTIFY, UpdateClient.notifyEnabled(this) ? "1" : "0");
        settings.put(AppSettings.UPDATE_HOUR, String.valueOf(UpdateClient.checkHour(this)));
        return settings;
    }

    /**
     * Settings in an imported file replace the present ones, so they are used only on a yes.
     * The presets of the same file are in by now either way.
     */
    private void askImportedSettings(String lists, final Map<String, String> settings, final Map<String, String> tweaks) {
        LinearLayout body = dialogBody("Use the file's settings?", lists);
        if (!settings.isEmpty()) {
            Ui.add(body, Ui.label(this, "The file also holds " + count(settings.size(), "app setting", "app settings")
                    + ": how the app looks and behaves. Using them replaces yours."
                    + (tweaks.isEmpty() ? " The Tweaks page and the sound stay as they are." : ""), 13, Ui.ACCENT), 8);
        }
        if (!tweaks.isEmpty()) {
            Ui.add(body, Ui.label(this, "It holds the Tweaks choices of this device and firmware. Using them sets the "
                    + "controls on the Tweaks page and nothing else: the sound changes only after you press Apply "
                    + "selections there and restart.", 13, Ui.ACCENT), 8);
        }
        Button use = Ui.button(this, "Use settings", Ui.BUTTON_PRIMARY);
        Button keep = Ui.cancel(this, "Keep mine");
        Ui.add(body, dialogActions(use, keep), 16);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        keep.setOnClickListener(v -> dialog.dismiss());
        use.setOnClickListener(v -> {
            if (busy || routeChecking) {
                // The rebuilt screen would lose the running step's result.
                notice("Wait for the running step to finish, then import again.");
                return;
            }
            dialog.dismiss();
            if (!tweaks.isEmpty()) showTweaks(tweaks);
            if (!settings.isEmpty()) applySettings(settings);
            else notice("Tweaks choices set. Press Apply selections on the Tweaks page.");
        });
        present(dialog, 460);
    }

    /** What is set on the Tweaks page, as a preset file carries it. */
    private Map<String, String> currentTweaks() {
        Map<String, String> tweaks = new LinkedHashMap<>();
        tweaks.put(AppSettings.VOLUME, volumeSwitch.isChecked() ? "1" : "0");
        tweaks.put(AppSettings.VOLUME_MODE, volumeMode);
        if (canonicalCurve(customVolumeCurve) != null) tweaks.put(AppSettings.VOLUME_CURVE, canonicalCurve(customVolumeCurve));
        tweaks.put(AppSettings.GATE, gateSwitch.isChecked() ? "1" : "0");
        tweaks.put(AppSettings.PRECISION, precisionSwitch.isChecked() ? "1" : "0");
        tweaks.put(AppSettings.AYA_EQ, eqModeControl.getSelectedItemPosition() == 0 ? "off" : "aya");
        tweaks.put(AppSettings.EQ_PERIODIC, eqPeriodicSwitch.isChecked() ? "1" : "0");
        tweaks.put(AppSettings.EXPANDER_LL, expanderLlSwitch.isChecked() ? "1" : "0");
        tweaks.put(AppSettings.EXPANDER_ULL, expanderUllSwitch.isChecked() ? "1" : "0");
        tweaks.put(AppSettings.EXPANDER_MEDIA, expanderMediaSwitch.isChecked() ? "1" : "0");
        tweaks.put(AppSettings.ULL_BASS, ullBassBypassSwitch.isChecked() ? "1" : "0");
        tweaks.put(AppSettings.MEDIA_GAIN, mediaGainUnitySwitch.isChecked() ? "1" : "0");
        tweaks.put(AppSettings.EXACT_MUSIC, exactMusicSwitch.isChecked() ? "1" : "0");
        tweaks.put(AppSettings.EXACT_ULL, exactUllSwitch.isChecked() ? "1" : "0");
        if (gamePathFactory(status) != null) tweaks.put(AppSettings.GAME_PATH, selectedGamePath());
        return tweaks;
    }

    /**
     * Puts checked Tweaks choices ({@link AppSettings#parseTweaks}, same device and firmware) on
     * the Tweaks page's controls. It writes nothing to the device and asks root for nothing:
     * Apply selections does that, with its own checks, when the person presses it.
     */
    private void showTweaks(Map<String, String> tweaks) {
        for (Map.Entry<String, String> entry : tweaks.entrySet()) {
            String value = entry.getValue();
            boolean on = "1".equals(value);
            switch (entry.getKey()) {
                case AppSettings.VOLUME: volumeSwitch.setChecked(on); break;
                case AppSettings.VOLUME_CURVE: customVolumeCurve = value; break;
                case AppSettings.VOLUME_MODE:
                    volumeMode = value;
                    volumeModeControl.setSelection("custom".equals(value) ? 1 : 0);
                    break;
                case AppSettings.GATE: gateSwitch.setChecked(on); break;
                case AppSettings.PRECISION: precisionSwitch.setChecked(on); break;
                case AppSettings.AYA_EQ: eqModeControl.setSelection("off".equals(value) ? 0 : 1); break;
                case AppSettings.EQ_PERIODIC: eqPeriodicSwitch.setChecked(on); break;
                case AppSettings.EXPANDER_LL: expanderLlSwitch.setChecked(on); break;
                case AppSettings.EXPANDER_ULL: expanderUllSwitch.setChecked(on); break;
                case AppSettings.EXPANDER_MEDIA: expanderMediaSwitch.setChecked(on); break;
                case AppSettings.ULL_BASS: ullBassBypassSwitch.setChecked(on); break;
                case AppSettings.MEDIA_GAIN: mediaGainUnitySwitch.setChecked(on); break;
                case AppSettings.EXACT_MUSIC: exactMusicSwitch.setChecked(on); break;
                case AppSettings.EXACT_ULL: exactUllSwitch.setChecked(on); break;
                case AppSettings.GAME_PATH:
                    if (gamePathFactory(status) != null) gamePathControl.setSelection("primary".equals(value) ? 1 : 0);
                    break;
                default: break;
            }
        }
    }

    /** Stores checked settings ({@link AppSettings#parse}) and rebuilds the screen with them. */
    private void applySettings(Map<String, String> settings) {
        if (settings.isEmpty()) return;
        SharedPreferences.Editor eq = getSharedPreferences(EqPrefs.FILE, MODE_PRIVATE).edit();
        for (Map.Entry<String, String> entry : settings.entrySet()) {
            String value = entry.getValue();
            boolean on = "1".equals(value);
            switch (entry.getKey()) {
                case AppSettings.THEME: Ui.saveTheme(this, Palette.byId(value)); break;
                case AppSettings.TEXT: Ui.saveTextMode(this, value); break;
                case AppSettings.SOUNDS: Options.sounds = on; break;
                case AppSettings.HINTS: Options.hints = on; break;
                case AppSettings.FREE_NAVIGATION: Options.freeNavigation = on; break;
                case AppSettings.WRITE_DELAY: eq.putInt(EqPrefs.WRITE_DELAY, Integer.parseInt(value)); break;
                case AppSettings.RESTORE_ON_BOOT: eq.putBoolean(EqPrefs.RESTORE_ON_BOOT, on); break;
                case AppSettings.OVERLAY_CONTROLLER: eq.putBoolean(EqPrefs.OVERLAY_CONTROLLER, on); break;
                case AppSettings.BARS_LEVEL: eq.putInt(Spectrum.TRIM_PREFERENCE, Integer.parseInt(value)); break;
                case AppSettings.BARS_FOLLOW: eq.putBoolean(Spectrum.FOLLOW_PREFERENCE, on); break;
                case AppSettings.UPDATE_HOUR:
                    UpdateClient.prefs(this).edit().putInt(UpdateClient.CHECK_HOUR, Integer.parseInt(value)).apply();
                    break;
                default: break; // update_notify follows, once the hour is stored.
            }
        }
        eq.apply();
        Options.save(this);
        if (Options.sounds) Sfx.start(this); else Sfx.stop();
        String notify = settings.get(AppSettings.UPDATE_NOTIFY);
        // Asks Android for the notification permission when it switches the check on, and plans it at the hour.
        if (notify != null) setUpdateNotify("1".equals(notify));
        else if (UpdateClient.notifyEnabled(this) && settings.containsKey(AppSettings.UPDATE_HOUR)) {
            try {
                UpdateClient.schedule(this, true);
            } catch (RuntimeException refused) {
                notice("Android refused the daily check.");
            }
        }
        keepStatus = true;
        recreate(); // Every view is rebuilt with the new look and choices.
    }

    // ---------------------------------------------------- sample music

    private static final String[] SAMPLE_PATHS = {"Primary", "ULL", "Media"};
    private int sampleRun;

    /**
     * The line beside the sample button once the route has been read. The title names every
     * speaker path in use ("Primary + ULL1 · EQ supported"): the app's silent sound stream holds
     * Primary open beside the sample. Android may also put the sample on another path than the
     * one it was sent to, and then the line says so.
     */
    static String samplePathNote(int path, String title) {
        String found = title.replace(" · EQ supported", "");
        for (String name : found.split(" \\+ ")) {
            if (name.startsWith(SAMPLE_PATHS[path])) return "Playing on " + name + ".";
        }
        return SAMPLE_PATHS[path] + " was not given to the app here; playing on " + found + ".";
    }

    /**
     * A sample is kept open at least this long. The Speaker EQ worker looks at the routes every
     * three seconds and writes the curve to a path it has not seen; the stream must still be
     * there when it does.
     */
    private static final long SAMPLE_SETTLE_MS = 4000;
    private final android.os.Handler sampleHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable closeSample = this::closeSample;
    private long sampleStartedAt;
    /** Stopped for the listener, silent, its stream still open until it is safe to close. */
    private boolean sampleClosing;
    /** Asked for on another path while the last one is still being closed. */
    private boolean sampleRestart;
    /** The app's own silent stream is let go for a Media sample: see {@link #quietForMedia}. */
    private boolean sampleQuiet;
    /** A Media sample is waiting for that stream's output to close. */
    private boolean sampleWaiting;
    private final Runnable startWaitingSample = this::startSample;

    /**
     * A Media stream that starts next to a running Primary stream makes the device change the
     * speaker's sample format and reconnect the Primary stream, which sets that path's filters
     * back to the factory sound. The app's navigation sounds keep a silent stream open on
     * Primary, so it is let go before a Media sample and taken up again after it.
     * Returns how long its output still needs to close, in milliseconds.
     */
    private long quietForMedia(boolean wanted) {
        if (wanted != sampleQuiet) {
            sampleQuiet = wanted;
            Sfx.mute(wanted);
        }
        // A sample that has just been closed on another path counts the same.
        return wanted ? Math.max(Sfx.settledAt(), TunePlayer.settledAt()) - android.os.SystemClock.uptimeMillis() : 0;
    }

    private int samplePathWanted() {
        // The path being edited is the one to listen to; "All paths" plays on Primary.
        int scope = systemEqPanel.scope();
        return scope == 2 ? TunePlayer.ULL : scope == 3 ? TunePlayer.MEDIA : TunePlayer.PRIMARY;
    }

    private void startSample() {
        if (systemEqPanel == null) return;
        if (verifyRunning) {
            systemEqPanel.setSample(false, "Verify tweaks is using the sample. Try again when it ends.");
            return;
        }
        final int path = samplePathWanted();
        // The route overlay is for games and players. The sample names its own path beside its
        // button, so the tile goes away when the sample starts; Show overlay brings it back.
        overlayPermissionPending = false;
        stopService(new Intent(this, RouteOverlayService.class));
        if (sampleClosing) {
            if (path == TunePlayer.path()) {
                // Its stream is still open: let it be heard again instead of closing and opening.
                sampleClosing = false;
                sampleHandler.removeCallbacks(closeSample);
                TunePlayer.mute(false);
                followSample(path);
            } else {
                sampleRestart = true;
                systemEqPanel.setSample(true, "Starting…");
            }
            return;
        }
        if (TunePlayer.playing()) return;
        sampleHandler.removeCallbacks(startWaitingSample);
        long wait = quietForMedia(path == TunePlayer.MEDIA);
        sampleWaiting = wait > 0;
        if (sampleWaiting) {
            systemEqPanel.setSample(true, "Starting…");
            sampleHandler.postDelayed(startWaitingSample, wait + 50);
            return;
        }
        sampleStartedAt = android.os.SystemClock.uptimeMillis();
        // With the factory Media reduction removed and loaded, the sample needs no help there.
        TunePlayer.setMediaBoost(!mediaGainUnitySupported(status)
                || !"configured".equals(status.get("media_gain_unity_state")));
        final int run = sampleRun + 1;
        TunePlayer.start(path, () -> runOnUiThread(() -> {
            if (run != sampleRun || isFinishing() || isDestroyed()) return;
            // The player has given up by itself; only the page still says "Playing".
            sampleRun++;
            Sfx.hush(false);
            quietForMedia(false);
            systemEqPanel.setSample(false, "The sample could not be played on " + SAMPLE_PATHS[path] + " on this device.");
        }));
        followSample(path);
    }

    /** Shows the sample as playing and reads, a little later, where it landed. */
    private void followSample(final int path) {
        final int run = ++sampleRun;
        Sfx.hush(true);
        systemEqPanel.setSample(true, "Playing…");
        // Where the stream landed is read from the device, once it has had time to start.
        systemEqPanel.postDelayed(() -> nameSamplePath(run, path, 0), 1800);
        systemEqPanel.postDelayed(() -> watchSample(run), 3000);
    }

    /**
     * Stops the sample for the listener at once. Its stream is closed a moment later, when no
     * change to the Speaker EQ can be under way: see {@link #closeSample}.
     */
    private void stopSample(String note) {
        if (sampleRestart) {
            // It was only waiting to start on another path.
            sampleRestart = false;
            if (systemEqPanel != null) systemEqPanel.setSample(false, note);
            return;
        }
        if (sampleWaiting) {
            // It was only waiting for the app's own stream to close.
            sampleWaiting = false;
            sampleHandler.removeCallbacks(startWaitingSample);
            quietForMedia(false);
            if (systemEqPanel != null) systemEqPanel.setSample(false, note);
            return;
        }
        if (!TunePlayer.playing() || sampleClosing) return;
        sampleRun++;
        Sfx.hush(false);
        TunePlayer.mute(true);
        sampleClosing = true;
        if (systemEqPanel != null) systemEqPanel.setSample(false, note);
        closeSample();
    }

    /**
     * Closes the silenced sample's stream. The Speaker EQ helper writes its curve to the stream's
     * path in several steps; a path that closes between two of them leaves the change unfinished,
     * and the EQ off until Restore filters is pressed. So the stream stays open while a change
     * from this app is running, and for the first seconds, in which the EQ worker makes its own.
     */
    private void closeSample() {
        sampleHandler.removeCallbacks(closeSample);
        if (!sampleClosing) return;
        boolean writing = (systemEqPanel != null && systemEqPanel.working())
                || SystemEqPanel.OVERLAY_WRITING.get() > 0;
        long early = sampleStartedAt + SAMPLE_SETTLE_MS - android.os.SystemClock.uptimeMillis();
        if (!isDestroyed() && (writing || early > 0)) {
            sampleHandler.postDelayed(closeSample, writing ? 250 : Math.min(early, SAMPLE_SETTLE_MS));
            return;
        }
        sampleClosing = false;
        TunePlayer.stop();
        if (sampleRestart && !isDestroyed()) {
            sampleRestart = false;
            startSample();
        } else {
            // A stream that opens beside the closing Media output takes the format the speaker has.
            quietForMedia(false);
        }
    }

    /** A stream that lost its output, to headphones for instance, plays nothing more: say so instead of "Playing". */
    private void watchSample(final int run) {
        if (run != sampleRun || !TunePlayer.playing() || isFinishing() || isDestroyed()) return;
        if (!TunePlayer.alive()) {
            stopSample("Stopped: the sound output changed.");
            return;
        }
        systemEqPanel.postDelayed(() -> watchSample(run), 2000);
    }

    /**
     * Names the speaker path the sample is on. A path the Speaker EQ does not know would make its
     * worker switch the EQ off, so the sample is stopped at once if the device reports one.
     */
    private void nameSamplePath(final int run, final int path, final int attempt) {
        if (run != sampleRun || !TunePlayer.playing() || isFinishing() || isDestroyed()) return;
        worker.execute(() -> {
            final RootClient.Result result = root.inspectRoute();
            final RouteOverlayStatus found = RouteOverlayStatus.parse(result.exitCode, result.output, result.timedOut);
            runOnUiThread(() -> {
                if (run != sampleRun || !TunePlayer.playing() || isFinishing() || isDestroyed()) return;
                appendReport("sample_route · sent to " + SAMPLE_PATHS[path] + " · " + TunePlayer.describe(), result);
                if (found.state == RouteOverlayStatus.State.UNSUPPORTED || found.state == RouteOverlayStatus.State.MIXED) {
                    stopSample("Stopped: it played on a speaker path the EQ does not work with.");
                    notice("Sample stopped: it played on a speaker path the Speaker EQ does not work with.");
                } else if (found.state == RouteOverlayStatus.State.SUPPORTED) {
                    systemEqPanel.setSample(true, samplePathNote(path, found.title));
                    readSampleDsp(run);
                } else if ((found.state == RouteOverlayStatus.State.BUSY || found.state == RouteOverlayStatus.State.CHECKING
                        || found.state == RouteOverlayStatus.State.IDLE) && attempt < 2) {
                    // Busy, the route still changing, or the stream not yet seen: look again.
                    systemEqPanel.postDelayed(() -> nameSamplePath(run, path, attempt + 1), 1500);
                } else {
                    systemEqPanel.setSample(true, "Playing. The path could not be read.");
                }
            });
        });
    }

    /**
     * While the sample plays on a supported path, reads the DSP once, read-only, as Verify tweaks
     * does: the Overview tiles of that path's tweaks then show what is really in effect.
     */
    private void readSampleDsp(final int run) {
        worker.execute(() -> {
            if (run != sampleRun || !TunePlayer.playing()) return;
            final RootClient.Result read = root.inspectSystemEq();
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                appendReport("sample_dsp_read", read);
                // Only a read taken while the sample still played counts.
                if (run != sampleRun || !TunePlayer.playing()) return;
                liveDsp = liveDsp.merge(LiveDsp.parse(read.exitCode, read.output, read.timedOut));
                renderTiles();
                renderFacts();
            });
        });
    }

    // ---------------------------------------------------- full-screen EQ

    /**
     * The Speaker EQ on the whole screen, with long faders. It is a second view of the panel on the
     * Equalizer page: it holds no settings of its own, and whatever is changed here is changed there.
     */
    private void openEqEditor() {
        if (systemEqPanel == null || eqEditor != null) return;
        final SystemEqPanel panel = systemEqPanel;
        final int bands = 10;
        DisplayMetrics metrics = getResources().getDisplayMetrics();
        boolean wide = metrics.widthPixels > metrics.heightPixels;
        LinearLayout frame = new LinearLayout(this);
        frame.setOrientation(wide ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        frame.setBackgroundColor(Ui.BACKGROUND);
        frame.setPadding(dp(14), dp(12), dp(14), dp(12));

        // Beside the faders on a wide screen, above and below them on an upright one.
        LinearLayout header = Ui.column(this);
        // The mark beside the title moves while the EQ is read or changed, as the one in the menu does.
        LinearLayout titleRow = Ui.row(this);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        titleRow.addView(Ui.title(this, "Speaker EQ", 19), new LinearLayout.LayoutParams(0, -2, 1));
        ImageView mark = new ImageView(this);
        editorMark = new Ui.Mark();
        mark.setImageDrawable(editorMark);
        mark.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        titleRow.addView(mark, new LinearLayout.LayoutParams(dp(29), dp(23)));
        header.addView(titleRow, new LinearLayout.LayoutParams(-1, -2));
        final TextView stateLine = Ui.label(this, "", 12, Ui.MUTED);
        Ui.add(header, stateLine, 2);
        Ui.add(header, Ui.caption(this, "Path"), 12);
        LinearLayout scopeHolder = new LinearLayout(this);
        scopeHolder.setOrientation(wide ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        String[] scopeNames = panel.scopeNames();
        final Button[] scopes = new Button[scopeNames.length];
        String[] scopeHelp = {
                "One curve for every speaker path. A change made here is given to Primary, ULL and Media alike.",
                "A curve for the Primary low-latency path only: native Android games and RetroArch.",
                "A curve for the ultra-low-latency (MMAP) path only, as GameNative uses.",
                "A curve for the Media paths only: music and video players."};
        for (int index = 0; index < scopes.length; index++) {
            final int target = index;
            scopes[index] = Ui.chip(this, scopeNames[index]);
            scopes[index].setContentDescription("Edit " + scopeNames[index]);
            scopes[index].setOnClickListener(v -> panel.setScope(target));
            Help.set(scopes[index], scopeNames[index], scopeHelp[Math.min(index, scopeHelp.length - 1)]);
            LinearLayout.LayoutParams scopeParams = wide ? new LinearLayout.LayoutParams(-1, -2)
                    : new LinearLayout.LayoutParams(0, -2, 1);
            if (index > 0 && wide) scopeParams.topMargin = dp(6);
            if (index > 0 && !wide) scopeParams.setMarginStart(dp(6));
            scopeHolder.addView(scopes[index], scopeParams);
        }
        Ui.add(header, scopeHolder, 6);
        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(wide ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        final Button reset = Ui.button(this, "Reset flat", Ui.BUTTON_TONAL);
        reset.setOnClickListener(v -> panel.resetShown());
        Help.set(reset, "Reset flat", "Sets every band of the path being edited back to 0 dB. After a failed change "
                + "this button reads Restore filters and puts the original speaker filters back.");
        Button done = Ui.sound(Ui.button(this, "Done", Ui.BUTTON_PRIMARY), Sfx.BACK);
        Help.set(done, "Done", "Closes the full-screen editor. Every change has already been applied; B does the same.");
        if (wide) {
            actions.addView(reset, new LinearLayout.LayoutParams(-1, -2));
            LinearLayout.LayoutParams doneParams = new LinearLayout.LayoutParams(-1, -2);
            doneParams.topMargin = dp(8);
            actions.addView(done, doneParams);
        } else {
            actions.addView(done, new LinearLayout.LayoutParams(-2, -2));
            actions.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
            actions.addView(reset, new LinearLayout.LayoutParams(-2, -2));
        }

        // Presets, the curve, then the faders taking all the height that is left.
        LinearLayout main = Ui.column(this);
        // One button names the preset in use and opens the whole list; a row of chips would run off the screen.
        final Button presetButton = Ui.button(this, "Preset", Ui.BUTTON_TONAL);
        presetButton.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        presetButton.setOnClickListener(v -> choosePreset(panel));
        Help.set(presetButton, "Preset", "Shows the preset the faders match, or Custom for a curve of your own, and "
                + "opens the list of ready-made presets and the ones you saved. Choosing one moves the faders and "
                + "applies it like any other change.");
        LinearLayout top = Ui.row(this);
        top.addView(presetButton, new LinearLayout.LayoutParams(0, -2, 1));
        final Button save = Ui.button(this, "+ Save", Ui.BUTTON_TONAL);
        save.setContentDescription("Save the faders as your own preset");
        save.setOnClickListener(v -> panel.saveShown());
        Help.set(save, "Save preset", "Keeps what the faders show, with its preamp choice, under a name of your own. "
                + "Saving changes no sound. Your presets are in the Preset list, under Yours.");
        LinearLayout.LayoutParams saveParams = new LinearLayout.LayoutParams(-2, -2);
        saveParams.setMarginStart(dp(8));
        top.addView(save, saveParams);
        final Button sample = Ui.button(this, "Play sample", Ui.BUTTON_TONAL);
        // One width for both of its texts, so the row does not shift when the sample starts.
        // Measured on buttons that are never shown: a view that was measured must not have its text changed.
        int sampleWidth = 0;
        for (String text : new String[] {"Play sample", "Stop sample"}) {
            Button probe = Ui.button(this, text, Ui.BUTTON_TONAL);
            probe.measure(View.MeasureSpec.UNSPECIFIED, View.MeasureSpec.UNSPECIFIED);
            sampleWidth = Math.max(sampleWidth, probe.getMeasuredWidth());
        }
        sample.setOnClickListener(v -> panel.toggleSample());
        Help.set(sample, "Sample music", SystemEqPanel.sampleHelp());
        LinearLayout.LayoutParams sampleParams = new LinearLayout.LayoutParams(sampleWidth, -2);
        sampleParams.setMarginStart(dp(8));
        top.addView(sample, sampleParams);
        main.addView(top, new LinearLayout.LayoutParams(-1, -2));
        final EqCurveView curve = new EqCurveView(this);
        LinearLayout.LayoutParams curveParams = new LinearLayout.LayoutParams(-1, dp(wide ? 84 : 106));
        curveParams.topMargin = dp(8);
        main.addView(curve, curveParams);
        LinearLayout bank = Ui.row(this);
        final BandSlider[] faders = new BandSlider[bands];
        final TextView[] values = new TextView[bands];
        final boolean[] syncing = {false};
        for (int index = 0; index < bands; index++) {
            final int band = index;
            LinearLayout column = Ui.column(this);
            column.setGravity(Gravity.CENTER_HORIZONTAL);
            values[index] = Ui.label(this, "0", 11, Ui.ACCENT);
            values[index].setGravity(Gravity.CENTER);
            column.addView(values[index], new LinearLayout.LayoutParams(-1, -2));
            BandSlider fader = new BandSlider(this);
            fader.setMax(24);
            faders[index] = fader;
            column.addView(fader, new LinearLayout.LayoutParams(-1, 0, 1));
            TextView name = Ui.label(this, panel.bandShortName(index), 11, Ui.MUTED);
            name.setGravity(Gravity.CENTER);
            column.addView(name, new LinearLayout.LayoutParams(-1, -2));
            Help.set(fader, panel.bandName(index), SystemEqPanel.bandHelp());
            fader.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
                @Override public void onProgressChanged(SeekBar view, int progress, boolean fromUser) {
                    if (fromUser && !syncing[0]) panel.editorBand(band, progress);
                }
                @Override public void onStartTrackingTouch(SeekBar view) { panel.editorTouch(true); }
                @Override public void onStopTrackingTouch(SeekBar view) { panel.editorTouch(false); }
            });
            bank.addView(column, new LinearLayout.LayoutParams(0, -1, 1));
        }
        LinearLayout.LayoutParams bankParams = new LinearLayout.LayoutParams(-1, 0, 1);
        bankParams.topMargin = dp(8);
        // The spectrum bars behind the faders here too, between the values and the names.
        final SpectrumView editorBars = SpectrumView.FEATURE ? new SpectrumView(this) : null;
        main.addView(SpectrumView.behind(this, editorBars, bank, -1, dp(24), dp(22), true), bankParams);

        if (wide) {
            LinearLayout side = Ui.column(this);
            side.addView(header, new LinearLayout.LayoutParams(-1, -2));
            side.addView(new View(this), new LinearLayout.LayoutParams(1, 0, 1));
            side.addView(actions, new LinearLayout.LayoutParams(-1, -2));
            frame.addView(side, new LinearLayout.LayoutParams(dp(128), -1));
            LinearLayout.LayoutParams mainParams = new LinearLayout.LayoutParams(0, -1, 1);
            mainParams.setMarginStart(dp(14));
            frame.addView(main, mainParams);
        } else {
            frame.addView(header, new LinearLayout.LayoutParams(-1, -2));
            LinearLayout.LayoutParams mainParams = new LinearLayout.LayoutParams(-1, 0, 1);
            mainParams.topMargin = dp(10);
            frame.addView(main, mainParams);
            LinearLayout.LayoutParams actionParams = new LinearLayout.LayoutParams(-1, -2);
            actionParams.topMargin = dp(10);
            frame.addView(actions, actionParams);
        }

        final Runnable sync = () -> {
            boolean usable = panel.bandsUsable();
            syncing[0] = true;
            for (int index = 0; index < bands; index++) {
                faders[index].setProgress(panel.bandProgress(index));
                faders[index].setEnabled(usable);
                String value = panel.bandValue(index);
                values[index].setText(value);
                values[index].setTextColor(panel.bandProgress(index) == 12 ? Ui.FAINT : Ui.ACCENT);
                faders[index].setContentDescription(panel.bandName(index) + ", " + value + " decibels");
            }
            syncing[0] = false;
            panel.drawCurve(curve);
            stateLine.setText(panel.stateText());
            stateLine.setTextColor(panel.stateLevel() == SystemEqPanel.LEVEL_ATTENTION ? Ui.ACCENT : Ui.MUTED);
            for (int index = 0; index < scopes.length; index++) {
                scopes[index].setSelected(index == panel.scope());
                scopes[index].setEnabled(panel.scopeUsable(index));
            }
            presetButton.setText("Preset · " + panel.shownPresetName());
            presetButton.setContentDescription("Preset: " + panel.shownPresetName() + ". Choose another");
            presetButton.setEnabled(panel.presetsUsable());
            save.setEnabled(panel.saveUsable());
            sample.setText(panel.samplePlaying() ? "Stop sample" : "Play sample");
            sample.setContentDescription(panel.samplePlaying() ? "Stop the sample music. " + panel.sampleNote()
                    : "Play the sample music");
            sample.setEnabled(panel.sampleUsable());
            reset.setText(panel.resetLabel());
            reset.setEnabled(panel.resetUsable());
        };

        final android.app.Dialog dialog = new android.app.Dialog(this, android.R.style.Theme_DeviceDefault_NoActionBar);
        dialog.setContentView(frame);
        dialog.setOnKeyListener((shown, code, event) -> dialog.getWindow() != null
                && Pad.dispatch(dialog.getWindow(), event, dialogHost));
        dialog.setOnDismissListener(shown -> {
            panel.setEditor(null);
            editorMark = null;
            if (eqEditor == dialog) eqEditor = null;
        });
        dialog.setOnCancelListener(shown -> Sfx.play(Sfx.BACK));
        done.setOnClickListener(v -> dialog.dismiss());
        eqEditor = dialog;
        Sfx.play(Sfx.OPEN);
        dialog.show();
        android.view.Window window = dialog.getWindow();
        if (window != null) {
            window.setLayout(-1, -1);
            window.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Ui.BACKGROUND));
            window.setStatusBarColor(Ui.BACKGROUND);
            window.setNavigationBarColor(Ui.BACKGROUND);
        }
        keepGamepadFocus(frame);
        panel.setEditor(sync);
        showWorking();
        // With a gamepad, start on the first fader: that is what the editor is for. A view can only
        // take focus once it has a size, so this waits for the window's first layout.
        faders[0].post(() -> { if (!frame.isInTouchMode()) faders[0].requestFocus(); });
    }

    /** The list behind the editor's Preset button: the ready-made presets, then the user's own, three to a row. */
    private void choosePreset(final SystemEqPanel panel) {
        LinearLayout body = dialogBody("Presets", "");
        ScrollView scroll = new ScrollView(this);
        scroll.setFocusable(false);
        LinearLayout grid = Ui.column(this);
        scroll.addView(grid, new ScrollView.LayoutParams(-1, -2));
        LinearLayout.LayoutParams scrollParams = new LinearLayout.LayoutParams(-1, -2, 1);
        scrollParams.topMargin = dp(10);
        body.addView(scroll, scrollParams);
        Button cancel = Ui.cancel(this, "Cancel");
        LinearLayout actions = Ui.row(this);
        actions.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1));
        actions.addView(cancel, new LinearLayout.LayoutParams(-2, -2));
        Ui.add(body, actions, 12);
        final AlertDialog dialog = new AlertDialog.Builder(this).setView(body).create();
        cancel.setOnClickListener(v -> dialog.dismiss());
        final View[] current = {null};
        boolean anyChosen = panel.shownBuiltIn() >= 0 || panel.shownCustom() >= 0;
        String[] builtIn = panel.builtInNames();
        Library library = panel.presetLibrary();
        final int perRow = 3;
        for (int group = 0; group < 2; group++) {
            int count = group == 0 ? builtIn.length : library.size();
            if (group == 1 && count > 0) Ui.add(grid, Ui.caption(this, "Yours"), 12);
            LinearLayout line = null;
            for (int index = 0; index < count; index++) {
                final int target = index;
                final boolean own = group == 1;
                String name = own ? library.name(index) : builtIn[index];
                if (index % perRow == 0) {
                    line = Ui.row(this);
                    Ui.add(grid, line, index == 0 && !own ? 0 : 8);
                }
                Button chip = Ui.chip(this, name);
                chip.setSingleLine(true);
                chip.setEllipsize(android.text.TextUtils.TruncateAt.END);
                chip.setContentDescription(name + (own ? ", your preset" : " preset"));
                boolean chosen = own ? index == panel.shownCustom() : index == panel.shownBuiltIn();
                chip.setSelected(chosen);
                // With a gamepad, start on the preset in use, or on the first one for a hand-made curve.
                if (chosen || (!anyChosen && current[0] == null)) current[0] = chip;
                chip.setOnClickListener(v -> {
                    dialog.dismiss();
                    if (own) panel.chooseCustom(target); else panel.chooseBuiltIn(target);
                });
                Help.set(chip, name, own ? "One of your own presets. It moves the faders to the saved curve, with "
                        + "its preamp choice, and applies it."
                        : "A ready-made curve. It moves the faders and applies like any other change. These presets "
                        + "only cut, so the overall level stays the same.");
                LinearLayout.LayoutParams chipParams = new LinearLayout.LayoutParams(0, -2, 1);
                if (index % perRow > 0) chipParams.setMarginStart(dp(8));
                line.addView(chip, chipParams);
            }
            // Empty places keep the last row's chips the same width as the others.
            for (int place = count % perRow; line != null && place > 0 && place < perRow; place++) {
                LinearLayout.LayoutParams gap = new LinearLayout.LayoutParams(0, 1, 1);
                gap.setMarginStart(dp(8));
                line.addView(new View(this), gap);
            }
        }
        present(dialog, 460);
        final View start = current[0];
        if (start != null) start.post(() -> { if (!start.isInTouchMode()) start.requestFocus(); });
    }

    private File pendingCompatibilityFile() {
        if (!pendingCompatibility.matches("dmg-audio-compatibility-[A-Za-z0-9_-]+\\.zip")) return null;
        return new File(getCacheDir(), pendingCompatibility);
    }

    private void finishCompatibilityExport(int result, Intent data) {
        final File archive = pendingCompatibilityFile();
        pendingCompatibility = "";
        if (result != RESULT_OK || data == null || data.getData() == null) {
            if (archive != null) archive.delete();
            return;
        }
        if (archive == null || !archive.isFile()) {
            notice("The temporary report is unavailable. Export it again.");
            return;
        }
        final Uri destination = data.getData();
        busy = true;
        updateControls();
        worker.execute(() -> {
            String message;
            try (InputStream input = new FileInputStream(archive);
                    OutputStream output = getContentResolver().openOutputStream(destination, "wt")) {
                if (output == null) throw new java.io.IOException("No output stream");
                byte[] buffer = new byte[16384];
                int count;
                while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
                message = "Compatibility ZIP saved. Share this file for review.";
            } catch (Exception error) {
                message = "Could not save the compatibility ZIP: " + error.getMessage();
            } finally {
                archive.delete();
            }
            final String toast = message;
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                busy = false;
                updateControls();
                notice(toast);
            });
        });
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == OVERLAY_PERMISSION) {
            finishOverlayPermission();
            return;
        }
        if (request == EXPORT_COMPATIBILITY) {
            finishCompatibilityExport(result, data);
            return;
        }
        if (request == VISUALISER_FOLDER) {
            if (result == RESULT_OK && data != null && data.getData() != null) finishVisualiserFolder(data.getData());
            return;
        }
        if (request == VISUALISER_LISTS_EXPORT || request == VISUALISER_LISTS_IMPORT) {
            if (result != RESULT_OK || data == null || data.getData() == null) return;
            if (request == VISUALISER_LISTS_EXPORT) finishVisualiserListsExport(data.getData());
            else finishVisualiserListsImport(data.getData());
            return;
        }
        if (request == EXPORT_PRESETS || request == IMPORT_PRESETS) {
            if (result != RESULT_OK || data == null || data.getData() == null) {
                pendingPresets = "";
                return;
            }
            if (request == EXPORT_PRESETS) finishPresetExport(data.getData());
            else finishPresetImport(data.getData());
            return;
        }
        if (request != EXPORT_REPORT || result != RESULT_OK || data == null || data.getData() == null) return;
        final Uri destination = data.getData();
        final String contents = pendingExport;
        worker.execute(() -> {
            String message;
            try (OutputStream output = getContentResolver().openOutputStream(destination, "wt")) {
                if (output == null) throw new java.io.IOException("No output stream");
                output.write(contents.getBytes(StandardCharsets.UTF_8));
                message = "Diagnostic report saved.";
            } catch (Exception error) {
                message = "Could not save the report: " + error.getMessage();
            }
            final String toast = message;
            runOnUiThread(() -> {
                if (!isFinishing() && !isDestroyed()) notice(toast);
            });
        });
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        state.putBoolean("volume", volumeSwitch.isChecked());
        state.putString("volumeMode", volumeMode);
        state.putString("customVolumeCurve", customVolumeCurve);
        state.putBoolean("gate", gateSwitch.isChecked());
        state.putBoolean("precision", precisionSwitch.isChecked());
        state.putBoolean("eq_periodic", eqPeriodicSwitch.isChecked());
        state.putBoolean("expander_ll", expanderLlSwitch.isChecked());
        state.putBoolean("expander_ull", expanderUllSwitch.isChecked());
        state.putBoolean("expander_media", expanderMediaSwitch.isChecked());
        state.putBoolean("ull_bass_bypass", ullBassBypassSwitch.isChecked());
        state.putBoolean("media_gain_unity", mediaGainUnitySwitch.isChecked());
        state.putBoolean("exact_volume_music", exactMusicSwitch.isChecked());
        state.putBoolean("exact_volume_ull", exactUllSwitch.isChecked());
        if (usbEqSwitch != null) state.putBoolean("usb_eq", usbEqSwitch.isChecked());
        state.putInt("game_path", gamePathControl.getSelectedItemPosition());
        state.putInt("eq", eqModeControl.getSelectedItemPosition());
        state.putInt("page", page);
        state.putBoolean("configurationLoaded", configurationLoaded);
        state.putString("report", report);
        state.putString("pendingExport", pendingExport);
        state.putString("pendingCompatibility", pendingCompatibility);
        state.putBoolean("overlayPermissionPending", overlayPermissionPending);
        state.putString("pendingPresets", pendingPresets);
        if (keepStatus) saveStatus(state);
        super.onSaveInstanceState(state);
    }

    /** The line under the Overview headline; hidden when there is nothing to say. */
    private void setExplanation(CharSequence text) {
        explanation.setText(text);
        explanation.setVisibility(text == null || text.length() == 0 ? View.GONE : View.VISIBLE);
    }

    /** What the last check found, for a rebuild that only changes the look. Read back by {@link #restoreStatus}. */
    private void saveStatus(Bundle state) {
        StringBuilder known = new StringBuilder();
        for (Map.Entry<String, String> entry : status.entrySet()) {
            known.append(entry.getKey()).append('=').append(entry.getValue()).append('\n');
        }
        state.putString("status", known.toString());
        state.putString("headline", String.valueOf(headline.getText()));
        state.putBoolean("headlineAttention", headline.getCurrentTextColor() == Ui.ACCENT);
        state.putString("explanation", String.valueOf(explanation.getText()));
        state.putString("deviceLine", String.valueOf(deviceLine.getText()));
        state.putInt("statusLevel", statusLevel);
        state.putString("verifySummary", verifySummary);
    }

    private void requestRouteOverlay() {
        boolean notifications = Build.VERSION.SDK_INT < 33
                || checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED;
        if (Settings.canDrawOverlays(this) && notifications) {
            startRouteOverlay();
            return;
        }
        // On a supported device the app allows its own overlay and notifications through root first
        // (the FIT Elite blocks the overlay setting for apps installed from a file); Android's own
        // settings page and question stay the fallback.
        if ("1".equals(status.get("supported"))) {
            new Thread(() -> {
                RootClient.Result granted = root.grantOverlay();
                boolean ok = granted.exitCode == 0 && "1".equals(parseStatus(granted.output).get("overlay_granted"));
                // Android applies the change to this process a moment later.
                for (int tries = 0; ok && tries < 20 && !Settings.canDrawOverlays(this); tries++) pause(100);
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed()) return;
                    if (Settings.canDrawOverlays(this)) startRouteOverlay();
                    else openOverlaySettings();
                });
            }, "overlay-grant").start();
            return;
        }
        if (Settings.canDrawOverlays(this)) {
            startRouteOverlay();
            return;
        }
        openOverlaySettings();
    }

    private void openOverlaySettings() {
        overlayPermissionPending = true;
        try {
            startActivityForResult(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                    Uri.parse("package:" + getPackageName())), OVERLAY_PERMISSION);
        } catch (RuntimeException error) {
            overlayPermissionPending = false;
            notice("Allow Display over other apps for " + APP_NAME + " in Android Settings, "
                    + "then tap Show overlay.");
        }
    }

    private void finishOverlayPermission() {
        if (!overlayPermissionPending) return;
        overlayPermissionPending = false;
        if (Settings.canDrawOverlays(this)) startRouteOverlay();
        else notice("Display over other apps permission is needed for the overlay.");
    }

    private void startRouteOverlay() {
        // Optional: the overlay still works if notifications are declined.
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                        != PackageManager.PERMISSION_GRANTED
                && !getPreferences(MODE_PRIVATE).getBoolean("overlayNotificationAsked", false)) {
            getPreferences(MODE_PRIVATE).edit().putBoolean("overlayNotificationAsked", true).apply();
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},
                    OVERLAY_NOTIFICATION_PERMISSION);
            return;
        }
        try {
            startForegroundService(new Intent(this, RouteOverlayService.class));
        } catch (RuntimeException error) {
            notice("Could not start the route overlay. Try again while this app is open.");
        }
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request == OVERLAY_NOTIFICATION_PERMISSION && Settings.canDrawOverlays(this)) startRouteOverlay();
        if (request == UPDATE_NOTIFICATION_PERMISSION && results.length > 0
                && results[0] != PackageManager.PERMISSION_GRANTED && updateNotifySwitch != null) {
            // Without notifications the daily check could tell nobody, so it is switched off again.
            updateNotifySwitch.setChecked(false);
            notice("Notifications are off for this app, so update notices stay off.");
        }
    }

    @Override protected void onPause() {
        // The sample music ends, and the app's sounds let go of the speaker path, when the app is not in front.
        stopSample("");
        // A theme change rebuilds the screen (recreate): the app stays in front, so its sounds keep the
        // speaker path. Letting it go and opening it again made the Speaker EQ worker write the EQ again.
        if (!isChangingConfigurations()) Sfx.onScreen(false);
        super.onPause();
    }

    @Override protected void onResume() {
        super.onResume();
        if (clearDataOnReturn || getSharedPreferences(EqPrefs.FILE, 0).getBoolean(CLEAR_ON_RETURN, false)) {
            // The uninstall was cancelled: everything else is gone already, so the app's data goes too.
            clearDataOnReturn = false;
            getSharedPreferences(EqPrefs.FILE, 0).edit().remove(CLEAR_ON_RETURN).commit();
            clearOwnData();
            return;
        }
        Sfx.onScreen(true);
        // The overlay EQ panel may have changed the EQ while the app was away.
        if (systemEqPanel != null) {
            systemEqPanel.reloadLibraryIfChanged();
            systemEqPanel.resyncIfChanged();
        }
        // Some Settings implementations omit an activity result. Always verify the grant.
        if (overlayPermissionPending && Settings.canDrawOverlays(this)) finishOverlayPermission();
    }

    /**
     * Stops the sample when the screen goes away, but never in the middle of a Speaker EQ write: a
     * path that closes between two steps of a write leaves the EQ off until Restore filters (see
     * {@link #closeSample}). Silent at once, closed when the write has ended, unless a new screen
     * took the player meanwhile.
     */
    private static void stopSampleAfterWrites() {
        if (!TunePlayer.playing() || !SystemEqPanel.writing()) {
            TunePlayer.stop();
            return;
        }
        TunePlayer.mute(true);
        final long mine = TunePlayer.claims();
        final long giveUp = android.os.SystemClock.uptimeMillis() + 30000;
        final android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());
        main.postDelayed(new Runnable() {
            @Override public void run() {
                if (TunePlayer.claims() != mine) return;
                if (SystemEqPanel.writing() && android.os.SystemClock.uptimeMillis() < giveUp) {
                    main.postDelayed(this, 250);
                    return;
                }
                TunePlayer.stop();
            }
        }, 250);
    }

    @Override protected void onDestroy() {
        if (UpdateClient.listener == updateListener) UpdateClient.listener = null;
        updateWorker.shutdown();
        // Nothing of the sample outlives the activity.
        sampleHandler.removeCallbacks(closeSample);
        sampleHandler.removeCallbacks(startWaitingSample);
        sampleClosing = sampleRestart = sampleWaiting = false;
        quietForMedia(false);
        if (eqEditor != null) eqEditor.dismiss();
        // First: this may send a fader change that was still waiting.
        if (systemEqPanel != null) systemEqPanel.dispose();
        if (headphoneEqPanel != null) headphoneEqPanel.dispose();
        stopSampleAfterWrites();
        worker.shutdown(); // Let an already-started write finish; do not interrupt root halfway through.
        // Leaving the app ends its idle root shell. A write still in progress keeps it.
        if (isFinishing()) RootClient.closeSession();
        super.onDestroy();
    }

    private String value(String key, String fallback) {
        String found = status.get(key);
        return found == null || found.isEmpty() ? fallback : found;
    }

    private int dp(int size) {
        return Ui.dp(this, size);
    }
}
