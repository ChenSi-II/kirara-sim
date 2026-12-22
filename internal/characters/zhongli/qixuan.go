package zhongli

import (
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/construct"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

func (c *char) steles() ([]construct.Construct, []construct.Construct) {
	steles, others := c.Core.Constructs.ConstructsByType(construct.GeoConstructZhongliSkill)
	// A remnant continues to resonate but cannot occupy a Geo construct slot.
	live := c.shadows[:0]
	for _, s := range c.shadows {
		if c.Core.F < s.expiry {
			live = append(live, s)
			steles = append(steles, s)
		}
	}
	c.shadows = live
	return steles, others
}

func (c *char) nearby(steles []construct.Construct) int {
	pos := c.Core.Combat.Player().Pos()
	n := 0
	for _, s := range steles {
		if s.Pos().Sub(pos).MagnitudeSquared() <= 64 {
			n++
		}
	}
	return n
}

func (c *char) initQixuan() {
	c.Core.Player.Shields.AddShieldBonusMod("zhongli-major", -1, func() (float64, bool) {
		if c.MajorRite() {
			steles, _ := c.steles()
			if c.nearby(steles) > 0 {
				return .25, false
			}
		}
		return 0, false
	})
	c.Core.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.ActorIndex == c.Index() && c.Base.Cons >= 4 && a.Info.AttackTag == attacks.AttackTagElementalBurst {
			a.Snapshot.Stats[attributes.DmgP] += 2
		}
		if a.Info.ActorIndex == c.Core.Player.Active() && c.Base.Cons >= 2 && c.Tags["shielded"] == 1 {
			a.Snapshot.Stats[attributes.DmgP] += .5
		}
	}, "zhongli-qixuan")
	if c.Base.Cons < 6 {
		return
	}
	c.Core.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		m := c.Core.Player.ActiveChar()
		if a.Info.SourceIsSim || a.Info.AttackTag == attacks.AttackTagNone || a.Info.ActorIndex != m.Index() || !m.StatusIsActive("zhongli-c6-spear") || a.Info.AttackTag.IsReaction() {
			return
		}
		m.DeleteStatus("zhongli-c6-spear")
		c.Core.QueueAttack(info.AttackInfo{ActorIndex: c.Index(), Abil: "Zhongli: Stone Lance", AttackTag: attacks.AttackTagElementalArt,
			Element: attributes.Geo, Durability: 25, Mult: .59, UseHP: true}, combat.NewCircleHitOnTarget(args[0].(info.Target), nil, 4), 0, 1)
	}, "zhongli-c6-spear")
}

func (c *char) specialResonance(steles []construct.Construct) {
	n := c.nearby(steles)
	if n == 0 {
		return
	}
	if c.Core.F >= c.resonanceReady {
		c.resonanceReady = c.Core.F + 108
		mult := .259
		if c.Base.Cons >= 1 && n >= 2 {
			mult *= 1.3
		}
		c.Core.QueueAttack(info.AttackInfo{ActorIndex: c.Index(), Abil: "Zhongli: Polar Resonance",
			AttackTag: attacks.AttackTagElementalArt, Element: attributes.Geo, Durability: 25, UseHP: true, Mult: mult},
			combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 8), 0, 0, c.resonanceShred)
	}
	if c.Base.Cons >= 6 && c.Core.F >= c.spearReady {
		c.spearReady = c.Core.F + 228
		c.Core.Player.ActiveChar().AddStatus("zhongli-c6-spear", -1, false)
	}
}

func (c *char) resonanceShred(hit info.AttackCB) {
	e, ok := hit.Target.(info.Enemy)
	if !ok {
		return
	}
	value := -min(.10, .0025*c.MaxHP()/1000)
	for ele := attributes.Pyro; ele <= attributes.Physical; ele++ {
		e.AddResistMod(info.ResistMod{Base: modifier.NewBase("zhongli-resonance-"+ele.String(), 360), Ele: ele, Value: value})
	}
}
