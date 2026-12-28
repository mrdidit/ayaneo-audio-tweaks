package dev.dmgaudio.fix;

import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;

import java.io.File;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;

/**
 * The user's own folder of MilkDrop presets, chosen once through Android's folder picker: the app
 * can read that folder and nothing else, and needs no storage permission. None are part of the app.
 */
final class VisualiserPresets {
    /** In EqPrefs.FILE: the chosen folder, and the preset shown last. */
    static final String FOLDER = "visualiser_folder", LAST = "visualiser_preset";
    /**
     * Set just before a preset is given to the engine and taken away once it has drawn for a moment.
     * Found still set at the next opening, the engine went down with that preset: it joins SKIPPED,
     * and is not shown again unless it is picked by hand.
     */
    static final String LOADING = "visualiser_loading", SKIPPED = "visualiser_skipped";
    static final String FPS = "visualiser_fps";
    /**
     * The user's own lists: shown under "Favourites", and never shown by itself again. They, SKIPPED,
     * LAST and LOADING name a preset by its place inside the chosen folder ("Geiss/Feedback 2.milk"),
     * so they hold when the folder is chosen again, moved or copied back.
     */
    static final String FAVOURITES = "visualiser_favourites", HIDDEN = "visualiser_hidden";
    /** The auto change mode Select goes back to, and whether the button map was shown once. */
    static final String AUTO_LAST = "visualiser_auto_last", HINT_SEEN = "visualiser_hint_seen_2";

    /** The browser's own folders, beside the ones on disk; no real folder's name starts like these. */
    static final String SETTINGS_FOLDER = "\u0001settings", FAVOURITES_FOLDER = "\u0001favourites", HIDDEN_FOLDER = "\u0001hidden",
            CRASHED_FOLDER = "\u0001crashed";

    /** The settings inside the visualiser, each a whole number in EqPrefs.FILE. */
    static final int AUTO_MODE = 0, AUTO_SECONDS = 1, BLEND_TENTHS = 2, SLEEP_MINUTES = 3, SCALE_DOWN = 4, PICTURES = 5, BEAT_TENTHS = 6, BORDERS = 7,
            CUT_TENTHS = 8, MESH = 9, ASPECT = 10;
    static final int AUTO_OFF = 0, AUTO_RANDOM = 1, AUTO_IN_ORDER = 2, AUTO_FAVOURITES = 3;
    static final String[] SETTING_NAMES = {"Auto change", "Auto change every", "Blend", "Sleep timer", "Quality",
            "Pictures a second", "Beat sensitivity", "Preset borders", "Change on beats", "Mesh detail",
            "Aspect correction"};
    static final String[] SETTING_KEYS = {"visualiser_auto_mode", "visualiser_auto_seconds", "visualiser_blend_tenths",
            "visualiser_sleep_minutes", "visualiser_scale_down", FPS, "visualiser_beat_tenths", "visualiser_borders",
            "visualiser_cut_tenths", "visualiser_mesh", "visualiser_aspect"};
    /** How a setting is set: a few named choices, a slider, or a switch. */
    static final int CHOICE = 0, SLIDER = 1, SWITCH = 2;
    static final int[] SETTING_KINDS = {CHOICE, SLIDER, SLIDER, SLIDER, CHOICE, CHOICE, SLIDER, SWITCH, CHOICE, CHOICE, SWITCH};
    /** A choice's values; a slider's lowest, highest and step; a switch's on and off. */
    static final int[][] SETTING_VALUES = {{0, 1, 2, 3}, {10, 300, 5}, {0, 50, 5}, {0, 120, 5}, {2, 1}, {30, 60}, {5, 30, 1}, {1, 0},
            {0, 30, 20, 10}, {32, 48, 96}, {1, 0}};
    /** A choice's and a switch's names; a slider's value is written by {@link #settingValue}. */
    static final String[][] SETTING_LABELS = {{"Off", "Random", "In order", "Favourites"}, {}, {}, {}, {"Half", "Full"}, {"30", "60"}, {},
            {"Shown", "Hidden"}, {"Off", "Low", "Normal", "High"}, {"Low", "Normal", "High"}, {"On", "Off"}};
    static final int[] SETTING_DEFAULTS = {0, 30, 15, 0, 2, 30, 10, 1, 0, 48, 1};
    /** A change on a beat comes no sooner than this after the last change. */
    static final double CUT_SECONDS = 10;

