package dev.ggpad;

import java.util.*;
import net.minecraft.client.KeyMapping;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.*;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.input.KeyEvent;
import net.minecraft.client.resources.language.I18n;
import net.minecraft.network.chat.Component;
import static dev.ggpad.PadConfig.*;
import static com.mojang.blaze3d.platform.InputConstants.KEY_DELETE;

final class PadScreen extends Screen {
    private static final String[] TABS = {"device", "sticks", "tune", "game", "menu", "wheel"};
    private static final int MINT = 0xff70e5c4, MUTED = 0xffb5c5d7, WHITE = 0xfff5f7fb;
    private final Controller owner;
    private final Screen parent;
    private int tab, page, pages, rows, left, span, top, bottom, column;
    private List<String> actions = List.of();
    private String waiting;
    private int wheelSlot = -1;
    private long cancelSince;
    private static final String[] DIR = {"↑", "↗", "→", "↘", "↓", "↙", "←", "↖"};
    private boolean armed, reset, failed;

    PadScreen(Controller owner, Screen parent) {
        super(Component.literal("GGPad"));
        this.owner = owner;
        this.parent = parent;
    }

    private static String tr(String id) { return I18n.get("ggpad." + id); }
    private static String on(boolean value) { return tr(value ? "on" : "off"); }
    private static String actionName(String id) {
        if (id.startsWith("+")) id = id.substring(1);
        return id.startsWith("menu.") || id.equals("modifier") ? tr(id) : I18n.get(id);
    }
    private String fit(String text, int limit) {
        return font.width(text) <= limit ? text : font.plainSubstrByWidth(text, limit - 9) + "...";
    }

    private Button button(int x, int y, int w, String label, Runnable task) {
        var b = Button.builder(Component.literal(fit(label, w - 8)), ignored -> task.run()).bounds(x, y, w, 20).build();
        if (font.width(label) > w - 8) b.setTooltip(Tooltip.create(Component.literal(label)));
        return addRenderableWidget(b);
    }

    @Override protected void init() {
        var c = owner.config;
        span = Math.min(438, width - 18);
        left = (width - span) / 2;
        column = (span - 6) / 2;
        top = Math.max(5, (height - 318) / 2);
        bottom = height - top - 22;
        int mid = width / 2;
        if (waiting != null || reset) {
            int y = height / 2 + 19;
            if (reset) {
                button(left, y, column, tr("reset"), () -> {
                    owner.config = new PadConfig();
                    cancel();
                });
            } else if (!waiting.equals("modifier")) {
                button(left, y, column, tr("clear"), () -> bind(null));
            }
            button(mid + 3, y, column, tr("cancel"), this::cancel);
            return;
        }

        for (int i = 0; i < TABS.length; i++) {
            int t = i;
            int x = left + span * i / TABS.length;
            button(x, top + 20, left + span * (i + 1) / TABS.length - x - 1, tr(TABS[i]), () -> {
                tab = t;
                wheelSlot = -1;
                page = 0;
                rebuildWidgets();
            }).active = i != tab;
        }
        int y = top + 51;
        switch (tab) {
            case 0 -> {
                button(left, y, column, tr("enabled") + "  " + on(c.enabled), () -> {
                    c.enabled = !c.enabled;
                    rebuildWidgets();
                });
                button(mid + 3, y, column, tr("device") + "  " + (c.device == 0 ? tr("auto") : "#" + c.device), () -> {
                    c.device = c.device >= Math.min(owner.pad.count, 32) ? 0 : c.device + 1;
                    rebuildWidgets();
                });
                button(left, y + 24, column, tr("modifier") + "  " + owner.pad.label(c.modifier), () -> listen("modifier"));
                button(mid + 3, y + 24, column, tr("reset"), () -> { reset = true; rebuildWidgets(); });
            }
            case 1 -> {
                for (int i = 0; i < 4; i++) {
                    int slot = i;
                    button(left + (column + 6) * (i % 2), y + (i / 2) * 24, column,
                        tr(i < 2 ? "game" : "menu") + (i % 2 == 0 ? " LS  " : " RS  ") + tr(c.sticks[i].name()),
                        () -> {
                            var choices = roles(slot);
                            c.sticks[slot] = choices.get((choices.indexOf(c.sticks[slot]) + 1) % choices.size());
                            rebuildWidgets();
                        });
                }
                button(left, y + 48, column, tr("invert") + " X  " + on(c.invertX), () -> {
                    c.invertX = !c.invertX; rebuildWidgets();
                });
                button(mid + 3, y + 48, column, tr("invert") + " Y  " + on(c.invertY), () -> {
                    c.invertY = !c.invertY; rebuildWidgets();
                });
            }
            case 2 -> {
                button(mid + 3, y + 92, column, tr("kb.auto") + " " + on(c.autoKeyboard), () -> {
                    c.autoKeyboard = !c.autoKeyboard;
                    rebuildWidgets();
                });
                for (Setting s : Setting.values()) {
                    int i = s.ordinal();
                    addRenderableWidget(new Slider(left + (column + 6) * (i % 2), y + (i / 2) * 23, column, c, s));
                }
            }
            case 5 -> wheel(c, mid, y);
            default -> bindings(c);
        }
        if (tab == 0) {
            button(left, bottom, (span - 86)/2, tr("hints") + " " + on(c.hints), () -> {
                c.hints = !c.hints; rebuildWidgets();
            });
            button(mid + 43, bottom, (span - 86)/2, tr("snap") + " " + on(c.snap), () -> {
                c.snap = !c.snap; rebuildWidgets();
            });
            button(mid - 39, bottom, 78, tr("done"), this::onClose);
        } else button(mid - 53, bottom, 106, wheelSlot < 0 ? tr("done") : tr("cancel"), this::onClose);
    }

