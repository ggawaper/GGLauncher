package dev.ggpad;

import net.minecraftforge.api.distmarker.Dist;
import net.minecraftforge.fml.common.Mod;
import net.minecraftforge.fml.javafmlmod.FMLJavaModLoadingContext;
import net.minecraftforge.fml.loading.FMLEnvironment;

@Mod("ggpad")
public final class GGPad {
    public GGPad(FMLJavaModLoadingContext context) {
        if (FMLEnvironment.dist == Dist.CLIENT) new Controller(context);
    }
}
