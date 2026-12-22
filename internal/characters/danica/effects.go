package danica

import (
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/core/player/shield"
	"github.com/genshinsim/gcsim/pkg/enemy"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

func (c *char) initBuffs() {
	for _, member := range c.Core.Player.Chars() {
		member.AddStatMod(character.StatMod{Base: modifier.NewBase("danica-guard-atk", -1), Extra: true, AffectedStat: attributes.ATK, Amount: func() []float64 {
			if !c.anchored() || c.mode != guard || c.Core.F >= c.burstUntil || !c.radiance() {
				return nil
			}
			p := burst[c.TalentLvlBurst()]
			atk := c.SelectStat(true, attributes.BaseATK, attributes.ATKP, attributes.ATK).TotalATK()
			amount := min(p[6], atk*p[5])
			if c.Base.Cons >= 1 {
				amount *= 2
			}
			out := make([]float64, attributes.EndStatType)
			out[attributes.ATK] = amount
			return out
		}})
		if c.Base.Cons >= 6 {
			member.AddReactBonusMod(character.ReactBonusMod{Base: modifier.NewBase("danica-guard-c6", -1), Amount: func(a info.AttackInfo) float64 {
				if c.anchored() && c.mode == guard && member.Index() == c.Core.Player.Active() && a.AttackTag == attacks.AttackTagDirectStellarConduct {
					return min(.4, c.TotalAtk()*.0001)
				}
				return 0
			}})
		}
	}
	if c.Base.Ascension >= 4 {
		c.AddStatMod(character.StatMod{Base: modifier.NewBase("danica-cleaner-a4", -1), AffectedStat: attributes.AtkSpd, Amount: func() []float64 {
			if !c.anchored() || c.mode != cleaner {
				return nil
			}
			out := make([]float64, attributes.EndStatType)
			out[attributes.AtkSpd] = .2 * float64(min(3, c.sweeps))
			return out
		}})
		c.AddStatMod(character.StatMod{Base: modifier.NewBase("danica-guard-a4", -1), AffectedStat: attributes.ATKP, Amount: func() []float64 {
			if !c.anchored() || c.mode != guard {
				return nil
			}
			out := make([]float64, attributes.EndStatType)
			out[attributes.ATKP] = .20
			return out
		}})
	}
	c.Core.Events.Subscribe(event.OnApplyAttack, func(args ...any) {
		a := args[0].(*info.AttackEvent)
		if a.Info.AttackTag != attacks.AttackTagDirectStellarConduct {
			return
		}
		atk := c.TotalAtk()
		a.Info.BaseDmgBonus += min(.14, atk*.00007)
		if !c.anchored() {
			return
		}
		if c.Base.Cons >= 6 {
			a.Info.Elevation += .15
		}
		if c.Base.Cons >= 6 && a.Info.ActorIndex == c.Index() && a.Info.Abil == "Sweeper's Resolve" {
			f := min(4., atk/500)
			a.Snapshot.Stats[attributes.CR] += .025 * f
			a.Snapshot.Stats[attributes.CD] += .25 * f
		}
	}, "danica-stellar")
	c.Core.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		i := a.Info.ActorIndex
		if c.Base.Cons < 2 || a.Info.AttackTag != attacks.AttackTagDirectStellarConduct || i < 0 || i >= len(c.songs) || c.songs[i] == 0 {
			return
		}
		if i == c.Index() && c.mode == cleaner {
			c.songs[i] = max(0, c.songs[i]-2)
			a.Info.FlatDmg += 5 * c.TotalAtk()
		} else {
			c.songs[i]--
			a.Info.FlatDmg += .8 * c.TotalAtk()
		}
	}, "danica-songs")
	if c.Base.Cons >= 4 {
		c.Core.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
			a := args[1].(*info.AttackEvent)
			i := a.Info.ActorIndex
			if a.Info.AttackTag != attacks.AttackTagDirectStellarConduct || i != c.Core.Player.Active() || i == c.Index() || c.Core.F < c.c4Ready || c.Core.Player.Shields.Get(shield.DanicaGuard) == nil {
				return
			}
			c.c4Ready = c.Core.F + 210
			for _, ally := range c.Core.Player.Chars() {
				if ally.Index() != i {
					ally.AddEnergy("danica-c4", 3)
				}
			}
		}, "danica-c4")
	}
}
func (c *char) applyShred() {
	if c.Base.Ascension < 1 {
		return
	}
	expiry := c.anchorUntil
	var pulse func()
	pulse = func() {
		if !c.anchored() || c.anchorUntil != expiry {
			return
		}
		electro := .15
		if c.radiance() {
			electro = .30
		}
		for _, target := range c.Core.Combat.Enemies() {
			e, ok := target.(*enemy.Enemy)
			if !ok || e.Pos().Distance(c.Core.Combat.Player().Pos()) > 8 {
				continue
			}
			dur := min(30, c.anchorUntil-c.Core.F)
			e.AddResistMod(info.ResistMod{Base: modifier.NewBase("danica-electro-shred", dur), Ele: attributes.Electro, Value: -electro})
			if c.radiance() {
				e.AddResistMod(info.ResistMod{Base: modifier.NewBase("danica-cryo-shred", dur), Ele: attributes.Cryo, Value: -.30})
			}
		}
		c.Core.Tasks.Add(pulse, 30)
	}
	pulse()
}
