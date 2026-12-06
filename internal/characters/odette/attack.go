package odette

import (
	"fmt"

	"github.com/genshinsim/gcsim/internal/characters/odette/timing"
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

var (
	attackHitlagHaltFrame = [][]float64{{0.03}, {0.03}, {0, 0.03}, {0.05}, {0.00}}
	attackDefHalt         = [][]bool{{true}, {true}, {false, false}, {false}, {true}}
	attackHitboxes        = [][]float64{{2}, {1.6}, {1.8}, {3.3, 4.5}, {3.7}}
	attackOffsets         = []info.Point{{Y: 1}, {Y: 0.5}, {Y: 0.4}, {X: -0.2, Y: -0.6}, {Y: 0.4}}
)

const normalHitNum = 5

func (c *char) Attack(p map[string]int) (action.Info, error) {
	for i, mult := range attack[c.NormalCounter] {
		ai := info.AttackInfo{
			Abil:               fmt.Sprintf("Normal %v", c.NormalCounter),
			ActorIndex:         c.Index(),
			AttackTag:          attacks.AttackTagNormal,
			ICDTag:             attacks.ICDTagNormalAttack,
			ICDGroup:           attacks.ICDGroupDefault,
			StrikeType:         attacks.StrikeTypeSlash,
			Element:            attributes.Physical,
			Durability:         25,
			Mult:               mult[c.TalentLvlAttack()],
			HitlagFactor:       0.01,
			HitlagHaltFrames:   attackHitlagHaltFrame[c.NormalCounter][i] * 60,
			CanBeDefenseHalted: attackDefHalt[c.NormalCounter][i],
		}
		ap := combat.NewCircleHitOnTarget(
			c.Core.Combat.Player(),
			attackOffsets[c.NormalCounter],
			attackHitboxes[c.NormalCounter][0],
		)
		if c.NormalCounter == 3 {
			ap = combat.NewBoxHitOnTarget(
				c.Core.Combat.Player(),
				attackOffsets[c.NormalCounter],
				attackHitboxes[c.NormalCounter][0],
				attackHitboxes[c.NormalCounter][1],
			)
		}
		c.QueueCharTask(func() {
			c.Core.QueueAttack(ai, ap, 0, 0)
		}, timing.NormalHits[c.NormalCounter][i])
	}

	defer c.AdvanceNormalIndex()

	// normal state
	return action.Info{
		Frames:          frames.NewAttackFunc(c.Character, timing.NormalFrames),
		AnimationLength: timing.NormalFrames[c.NormalCounter][action.InvalidAction],
		CanQueueAfter:   timing.NormalHits[c.NormalCounter][len(timing.NormalHits[c.NormalCounter])-1],
		State:           action.NormalAttackState,
	}, nil
}
