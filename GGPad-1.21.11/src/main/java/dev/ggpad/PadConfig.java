package dev.ggpad;

import java.io.IOException;
import java.nio.file.*;
import java.util.*;

final class PadConfig {
    // First 26 entries are SDL_GamepadButton values in SDL 3, in order.
    enum Key {
        A, B, X, Y, BACK, GUIDE, START, LS, RS, LB, RB, UP, DOWN, LEFT, RIGHT,
        MISC1, RP1, LP1, RP2, LP2, TOUCH, MISC2, MISC3, MISC4, MISC5, MISC6,
        LT, RT, LS_UP, LS_DOWN, LS_LEFT, LS_RIGHT, RS_UP, RS_DOWN, RS_LEFT, RS_RIGHT;
        static final Key[] ALL = values();
        long bit() { return 1L << ordinal(); }
        String label() {
            return switch (this) {
                case A -> "A / ×";
                case B -> "B / ○";
                case X -> "X / □";
                case Y -> "Y / △";
                case UP, DOWN, LEFT, RIGHT -> "D-" + name();
                default -> name().replace('_', ' ');
            };
        }
    }

    enum Role { MOVE, LOOK, CURSOR, SCROLL, BUTTONS, OFF }
    enum Setting {
        LEFT_DEAD(0, 70, 16), RIGHT_DEAD(0, 70, 12), TRIGGER(5, 95, 30),
        SPEED_X(30, 600, 210), SPEED_Y(30, 600, 145), CURVE(50, 300, 160),
        MOVE_SPEED(10, 100, 100), CURSOR_SPEED(50, 900, 320), SCROLL_SPEED(1, 25, 9);
        final int min, max, initial;
        Setting(int min, int max, int initial) {
            this.min = min;
            this.max = max;
            this.initial = initial;
        }
    }

    boolean enabled = true, invertX, invertY;
    int device;
    boolean hints = true, snap = true, autoKeyboard = true;
    final String[] wheel = {"key.inventory", "key.togglePerspective", "key.swapOffhand", "key.advancements",
        "ggpad.open", "key.screenshot", "key.chat", "key.pickItem"};

    static int sector(double x, double y) {
        return Math.hypot(x, y) < .42 ? -1 : Math.floorMod((int)Math.round(Math.atan2(x, -y) * 4 / Math.PI), 8);
    }
    Key modifier = Key.BACK;
    final Role[] sticks = {Role.MOVE, Role.LOOK, Role.CURSOR, Role.SCROLL};
    final EnumMap<Setting, Integer> settings = new EnumMap<>(Setting.class);
    final Map<String, Key> bindings = new LinkedHashMap<>();
    static final List<String> GAME = List.of("key.jump", "key.sneak", "key.sprint", "key.attack", "key.use",
        "key.inventory", "key.drop", "key.swapOffhand", "key.pickItem", "ggpad.prev", "ggpad.next",
        "key.togglePerspective", "key.chat", "ggpad.wheel", "ggpad.pause", "ggpad.open", "key.playerlist");
    static final List<String> MENU = List.of("menu.left", "menu.right", "menu.back", "menu.quick",
        "menu.up", "menu.down", "menu.middle", "menu.enter", "menu.settings",
        "menu.navUp", "menu.navDown", "menu.navLeft", "menu.navRight", "menu.tab", "menu.keyboard");

    PadConfig() {
        for (Setting s : Setting.values()) settings.put(s, s.initial);
        Key[] game = {Key.A, Key.B, Key.LS, Key.RT, Key.LT, Key.Y, Key.DOWN, Key.LEFT, Key.RS,
            Key.LB, Key.RB, Key.UP, Key.RIGHT, Key.X, Key.START};
        Key[] menu = {Key.A, Key.X, Key.B, Key.Y, Key.LB, Key.RB, Key.RS, Key.START};
        for (int i = 0; i < game.length; i++) bindings.put(GAME.get(i), game[i]);
        for (int i = 0; i < menu.length; i++) bindings.put(MENU.get(i), menu[i]);
        bindings.put("menu.keyboard", Key.LS);
        bindings.put("menu.navUp", Key.UP);
        bindings.put("menu.navDown", Key.DOWN);
        bindings.put("menu.navLeft", Key.LEFT);
        bindings.put("menu.navRight", Key.RIGHT);
        bindings.put("+key.playerlist", Key.RS);
        bindings.put("+ggpad.open", Key.START);
        bindings.put("+menu.settings", Key.START);
        bindings.put("+key.advancements", Key.Y);
        bindings.put("+key.toggleGui", Key.X);
        bindings.put("+key.screenshot", Key.A);
    }

    int get(Setting s) { return settings.get(s); }
    static boolean menu(String id) { return id.startsWith("menu.") || id.startsWith("+menu."); }

