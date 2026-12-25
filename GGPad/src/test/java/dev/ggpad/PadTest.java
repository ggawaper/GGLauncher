package dev.ggpad;

import java.nio.file.*;
import org.lwjgl.sdl.SDL_VirtualJoystickDesc;
import static org.lwjgl.sdl.SDLJoystick.*;
import static org.lwjgl.sdl.SDLInit.*;
import static dev.ggpad.PadConfig.*;
import static dev.ggpad.PadConfig.Key.*;

public final class PadTest {
    @org.junit.Test public void keyboardPosition() {
        var pos = new KeyboardPosition();
        for (int i = 0; i < 120; i++) pos.move(.25f, 0, 1.0 / 120);
        check(pos.placeX(100, 512, 312) == 134, "fractional motion");
        pos.move(-1, 0, 1);
        check(pos.placeX(100, 512, 312) == 4, "left border");
        pos.move(1, 0, .01);
        check(pos.placeX(100, 512, 312) == 7, "no edge stickiness");
        pos.move(1, 1, 1);
        check(pos.placeX(100, 512, 312) == 196 && pos.placeY(42, 240, 123) == 114, "bottom right");
        check(pos.placeX(10, 320, 300) == 16, "resize");
        pos.move(0, -1, 1);
        check(pos.placeY(42, 240, 123) == 3, "top border");
        pos.reset();
        check(pos.placeX(100, 512, 312) == 100 && pos.placeY(42, 240, 123) == 42, "reset");
    }

    static void check(boolean pass, String label) {
        if (!pass) throw new AssertionError(label);
    }

    @org.junit.Test public void wheelAndUpgrade() throws Exception {
        for (int i = 0; i < 8; i++) {
            double angle = Math.PI * i / 4;
            check(PadConfig.sector(Math.sin(angle), -Math.cos(angle)) == i, "sector " + i);
        }
        check(PadConfig.sector(.25, -.25) == -1, "cancel wheel");
        var file = Files.createTempFile("ggpad-upgrade", ".properties");
        try {
            Files.writeString(file, "bind.key.playerlist=X\nbind.+key.chat=RS\nbind.key.jump=B\n");
            PadConfig c = PadConfig.load(file);
            check(c.bindings.get("key.playerlist") == X && c.bindings.get("+key.chat") == RS
                && c.bindings.get("key.jump") == B && c.bindings.get("+ggpad.wheel") == LS, "migration");
            c.assign("+ggpad.wheel", null);
            c.wheel[2] = "key.hotbar.4";
            c.snap = c.hints = false;
            c.save(file);
            c = PadConfig.load(file);
            check(!c.hints && !c.snap && !c.bindings.containsKey("+ggpad.wheel")
                && c.wheel[2].equals("key.hotbar.4"), "save wheel");
        } finally { Files.delete(file); }
        var pad = new Gamepad();
        pad.playStation = true;
        check(pad.label(RT).equals("R2") && pad.label(LS).equals("L3"), "DualSense");
    }

    @org.junit.Test public void controls() throws Exception {
        var c = new PadConfig();
        var buttons = new Buttons();
        check(buttons.update(c, false, A.bit()).contains("key.jump"), "jump");
        buttons.reset(A.bit());
        check(buttons.update(c, true, A.bit()).isEmpty(), "ignore held on screen change");
        buttons.update(c, true, 0);
        check(buttons.update(c, true, A.bit()).contains("menu.left"), "menu");
        check(buttons.update(c, false, BACK.bit() | START.bit()).contains("+ggpad.open"), "chord");
        check(!buttons.update(c, false, START.bit()).contains("ggpad.pause"), "no phantom press");
        c.assign("key.jump", B);
        check(c.bindings.get("key.sneak") == A, "swap");
        c.assign("key.drop", null);
        c.assign("modifier", RB);
        c.invertX = true;
        c.sticks[0] = Role.BUTTONS;
        c.settings.put(Setting.LEFT_DEAD, 25);
        var file = Files.createTempFile("ggpad-test", ".properties");
        try {
            c.save(file);
            var copy = PadConfig.load(file);
            check(copy.bindings.equals(c.bindings) && copy.modifier == RB && copy.invertX
                && copy.sticks[0] == Role.BUTTONS && copy.get(Setting.LEFT_DEAD) == 25, "configuration");
        } finally { Files.delete(file); }
        var pad = new Gamepad();
        Gamepad.shape(.1f, 0, 15, pad.sticks, 0);
        check(pad.sticks[0] == 0, "drift");
        Gamepad.shape(1, -1, 15, pad.sticks, 0);
        check(Math.abs(Math.hypot(pad.sticks[0], pad.sticks[1]) - 1) < .001, "diagonal");
        System.out.println("Bindings, config and stick math OK");
        check(SDL_InitSubSystem(SDL_INIT_GAMEPAD), "SDL init");
        try (var stack = org.lwjgl.system.MemoryStack.stackPush(); var desc = SDL_VirtualJoystickDesc.calloc()) {
            SDL_INIT_INTERFACE(desc);
            desc.name(stack.UTF8("GGPad Test")).type((short)SDL_JOYSTICK_TYPE_GAMEPAD).naxes((short)6).nbuttons((short)15)
                .axis_mask(63).button_mask(32767);
            int id = SDL_AttachVirtualJoystick(desc);
            check(id != 0, "attach");
            long js = SDL_OpenJoystick(id);
            check(js != 0, "joystick");
            try {
                var ids = org.lwjgl.sdl.SDLGamepad.SDL_GetGamepads();
                check(ids != null, "gamepad ids");
                try {
                    for (int i = 0; i < ids.remaining(); i++) if (ids.get(i) == id) c.device = i + 1;
                } finally { org.lwjgl.sdl.SDLStdinc.SDL_free(ids); }
                check(c.device > 0 && pad.poll(c, 1), "connect");
                SDL_SetJoystickVirtualButton(js, 0, true);
                SDL_SetJoystickVirtualAxis(js, 0, (short)30000);
                SDL_SetJoystickVirtualAxis(js, 5, Short.MAX_VALUE);
                check(pad.poll(c, 2), "poll");
                check((pad.pressed & A.bit()) != 0 && (pad.pressed & RT.bit()) != 0, "button and trigger");
                check((pad.buttons(c, false) & LS_RIGHT.bit()) != 0 && pad.sticks[0] > .8, "stick");
                SDL_SetJoystickVirtualButton(js, 0, false);
                pad.poll(c, 3);
                check((pad.pressed & A.bit()) == 0, "release");
            } finally {
                SDL_CloseJoystick(js);
                SDL_DetachVirtualJoystick(id);
            }
            check(!pad.poll(c, 4) && pad.pressed == 0, "unplug");
            System.out.println("SDL virtual gamepad OK");
        } finally {
            pad.stop();
            SDL_QuitSubSystem(SDL_INIT_GAMEPAD);
        }
    }
}