    /** The mesh's rows for its columns: 32 x 24, 48 x 32, 96 x 64. */
    static int meshHeight(int width) { return width <= 32 ? 24 : width * 2 / 3; }

    /**
     * The preset's text with its two border sizes set to nothing, for "Preset borders: Hidden". A
     * border a preset sizes by its own code each picture is the preset's and stays.
     */
    static String noBorders(String text) {
        return text == null ? null : text.replaceAll("(?mi)^([ \\t]*(?:ob_size|ib_size)[ \\t]*=).*$", "$10");
    }

    /** The user's three lists as a file to keep or carry over: one preset a line, by its place in the folder. */
    static final String LISTS_HEAD = "# Ayaneo Audio Tweaks visualiser lists 1";
    static final int LISTS_BYTES_MOST = 1024 * 1024;

    static String listsText(java.util.Set<String> favourites, java.util.Set<String> hidden, java.util.Set<String> crashed) {
        StringBuilder text = new StringBuilder(LISTS_HEAD).append('\n');
        String[] kinds = {"favourite", "hidden", "crashed"};
        java.util.List<java.util.Set<String>> lists = java.util.Arrays.asList(favourites, hidden, crashed);
        for (int kind = 0; kind < kinds.length; kind++) {
            for (String place : new java.util.TreeSet<>(lists.get(kind))) {
                if (place.indexOf('\n') < 0 && place.indexOf('\t') < 0) text.append(kinds[kind]).append('\t').append(place).append('\n');
            }
        }
        return text.toString();
    }

    /**
     * Adds a lists file's presets to the three lists; nothing is taken away. Returns how many lines
     * it read, or -1 for a file that is not one of these.
     */
    static int addLists(String text, java.util.Set<String> favourites, java.util.Set<String> hidden, java.util.Set<String> crashed) {
        if (text == null) return -1;
        String[] lines = text.split("\r?\n");
        if (lines.length == 0 || !LISTS_HEAD.equals(lines[0].trim())) return -1;
        int read = 0;
        for (int i = 1; i < lines.length; i++) {
            int tab = lines[i].indexOf('\t');
            if (tab <= 0 || tab == lines[i].length() - 1) continue;
            String kind = lines[i].substring(0, tab), place = lines[i].substring(tab + 1);
            java.util.Set<String> list = "favourite".equals(kind) ? favourites : "hidden".equals(kind) ? hidden : "crashed".equals(kind) ? crashed : null;
            if (list == null) continue;
            list.add(place);
            read++;
        }
        return read;
    }

    private static int place(int setting, int value) {
        int[] values = SETTING_VALUES[setting];
        for (int i = 0; i < values.length; i++) if (values[i] == value) return i;
        return -1;
    }

    /** A stored value, or the setting's own when what is stored is not one it can have. */
    static int value(int setting, int saved) {
        if (SETTING_KINDS[setting] != SLIDER) return place(setting, saved) >= 0 ? saved : SETTING_DEFAULTS[setting];
        int[] range = SETTING_VALUES[setting];
        return saved >= range[0] && saved <= range[1] && (saved - range[0]) % range[2] == 0 ? saved : SETTING_DEFAULTS[setting];
    }

    /** The value {@code by} places on: a slider stops at its ends, a choice and a switch go round. */
    static int next(int setting, int value, int by) {
        int[] values = SETTING_VALUES[setting];
        int now = value(setting, value);
        if (SETTING_KINDS[setting] == SLIDER) return Math.max(values[0], Math.min(values[1], now + by * values[2]));
        return values[Math.floorMod(place(setting, now) + by, values.length)];
    }

    /** Which of the setting's choices a stored value is, from 0. */
    static int choice(int setting, int value) { return place(setting, value(setting, value)); }

