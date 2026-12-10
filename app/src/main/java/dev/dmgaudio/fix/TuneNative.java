package dev.dmgaudio.fix;

/**
 * The door to libayatune.so (tools/native/tune_player.c), which plays the sample music through
 * AAudio in low-latency mode. That is the only way an app reaches the speaker's ultra-low-latency
 * path; an AudioTrack is never given it. One stream at a time.
 */
final class TuneNative {
    private static boolean tried;
    private static boolean loaded;

    private TuneNative() { }

    /** Loads the library on first use. False when this build or this device has none. */
    static synchronized boolean available() {
        if (!tried) {
            tried = true;
            try {
                System.loadLibrary("ayatune");
                loaded = true;
            } catch (UnsatisfiedLinkError | SecurityException missing) {
                loaded = false;
            }
        }
        return loaded;
    }

    /**
     * Starts the loop of 16-bit stereo samples, silent from the first frame when muted is true.
     * Always the tune itself: the library keeps the first tune it is given. Returns 0, or a
     * negative AAudio error.
     */
    static native int start(short[] samples, int frames, int rate, boolean muted);

    static native void stop();

    /** Plays silence (true) or the tune again (false). The stream stays open. */
    static native void mute(boolean value);

    /** True while the stream is open and still has its output. */
    static native boolean alive();

    /** What Android gave the stream, for the diagnostics report. */
    static native String describe();
}
