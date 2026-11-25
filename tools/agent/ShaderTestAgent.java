import net.minecraft.client.Minecraft;
import net.minecraft.client.Screenshot;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.world.Difficulty;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.LevelSettings;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.levelgen.WorldOptions;
import net.minecraft.world.level.levelgen.presets.WorldPresets;

import java.io.IOException;
import java.lang.instrument.Instrumentation;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.concurrent.CompletableFuture;

/**
 * Java agent that drives the game from a script, for tests: no mod, nothing installed in the game.
 *
 * Script (one action per line, # for comments):
 *   world <name> [seed]   create a fresh creative world (replacing any previous one) and join it: a flat test
 *                         world, or a normal world with this seed
 *   wait <seconds>
 *   command <command>     run a command as the player, without the leading slash
 *   hud off|on            hide or show the HUD (like F1)
 *   inventory             open the player's inventory screen (closed by the next world action or quit)
 *   packs                 open the resource pack screen (to see the packs' icons)
 *   key forward on|off    hold or release the walk-forward key (also jump, sprint, sneak, left, right, back,
 *                         playerlist: the tab list, shown in singleplayer if an objective is in the list slot)
 *   tabheader <file>      set the tab list's header to the text component in this JSON file
 *   camera first|third    first-person view, or third person from behind (like F5)
 *   position              log the player's position, its block and the camera's position
 *   datapack <folder>     copy a datapack folder into the world's datapacks/ and run /reload, which enables it
 *   screenshot <name>     save screenshots/<name>.png from the game's own framebuffer
 *   quit
 */
public class ShaderTestAgent {
    public static void premain(String args, Instrumentation inst) {
        Thread t = new Thread(() -> run(Path.of(args)), "shader-test-agent");
        t.setDaemon(true);
        t.start();
    }

