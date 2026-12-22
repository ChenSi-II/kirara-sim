package hutao

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

var burstFrames []int

const burstHitmark = 66

func init() {
	burstFrames = frames.InitAbilSlice(98) // Q -> D/J
	burstFrames[action.ActionAttack] = 97  // Q -> N1
	burstFrames[action.ActionSkill] = 97   // Q -> E
	burstFrames[action.ActionSwap] = 95    // Q -> Swap
}

func (c *char) Burst(p map[string]int) (action.Info, error) {
	ai := info.AttackInfo{
		ActorIndex: c.Index(),
		Abil:       "Spirit Soother",
		AttackTag:  attacks.AttackTagElementalBurst,
		ICDTag:     attacks.ICDTagNone,
		ICDGroup:   attacks.ICDGroupDefault,
		StrikeType: attacks.StrikeTypeDefault,
		Element:    attributes.Pyro,
		Durability: 50,
		Mult:       burst[c.TalentLvlBurst()],
	}
	// Preserve Paramita's cast snapshot when its timer ends during the animation.
	snap := c.Snapshot(&ai)
	area := combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 6)
	low := c.CurrentHPRatio() <= .5
	c.Core.Tasks.Add(func() {
		if c.IsQixuan() {
			low = c.CurrentHPRatio() <= .5
		}
		ratio := regen[c.TalentLvlBurst()]
		if low {
			ai.Abil = "Spirit Soother (Low HP)"
			ai.Mult = burstLow[c.TalentLvlBurst()]
			ratio = regenLow[c.TalentLvlBurst()]
		}
		if c.IsQixuan() && c.Base.Cons >= 4 {
			ai.FlatDmg += 4.50 * snap.Stats.TotalATK()
		}
		heal := info.HealInfo{
			Caller: c.Index(), Target: c.Index(), Message: ai.Abil,
			Src: c.MaxHP() * ratio, Bonus: c.Stat(attributes.Heal),
		}
		hits := 0
		c.Core.QueueAttackWithSnap(ai, snap, area, 0, func(hit info.AttackCB) {
			if hit.Target.Type() != info.TargettableEnemy {
				return
			}
			if c.Base.Cons >= 2 {
				c.applyBB(hit)
			}
			hits++
		})
		// Damage callbacks run at the end of this frame. Count every target
		// before healing so a doubled single-target heal is still one event.
		c.Core.Tasks.Add(func() {
			if c.MinorRite && hits == 1 {
				heal.Src *= 2
			}
			for range min(5, hits) {
				c.Core.Player.Heal(heal)
			}
		}, 0)
	}, burstHitmark)

	c.ConsumeEnergy(68)
	c.SetCDWithDelay(action.ActionBurst, 900, 62)

	return action.Info{
		Frames:          frames.NewAbilFunc(burstFrames),
		AnimationLength: burstFrames[action.InvalidAction],
		CanQueueAfter:   burstFrames[action.ActionSwap], // earliest cancel
		State:           action.BurstState,
	}, nil
}
