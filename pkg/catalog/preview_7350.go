package catalog

import (
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/model"
)

func init() {
	CharacterMap[keys.Pingmo] = &model.AvatarData{
		Id: 10000142, Key: "pingmo", Rarity: model.QualityType_QUALITY_ORANGE,
		Body: model.BodyType_BODY_GIRL, Region: model.AssocType_ASSOC_TYPE_LIYUE,
		Element: model.ElementType_Water, WeaponClass: model.WeaponType_WEAPON_POLE, IconName: "UI_AvatarIcon_Pingmo",
		SkillDetails: &model.AvatarSkillsData{Attack: 11421, Skill: 11422, Burst: 11425, BurstEnergyCost: 55},
		Stats:        qixuanStats(pingmoStats, model.GrowCurveType_GROW_CURVE_HP_S5, model.GrowCurveType_GROW_CURVE_ATTACK_S5, model.FightPropType_FIGHT_PROP_CRITICAL_HURT, .096),
	}
	CharacterMap[keys.Qingping] = &model.AvatarData{
		Id: 10000144, Key: "qingping", Rarity: model.QualityType_QUALITY_PURPLE,
		Body: model.BodyType_BODY_GIRL, Region: model.AssocType_ASSOC_TYPE_LIYUE,
		Element: model.ElementType_Ice, WeaponClass: model.WeaponType_WEAPON_CATALYST, IconName: "UI_AvatarIcon_Qingping",
		SkillDetails: &model.AvatarSkillsData{Attack: 11441, Skill: 11442, Burst: 11445, BurstEnergyCost: 60},
		Stats:        qixuanStats(qingpingStats, model.GrowCurveType_GROW_CURVE_HP_S4, model.GrowCurveType_GROW_CURVE_ATTACK_S4, model.FightPropType_FIGHT_PROP_ATTACK_PERCENT, .06),
	}
	jade := WeaponMap[keys.PrimordialJadeWingedSpear].BaseStats
	WeaponMap[keys.Carpio] = &model.WeaponData{Id: 13518, Key: "carpio", Rarity: 5, WeaponClass: model.WeaponType_WEAPON_POLE, ImageName: "UI_EquipIcon_Pole_Carpio_Awaken", BaseStats: jade}
	if len(GrowCurve[model.GrowCurveType_GROW_CURVE_ATTACK_305]) == 0 {
		GrowCurve[model.GrowCurveType_GROW_CURVE_ATTACK_305] = jieguiGrowth
	}
	WeaponMap[keys.Jiegui] = &model.WeaponData{Id: 13519, Key: "jiegui", Rarity: 5, WeaponClass: model.WeaponType_WEAPON_POLE, ImageName: "UI_EquipIcon_Pole_Jiegui_Awaken",
		BaseStats: &model.WeaponStatsData{PromoData: jade.PromoData, BaseProps: []*model.WeaponProp{
			{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, InitialValue: 43, Curve: model.GrowCurveType_GROW_CURVE_ATTACK_305},
			{PropType: model.FightPropType_FIGHT_PROP_CRITICAL_HURT, InitialValue: .24, Curve: model.GrowCurveType_GROW_CURVE_CRITICAL_301},
		}},
	}
}

func qixuanStats(rows [8][3]float64, hp, atk model.GrowCurveType, secondary model.FightPropType, step float64) *model.AvatarStatsData {
	s := &model.AvatarStatsData{HpCurve: hp, AtkCurve: atk, DefCruve: hp, BaseHp: rows[0][0], BaseAtk: rows[0][1], BaseDef: rows[0][2]}
	for i, level := range []uint32{20, 40, 50, 60, 70, 80, 90} {
		row := rows[i+1]
		s.PromoData = append(s.PromoData, &model.PromotionData{MaxLevel: level, AddProps: []*model.PromotionAddProp{
			{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: row[0]},
			{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: row[1]},
			{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: row[2]},
			{PropType: secondary, Value: step * []float64{0, 0, 1, 2, 2, 3, 4}[i]},
		}})
	}
	return s
}
