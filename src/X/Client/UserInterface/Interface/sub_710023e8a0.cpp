#include "../../../../Contrib/Contrib/blz/include/blz/unordered_map.h"
#include "../../../../Contrib/Contrib/blz/include/blz/algo_seq_const.h"
#include "../../../../Contrib/Contrib/blz/include/blz/vector.h"
#include "../../../Sigma/Math/MathGeneral.h"
#include "../../../Common/Attributes/FastAttribute.h"
#include "../../../Common/Attributes/FastAttribConstantsSwig.h"
#include "../../../Common/Definitions/PowerDefinition.h"
#include "../../../Common/Definitions/StringListDefinition.h"
#include "../../../Common/Powers/PowersCommon.h"
#include "../../../Common/Powers/PowersStruct.h"
#include "../../../Common/TagMaps/PowerTags.h"
#include "../../../Common/UserInterface/UITextControl.h"
#include "../../../Common/UserInterface/UIToolTips.h"
#include "../../../Sigma/RefString.h"
#include "../../../Sigma/LanguageRules.h"
#include "../../../Common/GameSwig.h"
#include "../../../Common/GlobalSNO.h"
#include "../../../Common/ActorCommonData.h"
#include "../../Definitions/PreferencesDefinition.h"
#include "../Controls/UIWindowControl.h"
#include "../../CPlayer.h"
#include "../UIID.h"
#include "../../Gfx/GfxVB.h"  // Per-unit vertex normals initialized by the original startup routine.
#include "../UI.h"

void CACDAttributeSetValue(ActorCommonData & tACD, FastAttribKey tKey, FastAttribValue tValue, const BOOL fBypassRActorChanges);  // CActorCommonData.cpp:58
CRefString PowerTrace(SNO snoPower);
CRefString StringListEntryReplace(LPCSTR szString, LPCSTR szToken, LPCSTR szReplacement, BOOL bReplaceAll);  // StringListDefinition.cpp
namespace UISkills
{
BOOL ResolvePowerTag(const ActorCommonData *, AttribGroupID, AttribGroupID, LPCSTR, float &,
                     float *, CRefString &, SNO, int32, void *, void *, FontSpecifier &);
}

extern "C" SNO sub_71004b8b50(uint32 node);
extern "C" uint32 sub_71004b72f0(const ActorCommonData & actor);
extern "C" void sub_71003d0b70(ACDID id, SNO power);
static uint32 unk_71017ff43c;

static UIID unk_71017ff4b0[30];

struct Unk23e590
{
    UIID unk_00, unk_08, unk_10;
};
using AltarLineMap = blz::unordered_map<uint64, Unk23e590>;
using AltarLineTable = blz::chained_hash_table<blz::unordered_map_traits<uint64, Unk23e590>,
    blz::hash<uint64>, blz::equal_to<uint64>, blz::allocator<blz::pair<const uint64, Unk23e590>>>;

// Preserve the out-of-line insertion helper used by the altar line cache.
template __attribute__((noinline)) blz::pair<AltarLineTable::iterator, bool>
AltarLineTable::_insert_raw(const AltarLineTable::key_type&, AltarLineTable::node_type*);

// Never used, but the initializer at 0x710023f260 constructs it. The types are a guess.
static blz::unordered_map<uint64, UIID> unk_71017ff470;
static blz::unordered_map<uint64, Unk23e590> unk_71017ff490;

// Screen order from the initializer at 0x710023f304.
static blz::vector<uint32> unk_71017ff458 = {
    0, 1, 2, 3, 4, 5, 6, 7, 14, 15, 16, 8, 9, 10, 11,
    12, 13, 23, 24, 25, 17, 18, 19, 20, 21, 22, 26, 27, 28, 29
};
extern UIID unk_7101862568;