    static void run(Path script) {
        try {
            List<String> lines = Files.readAllLines(script);
            Minecraft mc = awaitGame();
            for (String raw : lines) {
                String line = raw.strip();
                if (line.isEmpty() || line.startsWith("#")) {
                    continue;
                }
                String[] parts = line.split("\\s+", 2);
                String arg = parts.length > 1 ? parts[1] : "";
                log("> " + line);
                switch (parts[0]) {
                    case "world" -> openWorld(mc, arg);
                    case "wait" -> Thread.sleep((long) (Double.parseDouble(arg) * 1000));
                    case "command" -> onGameThread(mc, () -> mc.getConnection().sendCommand(arg));
                    case "hud" -> onGameThread(mc, () -> {
                        if (mc.gui.hud.isHidden() != arg.equals("off")) {
                            mc.gui.hud.toggle();
                        }
                    });
                    case "screenshot" -> onGameThread(mc, () -> Screenshot.grab(mc.gameDirectory, arg + ".png", mc.gameRenderer.mainRenderTarget(), 1,
                        message -> log("screenshot " + arg + ": " + message.getString())));
                    case "inventory" -> onGameThread(mc, () -> mc.gui.setScreen(
                        new net.minecraft.client.gui.screens.inventory.InventoryScreen(mc.player)));
                    case "packs" -> onGameThread(mc, () -> mc.gui.setScreen(   // the resource pack screen, to see packs' icons
                        new net.minecraft.client.gui.screens.packs.PackSelectionScreen(mc.getResourcePackRepository(), repository -> {},
                            mc.getResourcePackDirectory(), net.minecraft.network.chat.Component.translatable("resourcePack.title"))));
                    case "key" -> {
                        String[] k = arg.split("\\s+");
                        var mapping = switch (k[0]) {
                            case "forward" -> mc.options.keyUp;
                            case "back" -> mc.options.keyDown;
                            case "left" -> mc.options.keyLeft;
                            case "right" -> mc.options.keyRight;
                            case "jump" -> mc.options.keyJump;
                            case "sprint" -> mc.options.keySprint;
                            case "sneak" -> mc.options.keyShift;
                            case "playerlist" -> mc.options.keyPlayerList;
                            default -> throw new IllegalArgumentException("unknown key: " + k[0]);
                        };
                        onGameThread(mc, () -> mapping.setDown(k[1].equals("on")));
                    }
                    case "camera" -> onGameThread(mc, () -> mc.options.setCameraType(arg.equals("third")
                        ? net.minecraft.client.CameraType.THIRD_PERSON_BACK : net.minecraft.client.CameraType.FIRST_PERSON));
                    case "position" -> onGameThread(mc, () -> log("player " + mc.player.position() + " block " + mc.player.blockPosition()
                        + " camera " + mc.gameRenderer.mainCamera().position() + " yaw " + mc.gameRenderer.mainCamera().yRot() + " pitch " + mc.gameRenderer.mainCamera().xRot()));
                    case "tabheader" -> {
                        var json = com.google.gson.JsonParser.parseString(Files.readString(Path.of(arg)));
                        var header = net.minecraft.network.chat.ComponentSerialization.CODEC
                            .parse(com.mojang.serialization.JsonOps.INSTANCE, json).getOrThrow();
                        onGameThread(mc, () -> mc.gui.hud.getTabList().setHeader(header));
                    }
                    case "datapack" -> {
                        Path source = Path.of(arg);
                        Path target = mc.getSingleplayerServer().getWorldPath(net.minecraft.world.level.storage.LevelResource.DATAPACK_DIR)
                            .resolve(source.getFileName());
                        try (var files = Files.walk(source)) {
                            for (Path from : files.toList()) {
                                Path to = target.resolve(source.relativize(from).toString());
                                if (Files.isDirectory(from)) {
                                    Files.createDirectories(to);
                                } else {
                                    Files.copy(from, to, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                                }
                            }
                        }
                        onGameThread(mc, () -> mc.getConnection().sendCommand("reload"));
                    }
                    case "quit" -> onGameThread(mc, mc::stop);
                    default -> log("unknown action: " + parts[0]);
                }
            }
        } catch (Exception e) {
            log("failed: " + e);
            e.printStackTrace();
        }
    }

    static Minecraft awaitGame() throws InterruptedException {
        while (Minecraft.getInstance() == null || !Minecraft.getInstance().isGameLoadFinished()) {
            Thread.sleep(250);
        }
        Thread.sleep(1000);
        return Minecraft.getInstance();
    }

    static void openWorld(Minecraft mc, String arg) throws Exception {
        String[] words = arg.split("\\s+");
        String name = words[0];
        Long seed = words.length > 1 ? Long.valueOf(words[1]) : null;
        // Always a fresh world: reproducible, and reopening a test world stops on an
        // "experimental settings" confirmation screen.
        Path save = mc.gameDirectory.toPath().resolve("saves").resolve(name);
        if (Files.exists(save)) {
            try (var files = Files.walk(save)) {
                for (Path p : files.sorted(java.util.Comparator.reverseOrder()).toList()) {
                    Files.delete(p);
                }
            }
        }
        onGameThread(mc, () -> {
            LevelSettings settings = new LevelSettings(name, GameType.CREATIVE,
                new LevelSettings.DifficultySettings(Difficulty.PEACEFUL, false, false), true, WorldDataConfiguration.DEFAULT);
            if (seed == null) {
                mc.createWorldOpenFlows().createFreshLevel(name, settings, WorldOptions.testWorldWithRandomSeed(),
                    WorldPresets::createTestWorldDimensions, new TitleScreen());
            } else {
                mc.createWorldOpenFlows().createFreshLevel(name, settings, new WorldOptions(seed, false, false),
                    WorldPresets::createNormalWorldDimensions, new TitleScreen());
            }
        });
        while (mc.player == null || mc.level == null || mc.gui.screen() != null) {
            Thread.sleep(250);
        }
        log("in world " + name);
    }

    static void onGameThread(Minecraft mc, Runnable action) throws Exception {
        CompletableFuture<Void> done = new CompletableFuture<>();
        mc.execute(() -> {
            try {
                action.run();
                done.complete(null);
            } catch (Throwable e) {
                done.completeExceptionally(e);
            }
        });
        done.get();
    }

    static void log(String message) {
        System.out.println("[shader-test-agent] " + message);
    }
}
