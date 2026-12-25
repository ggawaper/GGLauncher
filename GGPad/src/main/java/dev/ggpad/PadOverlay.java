package dev.ggpad;

import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.client.gui.screens.inventory.AbstractContainerScreen;
import net.minecraft.client.resources.language.I18n;
import net.minecraft.resources.Identifier;
import net.minecraft.world.phys.HitResult;
import net.minecraftforge.client.event.AddGuiOverlayLayersEvent;
import net.minecraftforge.client.event.ScreenEvent;
import static dev.ggpad.PadConfig.*;

final class PadOverlay {
    private static final int MINT = 0xff75f3cd, TEXT = 0xfff5faff, PANEL = 0xe5101c29;
    private final Controller controller;
    long lastInput;
    int sector = -1;
    boolean wheel;

    PadOverlay(Controller controller) {
        this.controller = controller;
        AddGuiOverlayLayersEvent.BUS.addListener(e -> e.getLayeredDraw().add(
            Identifier.fromNamespaceAndPath("ggpad", "controls"), (g, _) -> draw(g, false)));
        ScreenEvent.Render.Post.BUS.addListener(e -> {
            if (e.getScreen() == Minecraft.getInstance().gui.screen() && !(e.getScreen() instanceof PadScreen))
                draw(e.getGuiGraphics(), true);
        });
    }

    private String tr(String name) { return I18n.get("ggpad." + name); }

    private void draw(GuiGraphicsExtractor g, boolean menu) {
        var mc = Minecraft.getInstance();
        var c = controller.config;
        if (!c.enabled || controller.pad.name == null || mc.gui.overlay() != null
                || !mc.isWindowActive() || (mc.gui.screen() != null) != menu) return;
        if (menu && controller.keyboard.active()) { controller.keyboard.draw(g); return; }
        if (wheel && !menu) { drawWheel(g, sector); return; }
        if (!c.hints || System.nanoTime() - lastInput > 8_000_000_000L) return;
        var hints = new LinkedHashMap<String, String>();
        if (menu) {
            boolean inventory = mc.gui.screen() instanceof AbstractContainerScreen<?>;
            if (PadKeyboard.editor(mc.gui.screen()) != null) hints.put("menu.keyboard", tr("menu.keyboard"));
            hints.put("menu.left", tr(inventory ? "pickup" : "select"));
            if (inventory) {
                hints.put("menu.right", tr("split"));
                hints.put("menu.quick", tr("move"));
            }
            hints.put("menu.back", tr(inventory ? "close" : "back"));
            if (!inventory) hints.put("menu.settings", tr("settings"));
        } else {
            var target = mc.hitResult == null ? HitResult.Type.MISS : mc.hitResult.getType();
            if (target != HitResult.Type.MISS)
                hints.put("key.attack", tr(target == HitResult.Type.BLOCK ? "mine" : "attack"));
            hints.put("key.use", tr("use"));
            hints.put("key.inventory", tr("inventory"));
            hints.put("ggpad.wheel", tr("wheel"));
        }
        boolean title = mc.gui.screen() instanceof net.minecraft.client.gui.screens.TitleScreen;
        int x = 5, y = menu && !title ? g.guiHeight() - 16 : 5;
        for (var hint : hints.entrySet()) {
            String id = hint.getKey();
            boolean shifted = !c.bindings.containsKey(id);
            Key key = c.bindings.get(shifted ? "+" + id : id);
            if (key == null) continue;
            String button = (shifted ? controller.pad.label(c.modifier) + "+" : "") + controller.pad.label(key);
            int w = mc.font.width(button) + 8, total = w + mc.font.width(hint.getValue()) + 8;
            if (x + total > g.guiWidth() - 3) break;
            g.fill(x, y, x + total, y + 13, PANEL);
            g.fill(x, y, x + w, y + 13, 0xff215449);
            g.text(mc.font, button, x + 4, y + 3, MINT);
            g.text(mc.font, hint.getValue(), x + w + 4, y + 3, TEXT);
            x += total + 3;
        }
    }

    static String compact(String action) {
        String key = "ggpad.short." + action;
        String shortName = I18n.get(key);
        return shortName.equals(key) ? I18n.get(action) : shortName;
    }

    void drawWheel(GuiGraphicsExtractor g, int sector) {
        var font = Minecraft.getInstance().font;
        int cx = g.guiWidth()/2, cy = g.guiHeight()/2;
        int r = Math.min(90, cy - 30), rx = Math.min(140, cx - 50);
        g.fill(0, 0, g.guiWidth(), g.guiHeight(), 0xa5081019);
        for (int i = 0; i < 8; i++) {
            double angle = i * Math.PI / 4;
            int x = cx + (int)Math.round(rx * Math.sin(angle));
            int y = cy - (int)Math.round(r * Math.cos(angle));
            boolean selected = i == sector;
            int half = Math.min(52, rx / 2 - 3);
            String label = compact(controller.config.wheel[i]);
            if (font.width(label) > half * 2 - 8) label = font.plainSubstrByWidth(label, half * 2 - 16) + "...";
            g.fill(x-half, y-12, x+half, y+12, selected ? 0xff216552 : PANEL);
            g.outline(x-half, y-12, half*2, 24, selected ? MINT : 0xff496175);
            g.centeredText(font, label, x, y-4, selected ? MINT : TEXT);
        }
        int radius = Math.min(42, Math.min(rx / 2 - 6, r / 2));
        for (int j = 0; j < 8; j++) {
            for (int step = -4; step <= 4; step++) {
                double a = (j + step / 10.0) * Math.PI / 4;
                int x = cx + (int)Math.round(radius * Math.sin(a));
                int y = cy - 7 - (int)Math.round(radius * Math.cos(a));
                int size = j == sector ? 3 : 2;
                g.fill(x-size, y-size, x+size, y+size, j == sector ? MINT : 0xff395269);
            }
        }
        double angle = sector * Math.PI / 4;
        int offset = sector < 0 ? 0 : radius - 11;
        int px = cx + (int)Math.round(offset * Math.sin(angle));
        int py = cy - 7 - (int)Math.round(offset * Math.cos(angle));
        g.fill(px-3, py-3, px+3, py+3, MINT);
        String center = sector < 0 ? tr("stick") : compact(controller.config.wheel[sector]);
        g.centeredText(font, font.plainSubstrByWidth(center, rx + 6), cx, cy+radius, MINT);
        g.centeredText(font, tr(sector < 0 ? "releaseWheel" : "cancelWheel"), cx, cy+r+16, TEXT);
    }
}
