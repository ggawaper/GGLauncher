package dev.ggpad;

import java.util.Locale;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.components.*;
import net.minecraft.client.gui.components.events.*;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.gui.screens.ChatScreen;
import net.minecraft.client.gui.screens.inventory.AbstractSignEditScreen;
import net.minecraft.client.gui.screens.inventory.BookEditScreen;
import net.minecraft.client.input.CharacterEvent;
import net.minecraft.client.input.KeyEvent;
import net.minecraft.client.resources.language.I18n;
import static com.mojang.blaze3d.platform.InputConstants.*;
import static dev.ggpad.PadConfig.Key;

// The original screen owns validation, selection and the text itself.
final class PadKeyboard {
    static final String[][] LAYOUTS = {
        {"1234567890-=", "йцукенгшщзхъ", "фывапролджэё", "ячсмитьбю.,?"},
        {"1234567890-=", "qwertyuiop[]", "asdfghjkl;:'", "zxcvbnm,./?!"},
        {"1234567890+-", "!@#$%^&*()_=", "/\\:;,.?~|<>`", "[]{}\"'№€₽…—:"}
    };
    private static final String[] NAMES = {"РУС", "ENG", "123"};
    private final Gamepad pad;
    final KeyboardPosition position = new KeyboardPosition();
    private Screen screen;
    private GuiEventListener target;
    private int layout = -1, x, y = 1, repeating;
    private boolean upper;
    private long prior, next, blocked;
    private boolean waitStick;
    PadKeyboard(Gamepad pad) { this.pad = pad; }

    static GuiEventListener editor(Screen s) {
        if (s == null || s instanceof PadScreen) return null;
        GuiEventListener focus = s;
        for (int n = 0; n < 10 && focus instanceof ContainerEventHandler parent; n++) {
            GuiEventListener child = parent.getFocused();
            if (child == null || child == focus) break;
            focus = child;
        }
        if (focus instanceof EditBox box && box.canConsumeInput() && box.isVisible()) return box;
        if (focus instanceof MultiLineEditBox box && box.isFocused() && box.isActive()) return box;
        if (s instanceof AbstractSignEditScreen || s instanceof BookEditScreen || s instanceof ChatScreen) return s;
        return null;
    }

    void open(Screen current, long mask) {
        var field = editor(current);
        if (field == null) return;
        if (field instanceof EditBox box) box.setCanChangeValue(true);
        screen = current;
        target = field;
        if (layout < 0) layout = Minecraft.getInstance().getLanguageManager().getSelected().startsWith("ru") ? 0 : 1;
        position.reset();
        blocked = mask;
        prior = 0;
        waitStick = true;
        repeating = 0;
        upper = false;
    }

    void close() { screen = null; target = null; }
    boolean active() { return screen != null; }
    private boolean multiline() {
        return target instanceof MultiLineEditBox || screen instanceof AbstractSignEditScreen || screen instanceof BookEditScreen;
    }
    private void type(char c) { screen.charTyped(new CharacterEvent(c)); }
    private void key(int code) {
        int symbol = code == KEY_BACKSPACE ? 8 : code == KEY_RETURN ? 13 : code | (1 << 30);
        KeyEvent event = new KeyEvent(code, symbol, 0, false);
        screen.keyPressed(event);
        screen.keyReleased(event);
    }
    private String row(int i) {
        String line = LAYOUTS[layout][i];
        return upper ? line.toUpperCase(Locale.ROOT) : line;
    }
    private int columns() { return y == 4 ? 6 : 12; }

