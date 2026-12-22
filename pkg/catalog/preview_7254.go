// Combat data from the committed Nanoka 7.2.54 evidence.
package catalog

import (
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/model"
)

func init() {
	if WeaponMap[keys.BlazingLionfang] == nil {
		WeaponMap[keys.BlazingLionfang] = &model.WeaponData{
			Id:          12438,
			Key:         "blazinglionfang",
			WeaponClass: model.WeaponType_WEAPON_CLAYMORE,
			Rarity:      4,
			ImageName:   "UI_EquipIcon_Claymore_NatlanEventVennessa_Awaken",
			BaseStats: &model.WeaponStatsData{
				PromoData: WeaponMap[keys.PrototypeArchaic].BaseStats.PromoData,
				BaseProps: []*model.WeaponProp{
					{
						PropType:     model.FightPropType_FIGHT_PROP_BASE_ATTACK,
						InitialValue: 42.401,
						Curve:        model.GrowCurveType_GROW_CURVE_ATTACK_201,
					},
					{
						PropType:     model.FightPropType_FIGHT_PROP_CHARGE_EFFICIENCY,
						InitialValue: 0.1,
						Curve:        model.GrowCurveType_GROW_CURVE_CRITICAL_201,
					},
				},
			},
		}
	}
	if WeaponMap[keys.TorrentsOfSpring] == nil {
		WeaponMap[keys.TorrentsOfSpring] = &model.WeaponData{
			Id:          12517,
			Key:         "torrentsofspring",
			WeaponClass: model.WeaponType_WEAPON_CLAYMORE,
			Rarity:      5,
			ImageName:   "UI_EquipIcon_Claymore_Anchor_Awaken",
			BaseStats: &model.WeaponStatsData{
				PromoData: WeaponMap[keys.SongOfBrokenPines].BaseStats.PromoData,
				BaseProps: []*model.WeaponProp{
					{
						PropType:     model.FightPropType_FIGHT_PROP_BASE_ATTACK,
						InitialValue: 49.1377,
						Curve:        model.GrowCurveType_GROW_CURVE_ATTACK_303,
					},
					{
						PropType:     model.FightPropType_FIGHT_PROP_ATTACK_PERCENT,
						InitialValue: 0.036,
						Curve:        model.GrowCurveType_GROW_CURVE_CRITICAL_301,
					},
				},
			},
		}
	}
	if WeaponMap[keys.Silverdawn] == nil {
		WeaponMap[keys.Silverdawn] = &model.WeaponData{
			Id:          15517,
			Key:         "silverdawn",
			WeaponClass: model.WeaponType_WEAPON_BOW,
			Rarity:      5,
			ImageName:   "UI_EquipIcon_Bow_Ullr_Awaken",
			BaseStats: &model.WeaponStatsData{
				PromoData: WeaponMap[keys.SkywardHarp].BaseStats.PromoData,
				BaseProps: []*model.WeaponProp{
					{
						PropType:     model.FightPropType_FIGHT_PROP_BASE_ATTACK,
						InitialValue: 47.537,
						Curve:        model.GrowCurveType_GROW_CURVE_ATTACK_302,
					},
					{
						PropType:     model.FightPropType_FIGHT_PROP_CRITICAL_HURT,
						InitialValue: 0.096,
						Curve:        model.GrowCurveType_GROW_CURVE_CRITICAL_301,
					},
				},
			},
		}
	}
	if ArtifactMap[keys.EpochalAdvent] == nil {
		ArtifactMap[keys.EpochalAdvent] = &model.ArtifactData{
			SetId: 15049,
			Key:   "epochaladvent",
			ImageNames: &model.ArtifactImageData{
				Flower:  "UI_RelicIcon_15049_4",
				Plume:   "UI_RelicIcon_15049_2",
				Sands:   "UI_RelicIcon_15049_5",
				Goblet:  "UI_RelicIcon_15049_1",
				Circlet: "UI_RelicIcon_15049_3",
			},
		}
	}
	if ArtifactMap[keys.EmpyreanSojourn] == nil {
		ArtifactMap[keys.EmpyreanSojourn] = &model.ArtifactData{
			SetId: 15050,
			Key:   "empyreansojourn",
			ImageNames: &model.ArtifactImageData{
				Flower:  "UI_RelicIcon_15050_4",
				Plume:   "UI_RelicIcon_15050_2",
				Sands:   "UI_RelicIcon_15050_5",
				Goblet:  "UI_RelicIcon_15050_1",
				Circlet: "UI_RelicIcon_15050_3",
			},
		}
	}
	// Base promotion increments use the existing five-star ratios. The snapshot omits the secondary promotion stat.
	if CharacterMap[keys.Danica] == nil {
		CharacterMap[keys.Danica] = &model.AvatarData{
			Id:          10000147,
			Key:         "danica",
			Element:     model.ElementType_Electric,
			WeaponClass: model.WeaponType_WEAPON_CLAYMORE,
			Rarity:      model.QualityType_QUALITY_ORANGE,
			IconName:    "UI_AvatarIcon_Danica",
			SkillDetails: &model.AvatarSkillsData{
				Attack:          11471,
				Skill:           11472,
				Burst:           11475,
				BurstEnergyCost: 60,
			},
			Stats: &model.AvatarStatsData{
				HpCurve:  model.GrowCurveType_GROW_CURVE_HP_S5,
				DefCruve: model.GrowCurveType_GROW_CURVE_HP_S5,
				AtkCurve: model.GrowCurveType_GROW_CURVE_ATTACK_S5,
				BaseHp:   1015.2858,
				BaseAtk:  26.2542,
				BaseDef:  60.4283,
				PromoData: []*model.PromotionData{
					{
						MaxLevel: 20,
					},
					{
						MaxLevel: 40,
						AddProps: []*model.PromotionAddProp{
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK,
								Value:    22.50896,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE,
								Value:    51.81300,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_HP,
								Value:    870.51574,
							},
						},
					},
					{
						MaxLevel: 50,
						AddProps: []*model.PromotionAddProp{
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK,
								Value:    38.50216,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE,
								Value:    88.62750,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_HP,
								Value:    1489.04020,
							},
						},
					},
					{
						MaxLevel: 60,
						AddProps: []*model.PromotionAddProp{
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK,
								Value:    59.82644,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE,
								Value:    137.71349,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_HP,
								Value:    2313.73943,
							},
						},
					},
					{
						MaxLevel: 70,
						AddProps: []*model.PromotionAddProp{
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK,
								Value:    75.81965,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE,
								Value:    174.52800,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_HP,
								Value:    2932.26368,
							},
						},
					},
					{
						MaxLevel: 80,
						AddProps: []*model.PromotionAddProp{
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK,
								Value:    91.81285,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE,
								Value:    211.34250,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_HP,
								Value:    3550.78813,
							},
						},
					},
					{
						MaxLevel: 90,
						AddProps: []*model.PromotionAddProp{
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_ATTACK,
								Value:    107.80606,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_DEFENSE,
								Value:    248.15700,
							},
							{
								PropType: model.FightPropType_FIGHT_PROP_BASE_HP,
								Value:    4169.31238,
							},
						},
					},
				},
			},
		}
	}
}
