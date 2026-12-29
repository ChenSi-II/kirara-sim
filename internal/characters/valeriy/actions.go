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
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

// BV1hJx167Ehe 00:15, 60 FPS. Unmeasured ordinary attacks retain the
// preview timings. E -> Z and Q -> Z both hit 41 frames after the cancel.
const (
	skillHit     = 32
	skillFrames  = 38
	burstHit     = 51
	burstFrames  = 61
	mortarHit    = 41
	mortarFrames = 68
	barrageLock  = 66
)

var barrageHits = [...]int{133, 168, 199, 251, 277, 318, 367, 408, 444, 485, 521, 551, 604, 622, 680, 721, 755, 788, 834, 876, 912}

func actionInfo(length int, state action.AnimationState) action.Info {
	return action.Info{Frames: frames.NewAbilFunc(frames.InitAbilSlice(length)), AnimationLength: length, CanQueueAfter: length, State: state}
}
func (c *char) hit(ai info.AttackInfo, delay int, cb ...info.AttackCBFunc) {
	ai.ActorIndex = c.Index()
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3), delay, delay, cb...)
}

func (c *char) canChainMortar() bool {
	return c.potential >= 40 && c.Core.F < c.mortarUntil
}

func (c *char) NextQueueItemIsValid(k keys.Char, a action.Action, p map[string]int) error {
	if a == action.ActionCharge && c.canChainMortar() {
		return nil
	}
	return c.Character.NextQueueItemIsValid(k, a, p)
}

func (c *char) ActionStam(a action.Action, p map[string]int) float64 {
	if a == action.ActionCharge && c.canChainMortar() {
		return 0 // also accessible via a single tap
	}
	return c.Character.ActionStam(a, p)
}

