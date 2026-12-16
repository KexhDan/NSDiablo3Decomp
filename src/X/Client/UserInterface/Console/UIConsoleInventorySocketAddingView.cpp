// 2.7.7 only; the original file name is unknown. Its constructor calls the base view's instead of inlining it,
// so the original kept this view apart from UIConsoleInventoryAddSocketsView.cpp.
#include "../../../../BlizzardCore/Include/Blizzard/Types.h"
#include "UIConsoleInventoryAddSocketsView.h"
#include "../UIID.h"
#include "../UIStoryboard.h"
#include "../../../Common/ActorCommonData.h"

UIStoryboard & UI_GetStoryboardFromID(const UIID & id);

namespace UIInventory {
namespace Console {

UISocketAddingView::UISocketAddingView(const UIID & idRoot) : UIInventoryAddSocketsView(idRoot)
{
}

void UISocketAddingView::Reset()
{
    UIInventoryAddSocketsView::Reset();

    const UIID idStoryboard = UIIDCreateFromParent(GetRootUIID(), ".AddSocket1");
    UIStoryboard & tStoryboard = UI_GetStoryboardFromID(idStoryboard);
    tStoryboard.Stop();
    tStoryboard.Reset();
}

void UISocketAddingView::StartAddingSockets()
{
    UIInventoryAddSocketsView::StartAddingSockets();

    const UIID idStoryboard = UIIDCreateFromParent(GetRootUIID(), ".AddSocket1");
    UIStoryboard & tStoryboard = UI_GetStoryboardFromID(idStoryboard);
    tStoryboard.Stop();
    tStoryboard.Play(FALSE, 0.0f);
}

BOOL UISocketAddingView::IsAddingSocketsComplete()
{
    const UIID idStoryboard = UIIDCreateFromParent(GetRootUIID(), ".AddSocket1");
    UIStoryboard & tStoryboard = UI_GetStoryboardFromID(idStoryboard);
    const BOOL bAnimIsFinished = tStoryboard.IsPlaying();
    ActorCommonData * ptACDRecipient = ACDTryToGet(GetAddSocketsRecipient());
    return bAnimIsFinished && ptACDRecipient == NULL;
}

}  // namespace Console
}  // namespace UIInventory
