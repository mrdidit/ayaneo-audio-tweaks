package dev.dmgaudio.fix;

import java.util.ArrayList;
import java.util.List;

/**
 * Spectrum bars behind the EQ faders.
 *
 * The input is the speaker DSP's echo reference, its own copy of what goes to the speaker, read by the
 * root helper {@link EchoTap}: every path (media, Primary, ULL / MMAP), with the EQ already in the
 * sound. The backend decides per device whether the helper runs ({@code spectrum-tap check}); a device
 * that was not measured has no bars. The app itself needs no permission and records nothing.
 *
 * The helper runs only while a view of the bars is on screen with the screen on.
 * {@link #levels} is plain Java, so the test suite runs the same numbers.
 */
final class Spectrum {
    static final int BANDS = EqResponse.FREQUENCIES.length;
    /** The level shown as an empty bar, and as a full one, in dB of a full-scale sine. */
    static final double FLOOR_DB = -54, CEILING_DB = -6;
    /**
     * The lowest level a band is measured down to. Far below the empty bar: the echo reference is
     * quiet, and the helper's lift is added before anything is cut to an empty bar.
     */
    static final double MEASURED_FLOOR_DB = -120;

    /** {@code decibels} is null when the helper ended: the bars fall to empty. */
    interface Listener { void onLevels(double[] decibels); }

    /** The sound itself, for the visualiser: mono 16-bit at the helper's rate, on the reading thread. */
    interface Sound {
        void onSound(short[] samples);
        /** The hottest processor and graphics chip sensor, in thousandths of a degree; -1 for none. */
        void onHeat(int cpu, int gpu);
    }

    /** One helper line of temperatures: "heat" and two whole numbers; null for anything else. */
    static int[] parseHeat(String line) {
        String[] parts = line.trim().split(" ");
        if (parts.length != 3 || !"heat".equals(parts[0])) return null;
        try {
            return new int[]{Integer.parseInt(parts[1]), Integer.parseInt(parts[2])};
        } catch (NumberFormatException wrong) {
            return null;
        }
    }

    private static final List<Listener> LISTENERS = new ArrayList<>();
    /** At most one; the helper sends the sound only while this is set. */
    private static volatile Sound sound;

    static void sound(Sound wanted) { sound = wanted; }

    /** One helper line of sound: "pcm" and 16-bit little-endian samples in Base64; null for anything else. */
    static short[] parseSound(String line) {
        if (!line.startsWith("pcm ")) return null;
        try {
            byte[] bytes = java.util.Base64.getDecoder().decode(line.substring(4).trim());
            if (bytes.length == 0 || bytes.length % 2 != 0) return null;
            short[] out = new short[bytes.length / 2];
            for (int i = 0; i < out.length; i++) out[i] = (short) ((bytes[2 * i] & 0xFF) | (bytes[2 * i + 1] << 8));
            return out;
        } catch (IllegalArgumentException wrong) {
            return null;
        }
    }

    /**
     * The user's sensitivity for the bars: dB added to the device's lift in the helper, so a band that
     * was under the empty bar can come into view. Display only, never the sound.
     */
    static final String TRIM_PREFERENCE = "spectrum_bars_level_db";
    static final int TRIM_MAX_DB = 16;

    static int clampTrim(int decibels) {
        return Math.max(-TRIM_MAX_DB, Math.min(TRIM_MAX_DB, decibels));
    }

    static int trim(android.content.Context context) {
        return clampTrim(context.getSharedPreferences(EqPrefs.FILE, 0).getInt(TRIM_PREFERENCE, 0));
    }

    /**
     * On: the bars rise and fall with the volume, since the helper reads the sound after
     * the volume step. Off: the step's attenuation on the mounted curve is added back, so the bars show
     * the music at the same height at every volume. Only where the backend names the curve.
     */
    static final String FOLLOW_PREFERENCE = "spectrum_bars_follow_volume";
    /** The most that is added back for a volume step: under it the capture's own noise would show. */
    static final double COMPENSATION_MAX_DB = 40;
    /** How many helper lines pass between two looks at the volume and the settings: about 0.2 s. */
    private static final int WATCH_LINES = 5;

