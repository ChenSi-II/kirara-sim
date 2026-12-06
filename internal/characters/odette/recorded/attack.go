package recorded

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

func (c *char) Attack(map[string]int) (action.Info, error) {
	stage := c.NormalCounter
	hits := timing.NormalHits[stage]
	defer c.AdvanceNormalIndex()
	for hit, mult := range attack[stage] {
		ai := info.AttackInfo{
			ActorIndex: c.Index(), Abil: fmt.Sprintf("Normal %d-%d", stage+1, hit+1),
			AttackTag: attacks.AttackTagNormal, ICDTag: attacks.ICDTagNormalAttack,
			ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypeDefault,
			Element: attributes.Physical, Durability: 25, Mult: mult[c.TalentLvlAttack()],
		}
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 1.5), hits[hit], hits[hit])
	}
	return action.Info{
		Frames:          frames.NewAttackFunc(c.Character, timing.NormalFrames),
		AnimationLength: timing.NormalFrames[stage][action.InvalidAction],
		CanQueueAfter:   hits[len(hits)-1],
		State:           action.NormalAttackState,
	}, nil
}
