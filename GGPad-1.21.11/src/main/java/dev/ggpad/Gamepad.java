package dev.ggpad;

import org.lwjgl.glfw.GLFWGamepadState;
import static org.lwjgl.glfw.GLFW.*;
import static dev.ggpad.PadConfig.*;
import static dev.ggpad.PadConfig.Setting.*;

final class Gamepad {
    private int handle = -1, selected = -1;
    private long nextScan;
    private final GLFWGamepadState state = GLFWGamepadState.create();
    private static final Key[] MAP = {Key.A, Key.B, Key.X, Key.Y, Key.LB, Key.RB,
        Key.BACK, Key.START, Key.GUIDE, Key.LS, Key.RS, Key.UP, Key.RIGHT, Key.DOWN, Key.LEFT};
    int count, generation;
    String name;
    boolean playStation;

    String label(Key key) {
        if (playStation) return switch (key) {
            case A -> "×"; case B -> "○"; case X -> "□"; case Y -> "△";
            case LT -> "L2"; case RT -> "R2"; case LB -> "L1"; case RB -> "R1";
            case LS -> "L3"; case RS -> "R3"; case BACK -> "Create"; case START -> "Options";
            default -> key.label();
        };
        return name != null && key.ordinal() < 4 ? key.name() : key.label();
    }

    long pressed;
    final float[] raw = new float[6];
    final float[] sticks = new float[4];

    boolean poll(PadConfig config, long now) {
        if (selected != config.device || now >= nextScan) {
            selected = config.device;
            count = 0;
            int found = -1;
            for (int j = GLFW_JOYSTICK_1; j <= GLFW_JOYSTICK_LAST; j++) {
                if (!glfwJoystickIsGamepad(j)) continue;
                if (++count == Math.max(1, selected)) found = j;
            }
            if (found != handle) {
                close();
                handle = found;
                generation++;
                if (found >= 0) {
                    name = glfwGetGamepadName(found);
                    String model = (name + " " + glfwGetJoystickName(found)).toLowerCase(java.util.Locale.ROOT);
                    playStation = model.contains("dualsense") || model.contains("dualshock") || model.contains("playstation")
                        || model.contains("ps4") || model.contains("ps5") || model.contains("wireless controller");
                }
            }
            nextScan = now + 1_000_000_000L;
        }
        if (handle < 0) return false;
        if (!glfwGetGamepadState(handle, state)) {
            close();
            return false;
        }
        decode(state, config);
        return true;
    }

    void decode(GLFWGamepadState sample, PadConfig config) {
        long mask = 0;
        for (int i = 0; i < MAP.length; i++)
            if (sample.buttons(i) == GLFW_PRESS) mask |= MAP[i].bit();
        for (int i = 0; i < raw.length; i++) {
            float value = Math.clamp(sample.axes(i), -1f, 1f);
            raw[i] = i < 4 ? value : (value + 1f) * .5f;
        }

        float threshold = config.get(TRIGGER) / 100f;
        if (raw[4] >= threshold) mask |= Key.LT.bit();
        if (raw[5] >= threshold) mask |= Key.RT.bit();
        shape(raw[0], raw[1], config.get(LEFT_DEAD), sticks, 0);
        shape(raw[2], raw[3], config.get(RIGHT_DEAD), sticks, 2);
        pressed = mask;

    }

    static void shape(float x, float y, int dead, float[] out, int i) {
        double radius = Math.hypot(x, y);
        double cutoff = dead / 100.0;
        double scale = radius <= cutoff ? 0 : (Math.min(radius, 1) - cutoff) / ((1 - cutoff) * radius);
        out[i] = (float)(x * scale);
        out[i + 1] = (float)(y * scale);
    }

    long buttons(PadConfig c, boolean menu) {
        long mask = pressed;
        for (int i = 0; i < 2; i++) {
            if (c.sticks[(menu ? 2 : 0) + i] != Role.BUTTONS) continue;
            float x = sticks[i * 2], y = sticks[i * 2 + 1];
            long base = Key.LS_UP.bit() << (4 * i);
            if (y < -.5) mask |= base;
            if (y > .5) mask |= base << 1;
            if (x < -.5) mask |= base << 2;
            if (x > .5) mask |= base << 3;
        }
        return mask;
    }

    void close() {
        handle = -1;
        nextScan = pressed = 0;
        name = null; playStation = false;
        java.util.Arrays.fill(raw, 0);
        java.util.Arrays.fill(sticks, 0);
    }
    void stop() { close(); }
}