// The lines that the altar's layout has a control for.
static __attribute__((always_inline)) BOOL sIsAltarLine(const CRefString & label)
{
    return label == "line_1_2" || label == "line_1_3" || label == "line_2_4" || label == "line_2_5" ||
           label == "line_3_6" || label == "line_3_7" || label == "line_4_8" || label == "line_5_8" ||
           label == "line_6_8" || label == "line_7_8" || label == "line_8_9" || label == "line_8_10" ||
           label == "line_8_11" || label == "line_9_12" || label == "line_9_13" || label == "line_12_18" ||
           label == "line_13_18" || label == "line_18_21" || label == "line_18_22" || label == "line_21_27" ||
           label == "line_22_27" || label == "line_10_14" || label == "line_10_15" || label == "line_14_19" ||
           label == "line_15_19" || label == "line_19_23" || label == "line_19_24" || label == "line_23_28" ||
           label == "line_24_28" || label == "line_11_16" || label == "line_11_17" || label == "line_16_20" ||
           label == "line_17_20" || label == "line_20_25" || label == "line_20_26" || label == "line_25_29" ||
           label == "line_26_29" || label == "line_18_19" || label == "line_19_20";
}

// Probably: find or cache the three controls for a line between two altar nodes.
extern "C" BOOL sub_710023dcb0(uint32 a, uint32 b, UIID & line, UIID & on, UIID & enabled)
{
    uint64 key = (uint64(a) << 32) | b;
    auto it = unk_71017ff490.find(key);
    if (it == unk_71017ff490.end())
    {
        CRefString label;
        label.Format("line_%d_%d", a, b);
        if (!sIsAltarLine(label))
        {
            label.Format("line_%d_%d", b, a);
            if (!sIsAltarLine(label))
                return FALSE;
        }
        CRefString base;
        base.Format(".Lines.%s", label.str());
        CRefString lit;
        lit.Format(".Lines.%s.%s_on", label.str(), label.str());
        CRefString active;
        active.Format(".Lines.%s.%s_enabled", label.str(), label.str());
        UIID root = UIIDCreateFromParent(unk_7101862568, ".LayoutRoot");
        auto added = unk_71017ff490.emplace((uint64(a) << 32) | b, Unk23e590{UIIDCreateFromParent(root, base.str()), UIIDCreateFromParent(root, lit.str()),
                                                   UIIDCreateFromParent(root, active.str())});
        it = added.first;
        unk_71017ff490.emplace((uint64(b) << 32) | a, it->second);
    }
    line = it->second.unk_00;
    on = it->second.unk_08;
    enabled = it->second.unk_10;
    return TRUE;
}

// Probably: cache the glow control for each altar node in screen order.
extern "C" void sub_710023e7f0()
{
    extern UIID unk_7101862570;
    for (uint32 i = 0; i < 30; ++i)
        unk_71017ff4b0[i] = UIIDCreateFromParent(unk_7101862570, CRefString().Format(".Node_%d.UnlockFX_%d", i, i));
}

// Probably: get the glow control ID for a node in screen order.
extern "C" UIID & sub_710023e8a0(uint32 index)
{
    return unk_71017ff4b0[index];
}

// Inference: these helpers follow sGetDamageData and sParseTipTags in UISkillsCommon.cpp. Their names are guesses.
static void sGetNodeDamageData(SNO snoPower, ACDID idACD, PowerDamageData & tDamageData)
{
    SNO snoDisplayPower;
    {
        ScopedPowerDefinitionLockR power(snoPower);
        snoDisplayPower = PowerGeneralTagGetSNO(power, TAG_POWER_DAMAGE_DISPLAY_POWER);
        if (snoDisplayPower == SNO_NONE)
            snoDisplayPower = snoPower;
    }
    PowerGetDamageData(AutoPowerDefinitionR(snoDisplayPower), ACDTryToGet(idACD), POWERID_INVALID, tDamageData, NULL, FALSE);
}

