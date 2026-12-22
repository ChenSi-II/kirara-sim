package qingping

import (
	"github.com/genshinsim/gcsim/internal/template/character/preview"
	"github.com/genshinsim/gcsim/pkg/core/action"
)

// Estimated at 60 FPS. Use the medians of Yanfei, Citlali and Yae Miko
// for the three ranged attacks. Flight time starts at projectile release.
var attackTiming = preview.Timing{
	Normals: []preview.Normal{
		preview.NewNormal([]int{14}, 26, 28, 28, 0),
		preview.NewNormal([]int{16}, 36, 37, 39, 0),
		preview.NewNormal([]int{36}, 73, 50, 73, 0),
	},
	Travel:       10,
	XingqiuDelay: 7,
	// Sucrose's frontal AoE, including the shorter windup after a normal or charged attack.
	ChargeWindup: 15,
	Charged: preview.NewMotion(54, 71, map[action.Action]int{
		action.ActionAttack: 69, action.ActionCharge: 66, action.ActionSkill: 60,
		action.ActionBurst: 61, action.ActionDash: 54, action.ActionJump: 54, action.ActionSwap: 54,
	}),
	// Charlotte's low and high plunges.
	Plunges: [2]preview.Motion{
		preview.NewMotion(44, 65, map[action.Action]int{
			action.ActionAttack: 57, action.ActionCharge: 47, action.ActionSkill: 57, action.ActionBurst: 56,
			action.ActionDash: 44, action.ActionWalk: 64, action.ActionSwap: 48,
		}),
		preview.NewMotion(46, 67, map[action.Action]int{
			action.ActionAttack: 59, action.ActionCharge: 50, action.ActionSkill: 58, action.ActionBurst: 59,
			action.ActionDash: 46, action.ActionWalk: 66, action.ActionSwap: 50,
		}),
	},
}

// Charlotte's tap Skill and initial Burst are both single-cast Cryo AoEs.
var skillTiming = preview.NewMotion(31, 49, map[action.Action]int{
	action.ActionAttack: 42, action.ActionSkill: 48, action.ActionBurst: 42, action.ActionDash: 42,
	action.ActionJump: 42, action.ActionWalk: 42, action.ActionSwap: 41,
})

var burstTiming = preview.NewMotion(53, 70, map[action.Action]int{
	action.ActionAttack: 68, action.ActionCharge: 68, action.ActionSkill: 69, action.ActionDash: 57,
	action.ActionJump: 58, action.ActionSwap: 68,
})
