package dev.dmgaudio.fix;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * The user's own named settings (EQ curves, volume curves), kept in order in one
 * preference string: one "name TAB value" line each. Plain Java.
 *
 * Nothing here is trusted on the way back in: a line that is malformed, has an
 * unusable name, repeats a name or fails the value check is dropped.
 */
final class Library {
    static final int MAX_ENTRIES = 24;
    static final int MAX_NAME = 18;

    /** Returns the value in its canonical spelling, or null to reject it. */
    interface Check { String canonical(String value); }

    private final List<String> names = new ArrayList<>();
    private final List<String> values = new ArrayList<>();
    private final Check check;

    Library(Check check) { this.check = check; }

    static Library parse(String stored, Check check) {
        Library library = new Library(check);
        if (stored == null || stored.length() > 16384) return library;
        for (String line : stored.split("\n", -1)) {
            int tab = line.indexOf('\t');
            if (tab <= 0 || line.indexOf('\t', tab + 1) >= 0) continue;
            String name = line.substring(0, tab);
            if (!name.equals(cleanName(name))) continue;
            library.put(name, line.substring(tab + 1));
        }
        return library;
    }

    String encode() {
        StringBuilder text = new StringBuilder();
        for (int index = 0; index < names.size(); index++) {
            if (index > 0) text.append('\n');
            text.append(names.get(index)).append('\t').append(values.get(index));
        }
        return text.toString();
    }

    /** A name as it is stored: printable, single spaced, at most {@link #MAX_NAME} characters; "" if nothing is left. */
    static String cleanName(String raw) {
        if (raw == null) return "";
        StringBuilder name = new StringBuilder();
        boolean space = false;
        for (int offset = 0; offset < raw.length(); ) {
            int point = raw.codePointAt(offset);
            offset += Character.charCount(point);
            if (Character.isWhitespace(point) || Character.isSpaceChar(point)) {
                space = name.length() > 0;
                continue;
            }
            if (Character.isISOControl(point) || !Character.isDefined(point)) continue;
            if (name.codePointCount(0, name.length()) + (space ? 1 : 0) >= MAX_NAME) break;
            if (space) name.append(' ');
            space = false;
            name.appendCodePoint(point);
        }
        return name.toString();
    }

    int size() { return names.size(); }
    String name(int index) { return names.get(index); }
    String value(int index) { return values.get(index); }

    /** Position of a name, ignoring case, or -1. */
    int indexOf(String name) {
        String wanted = cleanName(name).toLowerCase(Locale.ROOT);
        for (int index = 0; index < names.size(); index++) {
            if (names.get(index).toLowerCase(Locale.ROOT).equals(wanted)) return index;
        }
        return -1;
    }

    /** Position of the first entry holding this value, or -1. */
    int find(String value) {
        String wanted = check.canonical(value);
        return wanted == null ? -1 : values.indexOf(wanted);
    }

    /** Saves under a name, replacing an entry of the same name. False if the name or value is unusable or the list is full. */
    boolean put(String name, String value) {
        String cleaned = cleanName(name);
        String canonical = check.canonical(value);
        if (cleaned.isEmpty() || canonical == null) return false;
        int existing = indexOf(cleaned);
        if (existing >= 0) {
            names.set(existing, cleaned);
            values.set(existing, canonical);
            return true;
        }
        if (names.size() >= MAX_ENTRIES) return false;
        names.add(cleaned);
        values.add(canonical);
        return true;
    }

    /** False if the new name is unusable or belongs to another entry. */
    boolean rename(int index, String name) {
        String cleaned = cleanName(name);
        int existing = indexOf(cleaned);
        if (cleaned.isEmpty() || index < 0 || index >= names.size() || (existing >= 0 && existing != index)) return false;
        names.set(index, cleaned);
        return true;
    }

    void remove(int index) {
        if (index < 0 || index >= names.size()) return;
        names.remove(index);
        values.remove(index);
    }
}
