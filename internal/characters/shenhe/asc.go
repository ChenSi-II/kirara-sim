package shenhe

import (
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

func (c *char) applyQuills(hold bool) {
	duration, count, extra := 10*60, 5, 2
	key := "shenhe-a4-press"
	if hold {
		duration, count, extra = 15*60, 7, 3
		key = "shenhe-a4-hold"
	}
	bonus := attributes.Stats{attributes.DmgP: .15}
	if c.IsQixuan() {
		// Both inputs now grant the same non-stacking buff.
		key = "shenhe-a4"
		bonus[attributes.DmgP] = .35
		if c.Base.Cons >= 1 {
			count += extra
		}
		if c.MinorRite && c.Base.Cons >= 2 {
			bonus[attributes.DmgP] = .80
		}
	}
	for _, other := range c.Core.Player.Chars() {
		other.AddStatus(quillKey, duration, true)
		other.SetTag(quillKey, count)
		if c.Base.Ascension < 4 {
			continue
		}
		other.AddAttackMod(character.AttackMod{
			Base: modifier.NewBaseWithHitlag(key, duration),
			Amount: func(a *info.AttackEvent, _ info.Target) []float64 {
				tag := a.Info.AttackTag
				if (hold || c.IsQixuan()) && tag.IsNormalChargedPlunge() ||
					(!hold || c.IsQixuan()) && tag.IsSkillOrBurst() {
					return bonus[:]
				}
				return nil
			},
		})
	}
}
