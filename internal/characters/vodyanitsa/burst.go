package vodyanitsa

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

// Timings are from user image 3: damage at 1.700s, action end at 1.750s.
// See PLACEHOLDER_FRAMES.md; earlier cancel points remain unmeasured.
func (c *char) Burst(map[string]int) (action.Info, error) {
	mult := burst[c.TalentLvlBurst()]
	if c.StatusIsActive(microphoneKey) {
		// The song bonus scales with Q level (48% at Lv1, 86.4% at Lv10).
		mult *= 1 + .48*mult/burst[0]
	}
	ai := info.AttackInfo{ActorIndex: c.Index(), Abil: "Water Nymph Aria", AttackTag: attacks.AttackTagElementalBurst, ICDTag: attacks.ICDTagNone, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypeDefault, Element: attributes.Hydro, Durability: 50, UseHP: true, Mult: mult}
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 5), burstHitmark, burstHitmark)
	c.SetCDWithDelay(action.ActionBurst, 15*60, burstCDDelay)
	c.ConsumeEnergy(60)
	f := frames.InitAbilSlice(burstLength)
	return action.Info{Frames: frames.NewAbilFunc(f), AnimationLength: burstLength, CanQueueAfter: burstLength, State: action.BurstState}, nil
}
