package epochaladvent

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

type Set struct{ Index, Count int }

func (s *Set) SetIndex(i int) { s.Index = i }
func (s *Set) GetCount() int  { return s.Count }
func (s *Set) Init() error    { return nil }
func NewSet(c *core.Core, ch *character.CharWrapper, count int, _ map[string]int) (info.Set, error) {
	s := &Set{Count: count}
	if count < 2 {
		return s, nil
	}
	base := make([]float64, attributes.EndStatType)
	base[attributes.ATKP] = 0.18
	ch.AddStatMod(character.StatMod{Base: modifier.NewBase("epochaladvent-2pc", -1), AffectedStat: attributes.ATKP, Amount: func() []float64 { return base }})
	if count < 4 {
		return s, nil
	}
	sparks, generation := 0, 0
	// A new stay on field starts a three-second interval. A second spark does
	// not postpone the next loss. Invalidate old callbacks on swap.
	startDecay := func() {
		generation++
		current := generation
		var loseSpark func()
		loseSpark = func() {
			if generation != current || sparks == 0 || c.Player.Active() != ch.Index() {
				return
			}
			sparks--
			if sparks > 0 {
				c.Tasks.Add(loseSpark, 180)
			}
		}
		c.Tasks.Add(loseSpark, 180)
	}
	for _, e := range []event.Event{event.OnAttack, event.OnSkill, event.OnBurst} {
		c.Events.Subscribe(e, func(...any) {
			if c.Player.Active() != ch.Index() {
				return
			}
			if sparks == 0 {
				startDecay()
			}
			sparks = min(2, sparks+1)
		}, "epochal-advent-"+ch.Base.Key.String())
	}
	c.Events.Subscribe(event.OnCharacterSwap, func(args ...any) {
		if args[0].(int) == ch.Index() {
			generation++
		}
		if args[1].(int) == ch.Index() && sparks > 0 {
			startDecay()
		}
	}, "epochal-advent-"+ch.Base.Key.String())
	cryo, stellar := make([]float64, attributes.EndStatType), make([]float64, attributes.EndStatType)
	cryo[attributes.CR] = .20
	stellar[attributes.CR] = .40
	c.Events.Subscribe(event.OnSpecialReactionAttack, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if sparks > 0 && a.Info.ActorIndex == ch.Index() && a.Info.AttackTag.IsStellar() && a.Info.Element == attributes.Cryo {
			a.Snapshot.Stats[attributes.CR] += .40
		}
	}, "epochal-advent-contribution-"+ch.Base.Key.String())
	ch.AddAttackMod(character.AttackMod{Base: modifier.NewBase("epochal-advent-4pc", -1), Amount: func(a *info.AttackEvent, _ info.Target) []float64 {
		if sparks == 0 || a.Info.Element != attributes.Cryo {
			return nil
		}
		if a.Info.AttackTag.IsStellar() {
			return stellar
		}
		return cryo
	}})
	return s, nil
}
