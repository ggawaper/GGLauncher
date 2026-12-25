package dev.ggpad;

// Fractional GUI coordinates allow slow movement at high frame rates.
final class KeyboardPosition {
    private double dx, dy;

    void reset() { dx = dy = 0; }

    void move(float x, float y, double dt) {
        double distance = dt * (80 + 220 * Math.hypot(x, y));
        dx += x * distance;
        dy += y * distance;
    }

    int placeX(int anchor, int screenWidth, int width) {
        dx = Math.clamp(dx, 4 - anchor, screenWidth - width - 4 - anchor);
        return (int)Math.round(anchor + dx);
    }

    int placeY(int anchor, int screenHeight, int height) {
        dy = Math.clamp(dy, 3 - anchor, screenHeight - height - 3 - anchor);
        return (int)Math.round(anchor + dy);
    }
}
