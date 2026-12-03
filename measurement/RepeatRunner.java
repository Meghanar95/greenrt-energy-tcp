import org.junit.runner.JUnitCore;
import org.junit.runner.Request;
import org.junit.runner.Result;
import java.io.FileWriter;

/** Runs one JUnit 4 test class repeatedly in a warm JVM for at least `seconds`.
 *  Writes: start_ms,end_ms,runs,failures,warmup_ms  (epoch milliseconds). */
public class RepeatRunner {
    public static void main(String[] a) throws Exception {
        Class<?> c = Class.forName(a[0]);
        double seconds = Double.parseDouble(a[1]);
        JUnitCore core = new JUnitCore();
        long w0 = System.currentTimeMillis();
        Result warm = core.run(Request.aClass(c));          // warm-up: class loading + JIT
        long w1 = System.currentTimeMillis();
        int fails = warm.getFailureCount();
        Thread.sleep(300);                                  // small gap so the window edge is clean
        long start = System.currentTimeMillis(), now = start; int runs = 0;
        while (now - start < seconds * 1000) {
            Result r = core.run(Request.aClass(c));
            fails += r.getFailureCount(); runs++;
            now = System.currentTimeMillis();
        }
        try (FileWriter f = new FileWriter(a[2])) {
            f.write(start + "," + now + "," + runs + "," + fails + "," + (w1 - w0) + "\n");
        }
        System.exit(0);
    }
}
