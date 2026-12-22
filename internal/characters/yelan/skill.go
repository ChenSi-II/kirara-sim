package yelan

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/glog"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

var skillFrames []int

const (
	skillHitmark        = 35
	particleICDKey      = "yelan-particle-icd"
	skillTargetCountTag = "marked"
	skillHoldDuration   = "hold_length" // not yet implemented
)

func init() {
	skillFrames = frames.InitAbilSlice(42)
	skillFrames[action.ActionBurst] = 41
	skillFrames[action.ActionDash] = 41
	skillFrames[action.ActionJump] = 41
	skillFrames[action.ActionSwap] = 40
}

/*
*
Fires off a Lifeline that tractors her in rapidly, entangling and marking opponents along its path.
When her rapid movement ends, the Lifeline will explode, dealing Hydro DMG to the marked opponents based on Yelan's Max HP.
*
*/
func (c *char) Skill(p map[string]int) (action.Info, error) {
	ai := info.AttackInfo{
		ActorIndex: c.Index(),
		Abil:       "Lingering Lifeline",
		AttackTag:  attacks.AttackTagElementalArt,
		ICDTag:     attacks.ICDTagNone,
		ICDGroup:   attacks.ICDGroupDefault,
		StrikeType: attacks.StrikeTypeDefault,
		Element:    attributes.Hydro,
		Durability: 25,
		Mult:       0,
		FlatDmg:    skill[c.TalentLvlSkill()] * c.MaxHP(),
	}

	limit, ok := p[skillTargetCountTag]
	if !ok {
		limit = 1
	}
	c.Core.Tasks.Add(func() {
		marked := 0
		triggered := false
		onHit := func(a info.AttackCB) {
			if triggered || a.Target.Type() != info.TargettableEnemy {
				return
			}
			triggered = true
			if c.IsQixuan() && c.Base.Cons >= 1 {
				for _, m := range c.Core.Player.Chars() {
					m.AddStatBonus("yelan-c1", attributes.EM, 80, 900)
				}
			}
			if c.StatusIsActive(burstKey) {
				c.summonExquisiteThrow()
				c.Core.Log.NewEvent("yelan burst on skill", glog.LogCharacterEvent, c.Index())
			}
		}

		for _, e := range c.Core.Combat.Enemies() {
			if marked >= limit {
				break
			}
			if e == nil || !e.IsAlive() {
				continue
			}
			marked++
			c.Core.Log.NewEvent("marked by Lifeline", glog.LogCharacterEvent, c.Index()).
				Write("target", e.Key())
			c.Core.QueueAttack(ai, combat.NewSingleTargetHit(e.Key()), 1, 1, c.particleCB, onHit)
		}
		if marked == 0 {
			return
		}
		// Roll once when Lifeline explodes. A successful hit one frame later
		// can immediately spend this Breakthrough on a coordinated attack.
		if c.Core.Rand.Float64() < min(1., .34*float64(marked)) {
			c.breakthrough = true
			c.Core.Log.NewEvent("breakthrough state added", glog.LogCharacterEvent, c.Index())
		}
		if c.Base.Cons >= 4 {
			c.applyC4(marked)
		}
	}, skillHitmark)

	c.SetCDWithDelay(action.ActionSkill, 600, skillHitmark-2)

	return action.Info{
		Frames:          frames.NewAbilFunc(skillFrames),
		AnimationLength: skillFrames[action.InvalidAction],
		CanQueueAfter:   skillFrames[action.ActionSwap], // earliest cancel
		State:           action.SkillState,
	}, nil
}

func (c *char) applyC4(marked int) {
	if c.StatusDuration("yelanc4") == 0 {
		c.c4count = 0
	}
	c.c4count = min(4, c.c4count+marked)
	c.AddStatus("yelanc4", 25*60, true)
	perMark := .10
	if c.IsQixuan() {
		perMark = .15
	}
	bonus := attributes.Stats{attributes.HPP: float64(c.c4count) * perMark}
	c.Core.Log.NewEvent("c4 activated", glog.LogCharacterEvent, c.Index()).
		Write("enemies count", c.c4count)
	for _, char := range c.Core.Player.Chars() {
		char.AddStatMod(character.StatMod{
			Base:         modifier.NewBaseWithHitlag("yelan-c4", 25*60),
			AffectedStat: attributes.HPP,
			Amount: func() []float64 {
				return bonus[:]
			},
		})
	}
}

func (c *char) particleCB(a info.AttackCB) {
	if a.Target.Type() != info.TargettableEnemy {
		return
	}
	if c.StatusIsActive(particleICDKey) {
		return
	}
	c.AddStatus(particleICDKey, 0.3*60, true)
	c.Core.QueueParticle(c.Base.Key.String(), 4, attributes.Hydro, c.ParticleDelay) // TODO: this used to be 82?
}
