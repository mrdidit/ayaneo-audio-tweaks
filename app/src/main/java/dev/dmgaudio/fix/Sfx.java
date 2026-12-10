package dev.dmgaudio.fix;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.SoundPool;
import android.os.SystemClock;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/**
 * The app's own sounds: short square-wave blips, made here instead of shipped as files.
 *
 * They are played as game audio, so the volume keys set their level. They are real
 * playback on the speaker, which is why the route check waits for them to end
 * (see {@link #quietAt}) before it looks at what is playing.
 *
 * A sound on its own opens the speaker's Primary path, and Android closes that path again
 * about three seconds later. The Speaker EQ helper treats a path that starts or stops while
 * it works as an error and switches the EQ off; 0.5.2 did exactly that to its own EQ (found
 * on a Pocket DMG: an unfinished EQ change on the Primary path, left behind by a blip).
 * So while the app is on screen a silent stream is kept running next to the sounds: the path
 * is opened once, stays as steady as it does under a game, and closes when the app leaves.
 *
 * Opening that stream while another app already plays (a music player) can make Android reset
 * the shared speaker output: a pop, and the music's DSP path restarts, so the Speaker EQ is put
 * back a moment later. So neither the stream nor the sounds start while another app plays; the
 * app looks again every few seconds and starts them once that playback has stopped.
 */
final class Sfx {
    static final int NONE = -1;
    static final int MOVE = 0;
    static final int SELECT = 1;
    static final int BACK = 2;
    static final int APPLY = 3;
    static final int CANCEL = 4;
    static final int UP = 5;
    static final int DOWN = 6;
    static final int GRAB = 7;
    static final int DROP = 8;
    static final int BUMP = 9;
    static final int PAGE = 10;
    static final int OPEN = 11;
    private static final int COUNT = 12;
    /** Not a sound: one second of silence, looped to keep the speaker path open. See the class comment. */
    private static final int HOLD = COUNT;
    private static final int RATE = 48000;
    /** After a sound, the audio service keeps its output open for about three seconds. */
    private static final long OUTPUT_LINGER_MS = 4000;
    // Each sound is a run of notes: where the pitch starts and ends, in hertz, and how long it lasts, in milliseconds.
    private static final int[][][] NOTES = {
            {{620, 430, 42}},                                         // MOVE: a short drop, "blup".
            {{988, 988, 26}, {1319, 1319, 46}},                       // SELECT
            {{587, 587, 30}, {440, 440, 44}},                         // BACK
            {{1047, 1047, 52}, {1319, 1319, 52}, {1568, 1568, 52}, {2093, 2093, 96}},  // APPLY: rising chord.
            {{659, 659, 54}, {494, 494, 54}, {330, 330, 96}},         // CANCEL: falling.
            {{880, 1320, 36}},                                        // UP: "prip", rising.
            {{880, 587, 36}},                                         // DOWN: falling.
            {{660, 990, 32}},                                         // GRAB
            {{990, 660, 32}},                                         // DROP
            {{116, 104, 52}},                                         // BUMP: nothing that way.
            {{784, 784, 30}, {1175, 1175, 42}},                       // PAGE
            {{523, 523, 30}, {784, 784, 30}, {1047, 1047, 44}},       // OPEN: a window appears.
    };
    private static final float[] DUTY = {.5f, .5f, .5f, .25f, .25f, .25f, .25f, .5f, .5f, .5f, .5f, .5f};
    private static final Object LOCK = new Object();
    private static final int[] loaded = new int[COUNT + 1];
    private static final long[] lastOf = new long[COUNT];
    private static SoundPool pool;
    private static volatile long lastPlayed = -OUTPUT_LINGER_MS;
    private static volatile long releasedAt = -OUTPUT_LINGER_MS;
    /** How many checks are listening at the moment; no sound is made while any is. */
    private static int muted;
    private static boolean onScreen;
    private static volatile boolean hushed;
    private static boolean holdReady;
    private static int holdStream;
    private static android.media.AudioManager audio;
    private static final long OTHER_PLAYBACK_RECHECK_MS = 2500;
    private static final android.os.Handler MAIN = new android.os.Handler(android.os.Looper.getMainLooper());
    private static final Runnable RECHECK = () -> { synchronized (LOCK) { hold(); } };

    private Sfx() { }

