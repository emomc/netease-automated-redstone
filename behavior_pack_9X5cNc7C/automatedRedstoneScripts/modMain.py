# -*- coding: utf-8 -*-

from mod.common.mod import Mod
import mod.server.extraServerApi as serverApi


@Mod.Binding(name="AutomatedRedstone", version="1.0.41")
class AutomatedRedstoneMod(object):

    @Mod.InitServer()
    def server_init(self):
        serverApi.RegisterSystem(
            "AutomatedRedstone",
            "AutomatedRedstoneServer",
            "automatedRedstoneScripts.server.AutomatedRedstoneServerSystem"
        )

    @Mod.DestroyServer()
    def server_destroy(self):
        pass
