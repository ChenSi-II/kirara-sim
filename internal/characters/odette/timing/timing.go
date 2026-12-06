// Package timing contains Odette's frame counts shared by both character implementations.
// Recording and frame sheet credits are in ../config.yml.
package timing

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
)

const (
	ChargeHit           = 30
	XingqiuN0StartDelay = 12
)

var (
	NormalHits   = [][]int{{9}, {9}, {16, 31}, {15}, {15}}
	NormalFrames [][]int
	ChargeFrames []int
)

func init() {
	// NA cancels
	NormalFrames = make([][]int, len(NormalHits))

	NormalFrames[0] = frames.InitNormalCancelSlice(NormalHits[0][0], 25) // N1 -> CA
	NormalFrames[0][action.ActionAttack] = 17                            // N1 -> N2
	NormalFrames[0][action.ActionWalk] = 19                              // N1 -> W

	NormalFrames[1] = frames.InitNormalCancelSlice(NormalHits[1][0], 23) // N2 -> W
	NormalFrames[1][action.ActionAttack] = 19                            // N2 -> N3
	NormalFrames[1][action.ActionCharge] = 21                            // N2 -> CA

	NormalFrames[2] = frames.InitNormalCancelSlice(NormalHits[2][1], 69) // N3 -> CA
	NormalFrames[2][action.ActionAttack] = 54                            // N3 -> N4
	NormalFrames[2][action.ActionWalk] = 63                              // N3 -> W

	NormalFrames[3] = frames.InitNormalCancelSlice(NormalHits[3][0], 85) // N4 -> W
	NormalFrames[3][action.ActionAttack] = 53                            // N4 -> N5
	NormalFrames[3][action.ActionCharge] = 73                            // N4 -> CA

	NormalFrames[4] = frames.InitNormalCancelSlice(NormalHits[4][0], 70) // N5 -> W
	NormalFrames[4][action.ActionAttack] = 62                            // N5 -> N1

	ChargeFrames = frames.InitAbilSlice(83)
	ChargeFrames[action.ActionAttack] = 83
	ChargeFrames[action.ActionSkill] = 57
	ChargeFrames[action.ActionBurst] = 58
	ChargeFrames[action.ActionDash] = ChargeHit
	ChargeFrames[action.ActionJump] = ChargeHit
	ChargeFrames[action.ActionWalk] = 82
	ChargeFrames[action.ActionSwap] = ChargeHit
}
