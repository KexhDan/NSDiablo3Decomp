#include "UIConsoleInventoryTargetedUse.h"

#include "../../../../Contrib/Contrib/blz/include/blz/algo_search.h"
#include "../../../Common/ActorCommonData.h"

namespace UIInventory {
namespace Console {

// The native descriptors and their reference-count blocks are separate allocations.
class TargetedUseDescriptorOwner : public blz::_shared_ptr_manager {
    TargetedUseDescriptor * descriptor;

public:
    explicit TargetedUseDescriptorOwner(TargetedUseDescriptor * value) : descriptor(value) {}

    void * get_deleter() override;
    void destroy_managed() override;
    void destroy_this() override;
};
static_assert(sizeof(TargetedUseDescriptorOwner) == 0x18, "TargetedUseDescriptorOwner");

void * TargetedUseDescriptorOwner::get_deleter()
{
    return nullptr;
}

void TargetedUseDescriptorOwner::destroy_managed()
{
    delete descriptor;
}

void TargetedUseDescriptorOwner::destroy_this()
{
    delete this;
}



static blz::shared_ptr<TargetedUseDescriptor> sCreateTargetedUse(TargetedUseDescriptor::Kind eKind)
{
    return blz::shared_ptr<TargetedUseDescriptor>(new TargetedUseDescriptor(eKind), blz::_shared_ptr_managed_by<TargetedUseDescriptorOwner>());
}

TargetedUseManager::TargetedUseManager()
{
    views.push_back(sCreateTargetedUse(TargetedUseDescriptor::ADD_SOCKETS));
    views.push_back(sCreateTargetedUse(TargetedUseDescriptor::ADD_SOUL_SHARD_RANKS));
    views.push_back(sCreateTargetedUse(TargetedUseDescriptor::SANCTIFY_LEGENDARY));
}

UIInventoryView * TargetedUseManager::GetActiveView() const
{
    return active ? active->view : nullptr;
}

const blz::string & TargetedUseManager::GetButtonText() const
{
    return active->button;
}

const blz::string & TargetedUseManager::GetConfirmationText() const
{
    return active->confirmation;
}

const blz::string & TargetedUseManager::GetErrorText() const
{
    return active->error;
}

ACDID TargetedUseManager::GetSource() const
{
    return active->view->GetAddSocketsItem();
}

ACDID TargetedUseManager::GetSelection() const
{
    return active->view->GetSelectedItem();
}

ACDID TargetedUseManager::GetRecipient() const
{
    return active->view->GetAddSocketsRecipient();
}

UIFilterType TargetedUseManager::GetFilter() const
{
    return active->filter;
}

BOOL TargetedUseManager::AcceptsTarget(const ActorCommonData & item) const
{
    return active->acceptsTarget(item);
}

void TargetedUseManager::Reset()
{
    active->view->Reset();
}

void TargetedUseManager::ClearTargeting()
{
    active->view->ClearTargeting();
}

BOOL TargetedUseManager::HasSource(const ActorCommonData & item) const
{
    return blz::find_if(views.begin(), views.end(),
        [&item](blz::shared_ptr<TargetedUseDescriptor> descriptor) {
            return descriptor->acceptsSource(item);
        }) != views.end();
}

void TargetedUseManager::SelectForSource(ACDID id)
{
    const ActorCommonData & item = ACDGet(id);
    auto found = blz::find_if(views.begin(), views.end(),
        [&item](blz::shared_ptr<TargetedUseDescriptor> descriptor) {
            return descriptor->acceptsSource(item);
        });
    if (active.get() != found->get())
        active = *found;
}

void TargetedUseManager::ClearSelection()
{
    active->view->SelectItem(ACDID_INVALID);
}

void TargetedUseManager::SelectItem(ACDID id)
{
    active->view->SelectItem(id);
}

void TargetedUseManager::SetSource(ACDID id)
{
    active->view->SetAddSocketsItem(id);
}

void TargetedUseManager::SetRecipient(ACDID id)
{
    active->view->SetAddSocketsRecipient(id);
}

BOOL TargetedUseManager::IsFinished() const
{
    return active->view->IsFinishedAddingSockets();
}

void TargetedUseManager::Start()
{
    active->view->StartAddingSockets();
}

}  // namespace Console
}  // namespace UIInventory