    static boolean followsVolume(android.content.Context context) {
        return context.getSharedPreferences(EqPrefs.FILE, 0).getBoolean(FOLLOW_PREFERENCE, false);
    }

    /**
     * The backend's line before the helper's own: "curve", the dB that go with a compensated step
     * (the device's lift was chosen at a step that attenuates by about that much), then the mounted
     * curve's 15 steps in dB. Null for any other line.
     */
    static double[] parseCurve(String line) {
        String[] parts = line.trim().split(" ");
        if (parts.length != 17 || !"curve".equals(parts[0])) return null;
        double[] out = new double[16];
        try {
            for (int index = 0; index < 16; index++) {
                double value = Double.parseDouble(parts[index + 1]);
                if (Double.isNaN(value)) return null;
                if (index == 0 ? Math.abs(value) > 40 : value > 0 || value < -100) return null;
                out[index] = value;
            }
        } catch (NumberFormatException wrong) {
            return null;
        }
        return out;
    }

    /**
     * What the running helper adds to the offset it was started with: the change of the bars level
     * since then and, when the bars do not follow the volume, the step's attenuation given back.
     * {@code curve} as {@link #parseCurve} gives it, or null where the backend names none.
     */
    static double added(int trim, int startedTrim, boolean follows, double[] curve, int step) {
        double out = clampTrim(trim) - clampTrim(startedTrim);
        if (follows || curve == null || step < 1 || step >= curve.length) return out;
        return out + curve[0] + Math.min(COMPENSATION_MAX_DB, -curve[step]);
    }

    /** For the setting: whether this device's bars can leave the volume out. Null until the backend answered. */
    static Boolean volumeKnown() { return volumeSupported; }

    private Spectrum() { }

    /**
     * The level of each EQ band: the power within half an octave of the band's centre, in dB of a
     * full-scale sine. Signed 16-bit samples, as the echo reference gives them; their count is a power
     * of two. {@code rate} is in Hz.
     */
    static double[] levels(short[] pcm, double rate) {
        double[] samples = new double[pcm.length];
        for (int i = 0; i < pcm.length; i++) samples[i] = pcm[i] / 32768.0;
        return levels(samples, rate);
    }

