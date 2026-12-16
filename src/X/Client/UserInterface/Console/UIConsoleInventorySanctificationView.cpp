// 2.7.7 only; the original file name is unknown. Its constructor calls the base view's instead of inlining it,
// so the original kept this view apart from UIConsoleInventoryAddSocketsView.cpp.
#include "../../../../BlizzardCore/Include/Blizzard/Types.h"
#include "UIConsoleInventoryAddSocketsView.h"
#include "../../../Common/ActorCommonData.h"

namespace UIInventory {
namespace Console {

UISanctificationView::UISanctificationView(const UIID & idRoot) : UIInventoryAddSocketsView(idRoot)
{
}

BOOL UISanctificationView::IsAddingSocketsComplete()
{
    return ACDTryToGet(GetAddSocketsRecipient()) == NULL;
}

}  // namespace Console
}  // namespace UIInventory
