package hutao

import (
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

const (
	a1BuffKey = "hutao-a1"
)

// When a Paramita Papilio state activated by Guide to Afterlife ends,
// all allies in the party (excluding Hu Tao herself) will have their CRIT Rate increased by 12% for 8s.
func (c *char) a1() {
	if c.Base.Ascension < 1 || !c.applyA1 {
		return
	}
	c.applyA1 = false

	for i, char := range c.Core.Player.Chars() {
		// does not affect hutao
		if c.Index() == i {
			continue
		}
		char.AddStatMod(character.StatMod{
			Base:         modifier.NewBaseWithHitlag(a1BuffKey, 480),
			AffectedStat: attributes.CR,
			Amount: func() []float64 {
				return c.a1buff
			},
		})
	}
}

// The preview distinguishes strictly below 50% (44%) from up to 75% (33%).
// The Burst's low-HP check still includes exactly 50%.
//
// - TODO: in-game this is actually a check every 0.3s. if hp is < 50% then buff is active until the next time check takes places
func (c *char) a4() {
	if c.Base.Ascension < 4 {
		return
	}
	c.a4buff = make([]float64, attributes.EndStatType)
	c.a4buff[attributes.PyroP] = 0.33
	high := attributes.Stats{attributes.PyroP: .44}
	if c.IsQixuan() {
		c.Core.Events.Subscribe(event.OnHeal, func(args ...any) {
			if args[1].(int) != c.Index() {
				return
			}
			hp := c.CurrentHP()
			if hp > .5*c.MaxHP() && hp-(args[2].(float64)-args[3].(float64)) <= .5*c.MaxHP() {
				c.AddStatus("hutao-a4-retain", 480, false)
			}
		}, "hutao-a4-retain")
	}
	c.AddStatMod(character.StatMod{
		Base:         modifier.NewBase("hutao-a4", -1),
		AffectedStat: attributes.PyroP,
		Amount: func() []float64 {
			hp := c.CurrentHPRatio()
			if c.IsQixuan() && (hp < .5 || c.StatusDuration("hutao-a4-retain") > 0) {
				return high[:]
			}
			if hp <= .5 || c.IsQixuan() && hp <= .75 {
				return c.a4buff
			}
			return nil
		},
	})
}
