package hutao

import (
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

func (c *char) initQixuan() {
	if c.Base.Ascension >= 1 {
		for _, m := range c.Core.Player.Chars() {
			if !m.IsQixuan() {
				continue
			}
			m.AddStatMod(character.StatMod{Base: modifier.NewBase("hutao-a1-during", -1), AffectedStat: attributes.CR, Amount: func() []float64 {
				if c.StatModIsActive(paramitaBuff) && !m.StatModIsActive(a1BuffKey) {
					return c.a1buff
				}
				return nil
			}})
		}
	}
	major := attributes.Stats{attributes.CD: .4}
	c.AddStatMod(character.StatMod{Base: modifier.NewBase("hutao-major", -1), AffectedStat: attributes.CD, Amount: func() []float64 {
		if c.MajorRite() {
			return major[:]
		}
		return nil
	}})
	if !c.MinorRite {
		return
	}
	c.Core.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.ActorIndex != c.Index() || a.Info.AttackTag.IsReaction() {
			return
		}
		if c.Base.Cons < 2 || !args[0].(info.Enemy).StatusIsActive(bbDebuff) {
			return
		}
		switch a.Info.AttackTag {
		case attacks.AttackTagNormal:
			a.Info.FlatDmg += .03 * c.MaxHP()
		case attacks.AttackTagExtra:
			a.Info.FlatDmg += .0333 * c.MaxHP()
		}
	}, "hutao-qixuan")
}
