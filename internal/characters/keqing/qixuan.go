package keqing

import (
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

const markKey = "keqing-thundermark"

func (c *char) mark(hit info.AttackCB) {
	e, ok := hit.Target.(info.Enemy)
	if !c.MinorRite || !ok {
		return
	}
	e.AddStatus(markKey, 600, false)
	if c.Base.Cons >= 1 {
		c.AddStatBonus("keqing-c1", attributes.ElectroP, .30, 600)
	}
}

func (c *char) burstMark(enabled bool) info.AttackCBFunc {
	if !enabled || !c.MinorRite {
		return nil
	}
	return func(hit info.AttackCB) {
		e, ok := hit.Target.(info.Enemy)
		if !ok {
			return
		}
		if e.StatusExpiry(markKey) > c.Core.F {
			c.starSlash(e)
		} else {
			c.mark(hit)
		}
	}
}

func (c *char) starSlash(e info.Enemy) {
	c.Core.QueueAttack(info.AttackInfo{ActorIndex: c.Index(), Abil: "Keqing: Star Slash", AttackTag: attacks.AttackTagElementalArt,
		ICDTag: attacks.ICDTagElementalArt, Element: attributes.Electro, Durability: 25, Mult: 2.8}, combat.NewSingleTargetHit(e.Key()), 0, 0)
}

func (c *char) initQixuan() {
	c.Core.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if !c.MajorRite() || a.Info.ActorIndex != c.Index() {
			return
		}
		tag := a.Info.AttackTag
		if tag == attacks.AttackTagNormal || tag == attacks.AttackTagExtra {
			a.Info.Mult *= 1.50
		}
		if tag.IsSkillOrBurst() {
			a.Info.Mult *= 1.25
		}
	}, "keqing-major")
	if !c.MinorRite || c.Base.Cons < 4 {
		return
	}
	c.Core.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.SourceIsSim || a.Info.ActorIndex < 0 || a.Info.ActorIndex == c.Core.Player.Active() || a.Info.AttackTag == attacks.AttackTagNone || a.Info.AttackTag.IsReaction() {
			return
		}
		if e, ok := args[0].(info.Enemy); ok && e.StatusExpiry(markKey) > c.Core.F {
			c.AddStatus("keqing-c4-mark", 600, false)
		}
	}, "keqing-c4-mark")
	bonus := attributes.Stats{attributes.DmgP: .20}
	for _, m := range c.Core.Player.Chars() {
		if !m.IsQixuan() {
			continue
		}
		m.AddAttackMod(character.AttackMod{Base: modifier.NewBase("keqing-c4-team", -1), Amount: func(a *info.AttackEvent, _ info.Target) []float64 {
			if c.StatusDuration("keqing-c4-mark") == 0 {
				return nil
			}
			tag := a.Info.AttackTag
			if tag.IsSkillOrBurst() || m == c.CharWrapper && (tag == attacks.AttackTagNormal || tag == attacks.AttackTagExtra) {
				return bonus[:]
			}
			return nil
		}})
	}
}
