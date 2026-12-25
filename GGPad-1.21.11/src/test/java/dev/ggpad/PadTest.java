package dev.ggpad;

import java.nio.file.*;
import static dev.ggpad.PadConfig.*;
import static dev.ggpad.PadConfig.Key.*;

public final class PadTest {
    static void keyboardPosition() {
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

    public static void main(String[] args) throws Exception {
        keyboardPosition();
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
        var sample = org.lwjgl.glfw.GLFWGamepadState.create();
        sample.axes(4,-1f).axes(5,-1f);
        pad.decode(sample,c);
        check(pad.pressed==0,"neutral");
        sample.buttons(0,(byte)1).buttons(4,(byte)1).buttons(12,(byte)1);
        sample.axes(0,1f).axes(5,1f);
        pad.decode(sample,c);
        check(pad.pressed==(A.bit()|LB.bit()|RIGHT.bit()|RT.bit()), "mapping");
        check((pad.buttons(c,false) & LS_RIGHT.bit())!=0, "stick");
        sample.buttons(0,(byte)0).axes(5,-1f);
        pad.decode(sample,c);
        check((pad.pressed&(A.bit()|RT.bit()))==0,"release");
        pad.close();
        check(pad.pressed==0 && pad.sticks[0]==0, "disconnect");
        System.out.println("GLFW input OK");
    }
}
