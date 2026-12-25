package dev.ggpad;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.client.gui.components.inventory.SlotGroup;
import net.minecraft.client.gui.components.inventory.SlotWidget;
import net.minecraft.client.gui.screens.Screen;
import org.lwjgl.sdl.SDLMouse;

final class Navigation {
    private AbstractWidget best;
    private double score, x, y;
    private int dx, dy;

    boolean step(Minecraft mc, Screen screen, String action) {
        var w = mc.getWindow();
        x = mc.mouseHandler.getScaledXPos(w);
        y = mc.mouseHandler.getScaledYPos(w);
        dx = action.endsWith("Left") ? -1 : action.endsWith("Right") ? 1 : 0;
        dy = action.endsWith("Up") ? -1 : action.endsWith("Down") ? 1 : 0;
        score = Double.POSITIVE_INFINITY;
        best = null;
        for (var child : screen.children()) {
            if (child instanceof SlotGroup group) {
                for (SlotWidget slot : group.children()) if (slot.slot().isActive()) consider(slot, screen);
            } else if (child instanceof AbstractWidget widget) consider(widget, screen);
        }
        if (best == null) return false;
        double px = (best.getX() + best.getWidth() * .5) * w.getScreenWidth() / screen.width;
        double py = (best.getY() + best.getHeight() * .5) * w.getScreenHeight() / screen.height;
        SDLMouse.SDL_WarpMouseInWindow(w.handle(), (float)px, (float)py);
        mc.mouseHandler.onMove(w.handle(), px, py, 0, 0);
        best = null;
        return true;
    }

    private void consider(AbstractWidget widget, Screen screen) {
        if (!widget.isVisible() || !widget.isActive() || widget.isMouseOver(x, y)) return;
        double cx = widget.getX() + widget.getWidth() * .5;
        double cy = widget.getY() + widget.getHeight() * .5;
        if (cx < 0 || cy < 0 || cx >= screen.width || cy >= screen.height) return;
        double forward = (cx - x) * dx + (cy - y) * dy;
        double side = Math.abs((cx - x) * dy - (cy - y) * dx);
        if (forward < 2) return;
        double cost = forward + 3 * side + side * side / forward;
        if (cost < score) {
            score = cost;
            best = widget;
        }
    }
}
