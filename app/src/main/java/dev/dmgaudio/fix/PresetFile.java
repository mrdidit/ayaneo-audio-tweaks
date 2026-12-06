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

    private PresetFile() { }

    static String write(Library eq, Library volume) {
        return HEADER + "\n" + EQ + "\n" + section(eq) + VOLUME + "\n" + section(volume);
    }

    private static String section(Library library) {
        String lines = library.encode();
        return lines.isEmpty() ? "" : lines + "\n";
    }

    /** The EQ lines and the volume lines of a preset file, or null when the text is not one. */
    static String[] read(String text) {
        if (text == null || text.length() > MAX_LENGTH) return null;
        if (text.startsWith("﻿")) text = text.substring(1);
        String[] lines = text.split("\r?\n", -1);
        if (lines.length == 0 || !HEADER.equals(lines[0].trim())) return null;
        StringBuilder[] found = {new StringBuilder(), new StringBuilder()};
        int section = -1;
        for (int index = 1; index < lines.length; index++) {
            String line = lines[index];
            if (EQ.equals(line.trim())) section = 0;
            else if (VOLUME.equals(line.trim())) section = 1;
            else if (section >= 0 && !line.isEmpty()) found[section].append(line).append('\n');
        }
        return new String[]{found[0].toString(), found[1].toString()};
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
