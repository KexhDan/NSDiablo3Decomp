// Intentionally included in two scopes. Keep the stat-text call out of line.
#if defined(__clang__)
__attribute__((noinline))
#endif
static CRefString sParseTipTags(ActorCommonData & tACDOwner,
                                SNO snoPower,
                                int32 nLevelOffset,
                                CRefString usTip)
{
    AttribGroupID idFastAttrib = tACDOwner.AttributesGetAttributeGroup();

    int32 nOldLevel = FastAttribGetValueInt(idFastAttrib, MakeAttribKey(ATTRIBUTE_SKILL_TOTAL, snoPower));
    int32 nNewLevel = nOldLevel + nLevelOffset;
    FastAttribValue nNewValue = nNewLevel;
    CACDAttributeSetValue(tACDOwner, MakeAttribKey(ATTRIBUTE_SKILL_TOTAL, snoPower), nNewValue, TRUE);

    int32 nReqPlayerLevel = sGetLevelReqForSkill(tACDOwner, snoPower);
    int32 nOldPlayerLevel = tACDOwner.AttributesGetInt(FastAttribKey(ATTRIBUTE_LEVEL));
    int32 nAdjustedPlayerLevel = Math::Max(nReqPlayerLevel, nOldPlayerLevel);
    CACDAttributeSetValue(tACDOwner, FastAttribKey(ATTRIBUTE_LEVEL), nAdjustedPlayerLevel, TRUE);

    usTip = UIToolTips_ProcessTip(&tACDOwner, idFastAttrib, -1, snoPower, nNewLevel, usTip, TTVC_NORMAL_COLORING, UISkills::ResolvePowerTag, NULL, NULL);


    PowerDamageData tDamageData;
    float flDamageMin = 0.0f;
    float flDamageMax = 0.0f;

    sGetDamageData(snoPower, tACDOwner.id, tDamageData);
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