    /** {@code samples} from -1 to 1; their count is a power of two. */
    static double[] levels(double[] samples, double rate) {
        int n = samples.length;
        double[] re = new double[n], im = new double[n];
        double windowSum = 0;
        for (int i = 0; i < n; i++) {
            double window = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / n);
            re[i] = samples[i] * window;
            windowSum += window;
        }
        fft(re, im);
        double width = rate / n; // Hz per bin.
        // A full-scale sine puts (windowSum / 2)^2 into its bin, spread over the window's main lobe.
        double reference = (windowSum / 2) * (windowSum / 2) * 1.5;
        double[] out = new double[BANDS];
        for (int band = 0; band < BANDS; band++) {
            double centre = EqResponse.FREQUENCIES[band];
            int low = Math.max(1, (int) Math.floor(centre / Math.sqrt(2) / width));
            int high = Math.min(n / 2 - 1, Math.max(low, (int) Math.ceil(centre * Math.sqrt(2) / width)));
            double power = 0;
            for (int bin = low; bin <= high; bin++) power += re[bin] * re[bin] + im[bin] * im[bin];
            out[band] = power <= 0 ? MEASURED_FLOOR_DB : Math.max(MEASURED_FLOOR_DB, 10 * Math.log10(power / reference));
        }
        return out;
    }

    /** In-place radix-2 FFT. */
    static void fft(double[] re, double[] im) {
        int n = re.length;
        for (int i = 1, j = 0; i < n; i++) {
            int bit = n >> 1;
            for (; (j & bit) != 0; bit >>= 1) j ^= bit;
            j ^= bit;
            if (i < j) {
                double t = re[i]; re[i] = re[j]; re[j] = t;
                t = im[i]; im[i] = im[j]; im[j] = t;
            }
        }
        for (int size = 2; size <= n; size <<= 1) {
            double angle = -2 * Math.PI / size;
            for (int start = 0; start < n; start += size) {
                for (int k = 0; k < size / 2; k++) {
                    double c = Math.cos(angle * k), s = Math.sin(angle * k);
                    int a = start + k, b = a + size / 2;
                    double tr = re[b] * c - im[b] * s, ti = re[b] * s + im[b] * c;
                    re[b] = re[a] - tr; im[b] = im[a] - ti;
                    re[a] += tr; im[a] += ti;
                }
            }
        }
    }

    /**
     * Display tilt, +3 dB per octave around 1 kHz (owner, 2026-12-11: "the lower the volume the less
     * activity 1k-10k"). Music has less energy in the highs, so an untilted bar there drops out of sight
     * first; analyzers commonly tilt this way. Only the bars' height, never the sound.
     */
    static final double TILT_DB_PER_OCTAVE = 3;

    static double tilted(double decibels, int band) {
        if (decibels <= FLOOR_DB) return decibels;
        double octaves = Math.log(EqResponse.FREQUENCIES[band] / 1000.0) / Math.log(2);
        return decibels + TILT_DB_PER_OCTAVE * octaves;
    }

    /** 0 for an empty bar, 1 for a full one. */
    static float fraction(double decibels) {
        double value = (decibels - FLOOR_DB) / (CEILING_DB - FLOOR_DB);
        return (float) Math.max(0, Math.min(1, value));
    }

    /**
     * Whether this device has the helper. Only a clean answer of the backend is remembered: a refused
     * or timed-out root call is asked again next time.
     */
    private static volatile Boolean tapSupported;
    private static volatile Boolean volumeSupported;
    private static Process tap;       // Guarded by the class lock.
    private static boolean starting;  // A start is under way on its worker thread.
    private static int generation;    // Raised by every stop: a start from before it gives up.
    /** After the helper ended by itself, one new start is tried after this long. */
    private static final long RESTART_MS = 5000;

    static synchronized void listen(android.content.Context context, Listener listener) {
        if (!LISTENERS.contains(listener)) LISTENERS.add(listener);
        start(context.getApplicationContext());
    }

    static synchronized void stop(Listener listener) {
        LISTENERS.remove(listener);
        if (!LISTENERS.isEmpty()) return;
        generation++;
        if (tap != null) {
            // Closing its output ends the helper at its next line; destroy ends su as well.
            try { tap.getOutputStream().close(); } catch (java.io.IOException ignored) { }
            tap.destroy();
            tap = null;
        }
    }

    /** Asks the backend; never on the main thread. */
    static boolean tapAvailable(android.content.Context app) {
        Boolean known = tapSupported;
        if (known != null) return known;
        RootClient.Result result = new RootClient(app).spectrumTap();
        if (result.timedOut || result.exitCode != 0) return false;
        List<String> lines = java.util.Arrays.asList(result.output.split("\\r?\\n"));
        if (lines.contains("spectrum_tap=1")) {
            volumeSupported = lines.contains("spectrum_volume=1");
            tapSupported = true;
        } else if (lines.contains("spectrum_tap=0")) {
            volumeSupported = false;
            tapSupported = false;
        }
        return lines.contains("spectrum_tap=1");
    }

    /** For the setting: {@code done} runs on the main thread with whether this device has the bars. */
    static void checkAvailable(android.content.Context context, java.util.function.Consumer<Boolean> done) {
        android.content.Context app = context.getApplicationContext();
        new Thread(() -> {
            boolean available = tapAvailable(app);
            new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> done.accept(available));
        }, "spectrum-check").start();
    }

    /** Starts the helper on its own thread, which then reads its lines until it ends. */
    private static synchronized void start(android.content.Context app) {
        if (tap != null || starting || LISTENERS.isEmpty()) return;
        starting = true;
        final int mine = generation;
        new Thread(() -> run(app, mine), "spectrum-tap").start();
    }

    private static void run(android.content.Context app, int mine) {
        Process process = null;
        final int startedTrim = trim(app);
        try {
            if (tapAvailable(app)) process = new RootClient(app).startSpectrumTap(startedTrim);
        } catch (java.io.IOException failed) {
            android.util.Log.w("AudioTweaks", "Spectrum helper unavailable", failed);
        }
        synchronized (Spectrum.class) {
            starting = false;
            if (process == null) return;
            if (mine != generation || LISTENERS.isEmpty()) {
                // The bars left the screen while the helper was starting.
                process.destroy();
                if (!LISTENERS.isEmpty()) start(app);
                return;
            }
            tap = process;
        }
        boolean heard = false;
        try (java.io.BufferedReader lines = new java.io.BufferedReader(new java.io.InputStreamReader(
                process.getInputStream(), java.nio.charset.StandardCharsets.US_ASCII))) {
            String line;
            double[] curve = null;
            double sent = 0;
            boolean soundSent = false;
            int count = 0;
            java.io.OutputStream toHelper = process.getOutputStream();
            android.media.AudioManager audio = (android.media.AudioManager) app.getSystemService(android.content.Context.AUDIO_SERVICE);
            while ((line = lines.readLine()) != null) {
                short[] samples = parseSound(line);
                if (samples != null) {
                    Sound to = sound;
                    if (to != null) to.onSound(samples);
                    continue;
                }
                double[] levels = parseLevels(line);
                int[] heat = levels == null ? parseHeat(line) : null;
                if (heat != null) {
                    Sound to = sound;
                    if (to != null) to.onHeat(heat[0], heat[1]);
                    continue;
                }
                if (levels == null) {
                    double[] named = parseCurve(line);
                    if (named != null) curve = named;
                    continue;
                }
                heard = true;
                deliver(levels);
                // The bars level, the switch and the volume step are looked at here, and a change goes
                // to the running helper: no restart, the bars do not drop.
                if (count++ % WATCH_LINES != 0 || toHelper == null) continue;
                // The sound itself is asked for only while the visualiser wants it.
                boolean soundWanted = sound != null;
                if (soundWanted != soundSent) {
                    try {
                        toHelper.write((soundWanted ? "pcm 1\n" : "pcm 0\n").getBytes(java.nio.charset.StandardCharsets.US_ASCII));
                        toHelper.flush();
                        soundSent = soundWanted;
                    } catch (java.io.IOException closed) {
                        toHelper = null;
                        continue;
                    }
                }
                int step = 0;
                try {
                    if (audio != null) step = audio.getStreamVolume(android.media.AudioManager.STREAM_MUSIC);
                } catch (RuntimeException refused) {
                    // No step: nothing is given back.
                }
                double wanted = added(trim(app), startedTrim, followsVolume(app), curve, step);
                if (Math.abs(wanted - sent) < 0.05) continue;
                try {
                    toHelper.write(("add " + Math.round(wanted * 10) / 10.0 + "\n").getBytes(java.nio.charset.StandardCharsets.US_ASCII));
                    toHelper.flush();
                    sent = wanted;
                } catch (java.io.IOException closed) {
                    toHelper = null; // The bars stay at the last value the helper had.
                }
            }
        } catch (java.io.IOException ended) {
            // Stopped.
        }
        process.destroy();
        boolean byItself;
        synchronized (Spectrum.class) {
            byItself = tap == process;
            if (byItself) tap = null;
        }
        if (!byItself) return;
        // The helper ended while the bars are still shown: they fall to empty, and a helper that had
        // been working is started once more. One that never gave a level is not tried in a loop.
        deliver(null);
        if (heard) {
            new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
                synchronized (Spectrum.class) { start(app); }
            }, RESTART_MS);
        }
    }

    /** One helper line: "levels" and one number per band; anything else is ignored. */
    static double[] parseLevels(String line) {
        String[] parts = line.trim().split(" ");
        if (parts.length != BANDS + 1 || !"levels".equals(parts[0])) return null;
        double[] out = new double[BANDS];
        try {
            for (int band = 0; band < BANDS; band++) {
                double value = Double.parseDouble(parts[band + 1]);
                if (Double.isNaN(value)) return null;
                out[band] = Math.max(FLOOR_DB, Math.min(0, value));
            }
        } catch (NumberFormatException wrong) {
            return null;
        }
        return out;
    }

    private static void deliver(double[] decibels) {
        Listener[] now;
        synchronized (Spectrum.class) {
            now = LISTENERS.toArray(new Listener[0]);
        }
        for (Listener listener : now) listener.onLevels(decibels);
    }
}
