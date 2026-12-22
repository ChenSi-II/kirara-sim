package yelan

import (
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

const diceBarb = "Exquisite Breakthrough Barb"

func (c *char) consumeBarb() {
	c.breakthrough = false
	if !c.IsQixuan() {
		return
	}
	c.breakthroughAt = c.Core.F + 240
	expiry := c.breakthroughAt
	c.Core.Tasks.Add(func() {
		if c.breakthroughAt == expiry {
			c.breakthrough = true
		}
	}, 240)
}

func isBarb(a *info.AttackEvent) bool {
	switch a.Info.Abil {
	case "Breakthrough Barb", diceBarb, "Exquisite Throw (C2)":
		return true
	}
	return false
}

func (c *char) initQixuan() {
	if !c.breakthrough {
		c.consumeBarb()
	}
	if !c.MinorRite {
		return
	}
	var b attributes.Stats
	if c.Base.Cons >= 6 {
		b[attributes.CD] = 1
	}
	c.AddAttackMod(character.AttackMod{Base: modifier.NewBase("yelan-barbs", -1), Amount: func(a *info.AttackEvent, _ info.Target) []float64 {
		if !isBarb(a) {
			return nil
		}
		b[attributes.DmgP] = 0
		if c.MajorRite() {
			b[attributes.DmgP] = .60
		}
		return b[:]
	}})
	if c.Base.Cons >= 2 {
		c.Core.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
			a := args[1].(*info.AttackEvent)
			if a.Info.ActorIndex == c.Index() && isBarb(a) && c.StatusIsActive(burstKey) {
				c.barbStacks = min(10, c.barbStacks+1)
			}
		}, "yelan-c2-barbs")
	}
}
