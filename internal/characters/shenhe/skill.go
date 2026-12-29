package shenhe

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/glog"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

var (
	skillPressFrames []int
	skillHoldFrames  []int
)

const (
	skillPressCDStart  = 2
	skillPressHitmark  = 4
	skillHoldCDStart   = 31
	skillHoldHitmark   = 33
	holdParticleICDKey = "shenhe-hold-particle-icd"
	quillKey           = "shenhe-quill"
)

func init() {
	// skill (press) -> x
	skillPressFrames = frames.InitAbilSlice(38) // walk
	skillPressFrames[action.ActionAttack] = 27
	skillPressFrames[action.ActionSkill] = 27
	skillPressFrames[action.ActionBurst] = 27
	skillPressFrames[action.ActionDash] = 21
	skillPressFrames[action.ActionJump] = 21
	skillPressFrames[action.ActionSwap] = 27

	// skill (hold) -> x
	// TODO: skill (hold) -> skill (hold) is 52 frames.
	skillHoldFrames = frames.InitAbilSlice(78) // walk
	skillHoldFrames[action.ActionAttack] = 45
	skillHoldFrames[action.ActionSkill] = 45 // assume skill (press)
	skillHoldFrames[action.ActionBurst] = 45
	skillHoldFrames[action.ActionDash] = 38
	skillHoldFrames[action.ActionJump] = 39
	skillHoldFrames[action.ActionSwap] = 44
}

func (c *char) Skill(p map[string]int) (action.Info, error) {
	if p["hold"] != 0 {
		return c.skillHold(), nil
	}
	return c.skillPress(), nil
}

func (c *char) skillPress() action.Info {
	ai := info.AttackInfo{
		ActorIndex:         c.Index(),
		Abil:               "Spring Spirit Summoning (Press)",
		AttackTag:          attacks.AttackTagElementalArt,
		ICDTag:             attacks.ICDTagNone,
		ICDGroup:           attacks.ICDGroupDefault,
		StrikeType:         attacks.StrikeTypeSpear,
		Element:            attributes.Cryo,
		Durability:         25,
		Mult:               skillPress[c.TalentLvlSkill()],
		HitlagFactor:       0.01,
		CanBeDefenseHalted: true,
		IsDeployable:       true,
	}

	c.Core.Tasks.Add(func() {
		snap := c.Snapshot(&ai)
		c.c4(&snap)
		c.Core.QueueAttackWithSnap(
			ai,
			snap,
			combat.NewCircleHit(
				c.Core.Combat.Player(),
				c.Core.Combat.PrimaryTarget(),
				nil,
				0.8,
			),
			0,
			c.makePressParticleCB(),
		)
	}, skillPressHitmark)

	c.Core.Tasks.Add(func() {
		c.applyQuills(false)
	}, skillPressCDStart+1)

	c.SetCDWithDelay(action.ActionSkill, 10*60, skillPressCDStart)

	return action.Info{
		Frames:          frames.NewAbilFunc(skillPressFrames),
		AnimationLength: skillPressFrames[action.InvalidAction],
		CanQueueAfter:   skillPressFrames[action.ActionDash], // earliest cancel
		State:           action.SkillState,
	}
}

func (c *char) makePressParticleCB() info.AttackCBFunc {
	done := false
	return func(a info.AttackCB) {
		if a.Target.Type() != info.TargettableEnemy {
			return
		}
		if done {
			return
		}
		// Skill actually moves you in game - actual catch is anywhere from 90-110 frames, take 100 as an average
		c.Core.QueueParticle(c.Base.Key.String(), 3, attributes.Cryo, c.ParticleDelay)
	}
}

func (c *char) skillHold() action.Info {
	ai := info.AttackInfo{
		ActorIndex: c.Index(),
		Abil:       "Spring Spirit Summoning (Hold)",
		AttackTag:  attacks.AttackTagElementalArt,
		ICDTag:     attacks.ICDTagNone,
		ICDGroup:   attacks.ICDGroupDefault,
		StrikeType: attacks.StrikeTypeSlash,
		Element:    attributes.Cryo,
		Durability: 50,
		Mult:       skillHold[c.TalentLvlSkill()],
	}

	c.Core.Tasks.Add(func() {
		snap := c.Snapshot(&ai)
		c.c4(&snap)
		c.Core.QueueAttackWithSnap(
			ai,
			snap,
			combat.NewCircleHitOnTarget(c.Core.Combat.Player(), info.Point{Y: 1.5}, 4),
			0,
			c.holdParticleCB,
		)
	}, skillHoldHitmark)

	c.Core.Tasks.Add(func() {
		c.applyQuills(true)
	}, skillHoldCDStart+1)

	c.SetCDWithDelay(action.ActionSkill, 15*60, skillHoldCDStart+1)

	return action.Info{
		Frames:          frames.NewAbilFunc(skillHoldFrames),
		AnimationLength: skillHoldFrames[action.InvalidAction],
		CanQueueAfter:   skillHoldFrames[action.ActionDash], // earliest cancel
		State:           action.SkillState,
	}
}

func (c *char) holdParticleCB(a info.AttackCB) {
	if a.Target.Type() != info.TargettableEnemy {
		return
	}
	if c.StatusIsActive(holdParticleICDKey) {
		return
	}
	c.AddStatus(holdParticleICDKey, 0.5*60, true)
	// Particle spawn timing is a bit later than press E
	c.Core.QueueParticle(c.Base.Key.String(), 4, attributes.Cryo, c.ParticleDelay)
}

func (c *char) quillDamageMod() {
	c.Core.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		atk := args[1].(*info.AttackEvent)
		tag := atk.Info.AttackTag
		if atk.Info.SourceIsSim || atk.Info.ActorIndex < 0 || (!tag.IsNormalChargedPlunge() && !tag.IsSkillOrBurst()) {
			return
		}
		char := c.Core.Player.ByIndex(atk.Info.ActorIndex)
		if atk.Info.Element != attributes.Cryo && !(c.MinorRite && char.IsQixuan() && atk.Info.Element == attributes.Hydro) {
			return
		}
		if char.StatusDuration(quillKey) == 0 {
			return
		}
		free := c.Base.Cons >= 6 && (tag == attacks.AttackTagNormal || tag == attacks.AttackTagExtra)
		if char.Tags[quillKey] > 0 || (free && c.IsQixuan()) {
			amt := skillpp[c.TalentLvlSkill()] * c.TotalAtk()
			if !free {
				char.Tags[quillKey]--
			}
			if c.MinorRite && c.Base.Cons >= 6 {
				atk.Snapshot.Stats[attributes.CD] += .80
			}

			if c.Core.Flags.LogDebug {
				c.Core.Log.NewEvent("Shenhe Quill proc dmg add", glog.LogPreDamageMod, atk.Info.ActorIndex).
					Write("before", atk.Info.FlatDmg).
					Write("addition", amt).
					Write("effect_ends_at", char.StatusExpiry(quillKey)).
					Write("quill_left", char.Tags[quillKey])
			}

			atk.Info.FlatDmg += amt
			if c.Base.Cons >= 4 {
				atk.Callbacks = append(atk.Callbacks, c.c4CB)
			}
		}
	}, "shenhe-quill-hook")
}
