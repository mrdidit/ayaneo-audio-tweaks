package dev.dmgaudio.fix;

import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

/**
 * Spectrum bars from the speaker DSP's echo reference. Started as root by
 * {@code dmgaudio.sh spectrum-tap run}, from this app's own APK through app_process; never by the app
 * process itself.
 *
 * The echo reference is the DSP's copy of what goes to the speaker, after every stream is mixed: it
 * includes the ULL / MMAP game path and the EQ already, and reading it does not route anything through
 * Android's mixer. The backend runs it only on devices where this was measured.
 *
 * Reads only. Prints one line per frame, about 25 a second: "levels" and one level per EQ band, in dB
 * of a full-scale sine, with the device's offset from the backend added. Nothing is saved. It ends
 * when the app stops reading (the write fails), after {@link #MAX_SECONDS}, or on a read error.
 */
public final class EchoTap {
    /** AudioSource.ECHO_REFERENCE, a system source: allowed to root, not to apps. */
    static final int ECHO_REFERENCE = 1997;
    static final int RATE = 48000, FRAME = 2048, HOP = 1920;
    /** A forgotten helper still ends: the app starts a new one when the bars are shown again. */
    static final long MAX_SECONDS = 6 * 60 * 60;

    /** The most the app may add while the helper runs: the bars level and the volume step together. */
    static final double ADD_MAX_DB = 64;
    /** Added to the start offset; changed by the app through the helper's input while it runs. */
    private static volatile double added;

    private EchoTap() { }

    /** One input line, "add" and a number of dB; anything else leaves the value as it is. */
    static double parseAdd(String line, double current) {
        String[] parts = line.trim().split(" ");
        if (parts.length != 2 || !"add".equals(parts[0])) return current;
        try {
            double value = Double.parseDouble(parts[1]);
            if (Double.isNaN(value)) return current;
            return Math.max(-ADD_MAX_DB, Math.min(ADD_MAX_DB, value));
        } catch (NumberFormatException wrong) {
            return current;
        }
    }

    /** Reads the app's lines until the input closes. Only the bars' height depends on it. */
    private static void follow() {
        Thread input = new Thread(() -> {
            try (java.io.BufferedReader lines = new java.io.BufferedReader(
                    new java.io.InputStreamReader(System.in, StandardCharsets.US_ASCII))) {
                String line;
                while ((line = lines.readLine()) != null) added = parseAdd(line, added);
            } catch (IOException | RuntimeException closed) {
                // No more changes: the last value stays.
            }
        }, "input");
        input.setDaemon(true);
        input.start();
    }

    public static void main(String[] args) {
        double offset = 0;
        try {
            if (args.length > 0) offset = Math.max(-40, Math.min(40, Double.parseDouble(args[0])));
        } catch (NumberFormatException ignored) {
            // Wrong offset: none.
        }
        OutputStream out = new FileOutputStream(FileDescriptor.out);
        android.media.AudioRecord record = null;
        int code = 0;
        try {
            if (android.os.Looper.myLooper() == null) android.os.Looper.prepare();
            // A read that never returns does not outlive the limit either.
            Thread limit = new Thread(() -> {
                android.os.SystemClock.sleep(MAX_SECONDS * 1000 + 5000);
                System.exit(5);
            }, "limit");
            limit.setDaemon(true);
            limit.start();
            follow();
            record = open();
            if (record == null) {
                write(out, "error unavailable\n");
                code = 2;
                return;
            }
            record.startRecording();
            write(out, "ready\n");
            short[] frame = new short[FRAME];
            long end = android.os.SystemClock.elapsedRealtime() + MAX_SECONDS * 1000;
            // The first frame fills fully; after that each read moves it on by one hop.
            if (!fill(record, frame, 0, FRAME)) { code = 3; return; }
            while (android.os.SystemClock.elapsedRealtime() < end) {
                double[] levels = Spectrum.levels(frame, RATE);
                write(out, line(levels, offset + added));
                System.arraycopy(frame, HOP, frame, 0, FRAME - HOP);
                if (!fill(record, frame, FRAME - HOP, HOP)) { code = 3; return; }
            }
        } catch (IOException readerGone) {
            // The app closed the bars, or it ended.
        } catch (RuntimeException failed) {
            try { write(out, "error " + failed.getClass().getSimpleName() + "\n"); } catch (IOException ignored) { }
            code = 4;
        } finally {
            if (record != null) {
                try { record.stop(); } catch (RuntimeException ignored) { }
                record.release();
            }
            System.exit(code);
        }
    }

    static String line(double[] levels, double offset) {
        StringBuilder text = new StringBuilder("levels");
        for (double level : levels) {
            // The lift first, the cut to an empty bar after: a band at -60 dB with a lift of 24 is a
            // low bar at -36, not an empty one.
            double shown = Math.max(Spectrum.FLOOR_DB, Math.min(0, level + offset));
            text.append(' ').append(Math.round(shown * 10) / 10.0);
        }
        return text.append('\n').toString();
    }

    private static boolean fill(android.media.AudioRecord record, short[] into, int at, int count) {
        int got = 0;
        while (got < count) {
            int read = record.read(into, at + got, count - got);
            if (read <= 0) return false;
            got += read;
        }
        return true;
    }

    private static void write(OutputStream out, String text) throws IOException {
        out.write(text.getBytes(StandardCharsets.US_ASCII));
        out.flush();
    }

    /** The echo reference, mono 16-bit at 48 kHz; null where Android refuses it. */
    private static android.media.AudioRecord open() {
        try {
            android.media.AudioAttributes.Builder builder = new android.media.AudioAttributes.Builder();
            android.media.AudioAttributes.Builder.class.getMethod("setInternalCapturePreset", int.class)
                    .invoke(builder, ECHO_REFERENCE);
            android.media.AudioFormat format = new android.media.AudioFormat.Builder().setSampleRate(RATE)
                    .setEncoding(android.media.AudioFormat.ENCODING_PCM_16BIT)
                    .setChannelMask(android.media.AudioFormat.CHANNEL_IN_MONO).build();
            int size = Math.max(android.media.AudioRecord.getMinBufferSize(RATE,
                    android.media.AudioFormat.CHANNEL_IN_MONO, android.media.AudioFormat.ENCODING_PCM_16BIT), FRAME * 4) * 2;
            android.media.AudioRecord record = (android.media.AudioRecord) android.media.AudioRecord.class
                    .getConstructor(android.media.AudioAttributes.class, android.media.AudioFormat.class, int.class, int.class)
                    .newInstance(builder.build(), format, size, 0);
            if (record.getState() == android.media.AudioRecord.STATE_INITIALIZED) return record;
            record.release();
            return null;
        } catch (ReflectiveOperationException | RuntimeException refused) {
            return null;
        }
    }
}