func (c *char) Attack(p map[string]int) (action.Info, error) {
	if c.canChainMortar() {
		// A tap replaces this normal. Retain the input in the normal
		// counter so an explicit subsequent charge is still legal.
		c.AdvanceNormalIndex()
		return c.ChargeAttack(p)
	}
	i := c.NormalCounter
	hit := 18
	if i == 0 {
		hit = 16
	}
	c.hit(info.AttackInfo{
		Abil: fmt.Sprintf("Normal %d", i+1), Mult: normalParams[c.TalentLvlAttack()][i],
		AttackTag: attacks.AttackTagNormal, ICDTag: attacks.ICDTagNormalAttack, Element: attributes.Physical, Durability: 25,
	}, hit)
	c.AdvanceNormalIndex()
	a := actionInfo(42, action.NormalAttackState)
	if i == 0 && c.potential >= 40 {
		// N1 + Z: hit 72, swap 98.
		a.CanQueueAfter = 31
		t := frames.InitAbilSlice(42)
		t[action.ActionCharge] = 31
		a.Frames = frames.NewAbilFunc(t)
	}
	return a, nil
}
func (c *char) Skill(p map[string]int) (action.Info, error) {
	c.mortarUntil = c.Core.F + skillHit + 48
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
		ICDTag: attacks.ICDTagNone, Element: attributes.Electro, Durability: 25,
	}, skillHit, c.SkillParticleCBWithICD(p, 3, 0))
	if c.Base.Cons >= 2 {
		for _, ch := range c.Core.Player.Chars() {
			m := make([]float64, attributes.EndStatType)
			m[attributes.EM] = 100
			ch.AddStatMod(character.StatMod{Base: modifier.NewBase("valeriy-c2-em", 1080), AffectedStat: attributes.EM, Amount: func() []float64 { return m }})
		}
	}
	a := actionInfo(skillFrames, action.SkillState)
	t := frames.InitAbilSlice(skillFrames)
	t[action.ActionBurst] = 36 // EQ ends at 97
	a.Frames, a.CanQueueAfter = frames.NewAbilFunc(t), 36
	return a, nil
}
func (c *char) ChargeAttack(map[string]int) (action.Info, error) {
	p := normalParams[c.TalentLvlAttack()]
	if c.potential < 40 {
		c.hit(info.AttackInfo{
			Abil: "Charged Attack", Mult: p[3], AttackTag: attacks.AttackTagExtra,
			ICDTag: attacks.ICDTagExtraAttack, Element: attributes.Physical, Durability: 25,
		}, 30)
		return actionInfo(60, action.ChargeAttackState), nil
	}
	c.mortarUntil = 0
	spent := c.potential
	c.potential = 0
	c.hit(info.AttackInfo{
		Abil: "Point-Blank Mortar", Mult: p[4], AttackTag: attacks.AttackTagExtra,
		ICDTag: attacks.ICDTagNone, Element: attributes.Electro, Durability: 25,
	}, mortarHit, c.c6Hit)
	// Orders are granted after the triggering special charged attack.
	c.QueueCharTask(func() {
		c.spent = spent
		c.orders = int(p[8])
		c.ordersUntil = c.Core.F + int(p[9]*60)
		if c.Base.Cons >= 1 && c.StatusDuration("valeriy-c1-energy") == 0 {
			c.AddEnergy("valeriy-c1", min(15, 6+math.Floor((spent-40)/10)*1.5))
			c.AddStatus("valeriy-c1-energy", 900, false)
		}
	}, mortarHit+1)
	switch c.Core.Player.LastAction.Type {
	case action.ActionBurst:
		return actionInfo(72, action.ChargeAttackState), nil
	case action.ActionAttack:
		a := actionInfo(67, action.ChargeAttackState)
		t := frames.InitAbilSlice(67)
		t[action.ActionSkill] = 70 // N1ZE ends at 139
		t[action.ActionBurst] = 70 // N1ZQ ends at 162
		a.Frames, a.AnimationLength = frames.NewAbilFunc(t), 70
		return a, nil
	}
	return actionInfo(mortarFrames, action.ChargeAttackState), nil
}
func (c *char) Burst(map[string]int) (action.Info, error) {
	c.mortarUntil = c.Core.F + burstHit + 48
	p := burstParams[c.TalentLvlBurst()]
	c.SetCD(action.ActionBurst, int(p[3]*60))
	c.ConsumeEnergy(0)
	c.burstSrc++
	src := c.burstSrc
	c.burstGained = 0
	c.burstUntil = c.Core.F + int(p[2]*60)
	c.hit(info.AttackInfo{
		Abil: "Thunder Barrage", Mult: p[0], AttackTag: attacks.AttackTagElementalBurst,
		ICDTag: attacks.ICDTagNone, Element: attributes.Electro, Durability: 25,
	}, burstHit)
	shrapnel := info.AttackInfo{
		Abil: "Thunder Shrapnel", Mult: p[1], AttackTag: attacks.AttackTagElementalBurst,
		ICDTag: attacks.ICDTagElementalBurst, ICDGroup: attacks.ICDGroupValeriyBurst,
		Element: attributes.Electro, Durability: 25,
	}
	// The talent's potential gain window is distinct from the projectile
	// impacts. Up to one enemy can be locked at each measured impact.
	locked := make(map[info.TargetKey]int)
	area := combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3)
	shrapnel.ActorIndex = c.Index()
	for _, d := range barrageHits {
		c.QueueCharTask(func() {
			if src != c.burstSrc {
				return
			}
			targets := c.Core.Combat.EnemiesWithinArea(area, func(t info.Enemy) bool {
				return locked[t.Key()] <= c.Core.F
			})
			if len(targets) == 0 {
				return
			}
			target := targets[0]
			locked[target.Key()] = c.Core.F + barrageLock
			// The lockout concerns targeting only. Nearby enemies can
			// still be hit by another target's explosion.
			c.Core.QueueAttack(shrapnel, combat.NewCircleHitOnTarget(target, nil, 3), 0, 0, c.c6Hit)
		}, d)
	}
	a := actionInfo(burstFrames, action.BurstState)
	t := frames.InitAbilSlice(burstFrames)
	t[action.ActionSkill] = 64 // QE ends at 102
	a.Frames, a.AnimationLength = frames.NewAbilFunc(t), 64
	return a, nil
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