    /** A slider's steps from its lowest value, and back. */
    static int sliderSteps(int setting) { return (SETTING_VALUES[setting][1] - SETTING_VALUES[setting][0]) / SETTING_VALUES[setting][2]; }
    static int sliderAt(int setting, int value) { return (value(setting, value) - SETTING_VALUES[setting][0]) / SETTING_VALUES[setting][2]; }
    static int sliderValue(int setting, int steps) {
        return next(setting, SETTING_VALUES[setting][0], Math.max(0, Math.min(sliderSteps(setting), steps)));
    }

    /** The value as the user reads it: "Off", "45 s", "2 min 30 s", "1.5 s", "15 min", "1.2 x". */
    static String settingValue(int setting, int value) {
        int now = value(setting, value);
        if (SETTING_KINDS[setting] != SLIDER) return SETTING_LABELS[setting][place(setting, now)];
        switch (setting) {
            case AUTO_SECONDS:
                return now < 60 ? now + " s" : now % 60 == 0 ? now / 60 + " min" : now / 60 + " min " + now % 60 + " s";
            case BLEND_TENTHS:
                return now == 0 ? "Off" : now % 10 == 0 ? now / 10 + " s" : now / 10 + "." + now % 10 + " s";
            case SLEEP_MINUTES:
                return now == 0 ? "Off" : now < 60 ? now + " min" : now % 60 == 0 ? now / 60 + " h" : now / 60 + " h " + now % 60 + " min";
            default:
                return now / 10 + "." + now % 10 + " x";
        }
    }

    static String settingLine(int setting, int value) { return SETTING_NAMES[setting] + ": " + settingValue(setting, value); }

    static int setting(android.content.SharedPreferences preferences, int setting) {
        try {
            return value(setting, preferences.getInt(SETTING_KEYS[setting], SETTING_DEFAULTS[setting]));
        } catch (ClassCastException other) {
            return SETTING_DEFAULTS[setting];
        }
    }

    /** The name a folder shows by: the browser's own folders have plain names. */
    static String folderTitle(String folder) {
        if (folder.isEmpty()) return "Presets";
        if (SETTINGS_FOLDER.equals(folder)) return "Visualisation Settings";
        if (FAVOURITES_FOLDER.equals(folder)) return "Favourites";
        if (HIDDEN_FOLDER.equals(folder)) return "Hidden";
        if (CRASHED_FOLDER.equals(folder)) return "Crashed";
        return folder;
    }

    /** Where a page key lands: a page on, held at the ends. */
    static int page(int position, int count, int pageRows, int by) {
        return count <= 0 ? 0 : Math.max(0, Math.min(count - 1, position + by * Math.max(1, pageRows)));
    }

    static int fps(int saved) { return saved == 60 ? 60 : 30; }

    /** The presets of one of the user's lists, in the list's order, for the browser's own folders. */
    static List<Row> listed(List<Entry> presets, java.util.Set<String> places) {
        List<Row> rows = new ArrayList<>();
        for (int i = 0; i < presets.size(); i++) {
            if (places.contains(presets.get(i).path())) rows.add(new Row(title(presets.get(i).name), null, i));
        }
        return rows;
    }

    /**
     * A name stored by the file's address, as before 0.12.5, as its place inside the folder; any
     * other name as it is. An address always holds a ":", a place of this folder never needs one to be found.
     */
    static String place(String stored, List<Entry> presets) {
        if (stored == null) return null;
        for (Entry entry : presets) if (entry.document.equals(stored)) return entry.path();
        return stored;
    }

    static java.util.Set<String> byPlace(java.util.Set<String> stored, List<Entry> presets) {
        java.util.Map<String, String> places = new java.util.HashMap<>();
        for (Entry entry : presets) places.put(entry.document, entry.path());
        java.util.Set<String> moved = new java.util.HashSet<>();
        for (String name : stored) moved.add(places.containsKey(name) ? places.get(name) : name);
        return moved;
    }