    /** Prepares the sounds when they are switched on. Safe to call again. */
    static void start(Context context) {
        if (!Options.sounds) return;
        final Context app = context.getApplicationContext();
        synchronized (LOCK) {
            if (audio == null) audio = app.getSystemService(android.media.AudioManager.class);
            if (pool != null) return;
            pool = new SoundPool.Builder().setMaxStreams(4).setAudioAttributes(new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_GAME)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()).build();
            final SoundPool created = pool;
            created.setOnLoadCompleteListener((from, sample, status) -> {
                synchronized (LOCK) {
                    if (pool != created || status != 0 || sample != loaded[HOLD]) return;
                    holdReady = true;
                    hold();
                }
            });
        }
        new Thread(() -> {
            File directory = new File(app.getCacheDir(), "sfx");
            if (!directory.isDirectory() && !directory.mkdirs()) return;
            // The silence first, so the path is steady before the first blip where possible.
            for (int step = 0; step <= COUNT; step++) {
                int sound = step == 0 ? HOLD : step - 1;
                File file = new File(directory, sound + ".wav");
                try {
                    try (FileOutputStream output = new FileOutputStream(file)) {
                        output.write(sound == HOLD ? wave(new int[][]{{0, 0, 1000}}, 0f) : wave(NOTES[sound], DUTY[sound]));
                    }
                    synchronized (LOCK) {
                        if (pool == null) return; // Switched off while preparing.
                        loaded[sound] = pool.load(file.getAbsolutePath(), 1);
                    }
                } catch (IOException | RuntimeException unavailable) {
                    return; // The app works the same without its sounds.
                }
            }
        }, "sfx-load").start();
    }

    static void stop() {
        synchronized (LOCK) {
            if (pool == null) return;
            if (holdStream != 0) lastPlayed = releasedAt = SystemClock.uptimeMillis();
            pool.release();
            pool = null;
            holdReady = false;
            holdStream = 0;
            java.util.Arrays.fill(loaded, 0);
        }
    }

    /** The activity is in front (true) or has left the screen (false). The speaker path is only held open in front. */
    static void onScreen(boolean value) {
        synchronized (LOCK) {
            onScreen = value;
            hold();
        }
    }

    /**
     * No sound is made while muted, and the speaker path is let go; used while the app listens to
     * what else is playing. Every mute(true) needs its mute(false): checks may overlap.
     */
    static void mute(boolean value) {
        synchronized (LOCK) {
            muted = Math.max(0, muted + (value ? 1 : -1));
            hold();
        }
    }

    /**
     * Keeps the sounds back without letting go of the speaker path; used while the sample music
     * plays, which the blips would only talk over.
     */
    static void hush(boolean value) { hushed = value; }

    /** Starts or ends the silent stream to match what the app wants now. Call with LOCK held. */
    private static void hold() {
        boolean wanted = onScreen && muted == 0 && Options.sounds && pool != null && holdReady;
        MAIN.removeCallbacks(RECHECK);
        try {
            if (wanted && holdStream == 0 && otherPlayback()) {
                // Not now: another app plays. Look again shortly; nothing sounds until then.
                MAIN.postDelayed(RECHECK, OTHER_PLAYBACK_RECHECK_MS);
            } else if (wanted && holdStream == 0) {
                // Above the sounds in priority, so a burst of blips never takes its stream.
                holdStream = pool.play(loaded[HOLD], 1f, 1f, 2, -1, 1f);
            } else if (!wanted && holdStream != 0) {
                if (pool != null) pool.stop(holdStream);
                holdStream = 0;
                lastPlayed = releasedAt = SystemClock.uptimeMillis();
            }
        } catch (RuntimeException unavailable) {
            holdStream = 0; // Audio is busy or gone; the app works the same without its sounds.
        }
    }

    /**
     * Something is playing while this app holds no stream of its own. That is nearly always
     * another app; when it is this app's own sample or check, waiting costs only the blips.
     */
    private static boolean otherPlayback() {
        try {
            return audio != null && audio.isMusicActive();
        } catch (RuntimeException unavailable) {
            return true; // Unknown: stay silent rather than risk the pop.
        }
    }

    /**
     * The time, on the uptime clock, from which the output of the silent stream that was last
     * let go is gone, whether or not it has been started again since.
     */
    static long settledAt() { return releasedAt + OUTPUT_LINGER_MS; }

    /** The time, on the uptime clock, from which the app's own sounds no longer hold an output open. */
    static long quietAt() {
        synchronized (LOCK) {
            return (holdStream != 0 ? SystemClock.uptimeMillis() : lastPlayed) + OUTPUT_LINGER_MS;
        }
    }

    static void play(int sound) {
        if (sound < 0 || sound >= COUNT || hushed || !Options.sounds) return;
        long now = SystemClock.uptimeMillis();
        synchronized (LOCK) {
            // Only next to the steady stream: a sound by itself would open and close the speaker path.
            if (muted != 0) return;
            if (holdStream == 0) hold(); // It could not start earlier; this sound is the one that is lost.
            if (holdStream == 0) return;
            if (pool == null || loaded[sound] == 0 || now - lastOf[sound] < 35) return;
            lastOf[sound] = now;
            try {
                if (pool.play(loaded[sound], .55f, .55f, 1, 0, 1f) != 0) lastPlayed = now;
            } catch (RuntimeException unavailable) {
                // Audio is busy or gone; a missing blip is not worth reporting.
            }
        }
    }

    /** A 16-bit mono WAV file of the given notes as a pulse wave. */
    static byte[] wave(int[][] notes, float duty) {
        int total = 0;
        for (int[] note : notes) total += note[2] * RATE / 1000;
        ByteBuffer data = ByteBuffer.allocate(44 + total * 2).order(ByteOrder.LITTLE_ENDIAN);
        data.put(new byte[]{'R', 'I', 'F', 'F'}).putInt(36 + total * 2).put(new byte[]{'W', 'A', 'V', 'E'});
        data.put(new byte[]{'f', 'm', 't', ' '}).putInt(16).putShort((short) 1).putShort((short) 1)
                .putInt(RATE).putInt(RATE * 2).putShort((short) 2).putShort((short) 16);
        data.put(new byte[]{'d', 'a', 't', 'a'}).putInt(total * 2);
        double phase = 0;
        int ramp = RATE * 2 / 1000;
        for (int[] note : notes) {
            int length = note[2] * RATE / 1000;
            for (int index = 0; index < length; index++) {
                double along = index / (double) length;
                phase += (note[0] + (note[1] - note[0]) * along) / RATE;
                phase -= Math.floor(phase);
                // Each note fades a little, and starts and ends on a short ramp so it does not click.
                // A note of no pitch is silence.
                double level = note[0] <= 0 && note[1] <= 0 ? 0
                        : 0.26 * (1 - 0.45 * along) * Math.min(1, Math.min(index, length - 1 - index) / (double) ramp);
                data.putShort((short) Math.round((phase < duty ? level : -level) * 32767));
            }
        }
        return data.array();
    }
}