    // One action per button within a context and layer. A reassignment swaps the old button.
    void assign(String id, Key key) {
        Key old = bindings.remove(id);
        if (key == null) return;
        if (id.equals("modifier")) {
            Key previous = modifier;
            modifier = key;
            bindings.replaceAll((ignored, k) -> k == key ? previous : k);
            return;
        }
        if (key == modifier) {
            if (old != null) bindings.put(id, old);
            return;
        }
        String conflict = null;
        for (var entry : bindings.entrySet()) {
            String other = entry.getKey();
            if (menu(id) == menu(other) && id.startsWith("+") == other.startsWith("+")
                    && entry.getValue() == key) {
                conflict = other;
                break;
            }
        }
        if (conflict != null) {
            if (old == null) bindings.remove(conflict);
            else bindings.put(conflict, old);
        }
        bindings.put(id, key);
    }

    void save(Path path) throws IOException {
        var p = new Properties();
        p.setProperty("format", "3");
        p.setProperty("autoKeyboard", String.valueOf(autoKeyboard));
        p.setProperty("hints", String.valueOf(hints));
        p.setProperty("snap", String.valueOf(snap));
        for (int i = 0; i < wheel.length; i++) p.setProperty("wheel." + i, wheel[i]);
        p.setProperty("enabled", String.valueOf(enabled));
        p.setProperty("invertX", String.valueOf(invertX));
        p.setProperty("invertY", String.valueOf(invertY));
        p.setProperty("device", String.valueOf(device));
        p.setProperty("modifier", modifier.name());
        for (int i = 0; i < sticks.length; i++) p.setProperty("stick." + i, sticks[i].name());
        settings.forEach((s, value) -> p.setProperty(s.name(), value.toString()));
        bindings.forEach((s, key) -> p.setProperty("bind." + s, key.name()));
        Files.createDirectories(path.getParent());
        Path tmp = path.resolveSibling(path.getFileName() + ".tmp");
        try (var out = Files.newBufferedWriter(tmp)) { p.store(out, "GGPad 1"); }
        try {
            Files.move(tmp, path, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        } catch (AtomicMoveNotSupportedException e) {
            Files.move(tmp, path, StandardCopyOption.REPLACE_EXISTING);
        }
    }

    static PadConfig load(Path path) throws IOException {
        var c = new PadConfig();
        if (!Files.exists(path)) return c;
        var p = new Properties();
        try (var in = Files.newBufferedReader(path)) { p.load(in); }
        c.autoKeyboard = !"false".equals(p.getProperty("autoKeyboard"));
        c.hints = !"false".equals(p.getProperty("hints"));
        c.snap = !"false".equals(p.getProperty("snap"));
        for (int i = 0; i < c.wheel.length; i++) c.wheel[i] = p.getProperty("wheel." + i, c.wheel[i]);
        c.enabled = !"false".equalsIgnoreCase(p.getProperty("enabled"));
        c.invertX = Boolean.parseBoolean(p.getProperty("invertX"));
        c.invertY = Boolean.parseBoolean(p.getProperty("invertY"));
        c.device = number(p, "device", 0, 0, 32);
        for (Setting s : Setting.values()) c.settings.put(s, number(p, s.name(), s.initial, s.min, s.max));
        for (int i = 0; i < c.sticks.length; i++) {
            try {
                Role r = Role.valueOf(p.getProperty("stick." + i, ""));
                if (roles(i).contains(r)) c.sticks[i] = r;
            } catch (IllegalArgumentException ignored) {}
        }
        if (p.containsKey("format") || p.stringPropertyNames().stream().anyMatch(k -> k.startsWith("bind."))) c.bindings.clear();
        try { c.modifier = Key.valueOf(p.getProperty("modifier", "")); } catch (IllegalArgumentException ignored) {}
        for (String id : p.stringPropertyNames()) {
            if (id.startsWith("bind.")) {
                try { c.assign(id.substring(5), Key.valueOf(p.getProperty(id))); }
                catch (IllegalArgumentException ignored) {}
            }
        }
        // Keep existing layouts intact, filling only an unused combination.
        if (!p.containsKey("format") && !c.bindings.containsKey("ggpad.wheel")
                && !c.bindings.containsKey("+ggpad.wheel")) {
            for (Key option : List.of(Key.RS, Key.LS, Key.UP, Key.RB, Key.LB)) {
                if (option != c.modifier && c.bindings.entrySet().stream().noneMatch(e ->
                        e.getKey().startsWith("+") && !menu(e.getKey()) && e.getValue() == option)) {
                    c.assign("+ggpad.wheel", option);
                    break;
                }
            }
        }
        if (!"3".equals(p.getProperty("format")) && c.modifier != Key.LS
                && !c.bindings.containsKey("menu.keyboard") && !c.bindings.containsKey("+menu.keyboard")
                && c.bindings.entrySet().stream().noneMatch(e -> e.getKey().startsWith("menu.") && e.getValue() == Key.LS))
            c.assign("menu.keyboard", Key.LS);
        return c;
    }

    static List<Role> roles(int slot) {
        return slot < 2 ? List.of(Role.MOVE, Role.LOOK, Role.BUTTONS, Role.OFF)
                        : List.of(Role.CURSOR, Role.SCROLL, Role.BUTTONS, Role.OFF);
    }

    private static int number(Properties p, String name, int fallback, int min, int max) {
        try { return Math.clamp(Integer.parseInt(p.getProperty(name)), min, max); }
        catch (NumberFormatException ignored) { return fallback; }
    }
}