    /**
     * The browser's rows: at the top "Favourites", "Hidden" and "Crashed" while they hold a preset
     * of this folder, then what is on disk. The settings are a menu of their own.
     */
    static List<Row> rows(List<Entry> presets, String folder, java.util.Set<String> favourites, java.util.Set<String> hidden,
                          java.util.Set<String> crashed) {
        if (FAVOURITES_FOLDER.equals(folder)) return listed(presets, favourites);
        if (HIDDEN_FOLDER.equals(folder)) return listed(presets, hidden);
        if (CRASHED_FOLDER.equals(folder)) return listed(presets, crashed);
        List<Row> rows = new ArrayList<>();
        if (folder.isEmpty()) {
            if (!listed(presets, favourites).isEmpty()) rows.add(new Row("Favourites", FAVOURITES_FOLDER, -1));
            if (!listed(presets, hidden).isEmpty()) rows.add(new Row("Hidden", HIDDEN_FOLDER, -1));
            if (!listed(presets, crashed).isEmpty()) rows.add(new Row("Crashed", CRASHED_FOLDER, -1));
        }
        rows.addAll(rows(presets, folder));
        return rows;
    }

    /** A random favourite that may be shown, other than the one showing when there is another; -1 for none. */
    static int favourite(List<Entry> presets, java.util.Set<String> favourites, java.util.Set<String> blocked, int current, int pick) {
        List<Integer> open = new ArrayList<>();
        for (int i = 0; i < presets.size(); i++) {
            String place = presets.get(i).path();
            if (favourites.contains(place) && !blocked.contains(place) && i != current) open.add(i);
        }
        if (!open.isEmpty()) return open.get(Math.floorMod(pick, open.size()));
        return current >= 0 && current < presets.size() && favourites.contains(presets.get(current).path()) ? current : -1;
    }
    /** A folder larger than this is read up to here. */
    static final int FILES_MOST = 20000;
    static final int PRESET_BYTES_MOST = 512 * 1024;
    /** Picture files copied beside the app for the engine, which opens them by path. */
    static final int TEXTURES_MOST = 400;
    static final long TEXTURE_BYTES_MOST = 96L * 1024 * 1024;

    static final class Entry {
        final String name;
        final String document;
        final long size;
        /** The subfolder it is in, from the chosen folder: "" for the folder itself, "stock", "a/b". */
        final String folder;
        Entry(String name, String document, long size) { this(name, document, size, ""); }
        Entry(String name, String document, long size, String folder) {
            this.name = name; this.document = document; this.size = size; this.folder = folder;
        }
        /** Its place inside the chosen folder: "Feedback 2.milk", "Geiss/Feedback 2.milk". */
        String path() { return folder.isEmpty() ? name : folder + "/" + name; }
    }

    /** A line of the browser: a subfolder to open, or a preset by its place in the list. */
    static final class Row {
        final String label;
        final String folder;
        final int preset;
        /** A row of the settings: which one, -1 for any other row. */
        final int setting;
        Row(String label, String folder, int preset) { this.label = label; this.folder = folder; this.preset = preset; this.setting = -1; }
        Row(String label, int setting) { this.label = label; this.folder = null; this.preset = -1; this.setting = setting; }
    }

    /** The folder above; "" for a folder directly in the chosen one, and for the chosen one itself. */
    static String parent(String folder) {
        int slash = folder.lastIndexOf('/');
        return slash < 0 ? "" : folder.substring(0, slash);
    }

    /** What the browser shows in {@code folder}: its subfolders that hold presets, then its own presets. */
    static List<Row> rows(List<Entry> presets, String folder) {
        java.util.TreeSet<String> folders = new java.util.TreeSet<>(String.CASE_INSENSITIVE_ORDER);
        List<Row> own = new ArrayList<>();
        String inside = folder.isEmpty() ? "" : folder + "/";
        for (int i = 0; i < presets.size(); i++) {
            Entry entry = presets.get(i);
            if (entry.folder.equals(folder)) own.add(new Row(title(entry.name), null, i));
            else if (entry.folder.startsWith(inside)) {
                String rest = entry.folder.substring(inside.length());
                int slash = rest.indexOf('/');
                folders.add(slash < 0 ? rest : rest.substring(0, slash));
            }
        }
        List<Row> rows = new ArrayList<>();
        for (String name : folders) rows.add(new Row(name, inside + name, -1));
        rows.addAll(own);
        return rows;
    }

