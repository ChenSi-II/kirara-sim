package empyreansojourn

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

type Set struct{ Index, Count int }

func (s *Set) SetIndex(i int) { s.Index = i }

func (s *Set) GetCount() int { return s.Count }

func (s *Set) Init() error { return nil }

func NewSet(c *core.Core, ch *character.CharWrapper, count int, _ map[string]int) (info.Set, error) {
	s := &Set{Count: count}
	if count < 2 {
		return s, nil
	}
	base := make([]float64, attributes.EndStatType)
	base[attributes.ER] = 0.20
	ch.AddStatMod(character.StatMod{Base: modifier.NewBase("empyreansojourn-2pc", -1), AffectedStat: attributes.ER, Amount: func() []float64 { return base }})
	if count < 4 {
		return s, nil
	}
	buff := make([]float64, attributes.EndStatType)
	buff[attributes.DmgP] = .25
	ch.AddAttackMod(character.AttackMod{Base: modifier.NewBase("empyrean-sojourn-4pc", -1), Amount: func(a *info.AttackEvent, _ info.Target) []float64 {
		switch a.Info.AttackTag {
		case attacks.AttackTagElementalArt, attacks.AttackTagElementalArtHold, attacks.AttackTagElementalBurst:
			return buff
		}
		return nil
	}})
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.SourceIsSim || a.Info.ActorIndex != ch.Index() || !a.Info.AttackTag.IsSkillOrBurst() {
			return
		}
		for _, member := range c.Player.Chars() {
			if member.IsQixuan() {
				member.AddElementalBonus("empyreansojourn-team", .30, 600)
			}
		}
	}, "empyreansojourn-"+ch.Base.Key.String())
	return s, nil
}
