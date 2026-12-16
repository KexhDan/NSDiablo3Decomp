// 2.7.7 only; the original file name is unknown. The manager calls this constructor three times with constant
// arguments and inlines none of them, so the original kept it apart from the manager.
#include "UIConsoleInventoryTargetedUse.h"

#include "../../../Common/ActorCommonData.h"
#include "../../../Common/Items.h"

extern UIID UIDLG_INVENTORY_CONSOLE_ADD_SOCKETS;  // X/Client/UserInterface/UIGlobals.cpp
BOOL ItemIsAddSocketsItem(const ActorCommonData & tACDItem);  // X/Common/Items.cpp
extern "C" BOOL sub_71004f8890(const ActorCommonData & tACDItem);  // can take added sockets
extern "C" BOOL sub_7100504970(const ActorCommonData & tACDItem);  // adds ranks to a soul shard
extern "C" BOOL sub_71004f71e0(const ActorCommonData & tACDItem);  // is a soul shard that can take more ranks
extern "C" BOOL sub_71005049f0(const ActorCommonData & tACDItem);  // sanctifies a legendary item
extern "C" BOOL sub_71004f7280(const ActorCommonData & tACDItem);  // can be sanctified

namespace UIInventory {
namespace Console {

TargetedUseDescriptor::TargetedUseDescriptor(Kind eKind)
    : view(nullptr)
    , acceptsSource(nullptr)
    , acceptsTarget(nullptr)
{
    switch (eKind)
    {
    case ADD_SOCKETS:
        view = new UISocketAddingView(UIDLG_INVENTORY_CONSOLE_ADD_SOCKETS);
        acceptsSource = ItemIsAddSocketsItem;
        acceptsTarget = sub_71004f8890;
        button = "ConsoleInventory:AddSocketsButton";
        confirmation = "Inventory:AddSocketsConfirmation";
        error = "Errors:CannotSocket";
        filter = FILTER_CAN_ADD_SOCKETS_WEAPONS;
        break;
    case ADD_SOUL_SHARD_RANKS:
        view = new UISoulShardRankView(UIDLG_INVENTORY_CONSOLE_ADD_SOCKETS);
        acceptsSource = sub_7100504970;
        acceptsTarget = sub_71004f71e0;
        button = "ConsoleInventory:AddSoulShardRanksButton";
        confirmation = "Inventory:AddSoulShardRanksConfirmation";
        error = "Errors:ItemUse_OnlyOnSoulShards";
        filter = FILTER_CAN_ADD_SOUL_SHARD_RANKS;
        break;
    case SANCTIFY_LEGENDARY:
        view = new UISanctificationView(UIDLG_INVENTORY_CONSOLE_ADD_SOCKETS);
        acceptsSource = sub_71005049f0;
        acceptsTarget = sub_71004f7280;
        button = "ConsoleInventory:SanctifyLegendaryItemButton";
        confirmation = "Inventory:SanctifyLegendaryItemConfirmation";
        error = "Errors:ItemUse_OnlyOnSanctifiableItems";
        filter = FILTER_CAN_SANCTIFY;
        break;
    }
}

}  // namespace Console
}  // namespace UIInventory