    /** The row to stand on: the preset shown, or the subfolder just left; the first otherwise. */
    static int rowOf(List<Row> rows, int preset, String cameFrom) {
        for (int i = 0; i < rows.size(); i++) {
            Row row = rows.get(i);
            if (row.setting >= 0) continue;
            if (row.folder == null ? row.preset == preset && preset >= 0 : row.folder.equals(cameFrom)) return i;
        }
        return 0;
    }

    /** From {@code start}, the first preset in direction {@code by} that is not skipped; -1 when all are. */
    static int allowed(List<Entry> presets, java.util.Set<String> skipped, int start, int by) {
        int count = presets.size();
        if (count == 0 || start < 0) return -1;
        for (int tried = 0, index = start % count; tried < count; tried++, index = ((index + by) % count + count) % count) {
            if (!skipped.contains(presets.get(index).path())) return index;
        }
        return -1;
    }

    static final class Folder {
        final List<Entry> presets = new ArrayList<>(), pictures = new ArrayList<>();
    }

    private VisualiserPresets() { }

    static boolean preset(String name) { return name != null && name.toLowerCase(java.util.Locale.ROOT).endsWith(".milk"); }

    static boolean picture(String name) {
        if (name == null) return false;
        String lower = name.toLowerCase(java.util.Locale.ROOT);
        for (String end : new String[]{".jpg", ".jpeg", ".png", ".bmp", ".tga", ".dds"}) if (lower.endsWith(end)) return true;
        return false;
    }

    /** The name shown: the file's name without ".milk". */
    static String title(String name) { return preset(name) ? name.substring(0, name.length() - 5) : name; }

    /** The preset {@code by} places on, round the ends; -1 when there is none. */
    static int step(int index, int count, int by) {
        if (count <= 0) return -1;
        if (index < 0) return by >= 0 ? 0 : count - 1;
        return ((index + by) % count + count) % count;
    }

    /** A preset other than the one shown, by {@code pick} (any whole number); -1 when there is none. */
    static int other(int index, int count, int pick) {
        if (count <= 0) return -1;
        if (count == 1) return 0;
        if (index < 0 || index >= count) return Math.floorMod(pick, count);
        return (index + 1 + Math.floorMod(pick, count - 1)) % count;
    }

    /** The app's own processor use between two looks, in per cent of one core. */
    static int cpuPercent(long cpuMs, long wallMs) {
        return wallMs <= 0 ? 0 : (int) Math.max(0, Math.min(999, Math.round(100.0 * cpuMs / wallMs)));
    }

    /** The usage panel's lines. A reading the device does not give ({@code null}) is left out. */
    static String usage(int index, int count, double pictures, double drawMs, int cpu, Integer gpu,
                        Integer cpuMilliC, Integer gpuMilliC, Integer milliamps, boolean charging) {
        StringBuilder text = new StringBuilder();
        if (count > 0 && index >= 0) text.append("Preset ").append(index + 1).append(" / ").append(count).append('\n');
        text.append(Math.round(pictures)).append(" FPS · ").append(Math.round(drawMs * 10) / 10.0).append(" ms\n");
        text.append("App CPU ").append(cpu).append(" %");
        if (cpuMilliC != null) text.append("\nCPU ").append(Math.round(cpuMilliC / 1000.0)).append(" °C");
        if (gpu != null || gpuMilliC != null) {
            text.append("\nGPU");
            if (gpu != null) text.append(' ').append(gpu).append(" %");
            if (gpuMilliC != null) text.append(gpu != null ? " · " : " ").append(Math.round(gpuMilliC / 1000.0)).append(" °C");
        }
        if (milliamps != null) text.append("\nBattery ").append(Math.abs(milliamps)).append(" mA").append(charging ? " · on charge" : "");
        return text.toString();
    }

