package ganyu

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

var skillFrames []int

func init() {
	skillFrames = frames.InitAbilSlice(28)
	skillFrames[action.ActionSwap] = 27
}

func (c *char) Skill(p map[string]int) (action.Info, error) {
	ai := info.AttackInfo{
		ActorIndex: c.Index(),
		Abil:       "Ice Lotus",
		AttackTag:  attacks.AttackTagElementalArt,
		ICDTag:     attacks.ICDTagNone,
		ICDGroup:   attacks.ICDGroupDefault,
		StrikeType: attacks.StrikeTypeDefault,
		Element:    attributes.Cryo,
		Durability: 25,
		Mult:       lotus[c.TalentLvlSkill()],
	}

	if c.MinorRite && c.Base.Cons >= 2 {
		c.AddStatBonus("ganyu-c2", attributes.ATKP, .50, 600)
	}
	snap := c.Snapshot(&ai)
	ap := combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 4)
	// flower damage immediately
	c.Core.QueueAttackWithSnap(ai, snap, ap, 13, c.makeParticleCB())
	// flower explosion is after 6 seconds
	flower := &iceLotus{expires: c.Core.F + 373, pos: ap.Shape.Pos()}
	if c.MinorRite {
		if c.cryoCount == 1 {
			c.lotuses = append(c.lotuses, flower)
		} else {
			limit := 2
			if c.Base.Cons >= 2 {
				limit = 3
			}
			c.frostStacks = min(limit, c.frostStacks+1)
		}
	}
	c.Core.Tasks.Add(func() {
		if !flower.consumed {
			c.Core.QueueAttackWithSnap(ai, snap, ap, 0, c.makeParticleCB())
		}
		if len(c.lotuses) > 0 && c.lotuses[0] == flower {
			c.lotuses = c.lotuses[1:]
		}
	}, 373)

	if c.Base.Cons == 6 {
		c.Core.Status.Add(c6Key, 1800)
	}

	c.SetCDWithDelay(action.ActionSkill, 600, 10)

	return action.Info{
		Frames:          frames.NewAbilFunc(skillFrames),
		AnimationLength: skillFrames[action.InvalidAction],
		CanQueueAfter:   skillFrames[action.ActionSwap], // earliest cancel
		State:           action.SkillState,
	}, nil
}

func (c *char) makeParticleCB() info.AttackCBFunc {
	done := false
	return func(a info.AttackCB) {
		if a.Target.Type() != info.TargettableEnemy {
			return
		}
		if done {
			return
		}
		done = true
		c.Core.QueueParticle(c.Base.Key.String(), 2, attributes.Cryo, c.ParticleDelay)
	}
}
