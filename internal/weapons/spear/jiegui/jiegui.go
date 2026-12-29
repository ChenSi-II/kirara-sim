// Package jiegui implements 金滕之镗 (13519), passive 定风波.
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
	rank := float64(p.Refine - 1)
	ch.AddStatBonus("jiegui-hp", attributes.HPP, .16+.04*rank, -1)
	c.Events.Subscribe(event.OnShielded, func(args ...any) {
		if args[0].(shield.Shield).ShieldOwner() != ch.Index() {
			return
		}
		perThousand := .007 + .002*rank
		if ch.IsLiyue() {
			perThousand *= 1.5
			if ch.StatusDuration("jiegui-energy-icd") == 0 {
				ch.AddStatus("jiegui-energy-icd", 18*60, false)
				ch.AddEnergy("jiegui", 14+rank)
			}
		}
		for _, m := range c.Player.Chars() {
			var bonus attributes.Stats
			m.AddStatMod(character.StatMod{Base: modifier.NewBase("jiegui-damage", 1200), AffectedStat: attributes.DmgP,
				Amount: func() []float64 {
					if m != ch && c.Player.Active() != m.Index() {
						return nil
					}
					bonus[attributes.DmgP] = perThousand * min(40, ch.MaxHP()/1000)
					return bonus[:]
				}})
		}
	}, "jiegui-"+ch.Base.Key.String())
	return &Weapon{}, nil
}
