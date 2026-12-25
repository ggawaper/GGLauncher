package dev.ggpad;

import java.util.*;
import static dev.ggpad.PadConfig.*;

// Resolve each press once. Releasing a modifier cannot turn a held chord into a new action.
final class Buttons {
    private final Map<Key, String> held = new EnumMap<>(Key.class);
    private long previous;
    void reset(long mask) {
        previous = mask;
        held.clear();
    }

    Collection<String> update(PadConfig config, boolean inMenu, long mask) {
        long rising = mask & ~previous;
        previous = mask;
        boolean shifted = (mask & config.modifier.bit()) != 0;
        held.keySet().removeIf(k -> (k.bit() & mask) == 0);
        if (rising != 0) {
            config.bindings.forEach((action, key) -> {
                if (menu(action) == inMenu && (key.bit() & rising) != 0 && action.startsWith("+") == shifted)
                    held.put(key, action);
            });
        }
        return held.values();
    }
}
