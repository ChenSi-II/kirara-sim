package blazinglionfang

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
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
	// Initial bench time starts at simulation initialization.
	offSince, onSince, ready := 0, 0, 0
	activeBuff := false
	buff := make([]float64, attributes.EndStatType)
	buff[attributes.ATKP] = .20 + .05*r
	ch.AddStatMod(character.StatMod{Base: modifier.NewBase("blazing-lionfang-atk", -1), AffectedStat: attributes.ATKP, Amount: func() []float64 {
		if c.Player.Active() != ch.Index() && c.F-offSince >= 300 || activeBuff && (c.Player.Active() != ch.Index() || c.F-onSince < 600) {
			return buff
		}
		return nil
	}})
	c.Events.Subscribe(event.OnCharacterSwap, func(args ...any) {
		from, to := args[0].(int), args[1].(int)
		if from == ch.Index() {
			activeBuff = activeBuff && c.F-onSince < 600
			offSince = c.F
		}
		if to != ch.Index() {
			return
		}
		activeBuff = activeBuff || c.F-offSince >= 300
		onSince = c.F
		if !activeBuff || c.F < ready || len(c.Combat.Enemies()) == 0 {
			return
		}
		ready = c.F + 840
		ai := info.AttackInfo{ActorIndex: ch.Index(), Abil: "Blazing Lionfang", AttackTag: attacks.AttackTagWeaponSkill, ICDTag: attacks.ICDTagNone, Element: attributes.Physical, Mult: 2.8 + .7*r, StrikeType: attacks.StrikeTypeBlunt}
		c.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Combat.Player(), nil, 3), 0, 0)
	}, "blazing-lionfang-"+ch.Base.Key.String())
	return &Weapon{}, nil
}
