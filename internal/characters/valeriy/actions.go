package valeriy

import (
	"fmt"
	"math"

	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

// UNMEASURED placeholder animation, hitmarks and barrage cadence. No image
// data exists for this character. See PLACEHOLDER_FRAMES.md.
const normalHit = 18
const normalFrames = 42
const skillHit = 24
const skillFrames = 50
const chargeHit = 30
const chargeFrames = 60
const burstHit = 45
const burstFrames = 90
const barrageInterval = 60

func actionInfo(length int, state action.AnimationState) action.Info {
	return action.Info{Frames: frames.NewAbilFunc(frames.InitAbilSlice(length)), AnimationLength: length, CanQueueAfter: length, State: state}
}
func (c *char) hit(ai info.AttackInfo, delay int, cb ...info.AttackCBFunc) {
	ai.ActorIndex = c.Index()
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3), delay, delay, cb...)
}

func (c *char) Attack(map[string]int) (action.Info, error) {
	i := c.NormalCounter
	c.hit(info.AttackInfo{
		Abil: fmt.Sprintf("Normal %d", i+1), Mult: normalParams[c.TalentLvlAttack()][i],
		AttackTag: attacks.AttackTagNormal, ICDTag: attacks.ICDTagNormalAttack, Element: attributes.Physical, Durability: 25,
	}, normalHit)
	c.AdvanceNormalIndex()
	return actionInfo(normalFrames, action.NormalAttackState), nil
}
func (c *char) Skill(p map[string]int) (action.Info, error) {
	c.SetCD(action.ActionSkill, int(skillParams[c.TalentLvlSkill()][4]*60))
	n := 40.0
	if c.firstSkill && c.Base.Cons >= 1 {
		n *= 2.5
	}
	c.firstSkill = false
	c.gainPotential(n * c.gainFactor())
	c.createShield()
	c.hit(info.AttackInfo{
		Abil: "Bastion Advance", Mult: skillParams[c.TalentLvlSkill()][0], AttackTag: attacks.AttackTagElementalArt,
		ICDTag: attacks.ICDTagElementalArt, Element: attributes.Electro, Durability: 25,
	}, skillHit, c.SkillParticleCB(p))
	if c.Base.Cons >= 2 {
		for _, ch := range c.Core.Player.Chars() {
			m := make([]float64, attributes.EndStatType)
			m[attributes.EM] = 100
			ch.AddStatMod(character.StatMod{Base: modifier.NewBase("valeriy-c2-em", 1080), AffectedStat: attributes.EM, Amount: func() []float64 { return m }})
		}
	}
	return actionInfo(skillFrames, action.SkillState), nil
}
func (c *char) ChargeAttack(map[string]int) (action.Info, error) {
	p := normalParams[c.TalentLvlAttack()]
	if c.potential < 40 {
		c.hit(info.AttackInfo{
			Abil: "Charged Attack", Mult: p[3], AttackTag: attacks.AttackTagExtra,
			ICDTag: attacks.ICDTagExtraAttack, Element: attributes.Physical, Durability: 25,
		}, chargeHit)
	} else {
		spent := c.potential
		c.potential = 0
		c.hit(info.AttackInfo{
			Abil: "Point-Blank Mortar", Mult: p[4], AttackTag: attacks.AttackTagExtra,
			ICDTag: attacks.ICDTagExtraAttack, Element: attributes.Electro, Durability: 25,
		}, chargeHit, c.c6Hit)
		// Orders are granted after the triggering special charged attack.
		c.QueueCharTask(func() {
			c.spent = spent
			c.orders = int(p[8])
			c.ordersUntil = c.Core.F + int(p[9]*60)
			if c.Base.Cons >= 1 && !c.StatusIsActive("valeriy-c1-energy") {
				c.AddEnergy("valeriy-c1", min(15, 6+math.Floor((spent-40)/10)*1.5))
				c.AddStatus("valeriy-c1-energy", 900, false)
			}
		}, chargeHit+1)
	}
	return actionInfo(chargeFrames, action.ChargeAttackState), nil
}
func (c *char) Burst(map[string]int) (action.Info, error) {
	p := burstParams[c.TalentLvlBurst()]
	c.SetCD(action.ActionBurst, int(p[3]*60))
	c.ConsumeEnergy(0)
	c.burstSrc++
	src := c.burstSrc
	c.burstGained = 0
	c.burstUntil = c.Core.F + int(p[2]*60)
	c.hit(info.AttackInfo{
		Abil: "Thunder Barrage", Mult: p[0], AttackTag: attacks.AttackTagElementalBurst,
		ICDTag: attacks.ICDTagElementalBurst, Element: attributes.Electro, Durability: 25,
	}, burstHit)
	shrapnel := info.AttackInfo{
		Abil: "Thunder Shrapnel", Mult: p[1], AttackTag: attacks.AttackTagElementalBurst,
		ICDTag: attacks.ICDTagElementalBurst, ICDGroup: attacks.ICDGroupValeriyBurst,
		Element: attributes.Electro, Durability: 25,
	}
	for d := barrageInterval; d < int(p[2]*60); d += barrageInterval {
		c.QueueCharTask(func() {
			if src == c.burstSrc && c.Core.F < c.burstUntil {
				c.hit(shrapnel, 0, c.c6Hit)
			}
		}, d)
	}
	return actionInfo(burstFrames, action.BurstState), nil
}
func (c *char) LowPlungeAttack(p map[string]int) (action.Info, error)  { return c.plunge(p, false) }
func (c *char) HighPlungeAttack(p map[string]int) (action.Info, error) { return c.plunge(p, true) }
func (c *char) plunge(p map[string]int, high bool) (action.Info, error) {
	c.Core.Player.SetAirborne(player.Grounded)
	v := normalParams[c.TalentLvlAttack()]
	if p["collision"] != 0 {
		c.hit(info.AttackInfo{Abil: "Plunge Collision", Mult: v[10], AttackTag: attacks.AttackTagPlunge, Element: attributes.Physical}, 30)
	}
	idx := 11
	if high {
		idx = 12
	}
	c.hit(info.AttackInfo{Abil: "Plunge", Mult: v[idx], AttackTag: attacks.AttackTagPlunge, Element: attributes.Physical, Durability: 25}, 40)
	return actionInfo(65, action.PlungeAttackState), nil
}
