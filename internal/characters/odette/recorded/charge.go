package recorded

import (
	"github.com/genshinsim/gcsim/internal/characters/odette/timing"
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

func (c *char) ChargeAttack(map[string]int) (action.Info, error) {
	for _, mult := range charge {
		ai := info.AttackInfo{
			ActorIndex: c.Index(), Abil: "Charged Attack", AttackTag: attacks.AttackTagExtra,
			ICDTag: attacks.ICDTagNormalAttack, ICDGroup: attacks.ICDGroupDefault,
			StrikeType: attacks.StrikeTypeDefault, Element: attributes.Physical,
			Durability: 25, Mult: mult[c.TalentLvlAttack()],
		}
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 2), timing.ChargeHit, timing.ChargeHit)
	}
	return action.Info{
		Frames:          frames.NewAbilFunc(timing.ChargeFrames),
		AnimationLength: timing.ChargeFrames[action.InvalidAction],
		CanQueueAfter:   timing.ChargeHit,
		State:           action.ChargeAttackState,
	}, nil
}
