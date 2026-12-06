package odette

import (
	"github.com/genshinsim/gcsim/internal/characters/odette/timing"
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

func (c *char) ChargeAttack(p map[string]int) (action.Info, error) {
	ai := info.AttackInfo{
		Abil:       "Charge",
		ActorIndex: c.Index(),
		AttackTag:  attacks.AttackTagExtra,
		ICDTag:     attacks.ICDTagNormalAttack,
		ICDGroup:   attacks.ICDGroupDefault,
		StrikeType: attacks.StrikeTypeSlash,
		Element:    attributes.Physical,
		Durability: 25,
		Mult:       charge[c.TalentLvlAttack()],
	}

	c.Core.QueueAttack(
		ai,
		combat.NewBoxHit(
			c.Core.Combat.Player(),
			c.Core.Combat.PrimaryTarget(),
			info.Point{X: -0.2, Y: -0.6},
			3.3,
			4.8,
		),
		timing.ChargeHit,
		timing.ChargeHit,
	)

	return action.Info{
		Frames:          frames.NewAbilFunc(timing.ChargeFrames),
		AnimationLength: timing.ChargeFrames[action.InvalidAction],
		CanQueueAfter:   timing.ChargeHit,
		State:           action.ChargeAttackState,
	}, nil
}
