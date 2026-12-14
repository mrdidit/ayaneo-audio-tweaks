package dev.dmgaudio.fix;

import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioTrack;
import android.os.SystemClock;

/**
 * Plays the sample music ({@link Tune}) as one stream that loops until it is stopped.
 *
 * One steady stream is the point: the Speaker EQ helper cannot work on a speaker path that
 * starts and stops under it (see {@link Sfx}). The stream asks Android for one of the three
 * speaker paths the equaliser has a curve for:
 *
 *   Primary  a low-latency track, as native games open and as the app's own sounds use
 *   ULL      an AAudio stream in low-latency mode, through {@link TuneNative}
 *   Media    a power-saving ("deep buffer") music track, as players open
 *
 * Android and the audio HAL decide where a stream really lands. That is for the route check to
 * say, not for this class.
 */
final class TunePlayer {
    static final int PRIMARY = 0, ULL = 1, MEDIA = 2;
    /** After playback ends, the audio service keeps its output open for about three seconds. */
    private static final long OUTPUT_LINGER_MS = 4000;
    private static final Object LOCK = new Object();
    /** Held while the native stream is opened or closed, so that an old start cannot close a new stream. */
    private static final Object NATIVE = new Object();
    /**
     * On the older devices the low-latency path clicks the moment its stream starts, even with
     * the speaker already on. A game opens that path a moment before its sound, so the sample
     * does the same: its stream starts silent and the tune is let in after this long.
     */
    static final long ULL_LEAD_IN_MS = 1000;
    /** True while the low-latency stream is still in its silent lead-in. Guarded by LOCK. */
    private static boolean leadIn;
    private static AudioTrack track;
    private static boolean nativeRunning;
    private static boolean wanted;
    private static boolean muted;
    private static int current = PRIMARY;
    private static int request;
    private static short[] samples;
    private static short[] mediaSamples;
    private static short[] silence;
    private static long stoppedAt = -OUTPUT_LINGER_MS;
    private static volatile boolean mediaBoost = true;

    /** Raised whenever a screen takes the player: a stop that was put off for an EQ write gives way. */
    private static volatile long claims;

    private TunePlayer() { }

    static long claims() { return claims; }

    static boolean playing() {
        synchronized (LOCK) { return wanted; }
    }

    private static boolean current(int mine) {
        synchronized (LOCK) { return wanted && request == mine; }
    }

    /**
     * Whether the Media sample is raised by {@link Tune#MEDIA_GAIN_DB}. It is not when the
     * factory reduction of that path has been removed with the Media volume tweak: the path is
     * then as loud as the others, and the sample should be the same on all three.
     */
    static void setMediaBoost(boolean value) { mediaBoost = value; }

    /** Makes the tune now, on the calling (worker) thread, if it has not been made yet. */
    static void prepare() {
        synchronized (LOCK) { if (samples != null) return; }
        short[] tune = Tune.render();
        synchronized (LOCK) { if (samples == null) samples = tune; }
    }

    /** Starts the loop on a path. The tune is made on first use, off the main thread; failed runs there too. */
    static void start(final int path, final Runnable failed) { start(path, failed, false); }

    /**
     * Opens the same looping stream on a path, with nothing but silence in it. A check of the
     * speaker path only needs the path open, and nobody gets music they did not ask for.
     */
    static void startSilent(final int path, final Runnable failed) { start(path, failed, true); }

    private static void start(final int path, final Runnable failed, final boolean silent) {
        claims++;
        final int mine;
        synchronized (LOCK) {
            if (wanted) return;
            wanted = true;
            // The low-latency library keeps the first tune it is given, so a silent check there
            // plays the tune muted instead of a buffer of silence.
            muted = silent && path == ULL;
            current = path;
            mine = ++request;
        }
        new Thread(() -> {
            try {
                short[] tune;
                final boolean silence = silent && path != ULL;
                synchronized (LOCK) { tune = silence ? TunePlayer.silence : samples; }
                if (tune == null && silence) {
                    tune = new short[Tune.FRAMES * 2];
                    synchronized (LOCK) { TunePlayer.silence = tune; }
                } else if (tune == null) {
                    tune = Tune.render();
                    synchronized (LOCK) { samples = tune; }
                }
                if (path == MEDIA && (silent || !mediaBoost)) {
                    startTrack(tune, true, mine);
                } else if (path == MEDIA) {
                    // The Media path is tuned quieter than the others; see Tune.MEDIA_GAIN_DB.
                    short[] louder;
                    synchronized (LOCK) { louder = mediaSamples; }
                    if (louder == null) {
                        louder = Tune.louder(tune, Tune.MEDIA_GAIN_DB);
                        synchronized (LOCK) { mediaSamples = louder; }
                    }
                    startTrack(louder, true, mine);
                } else if (path == ULL) {
                    startNative(tune, mine);
                } else {
                    startTrack(tune, false, mine);
                }
            } catch (RuntimeException | LinkageError | OutOfMemoryError unavailable) {
                boolean stillWanted;
                synchronized (LOCK) {
                    stillWanted = wanted && request == mine;
                    if (stillWanted) wanted = false;
                }
                if (stillWanted && failed != null) failed.run();
            }
        }, "tune").start();
    }

