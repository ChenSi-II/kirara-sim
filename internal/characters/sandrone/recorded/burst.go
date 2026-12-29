package recorded

import (
	"fmt"

	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

func (c *char) Burst(map[string]int) (action.Info, error) {
	lvl := c.TalentLvlBurst()
	c.AddStatus("sandrone-qed", 99, true)
	for i := 0; i < 3; i++ {
		ai := info.AttackInfo{ActorIndex: c.Index(), Abil: fmt.Sprintf("Prismatic Bombardment %d", i+1), AttackTag: attacks.AttackTagElementalBurst, ICDTag: attacks.ICDTagElementalBurst, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypeDefault, Element: attributes.Cryo, Durability: 25, Mult: burstParam[0][lvl]}
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3), burstBombardmentHitmarks[i], burstBombardmentHitmarks[i])
	}
	// The generated hit list repeats the first three slashes. Use the talent
	// parameters for the ordinary, Stellar-Conduct and Stellar Swirl finishers.
	beam := info.AttackInfo{ActorIndex: c.Index(), Abil: "Convective Inhibition Ray", AttackTag: attacks.AttackTagElementalBurst, ICDTag: attacks.ICDTagElementalBurst, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypeDefault, Element: attributes.Cryo, Durability: 25, Mult: burstParam[1][lvl]}
	if c.SuperconductRadiance() {
		beam.Durability = 0
		beam.AttackTag, beam.ICDTag, beam.Mult = attacks.AttackTagReactionStarSuperconduct, attacks.ICDTagNone, burstParam[2][lvl]
	}
	if c.DiffusionRadiance() {
		beam.Durability = 0
		beam.AttackTag, beam.ICDTag, beam.Mult = attacks.AttackTagDirectStellarSwirl, attacks.ICDTagNone, burstParam[5][lvl]
	}
	if (c.SuperconductRadiance() || c.DiffusionRadiance()) && c.tacticStacks > 0 && c.Core.F < c.tacticExpiry {
		beam.Mult *= 1 + .10*float64(c.tacticStacks)
		c.tacticStacks = 0
	}
	c.Core.QueueAttack(beam, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 4), 180, 180)
	c.SetCD(action.ActionBurst, int(burstParam[3][lvl]*60))
	c.ConsumeEnergy(60)
	// Images 1/6: Q ends at 1.650s, before every damage hit. Do not
	// extend the action to its 3.000s beam hit; see PLACEHOLDER_FRAMES.md.
	f := frames.InitAbilSlice(99)
	return action.Info{Frames: frames.NewAbilFunc(f), AnimationLength: 99, CanQueueAfter: 99, State: action.BurstState}, nil
}
