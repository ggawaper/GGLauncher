package dev.ggpad;

import java.util.Objects;
import org.lwjgl.sdl.SDLStdinc;
import static org.lwjgl.sdl.SDLGamepad.*;
import static org.lwjgl.sdl.SDLInit.*;
import static dev.ggpad.PadConfig.*;
import static dev.ggpad.PadConfig.Setting.*;

final class Gamepad {
    private long handle, nextScan;
    private int selected = -1;
    private boolean started;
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
        if (handle != 0 && (!SDL_GamepadConnected(handle) || selected != config.device)) close();
        if (now >= nextScan) {
            nextScan = now + 1_000_000_000L;
            if (!started) started = SDL_InitSubSystem(SDL_INIT_GAMEPAD);
            if (!started) return false;
            var ids = SDL_GetGamepads();
            count = ids == null ? 0 : ids.remaining();
            if (ids != null) {
                try {
                    int slot = Math.max(0, config.device - 1);
                    if (handle == 0 && slot < count) {
                        handle = SDL_OpenGamepad(ids.get(slot));
                        if (handle != 0) {
                            generation++;
                            int type = SDL_GetGamepadType(handle);
                            playStation = type == SDL_GAMEPAD_TYPE_PS5 || type == SDL_GAMEPAD_TYPE_PS4
                                || type == SDL_GAMEPAD_TYPE_PS3;
                            selected = config.device;
                            name = Objects.requireNonNullElse(SDL_GetGamepadName(handle), "Gamepad");
                        }
                    }
                } finally { SDLStdinc.SDL_free(ids); }
            }
        }
        if (handle == 0) return false;
        SDL_UpdateGamepads();
        long mask = 0;
        for (int i = 0; i < SDL_GAMEPAD_BUTTON_COUNT; i++)
            if (SDL_GetGamepadButton(handle, i)) mask |= 1L << i;
        for (int i = 0; i < raw.length; i++)
            raw[i] = Math.max(-1f, SDL_GetGamepadAxis(handle, i) / 32767f);
        float threshold = config.get(TRIGGER) / 100f;
        if (raw[4] >= threshold) mask |= Key.LT.bit();
        if (raw[5] >= threshold) mask |= Key.RT.bit();
        shape(raw[0], raw[1], config.get(LEFT_DEAD), sticks, 0);
        shape(raw[2], raw[3], config.get(RIGHT_DEAD), sticks, 2);
        pressed = mask;
        return true;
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
        if (handle != 0) SDL_CloseGamepad(handle);
        handle = 0;
        nextScan = pressed = 0;
        name = null; playStation = false;
        java.util.Arrays.fill(raw, 0);
        java.util.Arrays.fill(sticks, 0);
    }

    void stop() {
        close();
        if (started) SDL_QuitSubSystem(SDL_INIT_GAMEPAD);
        started = false;
    }
}
