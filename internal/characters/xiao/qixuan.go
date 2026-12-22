package xiao

import (
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

func (c *char) initQixuan() {
	c.Core.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.ActorIndex != c.Index() || c.Core.F < c.hitReady || !c.StatusIsActive(burstBuffKey) {
			return
		}
		if a.Info.AttackTag == attacks.AttackTagPlunge || a.Info.AttackTag == attacks.AttackTagElementalArt {
			c.bonusHits = min(4, c.bonusHits+1)
			c.hitReady = c.Core.F + 6
		}
	}, "xiao-a1-hit")
	used, pending := false, false
	c.Core.Events.Subscribe(event.OnMajorRite, func(args ...any) {
		if used {
			return
		}
		used = true
		// The cast event precedes the energy cost. If Xiao triggers the
		// rite with his Burst, credit the refund after that cost is paid.
		if c.Core.Player.Active() == c.Index() && len(args) > 0 && args[0] == event.OnBurst {
			pending = true
			return
		}
		c.AddEnergy("Xiao: Major Rite", 50)
	}, "xiao-major")
	c.Core.Events.Subscribe(event.OnEnergyBurst, func(args ...any) {
		if pending && args[0] == c.CharWrapper {
			pending = false
			c.AddEnergy("Xiao: Major Rite", 50)
		}
	}, "xiao-major-refund")
	if c.Base.Cons >= 2 {
		stacks := 0
		c.Core.Events.Subscribe(event.OnPlayerHPDrain, func(args ...any) {
			d := args[0].(*info.DrainInfo)
			if d.ActorIndex != c.Index() || c.Core.Player.Active() != c.Index() || !d.External || d.Amount <= 0 {
				return
			}
			if !c.StatModIsActive("xiao-c2-cd") {
				stacks = 0
			}
			stacks = min(stacks+1, 3)
			c.AddStatBonus("xiao-c2-cd", attributes.CD, .25*float64(stacks), 900)
		}, "xiao-c2-cd")
	}
	if c.Base.Cons >= 4 {
		c.AddDamageReductionMod(character.DamageReductionMod{Base: modifier.NewBase("xiao-c4-dr", -1), Amount: func() float64 {
			if !c.StatusIsActive(burstBuffKey) {
				return 0
			}
			if c.CurrentHPRatio() < .5 {
				return .70
			}
			return .50
		}})
	}
}

func (c *char) gainFeather() {
	if !c.MinorRite {
		return
	}
	if c.StatusDuration("xiao-feather") == 0 {
		c.feathers = 0
	}
	c.feathers = min(c.feathers+1, 3)
	c.AddStatus("xiao-feather", 720, false)
}

func (c *char) featherCB() info.AttackCBFunc {
	done := false
	return func(hit info.AttackCB) {
		if done {
			return
		}
		if hit.Target.Type() != info.TargettableEnemy || !c.MinorRite || hit.AttackEvent.Info.Element != attributes.Anemo || c.StatusDuration("xiao-feather") == 0 || c.feathers == 0 {
			return
		}
		done = true
		n, mult := 1, 4.5
		if c.Base.Cons >= 6 {
			n, mult = c.feathers, 1.8
			if c.StatusIsActive(burstBuffKey) && !c.StatusIsActive(c6BuffKey) {
				c.ResetActionCooldown(action.ActionSkill)
				c.AddStatus(c6BuffKey, 60, true)
			}
		}
		c.feathers -= n
		if c.Base.Cons >= 1 && c.Core.F >= c.energyReady {
			c.energyReady = c.Core.F + 900
			c.AddEnergy("Xiao C1", 30)
		}
		ai := info.AttackInfo{
			ActorIndex: c.Index(), Abil: "Xiao: Feather",
			AttackTag: attacks.AttackTagPlunge, AdditionalTags: []attacks.AttackTag{attacks.AttackTagPlungeFollowup},
			Element: attributes.Anemo, Mult: mult, Durability: 25, ICDTag: attacks.ICDTagElementalArt,
		}
		for i := 0; i < n; i++ {
			c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 6), 0, 1+i)
		}
	}
}