    private void wheel(PadConfig c, int mid, int y) {
        if (wheelSlot < 0) {
            for (int i = 0; i < 8; i++) {
                int slot = i;
                button(left + (i % 2) * (column + 6), y + 21 + 24 * (i / 2), column,
                    DIR[i] + "   " + PadOverlay.compact(c.wheel[i]), () -> {
                        wheelSlot = slot; page = 0; rebuildWidgets();
                    });
            }
            return;
        }
        var options = new ArrayList<>(List.of("key.inventory", "key.togglePerspective", "key.swapOffhand",
            "key.advancements", "ggpad.open", "key.screenshot", "key.chat", "key.pickItem", "key.toggleGui",
            "key.quickActions", "key.smoothCamera", "key.command", "key.otherPlayers", "ggpad.prev", "ggpad.next"));
        for (KeyMapping k : minecraft.options.keyHotbarSlots) options.add(k.getName());
        for (KeyMapping k : minecraft.options.keyMappings) {
            String id = k.getName();
            if (k.getCategory() != KeyMapping.Category.DEBUG && !id.startsWith("key.") && !options.contains(id))
                options.add(id);
        }
        pages = (options.size() + 9) / 10;
        for (int i = 0; i < 10 && page * 10 + i < options.size(); i++) {
            String id = options.get(page * 10 + i);
            button(left + (i % 2) * (column + 6), y + 19 + 22 * (i / 2), column, actionName(id), () -> {
                c.wheel[wheelSlot] = id;
                wheelSlot = -1;
                rebuildWidgets();
            });
        }
        button(left, bottom, 38, "<", () -> changePage(-1)).active = page > 0;
        button(left + span - 38, bottom, 38, ">", () -> changePage(1)).active = page < pages - 1;
    }

    private void bindings(PadConfig c) {
        var list = new LinkedHashSet<>(tab == 3 ? GAME : MENU);
        if (tab == 3) {
            for (KeyMapping m : minecraft.options.keyMappings) {
                if (m.getCategory() != KeyMapping.Category.DEBUG) list.add(m.getName());
            }
        }
        actions = List.copyOf(list);
        rows = Math.max(1, (bottom - top - 67) / 22);
        pages = (actions.size() + rows - 1) / rows;
        page = Math.min(page, pages - 1);
        int right = left + span;
        int w = span / 4;
        for (int i = 0; i < rows && page * rows + i < actions.size(); i++) {
            String id = actions.get(page * rows + i);
            for (int n = 0; n < 2; n++) {
                String full = n == 0 ? id : "+" + id;
                Key k = c.bindings.get(full);
                var b = button(right - (2 - n) * w, top + 61 + i * 22, w - 2,
                    k == null ? "—" : owner.pad.label(k), () -> listen(full));
                b.setTooltip(Tooltip.create(Component.literal(actionName(id) + "\n" + tr("swap"))));
            }
        }
        button(left, bottom, 38, "<", () -> changePage(-1)).active = page > 0;
        button(right - 38, bottom, 38, ">", () -> changePage(1)).active = page < pages - 1;
    }