    private static void startNative(short[] tune, int mine) {
        synchronized (NATIVE) {
            // Stopped, or stopped and asked for again, while the tune was being made.
            if (!current(mine)) return;
            if (!TuneNative.available()) throw new IllegalStateException("No low-latency player in this build");
            synchronized (LOCK) { leadIn = true; }
            int result = TuneNative.start(tune, Tune.FRAMES, Tune.RATE, true);
            if (result != 0) {
                synchronized (LOCK) { leadIn = false; }
                throw new IllegalStateException("AAudio refused the stream: " + result);
            }
            synchronized (LOCK) {
                if (wanted && request == mine) {
                    nativeRunning = true;
                    endLeadInLater(mine);
                    return;
                }
                leadIn = false;
            }
            TuneNative.stop();
        }
    }

    private static void startTrack(short[] tune, boolean media, int mine) {
        AudioTrack created = new AudioTrack.Builder()
                .setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(media ? AudioAttributes.USAGE_MEDIA : AudioAttributes.USAGE_GAME)
                        .setContentType(media ? AudioAttributes.CONTENT_TYPE_MUSIC
                                : AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
                .setAudioFormat(new AudioFormat.Builder()
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setSampleRate(Tune.RATE)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).build())
                .setTransferMode(AudioTrack.MODE_STATIC)
                .setBufferSizeInBytes(tune.length * 2)
                // Power saving is how a track asks for the deep-buffer output that players use.
                .setPerformanceMode(media ? AudioTrack.PERFORMANCE_MODE_POWER_SAVING
                        : AudioTrack.PERFORMANCE_MODE_LOW_LATENCY)
                .build();
        boolean started = false;
        try {
            if (created.write(tune, 0, tune.length) != tune.length
                    || created.setLoopPoints(0, Tune.FRAMES, -1) != AudioTrack.SUCCESS) {
                throw new IllegalStateException("The sample could not be loaded");
            }
            synchronized (LOCK) {
                if (wanted && request == mine) {
                    if (muted) created.setVolume(0f);
                    created.play();
                    track = created;
                    started = true;
                }
            }
        } finally {
            if (!started) created.release();
        }
    }

    static void stop() {
        boolean closeNative;
        synchronized (LOCK) {
            if (!wanted && track == null && !nativeRunning) return;
            wanted = false;
            request++;
            if (track != null) {
                try {
                    track.pause();
                } catch (RuntimeException gone) {
                    // Already stopped by the system; releasing is all that is left.
                }
                track.release();
                track = null;
            }
            closeNative = nativeRunning;
            nativeRunning = false;
            stoppedAt = SystemClock.uptimeMillis();
        }
        if (closeNative) {
            synchronized (NATIVE) { TuneNative.stop(); }
            synchronized (LOCK) { stoppedAt = SystemClock.uptimeMillis(); }
        }
    }

    /**
     * Silences the sample without closing its stream, or lets it be heard again. The stream is
     * what the Speaker EQ helper writes to: closing it in the middle of a change leaves the change
     * unfinished, so "stop" is silence first and the close follows when it is safe.
     */
    static void mute(boolean value) {
        if (!value) claims++;
        synchronized (LOCK) {
            muted = value;
            try {
                if (track != null) track.setVolume(value ? 0f : 1f);
                if (nativeRunning) TuneNative.mute(value || leadIn);
            } catch (RuntimeException | LinkageError gone) {
                // The stream is gone already; there is nothing left to silence.
            }
        }
    }

    private static void endLeadInLater(final int mine) {
        new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
            synchronized (LOCK) {
                if (request != mine || !leadIn) return;
                leadIn = false;
                try {
                    if (nativeRunning) TuneNative.mute(muted);
                } catch (RuntimeException | LinkageError gone) {
                    // The stream is gone already.
                }
            }
        }, ULL_LEAD_IN_MS);
    }

    /** The path the sample was last started on. */
    static int path() {
        synchronized (LOCK) { return current; }
    }

    /** False once a stream that was started has lost its output, for instance to headphones. */
    static boolean alive() {
        synchronized (LOCK) {
            if (!wanted) return false;
            try {
                if (track != null) return track.getPlayState() == AudioTrack.PLAYSTATE_PLAYING;
                if (nativeRunning) return TuneNative.alive();
            } catch (RuntimeException | LinkageError gone) {
                return false;
            }
            return true; // Still being made.
        }
    }

    /** What Android gave the stream, for the diagnostics report. */
    static String describe() {
        synchronized (LOCK) {
            try {
                if (track != null) {
                    return "track performance=" + track.getPerformanceMode() + " rate=" + track.getSampleRate()
                            + " frames=" + track.getBufferSizeInFrames();
                }
                if (nativeRunning) return TuneNative.describe();
            } catch (RuntimeException | LinkageError gone) {
                return "unreadable";
            }
            return "not started";
        }
    }

    /**
     * The time, on the uptime clock, from which the output of the last sample that was closed is
     * gone, whether or not another sample plays now.
     */
    static long settledAt() {
        synchronized (LOCK) { return stoppedAt + OUTPUT_LINGER_MS; }
    }

    /** The time, on the uptime clock, from which the sample no longer holds an output open. */
    static long quietAt() {
        synchronized (LOCK) {
            return (wanted ? SystemClock.uptimeMillis() : stoppedAt) + OUTPUT_LINGER_MS;
        }
    }
}
