package pingmo

import (
	"github.com/genshinsim/gcsim/internal/template/character/preview"
	"github.com/genshinsim/gcsim/pkg/core/action"
)

// Estimates at 60 FPS. Normal frames are medians from Xiangling, Shenhe,
// Rosaria, Yun Jin and Raiden (polearm). For N3, take the median first
// and last hits of the three multi-hit N3s and interpolate the middle hit.
var attackTiming = preview.Timing{
	Normals: []preview.Normal{
		preview.NewNormal([]int{14}, 20, 24, 24, .03*60),
		preview.NewNormal([]int{13}, 17, 27, 27, .03*60),
		preview.NewNormal([]int{11, 17, 23}, 31, 33, 33, .03*60),
		preview.NewNormal([]int{27}, 41, 46, 46, .03*60),
		preview.NewNormal([]int{26}, 66, 66, 66, .06*60),
	},
	XingqiuDelay: 12,
	// Yun Jin's forward thrust and Xiangling's Xianyun-assisted plunges.
	Charged: preview.NewMotion(25, 59, map[action.Action]int{
		action.ActionSkill: 58, action.ActionBurst: 58, action.ActionDash: 29,
		action.ActionJump: 29, action.ActionSwap: 57,
	}),
	Plunges: [2]preview.Motion{
		preview.NewMotion(45, 77, map[action.Action]int{
			action.ActionAttack: 59, action.ActionSkill: 59, action.ActionBurst: 58,
			action.ActionDash: 75, action.ActionWalk: 74, action.ActionSwap: 62,
		}),
		preview.NewMotion(46, 77, map[action.Action]int{
			action.ActionAttack: 58, action.ActionSkill: 60, action.ActionBurst: 60,
			action.ActionWalk: 76, action.ActionSwap: 63,
		}),
	},
}

// Furina's Ousia Skill also deals initial Hydro damage before periodic
// attacks. Shenhe's Burst is a five-star polearm field cast.
var skillTiming = preview.NewMotion(18, 54, map[action.Action]int{
	action.ActionAttack: 53, action.ActionCharge: 53, action.ActionDash: 18,
	action.ActionJump: 18, action.ActionWalk: 42, action.ActionSwap: 53,
})

var burstTiming = preview.NewMotion(78, 100, map[action.Action]int{
	action.ActionAttack: 99, action.ActionDash: 78, action.ActionJump: 79,
	action.ActionWalk: 98, action.ActionSwap: 98,
})
