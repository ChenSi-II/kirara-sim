package recorded

import (
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

func (c *char) initAscensions() {
	c.AddStarDamageMod("odette-star-base-and-elevation", func(atk *info.AttackEvent) {
		atk.Info.BaseDmgBonus += min(c.TotalAtk()/100*.007, .14)
		if c.Base.Ascension >= 4 && atk.Info.ActorIndex == c.Index() {
			// Like Nefer's Phantasm multiplier: amplify original damage,
			// independently of the additive reaction/base/elevation buckets.
			bonus := 1 + min(max(c.TotalAtk()-1000, 0)/100*.015, .30)
			atk.Info.Mult *= bonus
			atk.Info.FlatDmg *= bonus
		}
		if c.Base.Cons >= 6 && c.StatusDuration(doubleKey) > 1 {
			if c.splendor[atk.Info.ActorIndex] > 0 {
				atk.Info.Elevation += .25
			}
			if atk.Info.ActorIndex == c.Index() {
				atk.Info.Elevation += .20
			}
		}
	})
	for _, ch := range c.Core.Player.Chars() {
		target := ch
		target.AddReactBonusMod(character.ReactBonusMod{Base: modifier.NewBase("odette-marvelous-splendor", -1), Amount: func(ai info.AttackInfo) float64 {
			if !ai.AttackTag.IsStellar() {
				return 0
			}
			bonus := 0.0
			if c.StatusDuration(doubleKey) > 1 {
				bonus = .15 * float64(c.splendor[target.Index()])
			}
			// Snow Swan's Dream increases Odette's own Stellar reaction damage;
			// C4 extends half of that bonus to the rest of the party.
			if c.StatusIsActive(dreamKey) {
				dream := burstParam[2][c.TalentLvlBurst()]
				if target.Index() == c.Index() {
					bonus += dream
				} else if c.Base.Cons >= 4 {
					bonus += dream * .5
				}
			}
			return bonus
		}})
		if c.Base.Cons >= 2 {
			target.AddStatMod(character.StatMod{Base: modifier.NewBase("odette-c2-atk", -1), AffectedStat: attributes.ATKP, Amount: func() []float64 {
				out := make([]float64, attributes.EndStatType)
				if c.StatusDuration(doubleKey) > 1 {
					out[attributes.ATKP] = .07 * float64(c.splendor[target.Index()])
				}
				return out
			}})
		}
	}
}

// A Q refresh extends both the double and the existing recipients' stacks.
// Only a fresh summon returns the stacks to Odette (BV1hUuo6uE3i, 01:10).
func (c *char) grantSplendor(src int, refresh bool) {
	if c.Base.Ascension < 1 {
		return
	}
	maxStacks, transfer := 4, 1
	if c.Base.Cons >= 1 {
		maxStacks, transfer = 6, 2
	}
	if !refresh {
		clear(c.splendor[:])
		c.splendor[c.Index()] = maxStacks
	}
	var tick func()
	tick = func() {
		if src != c.doubleSrc || c.StatusDuration(doubleKey) <= 1 || c.splendor[c.Index()] == 0 {
			return
		}
		if c.Core.Player.Active() != c.Index() {
			move := min(transfer, c.splendor[c.Index()])
			if c.Base.Cons < 6 {
				c.splendor[c.Index()] -= move
			}
			// C6 prevents depletion on Odette, not the cap on each recipient.
			for _, ally := range c.Core.Player.Chars() {
				i := ally.Index()
				if i != c.Index() {
					c.splendor[i] = min(maxStacks, c.splendor[i]+move)
				}
			}
		}
		c.QueueCharTask(tick, 60)
	}
	c.QueueCharTask(tick, 60)
}
