import java.lang.reflect.Method;

/** Read-only policy query. Never constructs an audio effect or starts playback. */
public final class AudioProbe {
    public static void main(String[] args) {
        try {
            Class<?> audioSystem = Class.forName("android.media.AudioSystem");
            Method gain = audioSystem.getMethod("getStreamVolumeDB", int.class, int.class, int.class);
            for (int index = 0; index <= 15; index++) {
                System.out.println("curve_" + index + "=" + gain.invoke(null, 3, index, 2));
            }
            System.out.println("probe_ok=1");
        } catch (Throwable failure) {
            System.out.println("probe_ok=0");
            System.out.println("probe_error=" + failure.getClass().getSimpleName());
            System.exit(1);
        }
    }
}
