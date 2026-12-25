package dev.ggpad;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.components.AbstractWidget;
import net.minecraft.client.gui.screens.inventory.AbstractContainerScreen;
import net.minecraft.client.gui.screens.Screen;
import org.lwjgl.glfw.GLFW;

final class Navigation {
    private double bestX, bestY;
    private double score, x, y;
    private int dx, dy;

    boolean step(Minecraft mc, Screen screen, String action) {
        var w = mc.getWindow();
        x = mc.mouseHandler.getScaledXPos(w);
        y = mc.mouseHandler.getScaledYPos(w);
        dx = action.endsWith("Left") ? -1 : action.endsWith("Right") ? 1 : 0;
        dy = action.endsWith("Up") ? -1 : action.endsWith("Down") ? 1 : 0;
        score = Double.POSITIVE_INFINITY;
        if (screen instanceof AbstractContainerScreen<?> inventory) {
            for (var slot : inventory.getMenu().slots) {
                if (slot.isActive()) consider(inventory.getGuiLeft()+slot.x+8, inventory.getGuiTop()+slot.y+8, screen);
            }
        }
        for (var child : screen.children()) {
            if (child instanceof AbstractWidget widget && widget.visible && widget.isActive() && !widget.isMouseOver(x,y))
                consider(widget.getX()+widget.getWidth()*.5, widget.getY()+widget.getHeight()*.5, screen);
        }
        if (!Double.isFinite(score)) return false;
        GLFW.glfwSetCursorPos(w.handle(),bestX*w.getScreenWidth()/screen.width,bestY*w.getScreenHeight()/screen.height);
        return true;
    }

    private void consider(double cx, double cy, Screen screen) {
        if (Math.abs(cx-x)<8 && Math.abs(cy-y)<8) return;
        if (cx < 0 || cy < 0 || cx >= screen.width || cy >= screen.height) return;
        double forward = (cx - x) * dx + (cy - y) * dy;
        double side = Math.abs((cx - x) * dy - (cy - y) * dx);
        if (forward < 2) return;
        double cost = forward + 3 * side + side * side / forward;
        if (cost < score) {
            score = cost;
            bestX = cx; bestY = cy;
        }
    }
}
