package anastasya

import (
	"fmt"
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player"
)

// Unmeasured timings are intentionally centralized here.
const normalHit = 18
const normalFrames = 42
const skillHit = 24
const skillFrames = 60
const burstHit = 45
const burstFrames = 90
const releaseFrames = 90

func anim(n int, s action.AnimationState) action.Info {
	return action.Info{Frames: frames.NewAbilFunc(frames.InitAbilSlice(n)), AnimationLength: n, CanQueueAfter: n, State: s}
}
func (c *char) hit(name string, mult float64, tag attacks.AttackTag, ele attributes.Element, delay int, gloryBonus bool) {
	if gloryBonus && c.Core.F < c.c2GloryUntil {
		mult *= 1.3
	}
	ai := info.AttackInfo{ActorIndex: c.Index(), Abil: name, Mult: mult, AttackTag: tag, Element: ele, IgnoreInfusion: ele == attributes.Cryo, ICDTag: attacks.ICDTagElementalArt, ICDGroup: attacks.ICDGroupDefault, Durability: 25}
	if tag.IsStellar() {
		ai.ICDTag = attacks.ICDTagNone
		ai.Durability = 0
	}
	if tag == attacks.AttackTagNormal {
		ai.ICDTag = attacks.ICDTagNormalAttack
	}
	if tag == attacks.AttackTagElementalBurst {
		ai.ICDTag = attacks.ICDTagElementalBurst
	}
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 4), delay, delay)
}
func (c *char) stellarHit(name string, conduct, swirl float64, delay int, gloryBonus bool) {
	tag := attacks.AttackTagDirectStellarConduct
	mult := conduct
	if c.DiffusionRadiance() {
		tag = attacks.AttackTagDirectStellarSwirl
		mult = swirl
	}
	c.hit(name, mult, tag, attributes.Cryo, delay, gloryBonus)
}
func (c *char) Attack(map[string]int) (action.Info, error) {
	i := c.NormalCounter
	if c.glory {
		p := skillParams[c.TalentLvlSkill()]
		count := []int{1, 2, 1, 3, 3}[i]
		for j := 0; j < count; j++ {
			delay := normalHit + j*6
			if j == count-1 && c.StellarRadiance() {
				c.stellarHit(fmt.Sprintf("Glory Normal %d Stellar", i+1), p[10+i*2], p[11+i*2], delay, true)
			} else {
				c.hit(fmt.Sprintf("Glory Normal %d", i+1), p[5+i], attacks.AttackTagNormal, attributes.Cryo, delay, true)
			}
		}
		if c.burstGlory && c.paused {
			c.shortenSeals()
		}
	} else {
		count := []int{1, 1, 2, 3, 1}[i]
		for j := 0; j < count; j++ {
			c.hit(fmt.Sprintf("Normal %d", i+1), normalParams[c.TalentLvlAttack()][i], attacks.AttackTagNormal, attributes.Physical, normalHit+j*6, true)
		}
	}
	c.AdvanceNormalIndex()
	return anim(normalFrames, action.NormalAttackState), nil
}
func (c *char) Skill(p map[string]int) (action.Info, error) {
	if p["hold"] == 0 {
		if c.releaseAvailable() {
			for i := range c.Core.Player.Chars() {
				if i != c.Index() && c.releaseUntil[i] > c.Core.F {
					c.releaseUntil[i] = 0
					break
				}
			}
			return c.annihilation(1, false), nil
		}
		if c.c6Glory && c.Core.F < c.c6Until {
			c.c6Glory = false
			c.c6OwnAllHonors = true
			for i := range c.Core.Player.Chars() {
				if c.sealedUntil[i] > c.Core.F {
					c.c6OwnAllHonors = false
				}
			}
			c.stellarHit("Annihilation C6", burstParams[c.TalentLvlBurst()][13]*2.5, burstParams[c.TalentLvlBurst()][14]*2.5, skillHit, true)
			// Honor aggregation is evaluated at the scheduled hit, then removed.
			c.QueueCharTask(func() { c.c6OwnAllHonors = false }, skillHit+1)
			return anim(skillFrames, action.SkillState), nil
		}
	}
	c.glory = p["hold"] != 0
	c.releaseStage = 0
	c.paused = false
	c.burstUntil = 0
	for i := range c.Core.Player.Chars() {
		c.sealedUntil[i] = 0
		c.releaseUntil[i] = 0
		c.shareUntil[i] = 0
	}
	v := skillParams[c.TalentLvlSkill()]
	idx := 0
	if c.glory {
		idx = 1
		c.blessingRemaining = int(v[21] * 60)
		c.crownRemaining = 0
	} else {
		c.blessingRemaining = 0
		c.crownRemaining = int(v[20] * 60)
		c.crownNext = c.Core.F + 120
	}
	c.hit("Polestar Judgment", v[idx], attacks.AttackTagElementalArt, attributes.Cryo, skillHit, false)
	c.SetCD(action.ActionSkill, int(v[22]*60))
	if c.Base.Ascension >= 1 {
		c.honorUntil = c.Core.F + 1200
	}
	if c.Base.Cons >= 2 {
		if c.glory {
			c.c2GloryUntil = c.Core.F + 900
		} else {
			c.c2MercyUntil = c.Core.F + 1800
		}
	}
	if c.Base.Cons >= 6 && c.Core.F >= c.c6Ready {
		c.c6Ready = c.Core.F + 900
		c.c6Until = c.Core.F + 1800
		c.c6Mercy = !c.glory
		c.c6Glory = c.glory
	}
	return anim(skillFrames, action.SkillState), nil
}
func (c *char) crownAttack() {
	p := skillParams[c.TalentLvlSkill()]
	c.hit("Crown Cryo 1", p[2], attacks.AttackTagElementalArt, attributes.Cryo, 0, false)
	if c.StellarRadiance() {
		c.stellarHit("Crown Stellar", p[3], p[4], 6, false)
	} else {
		c.hit("Crown Cryo 2", p[2], attacks.AttackTagElementalArt, attributes.Cryo, 6, false)
	}
	if c.paused && !c.burstGlory {
		q := burstParams[c.TalentLvlBurst()]
		c.stellarHit("Crown Burst Extra", q[2], q[3], 12, false)
	}
}
func (c *char) Burst(map[string]int) (action.Info, error) {
	p := burstParams[c.TalentLvlBurst()]
	c.ConsumeEnergy(0)
	c.SetCD(action.ActionBurst, int(p[17]*60))
	c.burstGlory = c.glory
	c.paused = true
	c.releaseStage = 0
	idx := 15
	if c.glory {
		idx = 16
	}
	c.burstUntil = c.Core.F + int(p[idx]*60)
	if c.glory {
		c.stellarHit("End of Endless Night", p[6], p[7], burstHit, true)
		for i := range c.Core.Player.Chars() {
			if i != c.Index() {
				c.seal(i, int(p[idx]*60))
			}
		}
	} else {
		c.hit("To the New World", p[0], attacks.AttackTagElementalBurst, attributes.Cryo, burstHit, false)
	}
	return anim(burstFrames, action.BurstState), nil
}
func (c *char) triumph(mult float64) {
	p := burstParams[c.TalentLvlBurst()]
	c.stellarHit("Stellar Edict Triumph", p[4]*mult, p[5]*mult, skillHit, false)
}
func (c *char) annihilation(mult float64, thirdOnly bool) action.Info {
	p := burstParams[c.TalentLvlBurst()]
	c.releaseStage++
	c.chainUntil = c.Core.F + c.releaseWindow
	if thirdOnly {
		c.releaseStage = 3
	}
	stage := c.releaseStage
	switch stage {
	case 1:
		for j := 0; j < 5; j++ {
			c.hit("Annihilation 1 Cryo", p[8]*mult, attacks.AttackTagElementalArt, attributes.Cryo, 12+j*10, true)
		}
		c.stellarHit("Annihilation 1 Stellar", p[9]*mult, p[10]*mult, 66, true)
	case 2:
		c.stellarHit("Annihilation 2 Stellar", p[11]*mult, p[12]*mult, skillHit, true)
	case 3:
		c.stellarHit("Annihilation 3 Stellar", p[13]*mult, p[14]*mult, 60, true)
		// The blessing remains paused until the third attack, not its input frame.
		c.QueueCharTask(func() {
			c.resume()
			for i := range c.Core.Player.Chars() {
				c.releaseUntil[i] = 0
			}
		}, 60)
	}
	return anim(releaseFrames, action.SkillState)
}
func (c *char) Aimed(p map[string]int) (action.Info, error) {
	if c.glory {
		return action.Info{}, fmt.Errorf("Glory prevents aimed shots")
	}
	idx := 5
	ele := attributes.Physical
	if p["hold"] != 0 {
		idx = 6
		ele = attributes.Cryo
	}
	c.hit("Aimed Shot", normalParams[c.TalentLvlAttack()][idx], attacks.AttackTagExtra, ele, 30, false)
	return anim(60, action.AimState), nil
}
func (c *char) ChargeAttack(p map[string]int) (action.Info, error) {
	return c.Aimed(map[string]int{"hold": 1})
}
func (c *char) plunge(p map[string]int, high bool) (action.Info, error) {
	c.Core.Player.SetAirborne(player.Grounded)
	v := normalParams[c.TalentLvlAttack()]
	if p["collision"] != 0 {
		c.hit("Plunge Collision", v[7], attacks.AttackTagPlunge, attributes.Physical, 30, false)
	}
	idx := 8
	if high {
		idx = 9
	}
	c.hit("Plunge", v[idx], attacks.AttackTagPlunge, attributes.Physical, 40, false)
	return anim(65, action.PlungeAttackState), nil
}
func (c *char) LowPlungeAttack(p map[string]int) (action.Info, error)  { return c.plunge(p, false) }
func (c *char) HighPlungeAttack(p map[string]int) (action.Info, error) { return c.plunge(p, true) }
