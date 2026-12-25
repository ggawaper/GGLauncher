package dev.ggpad;

import com.mojang.blaze3d.platform.InputConstants;
import com.mojang.logging.LogUtils;
import java.io.IOException;
import java.nio.file.Path;
import java.util.*;
import net.minecraft.client.*;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.input.KeyEvent;
import net.minecraft.client.input.MouseButtonInfo;
import net.minecraft.world.entity.player.Input;
import net.minecraft.world.phys.Vec2;
import net.minecraftforge.client.ConfigScreenHandler.ConfigScreenFactory;
import net.minecraftforge.client.event.MovementInputUpdateEvent;
import net.minecraftforge.client.event.RegisterKeyMappingsEvent;
import net.minecraftforge.event.GameShuttingDownEvent;
import net.minecraftforge.event.TickEvent;
import net.minecraftforge.fml.javafmlmod.FMLJavaModLoadingContext;
import net.minecraftforge.fml.loading.FMLPaths;
import org.lwjgl.glfw.GLFW;
import static com.mojang.blaze3d.platform.InputConstants.*;
import static dev.ggpad.PadConfig.*;
import static dev.ggpad.PadConfig.Setting.*;

final class Controller {
    private final Path file = FMLPaths.CONFIGDIR.get().resolve("ggpad.properties");
    final Gamepad pad = new Gamepad();
    final PadKeyboard keyboard = new PadKeyboard(pad);
    private long lastButton;
    PadConfig config = new PadConfig();
    final PadOverlay overlay = new PadOverlay(this);
    private final Navigation navigation = new Navigation();
    private long nextStep;
    private String repeat;
    private final Buttons buttons = new Buttons();
    private final Set<String> active = new HashSet<>();
    private final KeyMapping shortcut = new KeyMapping("ggpad.open", KEY_F8, KeyMapping.Category.MISC);
    private Screen screen;
    private boolean ready;
    private int generation;
    private long lastFrame;
    private double scroll, cursorX, cursorY;
    private float moveX, moveY;

    Controller(FMLJavaModLoadingContext context) {
        try { config = PadConfig.load(file); }
        catch (IOException | IllegalArgumentException e) { LogUtils.getLogger().warn("Cannot read GGPad config", e); }
        context.registerExtensionPoint(ConfigScreenFactory.class, () -> new ConfigScreenFactory(parent -> new PadScreen(this, parent)));
        RegisterKeyMappingsEvent.BUS.addListener(event -> event.register(shortcut));
        TickEvent.ClientTickEvent.Pre.BUS.addListener(ignored -> {
            var mc = Minecraft.getInstance();
            if (shortcut.consumeClick() && mc.screen == null && mc.getOverlay() == null && mc.player != null)
                open(mc);
        });
        TickEvent.RenderTickEvent.Pre.BUS.addListener(ignored -> frame(Minecraft.getInstance(), System.nanoTime()));
        MovementInputUpdateEvent.BUS.addListener(this::movement);
        GameShuttingDownEvent.BUS.addListener(ignored -> pad.stop());
        LogUtils.getLogger().info("GGPad controller support registered");
    }

    boolean save() {
        try {
            config.save(file);
            return true;
        } catch (IOException e) {
            LogUtils.getLogger().error("Cannot write GGPad config", e);
            return false;
        }
    }

    private void open(Minecraft mc) {
        var settings = new PadScreen(this, null);
        if (mc.screen == null) mc.setScreen(settings);
        else if (!(mc.screen instanceof PadScreen)) mc.pushGuiLayer(settings);
    }

