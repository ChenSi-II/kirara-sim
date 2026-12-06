// Package timing contains Alyosha's frame counts shared by both character implementations.
// Recording and frame sheet credits are in ../config.yml.
package timing

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
)

const (
	ChargeHit           = 24
	HoldHit             = 113
	HoldCDDelay         = 111
	XingqiuN0StartDelay = 14
)

var (
	NormalHits   = [][]int{{13}, {14}, {17, 32}, {17}}
	NormalFrames [][]int
	ChargeFrames []int
	HoldFrames   []int
)

func init() {
	NormalFrames = make([][]int, len(NormalHits))
	NormalFrames[0] = frames.InitNormalCancelSlice(NormalHits[0][0], 34) // N1 -> W
	NormalFrames[0][action.ActionAttack] = 18
	NormalFrames[0][action.ActionCharge] = 24

	NormalFrames[1] = frames.InitNormalCancelSlice(NormalHits[1][0], 38) // N2 -> W
	NormalFrames[1][action.ActionAttack] = 23
	NormalFrames[1][action.ActionCharge] = 26

	NormalFrames[2] = frames.InitNormalCancelSlice(NormalHits[2][1], 65) // N3 -> W
	NormalFrames[2][action.ActionAttack] = 53
	NormalFrames[2][action.ActionCharge] = 54

	NormalFrames[3] = frames.InitNormalCancelSlice(NormalHits[3][0], 62) // N4 -> W
	NormalFrames[3][action.ActionAttack] = 56

	ChargeFrames = frames.InitAbilSlice(63)
	ChargeFrames[action.ActionSkill] = 62
	ChargeFrames[action.ActionBurst] = 62
	ChargeFrames[action.ActionDash] = ChargeHit
	ChargeFrames[action.ActionJump] = ChargeHit
	ChargeFrames[action.ActionSwap] = 61

	HoldFrames = frames.InitAbilSlice(142)
	HoldFrames[action.ActionAttack] = 138
	HoldFrames[action.ActionBurst] = 138
	HoldFrames[action.ActionDash] = 138
	HoldFrames[action.ActionJump] = 138
	HoldFrames[action.ActionSwap] = 137
}
