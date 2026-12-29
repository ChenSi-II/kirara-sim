package anastasya

import (
	tmpl "github.com/genshinsim/gcsim/internal/template/character"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

func (c *char) sharingHonor(i int) bool {
	return c.sealedUntil[i] > c.sealFrame() || c.Core.F < c.shareUntil[i]
}

func (c *char) honorUnits(recipient int) float64 {
	if c.Core.F >= c.honorUntil {
		return 0
	}
	// Sharing persists eight seconds after Sealing, independently of the release window.
	receivers := 0
	for i := range c.Core.Player.Chars() {
		if !c.sharingHonor(i) {
			receivers++
		}
	}
	units := 0.0
	if !c.sharingHonor(recipient) || c.Base.Cons >= 1 {
		units = 1
	}
	if c.sharingHonor(recipient) {
		return units
	}
	if receivers == 0 {
		return units
	}
	for donor := range c.Core.Player.Chars() {
		if !c.sharingHonor(donor) {
			continue
		}
		amount := 1.0 / float64(receivers)
		if c.Base.Cons >= 1 && donor == c.Index() {
			amount *= 3
		}
		units += amount
	}
	return units
}
func (c *char) initEffects() {
	if c.Base.Ascension >= 4 {
		c.Core.StarReactions.PolestarBonus = c.polestarBonus
		c.Core.StarReactions.EnhancedVortex = true
		c.Core.StarReactions.PrismImmediateSettlement = true
		c.Core.StarReactions.DiffusionBaseMultiplier = 1.1
	}
	for _, ally := range c.Core.Player.Chars() {
		ch := ally
		ch.AddStatMod(character.StatMod{Base: modifier.NewBase("anastasya-honor", -1), AffectedStat: attributes.NoStat, Extra: true, Amount: func() []float64 {
			units := c.honorUnits(ch.Index())
			if units == 0 {
				return nil
			}
			if c.Base.Cons >= 4 {
				units *= 1.3
			}
			m := make([]float64, attributes.EndStatType)
			m[attributes.CD] = .12 * units
			if c.Base.Cons >= 1 {
				if ch.Base.Element == attributes.Cryo {
					m[attributes.ATKP] = .15 * units
				} else {
					m[attributes.EM] = 60 * units
				}
			}
			return m
		}})
		ch.AddReactBonusMod(character.ReactBonusMod{Base: modifier.NewBase("anastasya-mercy-burst", -1), Amount: func(ai info.AttackInfo) float64 {
			if !ai.AttackTag.IsStellar() || c.Core.F >= c.mercyBuffUntil {
				return 0
			}
			return burstParams[c.TalentLvlBurst()][1]
		}})
		ch.AddAttackMod(character.AttackMod{Base: modifier.NewBase("anastasya-c2-mercy-cd", -1), Amount: func(a *info.AttackEvent, _ info.Target) []float64 {
			if !a.Info.AttackTag.IsStellar() || c.Core.F >= c.c2MercyUntil {
				return nil
			}
			m := make([]float64, attributes.EndStatType)
			m[attributes.CD] = .5
			return m
		}})
	}
	c.AddAttackMod(character.AttackMod{Base: modifier.NewBase("anastasya-c6-honors", -1), Amount: func(a *info.AttackEvent, _ info.Target) []float64 {
		if a.Info.Abil != "Annihilation C6" || !c.c6OwnAllHonors || c.Core.F >= c.honorUntil {
			return nil
		}
		extra := float64(len(c.Core.Player.Chars())) - c.honorUnits(c.Index())
		if c.Base.Cons >= 4 {
			extra *= 1.3
		}
		m := make([]float64, attributes.EndStatType)
		m[attributes.CD] = .12 * extra
		m[attributes.ATKP] = .15 * extra
		return m
	}})

	c.AddStarDamageMod("anastasya-star-blessing", func(a *info.AttackEvent) {
		// Reaction contributions already include this coefficient in the
		// vortex calculation. Talent hits have a base coefficient of one.
		if c.Base.Ascension >= 4 && a.Info.IsDirectStarDamage() && tmpl.IsStarDiffusion(a.Info.AttackTag) {
			a.Info.Mult *= c.Core.StarReactions.DiffusionBaseMultiplier
		}
		a.Info.BaseDmgBonus += min(.14, c.TotalAtk()*.00007)
		if c.Base.Cons >= 2 {
			a.Info.Elevation += .05
		}
		if c.Base.Cons >= 6 && c.Core.F < c.c6Until {
			if c.glory {
				if a.Info.ActorIndex == c.Index() {
					a.Info.Elevation += .2
				}
			} else {
				a.Info.Elevation += .1
			}
		}
	})
	// Mercy Sealing is shortened by actual stellar damage, not by a queued/missed attack.
	c.Core.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if !c.burstGlory && c.sealedUntil[c.Index()] > c.Core.F && a.Info.AttackTag.IsStellar() {
			c.shortenSeals(c.sealReduction)
		}
	}, "anastasya-seal-damage")
}
