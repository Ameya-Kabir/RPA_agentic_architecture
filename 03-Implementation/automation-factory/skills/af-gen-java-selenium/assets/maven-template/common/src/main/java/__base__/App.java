package __BASE_PACKAGE__;

import __BASE_PACKAGE__.config.AppConfig;
import __BASE_PACKAGE__.core.Result;
import java.nio.file.Path;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** CLI entry: {@code --config <file>}. Exit codes: 0 Complete, 2 Diverted, 1 Failure. */
public final class App {

    private static final Logger LOG = LoggerFactory.getLogger(App.class);

    private App() {
    }

    public static void main(String[] args) {
        System.exit(run(args).exitCode());
    }

    static Result run(String[] args) {
        Result result;
        if (args.length != 2 || !"--config".equals(args[0])) {
            result = Result.failure("usage: --config <file>", null);
        } else {
            try {
                result = execute(AppConfig.load(Path.of(args[1])));
            } catch (RuntimeException e) {
                result = Result.failure("run failed: " + e.getClass().getSimpleName(), e);
            }
        }
        LOG.info("{}", result);
        return result;
    }

    /** The generated bot replaces this with its MainFlow. */
    static Result execute(AppConfig config) {
        return Result.complete("no flow generated yet");
    }
}
