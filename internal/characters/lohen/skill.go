package lohen

import (
	"fmt"

	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

const masterstrokeKey = "lohen-masterstroke"

func (c *char) Skill(map[string]int) (action.Info, error) {
	if c.StatusIsActive(masterstrokeKey) && c.joy >= 100 {
		return c.etchedIntoBoneAndSoul()
	}
	lvl := c.TalentLvlSkill()
	c.joy, c.will, c.etchedUses = 0, 0, 0
	if !c.StatusIsActive("lohen-c3-cooldown") {
		momentumDur := 9 * 60
		for _, ch := range c.Core.Player.Chars() {
			if ch.Index() == c.Index() {
				continue
			}
			if ch.TalentLvlAttack() >= lvl || ch.TalentLvlSkill() >= lvl || ch.TalentLvlBurst() >= lvl {
				momentumDur += 6 * 60
				break
			}
		}
		c.AddStatus(c3MomentumKey, momentumDur, true)
		c.AddStatus("lohen-c3-cooldown", 18*60, true)
	}
	dur := int(skillParam[11][lvl] * 60)
	c.AddStatus(masterstrokeKey, dur, true)
	if c.Base.Cons >= 4 {
		if c.Energy < c.EnergyMax {
			c.AddEnergy("lohen-c4", 15)
		} else {
			c.AddStatus("lohen-c4-refund", 15*60, true)
		}
	}
	c.SetCD(action.ActionSkill, int(skillParam[18][lvl]*60))
	// Image 8: E -> attack/charge starts at 0.350s. Other transitions
	// provisionally share that value; see PLACEHOLDER_FRAMES.md.
	f := frames.InitAbilSlice(21)
	return action.Info{Frames: frames.NewAbilFunc(f), AnimationLength: 21, CanQueueAfter: 21, State: action.SkillState}, nil
}

func (c *char) etchedIntoBoneAndSoul() (action.Info, error) {
	lvl := c.skillLevel()
	will := c.will
	bonus := skillParam[17][lvl] * float64(will)
	for i := 0; i < 4; i++ {
		ai := info.AttackInfo{ActorIndex: c.Index(), Abil: fmt.Sprintf("Etched Into Bone and Soul %d", i+1), AttackTag: attacks.AttackTagElementalArt, ICDTag: attacks.ICDTagElementalArt, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypePierce, Element: attributes.Cryo, Durability: 25, Mult: skillParam[16][lvl], BaseDmgBonus: bonus}
		if c.Base.Cons >= 6 {
			ai.FlatDmg += 0
		}
		cb := c.etchedHit
		if i > 0 {
			cb = nil
		}
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3), etchedHitmarks[i], etchedHitmarks[i], cb, func(hit info.AttackCB) {
			if hit.Target.Type() == info.TargettableEnemy {
				c.hexereiBuff(will)
			}
		})
	}
	c.joy = 0
	c.etchedUses++
	if c.Base.Cons >= 6 {
		c.joy = 100
	} else {
		c.will = 0
	}
	if c.Base.Cons >= 2 {
		c.evilsbane = true
	}
	// Image 8: the special E ends at 1.166s (70f).
	f := frames.InitAbilSlice(70)
	return action.Info{Frames: frames.NewAbilFunc(f), AnimationLength: 70, CanQueueAfter: 70, State: action.SkillState}, nil
}

func (c *char) attackElement() attributes.Element {
	if c.StatusIsActive(masterstrokeKey) {
		return attributes.Cryo
	}
	return attributes.Physical
}

func (c *char) maxEtchedUses() int {
	if c.Base.Cons >= 6 {
		return 5
	}
	return 3
}

func (c *char) masterstrokeHit(a info.AttackCB) {
	if a.Target.Type() != info.TargettableEnemy || !c.StatusIsActive(masterstrokeKey) {
		return
	}
	if c.etchedUses < c.maxEtchedUses() && !c.StatusIsActive("lohen-joy-icd") {
		c.joy = min(100, c.joy+int(skillParam[12][c.skillLevel()]))
		c.AddStatus("lohen-joy-icd", 6, true)
	}
	if c.evilsbane && c.Base.Cons >= 2 {
		c.evilsbane = false
		ai := info.AttackInfo{ActorIndex: c.Index(), Abil: "Evilsbane Blade", AttackTag: attacks.AttackTagElementalArt, ICDTag: attacks.ICDTagNone, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypePierce, Element: attributes.Cryo, Mult: 5}
		// Image 8: the C2 hit at .583s follows EA1 at .550s by 2f.
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3), 2, 2)
		for _, ch := range c.Core.Player.Chars() {
			if ch.Index() == c.Index() {
				continue
			}
			buff := make([]float64, attributes.EndStatType)
			buff[attributes.EM] = 200
			ch.AddStatMod(character.StatMod{Base: modifier.NewBaseWithHitlag("lohen-c2-em", 8*60), AffectedStat: attributes.EM, Amount: func() []float64 { return buff }})
		}
	}
}

func (c *char) etchedHit(a info.AttackCB) {
	if a.Target.Type() == info.TargettableEnemy && !c.StatusIsActive("lohen-particle-icd") {
		c.AddStatus("lohen-particle-icd", 5*60, true)
		c.Core.QueueParticle(c.Base.Key.String(), 4, attributes.Cryo, c.ParticleDelay)
	}
	if c.Base.Cons >= 6 && a.Target.Type() == info.TargettableEnemy {
		if c.c6ExtendReady && !c.StatusIsActive("lohen-c6-extend-icd") {
			c.AddStatus("lohen-c6-extend-icd", 7*60, true)
			if c.StatusIsActive(masterstrokeKey) {
				c.AddStatus(masterstrokeKey, c.StatusDuration(masterstrokeKey)+75, true)
			}
		}
		c.c6ExtendReady = true
	}
}
