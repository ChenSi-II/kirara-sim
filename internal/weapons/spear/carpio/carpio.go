// Package carpio implements preview polearm 13518.
package carpio

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
)

type Weapon struct{ Index int }

func (w *Weapon) SetIndex(i int) { w.Index = i }
func (w *Weapon) Init() error    { return nil }

func NewWeapon(c *core.Core, ch *character.CharWrapper, p info.WeaponProfile) (info.Weapon, error) {
	r := float64(p.Refine - 1)
	key := "carpio-" + ch.Base.Key.String()
	for _, ev := range []event.Event{event.OnSkill, event.OnBurst} {
		c.Events.Subscribe(ev, func(...any) {
			if c.Player.Active() != ch.Index() {
				return
			}
			for _, m := range c.Player.Chars() {
				if ch.IsLiyue() || m == ch {
					m.AddStatBonus("carpio-atk", attributes.ATKP, .20+.05*r, 1200)
				}
			}
		}, key)
	}
	ready := 0
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if c.F < ready || a.Info.SourceIsSim || a.Info.ActorIndex < 0 || !a.Info.AttackTag.IsNormalChargedPlunge() {
			return
		}
		ready = c.F + 120
		ch.AddEnergy("Carpio", 2)
		for _, m := range c.Player.Chars() {
			if ch.IsLiyue() || m == ch {
				m.AddElementalBonus("carpio-elemental", .20+.07*r, 240)
			}
		}
	}, key)
	return &Weapon{}, nil
}