    private void changePage(int delta) {
        page = Math.clamp(page + delta, 0, pages - 1);
        rebuildWidgets();
    }

    @Override public boolean mouseScrolled(double x, double y, double dx, double dy) {
        if ((tab == 3 || tab == 4 || wheelSlot >= 0) && waiting == null && dy != 0) {
            changePage(dy > 0 ? -1 : 1);
            return true;
        }
        return super.mouseScrolled(x, y, dx, dy);
    }

    private void listen(String id) {
        waiting = id;
        armed = false;
        cancelSince = 0;
        rebuildWidgets();
    }

    boolean previewWheel() { return tab == 5 && wheelSlot < 0; }
    boolean capturing() { return waiting != null; }
    boolean menuBinding() { return tab == 4; }
    void capture(long mask) {
        if (mask == 0) { armed = true; cancelSince = 0; }
        if (armed && mask == owner.config.modifier.bit()) {
            if (cancelSince == 0) cancelSince = System.nanoTime();
            if (System.nanoTime() - cancelSince > 600_000_000L) cancel();
            return;
        }
        if (!armed || mask == 0) return;
        if (!waiting.equals("modifier")) mask &= ~owner.config.modifier.bit();
        if (mask != 0) bind(Key.ALL[Long.numberOfTrailingZeros(mask)]);
    }

    private void bind(Key key) {
        owner.config.assign(waiting, key);
        cancel();
    }
    private void cancel() {
        waiting = null;
        reset = false;
        rebuildWidgets();
    }

    @Override public boolean keyPressed(KeyEvent event) {
        if (event.key() == KEY_DELETE && waiting != null && !waiting.equals("modifier")) {
            bind(null);
            return true;
        }
        return super.keyPressed(event);
    }

    @Override public void onClose() {
        if (waiting != null || reset) { cancel(); return; }
        if (wheelSlot >= 0) { wheelSlot = -1; rebuildWidgets(); return; }
        if (!owner.save() && !failed) { failed = true; return; }
        if (parent == null) super.onClose();
        else minecraft.setScreen(parent);
    }