static CRefString sParseNodeTipTags(ActorCommonData & tACDOwner, SNO snoPower, CRefString usTip)
{
    AttribGroupID idFastAttrib = tACDOwner.AttributesGetAttributeGroup();

    int32 nOldLevel = FastAttribGetValueInt(idFastAttrib, MakeAttribKey(ATTRIBUTE_SKILL_TOTAL, snoPower));
    int32 nNewLevel = nOldLevel + 1;
    FastAttribValue nNewValue = nNewLevel;
    CACDAttributeSetValue(tACDOwner, MakeAttribKey(ATTRIBUTE_SKILL_TOTAL, snoPower), nNewValue, TRUE);

    int32 nOldPlayerLevel = tACDOwner.AttributesGetInt(FastAttribKey(ATTRIBUTE_LEVEL));
    int32 nAdjustedPlayerLevel = Math::Max(1, nOldPlayerLevel);
    CACDAttributeSetValue(tACDOwner, FastAttribKey(ATTRIBUTE_LEVEL), nAdjustedPlayerLevel, TRUE);

    usTip = UIToolTips_ProcessTip(&tACDOwner, idFastAttrib, -1, snoPower, nNewLevel, usTip, TTVC_NORMAL_COLORING, UISkills::ResolvePowerTag, NULL, NULL);

    PowerDamageData tDamageData;
    float flDamageMin = 0.0f;
    float flDamageMax = 0.0f;

    sGetNodeDamageData(snoPower, tACDOwner.id, tDamageData);
    for (int32 nDamageType = 0; nDamageType < 7; nDamageType++)
    {
        ElementDamage & tDmg = tDamageData.tElementDamage[nDamageType];
        flDamageMin += tDmg.flTotalMin;
        flDamageMax += tDmg.flTotalMin + tDmg.flTotalDelta;
    }

    CRefString usDamageMin;
    usDamageMin.Format("%d", (int32)flDamageMin);
    CRefString usDamageMax;
    usDamageMax.Format("%d", (int32)flDamageMax);
    usTip = StringListEntryReplace(usTip, "{DamageMin}", usDamageMin, 999);
    usTip = StringListEntryReplace(usTip, "{DamageMax}", usDamageMax, 999);

    CACDAttributeSetValue(tACDOwner, FastAttribKey(ATTRIBUTE_LEVEL), nOldPlayerLevel, TRUE);
    CACDAttributeSetValue(tACDOwner, MakeAttribKey(ATTRIBUTE_SKILL_TOTAL, snoPower), nOldLevel, TRUE);

    return usTip;
}

// Probably: format a node power description with one extra skill rank and a minimum player level of one.
extern "C" CRefString sub_710023e8c0(ActorCommonData & tACDOwner, SNO snoPower)
{
    CRefString skill = PowerTrace(snoPower);
    CRefString label;
    Prefs::GetGameplayPrefs().ShowAdvancedTooltips();
    label = CRefString().Format("%s_desc", skill.str());
    CRefString description = sParseNodeTipTags(tACDOwner, snoPower, StringListFetch(GlobalSNOGet(GLOBALSNO_STRINGLIST_POWERS), label));
    return LanguageRules::ApplyLanguageRules(description.str());
}

// Probably: map a screen position to its unlock bit index.
extern "C" uint32 sub_710023edc0(uint32 index)
{
    return unk_71017ff458[index];
}

// Probably: find the position of an unlock bit in screen order.
// The unsigned distance from the start also gives the vector size if the node is absent.
extern "C" size_t sub_710023edd0(uint32 node)
{
    const auto first = unk_71017ff458.begin();
    const auto found = blz::find(first, unk_71017ff458.end(), node);
    return (reinterpret_cast<uintptr_t>(found) - reinterpret_cast<uintptr_t>(first)) / sizeof(*first);
}

// Inference: read unlock flags from a single 32-bit word. Out-of-range nodes have no bit.
static bool sIsNodeUnlocked(uint32 nodes, uint32 node)
{
    const uint32 word = node < 32 ? nodes : 0;
    return (word & (1u << (node & 31))) != 0;
}

// Inference: notify the player and replay the glow animation for each newly unlocked node.
extern "C" void sub_710023ee30(BOOL notify)
{
    ACDID id = LocalPlayerACDGet();
    const ActorCommonData * actor = ACDTryToGet(id);
    uint32 nodes = actor ? sub_71004b72f0(*actor) : 0;
    uint32 previous = unk_71017ff43c;
    if (notify && previous != nodes)
    {
        for (uint32 node = 0; node != 32; ++node)
        {
            if (sIsNodeUnlocked(nodes, node) && !sIsNodeUnlocked(previous, node))
            {
                sub_71003d0b70(id, sub_71004b8b50(node));
                UIID glow = sub_710023e8a0(sub_710023edd0(node));
                UI_GetWindowFromID(glow).SetActive(FALSE);
                UI_GetWindowFromID(glow).SetActive(TRUE);
            }
        }
    }
    unk_71017ff43c = nodes;
}
