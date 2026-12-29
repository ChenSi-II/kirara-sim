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

// The ordinary bow string has no measured timeline.
const normalHit = 18
const normalFrames = 42

func anim(n int, s action.AnimationState) action.Info {
	return action.Info{Frames: frames.NewAbilFunc(frames.InitAbilSlice(n)), AnimationLength: n, CanQueueAfter: n, State: s}
}
func (c *char) hit(ai info.AttackInfo, delay int, gloryBonus bool, cb ...info.AttackCBFunc) {
	ai.ActorIndex = c.Index()
	ai.IgnoreInfusion = ai.Element == attributes.Cryo
	if gloryBonus && c.Core.F < c.c2GloryUntil {
		ai.Mult *= 1.3
	}
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 4), delay, delay, cb...)
}

func (c *char) stellarHit(name string, conduct, swirl float64, delay int, gloryBonus bool) {
	tag := attacks.AttackTagDirectStellarConduct
	mult := conduct
	if c.DiffusionRadiance() {
		tag = attacks.AttackTagDirectStellarSwirl
		mult = swirl
	}
	// Radiance replaces a hit. Stellar damage never advances the Cryo counter.
	c.hit(info.AttackInfo{
		Abil: name, Mult: mult, AttackTag: tag, Element: attributes.Cryo,
		Durability: 0, ICDTag: attacks.ICDTagNone,
	}, delay, gloryBonus)
}

