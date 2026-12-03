import org.junit.runner.JUnitCore;
import org.junit.runner.Request;
import org.junit.runner.Result;
import java.io.FileWriter;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

/** Runs a list of JUnit 4 test classes in order, in ONE JVM.
 *  args: <file with one class per line> <seconds> <out>
 *  seconds = 0  : run the list once (cold, CI-like: JVM start + class loading included in the window)
 *  seconds > 0  : run once as warm-up, then repeat the whole list until >= seconds (warm, additivity check)
 *  Writes: start_ms,end_ms,iterations,failures,jvm_start_ms */
public class SuiteRunner {
    public static void main(String[] a) throws Exception {
        long jvmStart = java.lang.management.ManagementFactory.getRuntimeMXBean().getStartTime();
        List<Class<?>> cs = new ArrayList<>();
        for (String l : Files.readAllLines(Paths.get(a[0]))) if (!l.trim().isEmpty()) cs.add(Class.forName(l.trim()));
        double seconds = Double.parseDouble(a[1]);
        JUnitCore core = new JUnitCore();
        int fails = 0, it = 0;
        long start, now;
        if (seconds <= 0) {
            start = System.currentTimeMillis();
            for (Class<?> c : cs) fails += core.run(Request.aClass(c)).getFailureCount();
            now = System.currentTimeMillis(); it = 1;
        } else {
            for (Class<?> c : cs) fails += core.run(Request.aClass(c)).getFailureCount();
            Thread.sleep(300);
            start = System.currentTimeMillis(); now = start;
            while (now - start < seconds * 1000) {
                for (Class<?> c : cs) fails += core.run(Request.aClass(c)).getFailureCount();
                it++; now = System.currentTimeMillis();
            }
        }
        try (FileWriter f = new FileWriter(a[2])) { f.write(start + "," + now + "," + it + "," + fails + "," + jvmStart + "\n"); }
        System.exit(0);
    }
}