    private void frame(Minecraft mc, long now) {
        double dt = Math.clamp((now - lastFrame) * 1e-9, 0, .05);
        lastFrame = now;
        moveX = moveY = 0;
        Screen current = mc.screen;
        boolean menu = current != null;
        boolean connected = pad.poll(config, now);
        boolean usable = connected && config.enabled && mc.isWindowActive() && mc.getOverlay() == null
            && (menu || mc.player != null && mc.mouseHandler.isMouseGrabbed());
        long mask = pad.buttons(config, menu);
        if (usable && (generation != pad.generation || mask != 0 || pad.sticks[0] != 0
                || pad.sticks[1] != 0 || pad.sticks[2] != 0 || pad.sticks[3] != 0))
            overlay.lastInput = now;
        if (usable && mask != 0) lastButton = now;
        if (!usable || !ready || current != screen || generation != pad.generation) {
            boolean typing = usable && ready && current != screen && config.autoKeyboard
                && now - lastButton < 1_500_000_000L && PadKeyboard.editor(current) != null;
            keyboard.close();
            releaseAll(mc);
            if (typing) keyboard.open(current, mask);
            ready = usable;
            generation = pad.generation;
            screen = current;
            buttons.reset(mask);
            scroll = cursorX = cursorY = 0;
            return;
        }

        if (keyboard.active()) {
            releaseAll(mc);
            buttons.reset(mask);
            float rx = pad.sticks[2], ry = pad.sticks[3];
            if (mask != 0 || rx != 0 || ry != 0) mc.getFramerateLimitTracker().onInputReceived();
            if ((mask & PadConfig.Key.RS.bit()) == 0) keyboard.position.move(rx, ry, dt);
            keyboard.update(current, mask, pad.sticks[0], pad.sticks[1], now);
            return;
        }
        if (current instanceof PadScreen settings && settings.capturing()) {
            releaseAll(mc);
            buttons.reset(mask);
            settings.capture(pad.buttons(config, settings.menuBinding()));
            return;
        }
        Collection<String> down = buttons.update(config, menu, mask);
        boolean wantWheel = !menu && (down.contains("ggpad.wheel") || down.contains("+ggpad.wheel"));
        if (wantWheel) {
            if (!overlay.wheel) {
                releaseAll(mc);
                overlay.wheel = true;
            }
            overlay.sector = PadConfig.sector(pad.sticks[2], pad.sticks[3]);
            mc.getFramerateLimitTracker().onInputReceived();
            return;
        }
        if (overlay.wheel) {
            overlay.wheel = false;
            buttons.reset(mask);
            if (overlay.sector >= 0) {
                String selected = config.wheel[overlay.sector];
                dispatch(mc, selected, true);
                dispatch(mc, selected, false);
            }
            return;
        }
        active.removeIf(id -> {
            if (down.contains(id)) return false;
            dispatch(mc, id, false);
            if (config.autoKeyboard && id.equals("menu.left") && current == mc.screen)
                keyboard.open(current, mask);
            return true;
        });
        if (keyboard.active() || current != mc.screen) return;
        for (String id : down) {
            if (active.add(id)) {
                mc.getFramerateLimitTracker().onInputReceived();
                dispatch(mc, id, true);
                if (keyboard.active() || mc.screen != current) return;
            }
        }
        if (menu && repeat != null && now >= nextStep) {
            nextStep = now + 125_000_000L;
            if (!config.snap || !navigation.step(mc, screen, repeat)) {
                int code = direction(repeat);
                screen.keyPressed(new KeyEvent(code, 0, 0));
            }
        }
        for (int i = 0; i < 2; i++) {
            if (i == 1 && current instanceof PadScreen settings && settings.previewWheel()) continue;
            float x = pad.sticks[i * 2], y = pad.sticks[i * 2 + 1];
            if (x == 0 && y == 0) continue;
            mc.getFramerateLimitTracker().onInputReceived();
            switch (config.sticks[i + (menu ? 2 : 0)]) {
                case MOVE -> {
                    moveX -= x * config.get(MOVE_SPEED) / 100f;
                    moveY -= y * config.get(MOVE_SPEED) / 100f;
                }
                case LOOK -> {
                    double speed = dt / .15 * Math.pow(Math.hypot(x, y), config.get(CURVE) / 100.0 - 1);
                    mc.player.turn(x * speed * config.get(SPEED_X) * (config.invertX ? -1 : 1),
                        y * speed * config.get(SPEED_Y) * (config.invertY ? -1 : 1));
                }
                case CURSOR -> cursor(mc, x, y, dt);
                case SCROLL -> {
                    scroll -= y * dt * config.get(SCROLL_SPEED);
                    int steps = (int)scroll;
                    if (steps != 0) {
                        mc.mouseHandler.onScroll(mc.getWindow().handle(), 0, steps);
                        scroll -= steps;
                    }
                }
                default -> {}
            }
        }
    }

    private void cursor(Minecraft mc, float x, float y, double dt) {
        var w = mc.getWindow();
        double speed = config.get(CURSOR_SPEED) * dt * (.25 + .75 * Math.hypot(x, y));
        cursorX += x * speed * w.getScreenWidth() / w.getGuiScaledWidth();
        cursorY += y * speed * w.getScreenHeight() / w.getGuiScaledHeight();
        int dx = (int)cursorX, dy = (int)cursorY;
        cursorX -= dx;
        cursorY -= dy;
        if (dx == 0 && dy == 0) return;
        double mx = mc.mouseHandler.getScaledXPos(w) * w.getScreenWidth() / w.getGuiScaledWidth();
        double my = mc.mouseHandler.getScaledYPos(w) * w.getScreenHeight() / w.getGuiScaledHeight();
        float px = (float)Math.clamp(mx + dx, 0, w.getScreenWidth() - 1);
        float py = (float)Math.clamp(my + dy, 0, w.getScreenHeight() - 1);
        GLFW.glfwSetCursorPos(w.handle(), px, py);
    }