    @Override protected void renderBlurredBackground(GuiGraphics graphics) {}
    @Override public void render(GuiGraphics g, int mx, int my, float tick) {
        var c = owner.config;
        if (previewWheel()) {
            int index = PadConfig.sector(owner.pad.sticks[2], owner.pad.sticks[3]);
            if (index >= 0) {
                owner.overlay.drawWheel(g, index);
                return;
            }
        }
        int mid = width / 2, right = left + span;
        g.fill(left - 6, top - 3, right + 6, bottom + 24, 0xe5131c2a);
        g.drawString(font, "GGPad", left, top + 5, MINT);
        String status = owner.pad.name == null ? tr("none") : owner.pad.name;
        g.drawString(font, fit(status, span - 60), left + 52, top + 5, MUTED);
        if (waiting != null || reset) {
            g.drawCenteredString(font, fit(reset ? tr("confirm") : actionName(waiting), span), mid, height / 2 - 26, WHITE);
            if (!reset) {
                g.drawCenteredString(font, fit(tr(armed ? "press" : "release"), span), mid, height / 2 - 6, MINT);
                g.drawCenteredString(font, fit(tr("escape") + "  /  " + tr("cancelHold"), span), mid, height / 2 + 6, MUTED);
            }
        } else {
            int x = left + span * tab / TABS.length;
            g.fill(x, top + 40, left + span * (tab + 1) / TABS.length - 1, top + 42, MINT);
            if (tab == 0) {
                int cy = top + 128;
                stick(g, left + 31, cy, 0);
                stick(g, right - 31, cy, 2);
                for (int i = 0; i < 2; i++) {
                    int bx = mid - 61, by = cy - 14 + i * 19;
                    g.drawString(font, i == 0 ? "LT" : "RT", bx, by, WHITE);
                    g.fill(bx + 19, by + 1, bx + 122, by + 8, 0xff34465d);
                    g.fill(bx + 19, by + 1, bx + 19 + (int)(103 * owner.pad.raw[4+i]), by + 8, MINT);
                    int mark = bx + 19 + c.get(Setting.TRIGGER) * 103 / 100;
                    g.fill(mark, by, mark + 1, by + 9, WHITE);
                }
                var keys = new StringJoiner("   ");
                for (Key k : Key.ALL) if ((owner.pad.pressed & k.bit()) != 0) keys.add(owner.pad.label(k));
                g.drawCenteredString(font, fit(keys.length() == 0 ? tr("test") : keys.toString(), span), mid, cy + 29, MINT);
            } else if (tab == 1) {
                g.drawCenteredString(font, fit(tr("hint1"), span), mid, top + 132, WHITE);
                g.drawCenteredString(font, fit(tr("hint2"), span), mid, top + 147, MUTED);
            } else if (tab == 2) {
                g.drawCenteredString(font, fit(tr("curve"), span), mid, top + 170, MUTED);
            } else if (tab == 5) {
                String label;
                if (wheelSlot >= 0) label = DIR[wheelSlot] + "   " + tr("choose") + "   " + (page + 1) + "/" + pages;
                else {
                    Key direct = c.bindings.get("ggpad.wheel");
                    Key combo = c.bindings.get("+ggpad.wheel");
                    label = direct != null ? owner.pad.label(direct) : combo != null
                        ? owner.pad.label(c.modifier) + " + " + owner.pad.label(combo) : tr("unbound");
                    label += "   /   " + tr("stick");
                }
                g.drawCenteredString(font, fit(label, span), mid, top + 54, MINT);
            } else {
                int w = span / 4;
                g.drawString(font, tr("action") + "   " + (page + 1) + "/" + pages, left + 3, top + 48, MUTED);
                g.drawCenteredString(font, tr("normal"), right - w - w / 2, top + 48, MUTED);
                g.drawCenteredString(font, owner.pad.label(c.modifier) + " +", right - w / 2, top + 48, MINT);
                for (int i = 0; i < rows && page * rows + i < actions.size(); i++) {
                    int y = top + 61 + 22 * i;
                    if ((i & 1) == 0) g.fill(left, y, right, y + 20, 0x14ffffff);
                    g.drawString(font, fit(actionName(actions.get(page * rows + i)), span - 2*w - 7), left + 3, y + 6, WHITE);
                }
            }
        }
        if (failed) g.drawCenteredString(font, tr("failed"), mid, bottom - 11, 0xffff8080);
        super.render(g, mx, my, tick);
    }

    private void stick(GuiGraphics g, int x, int y, int i) {
        g.renderOutline(x - 20, y - 20, 41, 41, 0xff52647a);
        g.fill(x - 19, y, x + 20, y + 1, 0xff36475a);
        g.fill(x, y - 19, x + 1, y + 20, 0xff36475a);
        int px = x + Math.round(owner.pad.raw[i] * 18), py = y + Math.round(owner.pad.raw[i + 1] * 18);
        g.fill(px - 2, py - 2, px + 3, py + 3, MINT);
    }

    private static final class Slider extends AbstractSliderButton {
        final PadConfig c;
        final Setting s;
        Slider(int x, int y, int width, PadConfig c, Setting s) {
            super(x, y, width, 20, Component.empty(), (c.get(s) - s.min) / (double)(s.max - s.min));
            this.c = c;
            this.s = s;
            updateMessage();
        }
        @Override protected void applyValue() { c.settings.put(s, s.min + (int)Math.round(value * (s.max - s.min))); }
        @Override protected void updateMessage() {
            String suffix = switch (s) {
                case SPEED_X, SPEED_Y -> "°/s";
                case CURSOR_SPEED, SCROLL_SPEED -> "/s";
                default -> "%";
            };
            setMessage(Component.literal(tr(s.name()) + "  " + c.get(s) + suffix));
        }
    }
}