    /** Where the preset shown last is in the list now; the first when it is gone, -1 for an empty list. */
    static int find(List<Entry> presets, String place) {
        for (int i = 0; i < presets.size(); i++) if (presets.get(i).path().equals(place)) return i;
        return presets.isEmpty() ? -1 : 0;
    }

    /** A picture's file name beside the app: its own name, with nothing that could leave the folder. */
    static String safeName(String name) {
        String plain = name.replaceAll("[^A-Za-z0-9._ -]", "_");
        return plain.startsWith(".") ? "_" + plain : plain;
    }

    static Uri folder(Context context) {
        String saved = context.getSharedPreferences(EqPrefs.FILE, 0).getString(FOLDER, null);
        return saved == null ? null : Uri.parse(saved);
    }

    /** The folder's name for the settings line; empty when it cannot be told. */
    static String folderName(Uri tree) {
        try {
            String id = DocumentsContract.getTreeDocumentId(tree);
            int colon = id.indexOf(':');
            String path = colon >= 0 ? id.substring(colon + 1) : id;
            return path.isEmpty() ? id : path;
        } catch (RuntimeException unknown) {
            return "";
        }
    }

    /** Left and right go through a folder's presets by name, folder after folder. */
    static final java.util.Comparator<Entry> ORDER = (a, b) -> {
        int folders = a.folder.compareToIgnoreCase(b.folder);
        return folders != 0 ? folders : a.name.compareToIgnoreCase(b.name);
    };

