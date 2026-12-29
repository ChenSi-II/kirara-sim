package zhongli

import (
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/construct"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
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
	if c.MinorRite {
		liyue := 0
		bonus := attributes.Stats{attributes.HPP: .25}
		for _, m := range c.Core.Player.Chars() {
			if m != c.CharWrapper && m.IsLiyue() {
				liyue++
			}
			if !m.IsQixuan() {
				continue
			}
			m.AddStatMod(character.StatMod{Base: modifier.NewBase("zhongli-major", -1), AffectedStat: attributes.HPP, Amount: func() []float64 {
				if c.MajorRite() {
					return bonus[:]
				}
				return nil
			}})
		}
		c.burstHPBonus = [...]float64{0, .49, .59, .69}[min(liyue, 3)]
	}
	if c.Base.Cons < 2 {
		return
	}
	c.Core.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.SourceIsSim || a.Info.AttackTag.IsReaction() {
			return
		}
		if a.Info.ActorIndex == c.Index() && c.Base.Cons >= 4 && a.Info.AttackTag == attacks.AttackTagElementalBurst {
			a.Snapshot.Stats[attributes.DmgP] += 2
		}
		if !c.MinorRite || (a.Info.ActorIndex != c.Index() && a.Info.ActorIndex != c.Core.Player.Active()) {
			return
		}
		steles, _ := c.steles()
		if c.nearby(steles) == 0 {
			return
		}
		a.Snapshot.Stats[attributes.DmgP] += .5
		if c.Base.Cons >= 6 {
			a.Snapshot.Stats[attributes.CD] += .80
		}
	}, "zhongli-qixuan")
	if !c.MinorRite || c.Base.Cons < 6 {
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
			mult *= 1.39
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
	value := -min(.175, .005*c.MaxHP()/1000)
	for ele := attributes.Pyro; ele <= attributes.Physical; ele++ {
		e.AddResistMod(info.ResistMod{Base: modifier.NewBase("zhongli-resonance-"+ele.String(), 360), Ele: ele, Value: value})
	}
}