    private void movement(MovementInputUpdateEvent event) {
        var mc = Minecraft.getInstance();
        if ((moveX == 0 && moveY == 0) || mc.screen != null || !mc.isWindowActive()
                || mc.player != event.getEntity()) return;
        var input = event.getInput();
        var k = input.keyPresses;
        float x = input.moveVector.x + moveX, y = input.moveVector.y + moveY;
        float length = (float)Math.max(1, Math.hypot(x, y));
        input.moveVector = new Vec2(x / length, y / length);
        input.keyPresses = new Input(y > .01, y < -.01, x > .01, x < -.01, k.jump(), k.shift(), k.sprint());
    }

    private void releaseAll(Minecraft mc) {
        for (String id : active) dispatch(mc, id, false);
        active.clear();
        repeat = null;
        overlay.wheel = false;
        overlay.sector = -1;
    }

    private void dispatch(Minecraft mc, String id, boolean press) {
        String action = id.startsWith("+") ? id.substring(1) : id;
        if (action.startsWith("menu.")) {
            if (screen == mc.screen) menuInput(mc, action, press);
            return;
        }
        switch (action) {
            case "ggpad.prev", "ggpad.next" -> {
                if (press) mc.mouseHandler.onScroll(mc.getWindow().handle(), 0, action.equals("ggpad.prev") ? 1 : -1);
            }
            case "ggpad.open" -> { if (press) open(mc); }
            case "ggpad.pause" -> { if (press) mc.pauseGame(false); }
            default -> {
                KeyMapping mapping = KeyMapping.get(action);
                if (mapping == null) return;
                if (mapping == mc.options.keyScreenshot || mapping == mc.options.keyFullscreen) {
                    if (press && !mapping.isUnbound()) mc.keyboardHandler.keyPress(mc.getWindow().handle(), PRESS, new KeyEvent(mapping.getKey().getValue(), 0, 0));
                    return;
                }
                if (press) {
                    mapping.setDown(true);
                    mapping.clickCount++;
                } else if (!physicallyHeld(mapping.getKey())) {
                    mapping.setDown(false);
                }
            }
        }
    }

    private boolean physicallyHeld(InputConstants.Key key) {
        int value = key.getValue();
        if (key.getType() == InputConstants.Type.MOUSE)
            return GLFW.glfwGetMouseButton(Minecraft.getInstance().getWindow().handle(),value) == GLFW.GLFW_PRESS;
        return value >= 32 && value <= GLFW.GLFW_KEY_LAST && InputConstants.isKeyDown(Minecraft.getInstance().getWindow(), value);
    }

    private int direction(String action) {
        return switch (action) {
            case "menu.navUp" -> KEY_UP;
            case "menu.navDown" -> KEY_DOWN;
            case "menu.navLeft" -> KEY_LEFT;
            case "menu.navRight" -> KEY_RIGHT;
            default -> 0;
        };
    }

    private void menuInput(Minecraft mc, String action, boolean press) {
        long window = mc.getWindow().handle();
        int mouse = switch (action) {
            case "menu.left", "menu.quick" -> MOUSE_BUTTON_LEFT;
            case "menu.right" -> MOUSE_BUTTON_RIGHT;
            case "menu.middle" -> MOUSE_BUTTON_MIDDLE;
            default -> -1;
        };
        if (mouse >= 0) {
            int mods = action.equals("menu.quick") ? MOD_SHIFT : 0;
            mc.mouseHandler.onButton(window, new MouseButtonInfo(mouse, mods), press ? PRESS : RELEASE);
            return;
        }
        if (action.equals("menu.keyboard")) {
            if (press) keyboard.open(screen, pad.buttons(config, true));
            return;
        }
        if (action.equals("menu.settings")) {
            if (press) open(mc);
            return;
        }
        if (action.equals("menu.up") || action.equals("menu.down")) {
            if (press) mc.mouseHandler.onScroll(window, 0, action.equals("menu.up") ? 1 : -1);
            return;
        }
        if (direction(action) != 0) {
            if (press) {
                repeat = action;
                nextStep = System.nanoTime() + 350_000_000L;
                if (config.snap && navigation.step(mc, screen, action)) return;
            } else if (action.equals(repeat)) repeat = null;
        }
        int key = switch (action) {
            case "menu.back" -> KEY_ESCAPE;
            case "menu.enter" -> KEY_RETURN;
            case "menu.tab" -> KEY_TAB;
            default -> direction(action);
        };
        if (key != 0) {
            var event = new KeyEvent(key, 0, 0);
            if (press) screen.keyPressed(event);
            else screen.keyReleased(event);
        }
    }
}