func (c *char) Attack(map[string]int) (action.Info, error) {
	i := c.NormalCounter
	if c.glory {
		p := skillParams[c.TalentLvlSkill()]
		for j, delay := range gloryHits[i] {
			if j == len(gloryHits[i])-1 && c.StellarRadiance() {
				c.stellarHit(fmt.Sprintf("Glory Normal %d Stellar", i+1), p[10+i*2], p[11+i*2], delay, true)
			} else {
				c.hit(info.AttackInfo{
					Abil: fmt.Sprintf("Glory Normal %d", i+1), Mult: p[5+i], AttackTag: attacks.AttackTagNormal,
					Element: attributes.Cryo, Durability: 25,
					ICDTag: attacks.ICDTagNormalAttack, ICDGroup: attacks.ICDGroupAnastasyaGlory,
				}, delay, true)
			}
		}
		if c.burstGlory && c.paused {
			reduction := glorySealReduction[i]
			if c.overrideReduction {
				reduction = c.sealReduction
			}
			c.shortenSeals(reduction)
		}
		c.AdvanceNormalIndex()
		a := anim(gloryLengths[i], action.NormalAttackState)
		cancel := gloryReleaseCancel[i]
		if i == 0 {
			cancel = firstNormalToRelease[min(c.releaseStage, 2)]
		}
		a.CanQueueAfter = cancel
		a.Frames = func(next action.Action) int {
			if (next == action.ActionSwap || next == action.ActionSkill) && (c.releaseAvailable() || (c.c6Glory && c.Core.F < c.c6Until)) {
				if i == 0 && !c.releaseAvailable() {
					return firstNormalToRelease[2]
				}
				return cancel
			}
			if next == action.ActionDash && i > 0 {
				if i == 4 {
					return gloryHits[i][2]
				}
				return cancel
			}
			return gloryLengths[i]
		}
		return a, nil
	} else {
		count := []int{1, 1, 2, 3, 1}[i]
		for j := 0; j < count; j++ {
			c.hit(info.AttackInfo{
				Abil: fmt.Sprintf("Normal %d", i+1), Mult: normalParams[c.TalentLvlAttack()][i],
				AttackTag: attacks.AttackTagNormal, Element: attributes.Physical,
				ICDTag: attacks.ICDTagNormalAttack, Durability: 25,
			}, normalHit+j*6, true)
		}
	}
	c.AdvanceNormalIndex()
	return anim(normalFrames, action.NormalAttackState), nil
}
func (c *char) Skill(p map[string]int) (action.Info, error) {
	if p["hold"] == 0 {
		if c.releaseAvailable() {
			return c.annihilation(), nil
		}
		if c.c6Glory && c.Core.F < c.c6Until {
			c.c6Glory = false
			c.c6OwnAllHonors = true
			for i := range c.Core.Player.Chars() {
				if c.sealedUntil[i] > c.sealFrame() {
					c.c6OwnAllHonors = false
				}
			}
			c.stellarHit("Annihilation C6", burstParams[c.TalentLvlBurst()][13]*2.5, burstParams[c.TalentLvlBurst()][14]*2.5, annihilationHits[2], true)
			// Honor aggregation is evaluated at the scheduled hit, then removed.
			c.QueueCharTask(func() { c.c6OwnAllHonors = false }, annihilationHits[2]+1)
			return anim(annihilationLengths[2], action.SkillState), nil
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
	idx, hit, length := 0, mercySkillHit, mercySkillLength
	if c.glory {
		hit, length = glorySkillHit, glorySkillLength
		idx = 1
		c.blessingRemaining = int(v[21] * 60)
		c.crownRemaining = 0
	} else {
		c.blessingRemaining = 0
		c.crownRemaining = int(v[20]*60) + crownHits[0] - crownInterval
		c.crownIndex = 0
		c.crownNext = c.Core.F + crownHits[0]
	}
	c.hit(info.AttackInfo{
		Abil: "Polestar Judgment", Mult: v[idx], AttackTag: attacks.AttackTagElementalArt,
		Element: attributes.Cryo, Durability: 25, ICDTag: attacks.ICDTagNone,
	}, hit, false, c.SkillParticleCBWithICD(p, 5, 15*60))
	c.SetCDWithDelay(action.ActionSkill, int(v[22]*60), skillCDDelay)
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
	a := anim(length, action.SkillState)
	if !c.glory {
		a.CanQueueAfter = mercyToBurst
		a.Frames = func(next action.Action) int {
			if next == action.ActionBurst {
				return mercyToBurst
			}
			return length
		}
	}
	return a, nil
}
func (c *char) crownAttack() {
	p := skillParams[c.TalentLvlSkill()]
	ai := info.AttackInfo{
		Abil: "Crown Cryo 1", Mult: p[2], AttackTag: attacks.AttackTagElementalArt,
		Element: attributes.Cryo, Durability: 25,
		ICDTag: attacks.ICDTagElementalArt, ICDGroup: attacks.ICDGroupAnastasyaCrown,
	}
	c.hit(ai, 0, false)
	if c.StellarRadiance() {
		c.stellarHit("Crown Stellar", p[3], p[4], crownSecond, false)
	} else {
		ai.Abil = "Crown Cryo 2"
		c.hit(ai, crownSecond, false)
	}
	if c.paused && !c.burstGlory {
		q := burstParams[c.TalentLvlBurst()]
		c.stellarHit("Crown Burst Extra", q[2], q[3], crownExtra, false)
	}
}
func (c *char) Burst(map[string]int) (action.Info, error) {
	p := burstParams[c.TalentLvlBurst()]
	c.ConsumeEnergy(0)

	c.burstGlory = c.glory
	c.paused = true
	c.releaseStage = 0
	if c.glory {
		c.SetCD(action.ActionBurst, int(p[17]*60))
		c.burstUntil = c.sealFrame() + gloryBurstDuration
		c.stellarHit("End of Endless Night", p[6], p[7], gloryBurstHit, true)
		for i := range c.Core.Player.Chars() {
			if i != c.Index() {
				c.seal(i, glorySeal)
			}
		}
		return anim(gloryBurstLength, action.BurstState), nil
	}
	c.SetCDWithDelay(action.ActionBurst, int(p[17]*60), mercyBurstCDDelay)
	c.burstUntil = c.Core.F + mercyBuffDuration
	c.mercyBuffUntil = c.burstUntil
	c.hit(info.AttackInfo{
		Abil: "To the New World", Mult: p[0], AttackTag: attacks.AttackTagElementalBurst,
		Element: attributes.Cryo, Durability: 25, ICDTag: attacks.ICDTagNone,
	}, mercyBurstHit, false)
	return anim(mercyBurstLength, action.BurstState), nil
}

func (c *char) Dash(p map[string]int) (action.Info, error) {
	a, err := c.Character.Dash(p)
	if err == nil && c.glory {
		jump := a.Frames(action.ActionJump)
		a.AnimationLength = gloryDash
		a.Frames = func(next action.Action) int {
			if next == action.ActionJump {
				return jump
			}
			return gloryDash
		}
	}
	return a, err
}

func (c *char) triumph(mult float64) {
	p := burstParams[c.TalentLvlBurst()]
	c.stellarHit("Stellar Edict Triumph", p[4]*mult, p[5]*mult, triumphFrames, false)
}

func (c *char) annihilation() action.Info {
	// Any of the highlighted keys advances the same chain. With Anastasya
	// in slot 1 the available keys shrink from 234 to 34 to 4, in order.
	for i := range c.Core.Player.Chars() {
		if i != c.Index() && c.releaseUntil[i] > c.sealFrame() {
			c.releaseUntil[i] = 0
			break
		}
	}
	p := burstParams[c.TalentLvlBurst()]
	stage := c.releaseStage
	c.releaseStage++
	switch stage {
	case 0:
		for _, delay := range annihilationSlashes {
			c.hit(info.AttackInfo{
				Abil: "Annihilation 1 Cryo", Mult: p[8], AttackTag: attacks.AttackTagElementalArt,
				Element: attributes.Cryo, Durability: 25, ICDTag: attacks.ICDTagAnastasyaAnnihilation,
			}, delay, true)
		}
		c.stellarHit("Annihilation 1 Stellar", p[9], p[10], annihilationHits[0], true)
	case 1:
		c.stellarHit("Annihilation 2 Stellar", p[11], p[12], annihilationHits[1], true)
	case 2:
		c.stellarHit("Annihilation 3 Stellar", p[13], p[14], annihilationHits[2], true)
		// A committed third strike survives expiry, but cannot end a later burst.
		c.QueueCharTask(func() {
			if c.burstGlory && c.releaseStage == 3 {
				c.resume()
			}
		}, annihilationHits[2])
	}
	return anim(annihilationLengths[stage], action.SkillState)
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
	c.hit(info.AttackInfo{
		Abil: "Aimed Shot", Mult: normalParams[c.TalentLvlAttack()][idx], AttackTag: attacks.AttackTagExtra,
		Element: ele, Durability: 25, ICDTag: attacks.ICDTagExtraAttack,
	}, 30, false)
	return anim(60, action.AimState), nil
}
func (c *char) ChargeAttack(p map[string]int) (action.Info, error) {
	return c.Aimed(map[string]int{"hold": 1})
}
func (c *char) plunge(p map[string]int, high bool) (action.Info, error) {
	c.Core.Player.SetAirborne(player.Grounded)
	v := normalParams[c.TalentLvlAttack()]
	if p["collision"] != 0 {
		c.hit(info.AttackInfo{Abil: "Plunge Collision", Mult: v[7], AttackTag: attacks.AttackTagPlunge, Element: attributes.Physical}, 30, false)
	}
	idx := 8
	if high {
		idx = 9
	}
	c.hit(info.AttackInfo{Abil: "Plunge", Mult: v[idx], AttackTag: attacks.AttackTagPlunge, Element: attributes.Physical, Durability: 25}, 40, false)
	return anim(65, action.PlungeAttackState), nil
}
func (c *char) LowPlungeAttack(p map[string]int) (action.Info, error)  { return c.plunge(p, false) }
func (c *char) HighPlungeAttack(p map[string]int) (action.Info, error) { return c.plunge(p, true) }
