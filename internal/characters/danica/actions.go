package danica

import (
	"errors"
	"fmt"

	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player"
)

// Timing and geometry are provisional. All talent coefficients are from 7.2.54.
const (
	normalHit    = 18
	normalLength = 42
	skillHit     = 24
	skillLength  = 60
	burstLength  = 90
)

func animation(n int, state action.AnimationState) action.Info {
	return action.Info{Frames: frames.NewAbilFunc(frames.InitAbilSlice(n)), AnimationLength: n, CanQueueAfter: n, State: state}
}
func (c *char) hit(ai info.AttackInfo, delay int, cb ...info.AttackCBFunc) {
	ai.ActorIndex = c.Index()
	ai.StrikeType = attacks.StrikeTypeBlunt
	ai.IgnoreInfusion = ai.Element == attributes.Electro
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 4), delay, delay, cb...)
}

func (c *char) anchorHit(name string, mult float64, delay int, cb ...info.AttackCBFunc) {
	c.hit(info.AttackInfo{
		Abil: name, Mult: mult, AttackTag: attacks.AttackTagElementalArt,
		Element: attributes.Electro, Durability: 25, ICDTag: attacks.ICDTagElementalArt,
	}, delay, cb...)
}

func (c *char) stellarHit(name string, mult float64, delay int) {
	c.hit(info.AttackInfo{
		Abil: name, Mult: mult, AttackTag: attacks.AttackTagDirectStellarConduct,
		Element: attributes.Electro, Durability: 0, ICDTag: attacks.ICDTagNone,
	}, delay)
}

func (c *char) Attack(map[string]int) (action.Info, error) {
	i := c.NormalCounter
	anchor := c.anchored()
	if anchor && c.mode == cleaner {
		i = max(i, min(3, c.sweeps))
	}
	ai := info.AttackInfo{
		Abil: fmt.Sprintf("Normal %d", i+1), Mult: normal[c.TalentLvlAttack()][i],
		AttackTag: attacks.AttackTagNormal, Element: attributes.Physical,
	}
	if anchor {
		ai.Mult = skill[c.TalentLvlSkill()][6+i]
		ai.Element = attributes.Electro
		ai.Durability = 25
		ai.ICDTag = attacks.ICDTagNormalAttack
	}
	added := false
	gain := func(cb info.AttackCB) {
		if !added && anchor && c.anchored() && c.mode != guard && cb.Target.Type() == info.TargettableEnemy {
			added = true
			gain := 25
			if c.Base.Ascension >= 4 {
				gain += 25 * min(3, c.sweeps)
			}
			c.resolve = min(100, c.resolve+gain)
		}
	}
	hits := 1
	if i == 2 {
		hits = 2
	}
	for n := 0; n < hits; n++ {
		c.hit(ai, frames.AtkSpdAdjust(normalHit+6*n, c.Stat(attributes.AtkSpd)), gain)
	}
	c.NormalCounter = i
	c.AdvanceNormalIndex()
	length := frames.AtkSpdAdjust(normalLength, c.Stat(attributes.AtkSpd))
	return animation(length, action.NormalAttackState), nil
}
func (c *char) Skill(params map[string]int) (action.Info, error) {
	switch {
	case c.openingGuard:
		c.specialGuard()
	case c.canSweep():
		c.specialSweep(1)
	default:
		if !c.anchored() {
			c.resetAnchor()
		}
		p := skill[c.TalentLvlSkill()]
		c.anchorHit("Cleansing Anchor", p[0], skillHit, c.SkillParticleCB(params))
		c.SetCD(action.ActionSkill, int(p[12]*60))
	}
	return animation(skillLength, action.SkillState), nil
}
func (c *char) Burst(map[string]int) (action.Info, error) {
	p := burst[c.TalentLvlBurst()]
	c.burstUntil = c.Core.F + int(p[8]*60)
	c.burstResolveGranted = false
	c.grantBurstResolve()
	// Lunaris 7.2.54 specifies the gauge by hit number. A missed hit must
	// not shift the sequence or put the next nonzero hit on standard ICD.
	gauges := [...]info.Durability{25, 0, 25, 0, 25}
	for i, m := range [...]float64{p[0], p[2], p[2], p[2], p[3]} {
		delay := 30 + i*10
		c.hit(info.AttackInfo{
			Abil: "Purifying Ceremonial Guard", Mult: m, AttackTag: attacks.AttackTagElementalBurst,
			Element: attributes.Electro, Durability: gauges[i], ICDTag: attacks.ICDTagNone,
		}, delay)
		if c.radiance() && (i == 0 || i == 4) {
			mult := p[1]
			if i == 4 {
				mult = p[4]
			}
			c.stellarHit("Purifying Ceremonial Guard (Stellar)", mult, delay)
		}
	}
	c.SetCD(action.ActionBurst, int(p[9]*60))
	c.ConsumeEnergy(0)
	return animation(burstLength, action.BurstState), nil
}
func (c *char) ActionStam(a action.Action, p map[string]int) float64 {
	if a == action.ActionCharge && !c.anchored() {
		return normal[c.TalentLvlAttack()][6] * float64(max(1, min(10, p["hits"]))) / 2
	}
	return c.Character.ActionStam(a, p)
}
func (c *char) ChargeAttack(p map[string]int) (action.Info, error) {
	if c.Core.F < c.orderUntil {
		c.Core.Events.Emit(event.OnSkill)
		c.orderUntil = 0
		for i := range c.songs {
			c.songs[i] = 10
		}
		c.specialSweep(1.5)
		return animation(skillLength, action.SkillState), nil
	}
	if c.anchored() {
		return action.Info{}, errors.New("Danica cannot charge while the anchor is active")
	}
	v := normal[c.TalentLvlAttack()]
	hits := max(1, min(p["hits"], 10))
	for i := 0; i < hits; i++ {
		c.hit(info.AttackInfo{Abil: "Charged slash", Mult: v[4], AttackTag: attacks.AttackTagExtra, Element: attributes.Physical}, 18+30*i)
	}
	c.hit(info.AttackInfo{Abil: "Charged finisher", Mult: v[5], AttackTag: attacks.AttackTagExtra, Element: attributes.Physical}, 30+30*hits)
	return animation(42+30*hits, action.ChargeAttackState), nil
}
func (c *char) plunge(p map[string]int, idx int) (action.Info, error) {
	if c.anchored() {
		return action.Info{}, errors.New("Danica cannot plunge while the anchor is active")
	}
	c.Core.Player.SetAirborne(player.Grounded)
	v := normal[c.TalentLvlAttack()]
	if p["collision"] != 0 {
		c.hit(info.AttackInfo{Abil: "Plunge collision", Mult: v[8], AttackTag: attacks.AttackTagPlunge, Element: attributes.Physical}, 30)
	}
	c.hit(info.AttackInfo{Abil: "Plunge", Mult: v[idx], AttackTag: attacks.AttackTagPlunge, Element: attributes.Physical, Durability: 25}, 40)
	return animation(65, action.PlungeAttackState), nil
}
func (c *char) LowPlungeAttack(p map[string]int) (action.Info, error)  { return c.plunge(p, 9) }
func (c *char) HighPlungeAttack(p map[string]int) (action.Info, error) { return c.plunge(p, 10) }
