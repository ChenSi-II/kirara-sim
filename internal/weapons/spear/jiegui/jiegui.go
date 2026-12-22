// Package jiegui implements preview polearm 13519.
package jiegui

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/core/player/shield"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

type Weapon struct{ Index int }

func (w *Weapon) SetIndex(i int) { w.Index = i }
func (w *Weapon) Init() error    { return nil }

func NewWeapon(c *core.Core, ch *character.CharWrapper, p info.WeaponProfile) (info.Weapon, error) {
	scale := 1 + .25*float64(p.Refine-1)
	ch.AddStatBonus("jiegui-hp", attributes.HPP, .16*scale, -1)
	c.Events.Subscribe(event.OnShielded, func(args ...any) {
		if args[0].(shield.Shield).ShieldOwner() != ch.Index() {
			return
		}
		for _, m := range c.Player.Chars() {
			var bonus attributes.Stats
			m.AddStatMod(character.StatMod{Base: modifier.NewBase("jiegui-damage", 1200), AffectedStat: attributes.DmgP,
				Amount: func() []float64 {
					if m != ch && c.Player.Active() != m.Index() {
						return nil
					}
					bonus[attributes.DmgP] = min(.28, .007*ch.MaxHP()/1000) * scale
					if ch.IsLiyue() {
						bonus[attributes.DmgP] *= 1.5
					}
					return bonus[:]
				}})
		}
	}, "jiegui-"+ch.Base.Key.String())
	return &Weapon{}, nil
}
