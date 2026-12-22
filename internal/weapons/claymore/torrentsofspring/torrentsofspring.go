package torrentsofspring

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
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
	until := 0
	enhanced := false
	atk := make([]float64, attributes.EndStatType)
	atk[attributes.ATKP] = .16 + .04*r
	double := make([]float64, attributes.EndStatType)
	double[attributes.ATKP] = 2 * atk[attributes.ATKP]
	ch.AddStatMod(character.StatMod{Base: modifier.NewBase("torrents-of-spring-atk", -1), AffectedStat: attributes.ATKP, Amount: func() []float64 {
		if c.F < until && enhanced {
			return double
		}
		return atk
	}})
	c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.ActorIndex != ch.Index() {
			return
		}
		if a.Info.Element == attributes.Electro {
			if c.F >= until {
				enhanced = false
			}
			until = c.F + 900
		}
		if a.Info.AttackTag == attacks.AttackTagDirectStellarConduct && c.F < until {
			enhanced = true
		}
	}, "torrents-of-spring-"+ch.Base.Key.String())
	c.Events.Subscribe(event.OnStellarConduct, func(args ...any) {
		if args[1].(*info.AttackEvent).Info.ActorIndex == ch.Index() && c.F < until {
			enhanced = true
		}
	}, "torrents-of-spring-"+ch.Base.Key.String())
	c.Events.Subscribe(event.OnInitialize, func(...any) {
		for _, member := range c.Player.Chars() {
			member.AddReactBonusMod(character.ReactBonusMod{Base: modifier.NewBase("torrents-of-spring-"+ch.Base.Key.String(), -1), Amount: func(ai info.AttackInfo) float64 {
				if ai.AttackTag != attacks.AttackTagDirectStellarConduct || c.F >= until || member.Index() != c.Player.Active() {
					return 0
				}
				bonus := .2 + .05*r
				if enhanced {
					return 2 * bonus
				}
				return bonus
			}})
		}
	}, "torrents-of-spring-"+ch.Base.Key.String())
	return &Weapon{}, nil
}