    /** Every preset and picture under the folder, in ORDER. Never on the main thread. */
    static Folder read(Context context, Uri tree) {
        Folder found = new Folder();
        java.util.ArrayDeque<String[]> folders = new java.util.ArrayDeque<>();
        int seen = 0;
        try {
            folders.add(new String[]{DocumentsContract.getTreeDocumentId(tree), ""});
            while (!folders.isEmpty() && seen < FILES_MOST) {
                String[] folder = folders.poll();
                Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, folder[0]);
                try (Cursor cursor = context.getContentResolver().query(children, new String[]{
                        DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                        DocumentsContract.Document.COLUMN_MIME_TYPE, DocumentsContract.Document.COLUMN_SIZE}, null, null, null)) {
                    while (cursor != null && cursor.moveToNext() && seen < FILES_MOST) {
                        seen++;
                        String document = cursor.getString(0), name = cursor.getString(1);
                        if (name == null) continue;
                        if (DocumentsContract.Document.MIME_TYPE_DIR.equals(cursor.getString(2))) {
                            folders.add(new String[]{document, folder[1].isEmpty() ? name : folder[1] + "/" + name});
                        } else if (preset(name)) found.presets.add(new Entry(name, document, cursor.getLong(3), folder[1]));
                        else if (picture(name)) found.pictures.add(new Entry(name, document, cursor.getLong(3)));
                    }
                }
            }
        } catch (RuntimeException unreadable) {
            android.util.Log.w("AudioTweaks", "Presets folder could not be read", unreadable);
        }
        java.util.Collections.sort(found.presets, ORDER);
        return found;
    }

    /** A preset's text; null when it cannot be read or is no preset's size. */
    /** The copy of the preset used last, in the app's own files: its place in the folder, a line break, its text. */
    static final String KEPT = "visualiser-last.milk";
    /** Larger than any real preset; a file beyond it is not read back. */
    static final int KEPT_MOST = 512 * 1024;

    static void keep(Context context, String place, String text) {
        if (place == null || place.indexOf('\n') >= 0 || text == null || text.length() > KEPT_MOST) return;
        java.io.File file = new java.io.File(context.getFilesDir(), KEPT), next = new java.io.File(context.getFilesDir(), KEPT + ".new");
        try (java.io.Writer out = new java.io.OutputStreamWriter(new java.io.FileOutputStream(next), java.nio.charset.StandardCharsets.UTF_8)) {
            out.write(place);
            out.write('\n');
            out.write(text);
        } catch (java.io.IOException | RuntimeException failed) {
            next.delete();
            return;
        }
        if (!next.renameTo(file)) next.delete();
    }

    /** {place, text} of the kept copy, or null when there is none or it cannot be read. */
    static String[] kept(Context context) {
        java.io.File file = new java.io.File(context.getFilesDir(), KEPT);
        if (!file.isFile() || file.length() > 4L * KEPT_MOST) return null;
        try {
            byte[] bytes = java.nio.file.Files.readAllBytes(file.toPath());
            return keptParts(new String(bytes, java.nio.charset.StandardCharsets.UTF_8));
        } catch (java.io.IOException | RuntimeException failed) {
            return null;
        }
    }

    static String[] keptParts(String whole) {
        int line = whole == null ? -1 : whole.indexOf('\n');
        if (line <= 0 || line == whole.length() - 1) return null;
        return new String[] {whole.substring(0, line), whole.substring(line + 1)};
    }

    static String text(Context context, Uri tree, Entry entry) {
        try (InputStream in = context.getContentResolver().openInputStream(
                DocumentsContract.buildDocumentUriUsingTree(tree, entry.document))) {
            if (in == null) return null;
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            byte[] buffer = new byte[16384];
            int read;
            while ((read = in.read(buffer)) > 0) {
                out.write(buffer, 0, read);
                if (out.size() > PRESET_BYTES_MOST) return null;
            }
            return new String(out.toByteArray(), java.nio.charset.StandardCharsets.ISO_8859_1);
        } catch (java.io.IOException | RuntimeException unreadable) {
            return null;
        }
    }

    /** Whether the app may delete in the chosen folder: only a folder chosen since 0.12.5 is kept with that right. */
    static boolean writable(Context context, Uri tree) {
        if (tree == null) return false;
        try {
            for (android.content.UriPermission kept : context.getContentResolver().getPersistedUriPermissions()) {
                if (kept.getUri().equals(tree) && kept.isWritePermission()) return true;
            }
        } catch (RuntimeException unknown) {
            // Counts as not allowed.
        }
        return false;
    }

    /** Deletes the preset's file from the user's folder. Only ever on the user's own, confirmed press. Never on the main thread. */
    static boolean delete(Context context, Uri tree, Entry entry) {
        try {
            return DocumentsContract.deleteDocument(context.getContentResolver(),
                    DocumentsContract.buildDocumentUriUsingTree(tree, entry.document));
        } catch (java.io.IOException | RuntimeException refused) {
            return false;
        }
    }

    /**
     * The folder's pictures copied into the app's cache, where the engine can open them by path. A
     * picture already there with the same size is kept. Returns the cache folder.
     */
    static File pictures(Context context, Uri tree, List<Entry> pictures) {
        File folder = new File(context.getCacheDir(), "visualiser-textures");
        if (!folder.isDirectory() && !folder.mkdirs()) return folder;
        java.util.Set<String> kept = new java.util.HashSet<>();
        long bytes = 0;
        int count = 0;
        for (Entry picture : pictures) {
            if (count >= TEXTURES_MOST || picture.size <= 0 || bytes + picture.size > TEXTURE_BYTES_MOST) continue;
            File target = new File(folder, safeName(picture.name));
            if (!kept.add(target.getName())) continue;
            count++;
            bytes += picture.size;
            if (target.isFile() && target.length() == picture.size) continue;
            try (InputStream in = context.getContentResolver().openInputStream(
                    DocumentsContract.buildDocumentUriUsingTree(tree, picture.document));
                 java.io.OutputStream out = new java.io.FileOutputStream(target)) {
                if (in == null) continue;
                byte[] buffer = new byte[65536];
                int read;
                while ((read = in.read(buffer)) > 0) out.write(buffer, 0, read);
            } catch (java.io.IOException | RuntimeException failed) {
                target.delete();
            }
        }
        // Pictures of a folder chosen before are not kept.
        File[] old = folder.listFiles();
        if (old != null) for (File file : old) if (!kept.contains(file.getName())) file.delete();
        return folder;
    }
}
