package dev.dmgaudio.fix;

/**
 * The text file that carries the user's own EQ presets and volume curves from one
 * device to another. Plain Java.
 *
 * A first line that names the format, then two sections of "name TAB value" lines, the
 * same lines {@link Library} stores. Nothing read from a file is trusted: every line
 * goes through the library's own checks before it is kept.
 */
final class PresetFile {
    static final String HEADER = "Ayaneo Audio Tweaks presets 1";
    static final int MAX_LENGTH = 65536;
    private static final String EQ = "[eq]";
    private static final String VOLUME = "[volume]";
    /**
     * The app's own settings ({@link AppSettings}), when the person put them in. This part stands
     * before the two lists, where versions up to 0.8.0 ignore every line.
     */
    private static final String SETTINGS = "[settings]";
    /** The Tweaks page's choices of the device named in the From line; also before the two lists. */
    private static final String TWEAKS = "[tweaks]";

    private PresetFile() { }

    /** The line that names the device a file was made on: "From TAB model TAB firmware build". */
    private static final String FROM = "From";
    static final int MAX_SOURCE = 64;

    static String write(Library eq, Library volume) {
        return write(eq, volume, null, null);
    }

    /**
     * The file, with the device and firmware build it was made on when both are known. That
     * line stands before the first section, where older versions of the app ignore it. No
     * name or serial number is written.
     */
    static String write(Library eq, Library volume, String model, String firmware) {
        return write(eq, volume, model, firmware, "");
    }

    /** The same file with the app's settings lines in it; empty lines leave that part out. */
    static String write(Library eq, Library volume, String model, String firmware, String settings) {
        return write(eq, volume, model, firmware, settings, "");
    }

    /**
     * The same with the Tweaks page's choices. They are written only together with the device
     * line: without it no app could tell which device they belong to.
     */
    static String write(Library eq, Library volume, String model, String firmware, String settings, String tweaks) {
        String cleanModel = cleanSource(model), cleanFirmware = cleanSource(firmware);
        String from = cleanModel == null || cleanFirmware == null ? ""
                : FROM + "\t" + cleanModel + "\t" + cleanFirmware + "\n";
        String own = settings == null || settings.isEmpty() ? "" : SETTINGS + "\n" + settings;
        if (tweaks != null && !tweaks.isEmpty() && !from.isEmpty()) own += TWEAKS + "\n" + tweaks;
        return HEADER + "\n" + from + own + EQ + "\n" + section(eq) + VOLUME + "\n" + section(volume);
    }

    /** Printable text without tabs, at most {@link #MAX_SOURCE} characters, or null when nothing is left. */
    static String cleanSource(String value) {
        if (value == null) return null;
        StringBuilder clean = new StringBuilder();
        for (int index = 0; index < value.length() && clean.length() < MAX_SOURCE; index++) {
            char c = value.charAt(index);
            clean.append(c >= 0x20 && c < 0x7f ? c : ' ');
        }
        String result = clean.toString().replaceAll(" +", " ").trim();
        return result.isEmpty() ? null : result;
    }

    /**
     * The device and firmware build a preset file names, {model, firmware}, or null when the
     * file names none (older versions of the app) or is not a preset file. Read only before
     * the first section; the text is shown to the user, never acted on.
     */
    static String[] source(String text) {
        if (text == null || text.length() > MAX_LENGTH) return null;
        if (text.startsWith("\ufeff")) text = text.substring(1);
        String[] lines = text.split("\r?\n", -1);
        if (lines.length == 0 || !HEADER.equals(lines[0].trim())) return null;
        for (int index = 1; index < lines.length; index++) {
            String line = lines[index];
            if (EQ.equals(line.trim()) || VOLUME.equals(line.trim()) || SETTINGS.equals(line.trim())
                    || TWEAKS.equals(line.trim())) return null;
            String[] parts = line.split("\t", -1);
            if (parts.length != 3 || !FROM.equals(parts[0])) continue;
            String model = cleanSource(parts[1]), firmware = cleanSource(parts[2]);
            return model == null || firmware == null ? null : new String[]{model, firmware};
        }
        return null;
    }

    private static String section(Library library) {
        String lines = library.encode();
        return lines.isEmpty() ? "" : lines + "\n";
    }

    /**
     * The end of the import message's first sentence: the device and firmware build the file
     * names, and a note when they differ from this device. A file from an older version names
     * none. Nothing is stored per preset.
     */
    static String importSource(String[] source, String model, String firmware) {
        if (source == null) return ".";
        String from = " from a " + source[0] + " (firmware " + source[1] + ").";
        String thisModel = cleanSource(model), thisFirmware = cleanSource(firmware);
        if (!source[0].equals(thisModel)) {
            return from + " It was made on another device: the same curve can sound different here.";
        }
        if (!source[1].equals(thisFirmware)) return from + " It was made on other firmware.";
        return from;
    }

    /**
     * The EQ lines, the volume lines, the app settings lines and the Tweaks lines of a preset file,
     * or null when the text is not one. The last two count only before the two lists.
     */
    static String[] read(String text) {
        if (text == null || text.length() > MAX_LENGTH) return null;
        if (text.startsWith("﻿")) text = text.substring(1);
        String[] lines = text.split("\r?\n", -1);
        if (lines.length == 0 || !HEADER.equals(lines[0].trim())) return null;
        StringBuilder[] found = {new StringBuilder(), new StringBuilder(), new StringBuilder(), new StringBuilder()};
        int section = -1;
        boolean lists = false;
        for (int index = 1; index < lines.length; index++) {
            String line = lines[index];
            if (EQ.equals(line.trim())) section = 0;
            else if (VOLUME.equals(line.trim())) section = 1;
            else if (SETTINGS.equals(line.trim()) && !lists) section = 2;
            else if (TWEAKS.equals(line.trim()) && !lists) section = 3;
            else if (section >= 0 && !line.isEmpty()) found[section].append(line).append('\n');
            lists |= section == 0 || section == 1;
        }
        return new String[]{found[0].toString(), found[1].toString(), found[2].toString(), found[3].toString()};
    }

    /**
     * Adds the entries of one library to another without replacing anything the user has.
     * A setting already present under any name is left alone; a name already taken by a
     * different setting gets a number after it.
     *
     * @return how many were added, how many were already there, and how many did not fit
     */
    static int[] merge(Library into, Library from) {
        int added = 0, present = 0, refused = 0;
        for (int index = 0; index < from.size(); index++) {
            String value = from.value(index);
            if (into.find(value) >= 0) {
                present++;
                continue;
            }
            String name = freeName(into, from.name(index));
            if (name != null && into.put(name, value)) added++;
            else refused++;
        }
        return new int[]{added, present, refused};
    }

    private static String freeName(Library into, String wanted) {
        if (into.indexOf(wanted) < 0) return wanted;
        for (int number = 2; number <= 99; number++) {
            String suffix = " " + number;
            int[] points = wanted.codePoints().limit(Library.MAX_NAME - suffix.length()).toArray();
            String candidate = Library.cleanName(new String(points, 0, points.length) + suffix);
            if (into.indexOf(candidate) < 0) return candidate;
        }
        return null;
    }
}
