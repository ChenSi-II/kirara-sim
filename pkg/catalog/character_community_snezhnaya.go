package catalog

import (
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/model"
)

func init() {
	for key, value := range map[keys.Char]*model.AvatarData{
		keys.Vodyanitsa: {
			Id:          10000140,
			Key:         "vodyanitsa",
			Rarity:      model.QualityType_QUALITY_ORANGE,
			Element:     model.ElementType_Water,
			WeaponClass: model.WeaponType_WEAPON_CATALYST,
			IconName:    "UI_AvatarIcon_Vodyanitsa",
			Stats: &model.AvatarStatsData{
				BaseHp:         1153.5172,
				BaseAtk:        8.379,
				BaseDef:        37.6929,
				ElementMastery: 0,
				HpCurve:        model.GrowCurveType_GROW_CURVE_HP_S5,
				AtkCurve:       model.GrowCurveType_GROW_CURVE_ATTACK_S5,
				DefCruve:       model.GrowCurveType_GROW_CURVE_HP_S5,
				PromoData: []*model.PromotionData{
					{MaxLevel: 20},
					{MaxLevel: 40, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 989.0367},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 32.319},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 7.18371},
					}},
					{MaxLevel: 50, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 1691.7733},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 55.2825},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 12.287925},
						{PropType: model.FightPropType_FIGHT_PROP_HP_PERCENT, Value: 0.072},
					}},
					{MaxLevel: 60, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 2628.7554},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 85.9005},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 19.093546},
						{PropType: model.FightPropType_FIGHT_PROP_HP_PERCENT, Value: 0.144},
					}},
					{MaxLevel: 70, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 3331.492},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 108.864},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 24.19776},
						{PropType: model.FightPropType_FIGHT_PROP_HP_PERCENT, Value: 0.144},
					}},
					{MaxLevel: 80, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 4034.2285},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 131.8275},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 29.301975},
						{PropType: model.FightPropType_FIGHT_PROP_HP_PERCENT, Value: 0.216},
					}},
					{MaxLevel: 90, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 4736.9653},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 154.791},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 34.40619},
						{PropType: model.FightPropType_FIGHT_PROP_HP_PERCENT, Value: 0.288},
					}},
				},
			},
			SkillDetails: &model.AvatarSkillsData{Attack: 11401, Skill: 11402, Burst: 11405, BurstEnergyCost: 60},
		},
		keys.Vesna: {
			Id:          10000143,
			Key:         "vesna",
			Rarity:      model.QualityType_QUALITY_ORANGE,
			Element:     model.ElementType_Wind,
			WeaponClass: model.WeaponType_WEAPON_SWORD_ONE_HAND,
			IconName:    "UI_AvatarIcon_Vesna",
			Stats: &model.AvatarStatsData{
				BaseHp:         1032.4456,
				BaseAtk:        27.5576,
				BaseDef:        56.8385,
				ElementMastery: 0,
				HpCurve:        model.GrowCurveType_GROW_CURVE_HP_S5,
				AtkCurve:       model.GrowCurveType_GROW_CURVE_ATTACK_S5,
				DefCruve:       model.GrowCurveType_GROW_CURVE_HP_S5,
				PromoData: []*model.PromotionData{
					{MaxLevel: 20},
					{MaxLevel: 40, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 885.2287},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 48.735},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 23.626425},
					}},
					{MaxLevel: 50, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 1514.207},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 83.3625},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 40.41362},
						{PropType: model.FightPropType_FIGHT_PROP_CRITICAL, Value: 0.048},
					}},
					{MaxLevel: 60, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 2352.8447},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 129.5325},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 62.796547},
						{PropType: model.FightPropType_FIGHT_PROP_CRITICAL, Value: 0.096},
					}},
					{MaxLevel: 70, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 2981.823},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 164.16},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 79.58374},
						{PropType: model.FightPropType_FIGHT_PROP_CRITICAL, Value: 0.096},
					}},
					{MaxLevel: 80, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 3610.8013},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 198.7875},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 96.37094},
						{PropType: model.FightPropType_FIGHT_PROP_CRITICAL, Value: 0.144},
					}},
					{MaxLevel: 90, AddProps: []*model.PromotionAddProp{
						{PropType: model.FightPropType_FIGHT_PROP_BASE_HP, Value: 4239.78},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE, Value: 233.415},
						{PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK, Value: 113.158134},
						{PropType: model.FightPropType_FIGHT_PROP_CRITICAL, Value: 0.192},
					}},
				},
			},
			SkillDetails: &model.AvatarSkillsData{Attack: 11431, Skill: 11432, Burst: 11435, BurstEnergyCost: 60},
		},
	} {
		if _, official := CharacterMap[key]; !official {
			CharacterMap[key] = value
		}
	}
}
