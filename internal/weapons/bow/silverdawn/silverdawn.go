package silverdawn

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

type Weapon struct{ Index int }

func (w *Weapon) SetIndex(i int) { w.Index = i }
func (w *Weapon) Init() error    { return nil }
func NewWeapon(c *core.Core, ch *character.CharWrapper, p info.WeaponProfile) (info.Weapon, error) {
	r := float64(p.Refine - 1)
	until, extensions, nextExtend, nextEnergy := 0, 0, 0, 0
	buff, crit := make([]float64, attributes.EndStatType), make([]float64, attributes.EndStatType)
	buff[attributes.ATKP] = .4 + .12*r
	crit[attributes.CD] = .4 + .12*r
	ch.AddStatMod(character.StatMod{Base: modifier.NewBase("silverdawn-atk", -1), AffectedStat: attributes.ATKP, Amount: func() []float64 {
		if c.F < until {
			return buff
		}
		return nil
	}})
	ch.AddAttackMod(character.AttackMod{Base: modifier.NewBase("silverdawn-crit", -1), Amount: func(a *info.AttackEvent, _ info.Target) []float64 {
		if c.F < until && a.Info.AttackTag.IsStellar() {
			return crit
		}
		return nil
	}})
	c.Events.Subscribe(event.OnSpecialReactionAttack, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.ActorIndex == ch.Index() && c.F < until && a.Info.AttackTag.IsStellar() {
			a.Snapshot.Stats[attributes.CD] += crit[attributes.CD]
		}
	}, "silverdawn-contribution-"+ch.Base.Key.String())
	for _, e := range []event.Event{event.OnSkill, event.OnBurst} {
		c.Events.Subscribe(e, func(...any) {
			if c.Player.Active() == ch.Index() {
				until = c.F + 360
				extensions = 0
				nextExtend = c.F
			}
		}, "silverdawn-"+ch.Base.Key.String())
	}
	for _, e := range []event.Event{event.OnStellarConduct, event.OnStellarSwirl, event.OnEnemyDamage} {
		c.Events.Subscribe(e, func(args ...any) {
			a := args[1].(*info.AttackEvent)
			if a.Info.ActorIndex != ch.Index() || e == event.OnEnemyDamage && !a.Info.AttackTag.IsStellar() {
				return
			}
			if c.F < until && c.F >= nextExtend && extensions < 8 {
				until += 180
				extensions++
				nextExtend = c.F + 6
			}
			if c.F >= nextEnergy {
				ch.AddEnergy("silverdawn", 10+.5*r)
				nextEnergy = c.F + 1080
			}
		}, "silverdawn-"+ch.Base.Key.String())
	}
	return &Weapon{}, nil
}
