// 2.7.7 only; the original file name is unknown. Its constructor calls the base view's instead of inlining it,
// so the original kept this view apart from UIConsoleInventoryAddSocketsView.cpp.
#include "../../../../BlizzardCore/Include/Blizzard/Types.h"
#include "UIConsoleInventoryAddSocketsView.h"
#include "../../../Common/ActorCommonData.h"

namespace UIInventory {
namespace Console {

UISoulShardRankView::UISoulShardRankView(const UIID & idRoot) : UIInventoryAddSocketsView(idRoot)
{
}

void UISoulShardRankView::StartAddingSockets()
{
    const ActorCommonData & tItem = ACDGet(GetSelectedItem());
    m_nExpectedRank = tItem.AttributesGetInt(FastAttribKey(ATTRIBUTE_JEWEL_RANK)) + 1;
    UIInventoryAddSocketsView::StartAddingSockets();
}

BOOL UISoulShardRankView::IsAddingSocketsComplete()
{
    const ActorCommonData * ptRecipient = ACDTryToGet(GetAddSocketsRecipient());
    return ptRecipient == NULL ||
           ptRecipient->AttributesGetInt(FastAttribKey(ATTRIBUTE_JEWEL_RANK)) == m_nExpectedRank;
}

}  // namespace Console
}  // namespace UIInventory
