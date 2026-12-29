package mitya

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

func actionInfo(length int, state action.AnimationState) action.Info {
	return action.Info{Frames: frames.NewAbilFunc(frames.InitAbilSlice(length)), AnimationLength: length, CanQueueAfter: length, State: state}
}
func (c *char) hit(name string, mult float64, tag attacks.AttackTag, icd attacks.ICDTag, delay int, cb ...info.AttackCBFunc) {
	ai := info.AttackInfo{ActorIndex: c.Index(), Abil: name, AttackTag: tag, ICDTag: icd, ICDGroup: attacks.ICDGroupDefault, Element: attributes.Electro, Durability: 25, Mult: mult, IgnoreInfusion: true}
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3), delay, delay, cb...)
}
func (c *char) starHit(name string, mult float64, snapshot, delay int, core bool) {
	if core && c.Base.Cons >= 6 && !c.overloaded {
		mult *= 1.15
	}
	ai := info.AttackInfo{ActorIndex: c.Index(), Abil: name, AttackTag: attacks.AttackTagReactionStarSuperconduct, ICDTag: attacks.ICDTagNone, Element: attributes.Electro, Mult: mult, UseEM: true, IgnoreInfusion: true}
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3), snapshot, delay)
}
func (c *char) Attack(map[string]int) (action.Info, error) {
	i := c.NormalCounter
	delay := normalHit
	if i == 0 {
		delay = firstNormalHit
	}
	c.hit(fmt.Sprintf("Normal %d", i+1), normalParams[c.TalentLvlAttack()][i], attacks.AttackTagNormal, attacks.ICDTagNormalAttack, delay)
	c.AdvanceNormalIndex()
	return actionInfo(normalFrames, action.NormalAttackState), nil
}
func (c *char) Dash(p map[string]int) (action.Info, error) {
	a, err := c.Character.Dash(p)
	if err != nil {
		return a, err
	}
	jump := a.Frames(action.ActionJump)
	a.AnimationLength = dashLength
	a.Frames = func(next action.Action) int {
		if next == action.ActionJump {
			return jump
		}
		return dashLength
	}
	return a, nil
}

func (c *char) Skill(p map[string]int) (action.Info, error) {
	if c.canSwitch(p) {
		c.overloaded = !c.overloaded
		c.switchReady = c.Core.F + 90
		c.refreshShred()
		return actionInfo(switchFrames, action.SkillState), nil
	}
	c.switchUntil, c.switchReady = c.Core.F+360, c.Core.F+90
	replacing := c.reactorActive() && !c.overloaded
	if c.reactorActive() {
		c.finishCore(recastDetonation)
	}
	c.reactorSrc++
	src := c.reactorSrc
	c.overloaded = p["hold"] != 0
	talent := skillParams[c.TalentLvlSkill()]
	lifetime := int(talent[5] * 60)
	c.reactorUntil = c.Core.F + lifetime
	idx, hit, length := 0, tapHit, tapLength
	if c.overloaded {
		idx, hit, length = 1, holdHit, holdLength
	} else if replacing {
		hit = recastHit
	}
	c.hit("Variable Detection", talent[idx], attacks.AttackTagElementalArt, attacks.ICDTagNone, hit, c.SkillParticleCBWithICD(p, 5, 0))
	c.SetCDWithDelay(action.ActionSkill, int(talent[6]*60), skillCDDelay)
	if c.Base.Cons >= 1 {
		c.addBeacon()
	}
	c.refreshShred()
	// An E recast cancels the old timeline. A stance toggle only changes
	// which of its ticks are active, and does not create a second loop.
	for i, delay := range steadyHits {
		if replacing && i < len(recastHits) {
			delay = recastHits[i]
		}
		// The last projectile lands after the 25s core lifetime.
		late := delay >= lifetime

		c.Core.Tasks.Add(func() {
			if src != c.reactorSrc || (!late && !c.reactorActive()) || c.overloaded {
				return
			}
			mult := talent[2]
			if c.Base.Cons >= 6 {
				mult *= 1.15
			}
			c.hit("Steady Core", mult, attacks.AttackTagElementalArt, attacks.ICDTagMityaSteadyCore, 0)
		}, delay)
	}
	c.Core.Tasks.Add(func() {
		if c.reactorSrc == src {
			c.finishCore(steadyDetonation - lifetime)
		}
	}, lifetime)
	return actionInfo(length, action.SkillState), nil
}

func (c *char) Burst(map[string]int) (action.Info, error) {
	c.SetCDWithDelay(action.ActionBurst, int(burstParams[c.TalentLvlBurst()][3]*60), burstCDDelay)
	length := burstLength
	if c.reactorActive() && !c.overloaded {
		length = steadyBurstLength
	}
	c.ConsumeEnergy(0)
	p := burstParams[c.TalentLvlBurst()]
	c.Core.Tasks.Add(func() {
		ai := info.AttackInfo{
			ActorIndex: c.Index(), Abil: "Theory of Gradation", AttackTag: attacks.AttackTagElementalBurst,
			ICDTag: attacks.ICDTagNone, Element: attributes.Electro, Durability: 50,
			Mult: p[0], FlatDmg: p[1] * c.Stat(attributes.EM), IgnoreInfusion: true,
		}
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 5), 0, 0)
	}, burstHit)
	// Q replenishes the channel by the Z -> Q -> Z transition. On a
	// steady core the overflow packet lands after the burst damage.
	c.Core.Tasks.Add(func() {
		for range int(p[2]) {
			c.addBeaconWithDelay(burstOverflow - length)
		}
	}, length)
	return actionInfo(length, action.BurstState), nil
}
func (c *char) LowPlungeAttack(p map[string]int) (action.Info, error)  { return c.plunge(p, false) }
func (c *char) HighPlungeAttack(p map[string]int) (action.Info, error) { return c.plunge(p, true) }
func (c *char) plunge(p map[string]int, high bool) (action.Info, error) {
	c.Core.Player.SetAirborne(player.Grounded)
	v := normalParams[c.TalentLvlAttack()]
	if p["collision"] != 0 {
		ai := info.AttackInfo{
			ActorIndex: c.Index(), Abil: "Plunge Collision", Mult: v[5], AttackTag: attacks.AttackTagPlunge,
			Element: attributes.Electro, IgnoreInfusion: true, Durability: 0,
		}
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3), 30, 30)
	}
	idx := 6
	if high {
		idx = 7
	}
	c.hit("Plunge", v[idx], attacks.AttackTagPlunge, attacks.ICDTagNone, 40)
	return actionInfo(65, action.PlungeAttackState), nil
}

func (c *char) canSwitch(p map[string]int) bool {
	return p["hold"] == 0 && c.reactorActive() && c.Core.F < c.switchUntil
}
func (c *char) ActionReady(a action.Action, p map[string]int) (bool, action.Failure) {
	if a == action.ActionSkill && c.canSwitch(p) {
		if c.Core.F >= c.switchReady {
			return true, action.NoFailure
		}
		return false, action.SkillCD
	}
	return c.Character.ActionReady(a, p)
}
