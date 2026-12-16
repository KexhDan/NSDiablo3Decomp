#pragma once
// 2.7.7 only; the original file name is unknown. The code sits between UIConsoleInventorySocketView.cpp and
// UIConsoleInventoryAddSocketsView.cpp in the executable.

#include "../../../../Contrib/Contrib/blz/include/blz/mem_shared_ptr.h"
#include "../../../../Contrib/Contrib/blz/include/blz/string.h"
#include "../../../../Contrib/Contrib/blz/include/blz/vector.h"
#include "UIConsoleInventoryAddSocketsView.h"
#include "UIConsoleInventoryFilters.h"

namespace UIInventory {
namespace Console {

// 2.7.7: using one item on another (reconstructed names). Each descriptor has its picker view, the checks for the item
// used and the item it is used on, its texts, and the filter that lists the possible targets.
struct TargetedUseDescriptor {
    typedef BOOL (*Predicate)(const ActorCommonData &);
    UIInventoryAddSocketsView * view;
    Predicate acceptsSource;
    Predicate acceptsTarget;
    blz::string button;
    blz::string confirmation;
    blz::string error;
    UIFilterType filter;

    enum Kind {
        ADD_SOCKETS = 0,
        ADD_SOUL_SHARD_RANKS = 1,
        SANCTIFY_LEGENDARY = 2,
    };
    explicit TargetedUseDescriptor(Kind eKind);
    ~TargetedUseDescriptor() { delete view; }
};
static_assert(sizeof(TargetedUseDescriptor) == 0x98, "TargetedUseDescriptor");

class TargetedUseManager {
    blz::vector<blz::shared_ptr<TargetedUseDescriptor> > views;
    blz::shared_ptr<TargetedUseDescriptor> active;

public:
    TargetedUseManager();
    UIInventoryView * GetActiveView() const;
    const blz::string & GetButtonText() const;
    const blz::string & GetConfirmationText() const;
    const blz::string & GetErrorText() const;
    ACDID GetSource() const;
    ACDID GetSelection() const;
    ACDID GetRecipient() const;
    UIFilterType GetFilter() const;
    BOOL AcceptsTarget(const ActorCommonData & item) const;
    void Reset();
    void ClearSelection();
    void ClearTargeting();
    BOOL HasSource(const ActorCommonData & item) const;
    // Caller must validate the source with HasSource before selecting it.
    void SelectForSource(ACDID id);
    void SelectItem(ACDID id);
    void SetSource(ACDID id);
    void SetRecipient(ACDID id);
    BOOL IsFinished() const;
    void Start();
};
static_assert(sizeof(TargetedUseManager) == 0x28, "TargetedUseManager");

}  // namespace Console
}  // namespace UIInventory