    void update(Screen current, long mask, float sx, float sy, long now) {
        if (screen != current || editor(current) != target) { close(); return; }
        // Ignore the input that opened chat until the user releases it.
        blocked &= mask;
        mask &= ~blocked;
        if (waitStick && Math.max(Math.abs(sx), Math.abs(sy)) < .5) waitStick = false;
        if (waitStick) sx = sy = 0;
        long edge = mask & ~prior;
        prior = mask;
        if ((edge & (Key.B.bit() | Key.START.bit() | Key.LS.bit())) != 0) { close(); return; }
        if ((edge & Key.RS.bit()) != 0) position.reset();
        if ((edge & Key.LT.bit()) != 0) upper = !upper;
        if ((edge & Key.RT.bit()) != 0) layout = (layout + 1) % 3;
        int command = 0;
        if ((mask & Key.X.bit()) != 0) command = 5;
        else if ((mask & Key.LB.bit()) != 0) command = 6;
        else if ((mask & Key.RB.bit()) != 0) command = 7;
        else if ((mask & Key.UP.bit()) != 0) command = 1;
        else if ((mask & Key.DOWN.bit()) != 0) command = 2;
        else if ((mask & Key.LEFT.bit()) != 0) command = 3;
        else if ((mask & Key.RIGHT.bit()) != 0) command = 4;
        else if (Math.max(Math.abs(sx), Math.abs(sy)) > .52)
            command = Math.abs(sx) > Math.abs(sy) ? (sx < 0 ? 3 : 4) : (sy < 0 ? 1 : 2);
        if (command != 0 && (command != repeating || now >= next)) {
            next = now + (command == repeating ? 105_000_000L : 370_000_000L);
            switch (command) {
                case 1, 2 -> {
                    int old = columns();
                    y = Math.floorMod(y + (command == 1 ? -1 : 1), 5);
                    x = x * columns() / old;
                }
                case 3, 4 -> x = Math.floorMod(x + (command == 3 ? -1 : 1), columns());
                case 5 -> key(KEY_BACKSPACE);
                case 6 -> key(KEY_LEFT);
                case 7 -> key(KEY_RIGHT);
            }
        }
        repeating = command;
        if ((edge & Key.Y.bit()) != 0) type(' ');
        if ((edge & Key.A.bit()) == 0) return;
        if (y < 4) type(row(y).charAt(x));
        else switch (x) {
            case 0 -> layout = (layout + 1) % 3;
            case 1 -> upper = !upper;
            case 2 -> type(' ');
            case 3 -> key(KEY_BACKSPACE);
            case 4 -> {
                if (multiline()) {
                    key(KEY_RETURN);
                    target = editor(screen);
                    if (target == null) close();
                } else type('/');
            }
            case 5 -> close();
        }
    }

    private String tr(String id) { return I18n.get("ggpad.kb." + id); }
    void draw(GuiGraphicsExtractor g) {
        var font = Minecraft.getInstance().font;
        int cell = Math.min(26, (g.guiWidth() - 16) / 12), width = cell * 12;
        int left = position.placeX((g.guiWidth() - width) / 2, g.guiWidth(), width);
        int step = Math.min(20, (g.guiHeight() - 52) / 10);
        int h = 5 * step + 33;
        boolean below = !(screen instanceof ChatScreen) && (!(target instanceof AbstractWidget widget)
            || widget.getY() + widget.getHeight() < g.guiHeight() - h - 5);
        int anchor = below ? g.guiHeight() - h - 5 : screen instanceof ChatScreen ? 42 : 5;
        int top = position.placeY(anchor, g.guiHeight(), h);
        g.fill(left - 4, top-3, left + width+4, top+h, 0xfa101c29);
        g.text(font, NAMES[layout] + (upper ? "  ↑" : ""), left+2, top+2, 0xff75f3cd);
        String hint = "RS " + tr("move") + "    " + pad.label(Key.LB)+"/"+pad.label(Key.RB)+"  ← →    "+pad.label(Key.B)+"  "+tr("hide");
        g.text(font, hint, left+width-font.width(hint)-3, top+2, 0xffe2eefa);
        String[] actions = {pad.label(Key.RT), pad.label(Key.LT)+" ↑", tr("space"), "←", multiline() ? "↵" : "/", tr("done")};
        for (int i = 0; i < 5; i++) {
            int w = i == 4 ? 2 * cell : cell;
            for (int j = 0; j < width / w; j++) {
                int xx = left + j*w, yy = top + 15 + i*step;
                boolean selected = i == y && x == j;
                g.fill(xx, yy, xx+w-1, yy+step-1, selected ? 0xff75f3cd : i == 4 ? 0xff205249 : 0xff293d52);
                String label = i == 4 ? actions[j] : String.valueOf(row(i).charAt(j));
                g.centeredText(font, label, xx + w/2, yy+(step-9)/2, selected ? 0xff102032 : 0xffffffff);
            }
        }
        g.centeredText(font, pad.label(Key.A)+" "+tr("type")+"   "+pad.label(Key.X)+" "+tr("erase")
            +"   "+pad.label(Key.Y)+" "+tr("space")+"   "+pad.label(Key.RT)+" "+tr("layout"),
            left + width/2, top+h-13, 0xffd3edea);
    }
}
