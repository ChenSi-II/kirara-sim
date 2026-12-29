package hutao

import (
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/enemy"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

const (
	c6ICDKey = "hutao-c6-icd"
)

func (c *char) c6() {
	c.c6buff = make([]float64, attributes.EndStatType)
	c.c6buff[attributes.CR] = 1
	// check for C6 proc on hurt
	c.Core.Events.Subscribe(event.OnPlayerHPDrain, func(args ...any) {
		di := args[0].(*info.DrainInfo)
		if di.ActorIndex != c.Index() || di.Amount <= 0 {
			return
		}
		c.checkc6(false)
	}, "hutao-c6")
	// check for C6 proc every 2s from start of sim regardless of hurt
	c.Core.Tasks.Add(func() { c.checkc6(true) }, 1) // start to check after hp set
}

func (c *char) checkc6(check1HP bool) {
	// check for C6 proc every 2s regardless of hurt and c6 icd
	if check1HP {
		c.QueueCharTask(func() { c.checkc6(true) }, 120)
	}
	// The recovery has its own cooldown and can trigger even while
	// the shorter CRIT buff is on cooldown, including at exactly 1 HP.
	oneHP := c.CurrentHP() <= 1+1e-9
	if c.MinorRite && oneHP && c.StatusDuration("hutao-c6-heal-icd") == 0 {
		c.AddStatus("hutao-c6-heal-icd", 3600, false)
		c.Core.Player.Heal(info.HealInfo{Caller: c.Index(), Target: c.Index(), Message: "Hu Tao C6", Src: .40 * c.MaxHP()})
	}
	// check if c6 is on icd
	if c.StatusDuration(c6ICDKey) > 0 {
		return
	}
	// check if hp less than 25%
	limit, icd := .25, 3600
	if c.MinorRite {
		limit, icd = .50, 1800
	}
	if !oneHP && c.CurrentHPRatio() > limit {
		return
	}
	if check1HP && !oneHP {
		return
	}
	// if dead, revive back to 1 hp
	if c.CurrentHPRatio() <= 0 {
		c.SetHPByAmount(1)
	}

	// increase crit rate to 100%
	c.AddStatMod(character.StatMod{
		Base:         modifier.NewBaseWithHitlag("hutao-c6", 600),
		AffectedStat: attributes.CR,
		Amount: func() []float64 {
			return c.c6buff
		},
	})

	c.AddResistMod(info.ResistMod{Base: modifier.NewBaseWithHitlag("hutao-c6-res", 600), Value: 2})
	if c.MinorRite {
		var bonus attributes.Stats
		c.AddAttackMod(character.AttackMod{
			Base: modifier.NewBaseWithHitlag("hutao-c6-overflow", 600),
			Amount: func(a *info.AttackEvent, _ info.Target) []float64 {
				bonus[attributes.CD] = min(1.50, 1.50*max(0, a.Snapshot.Stats[attributes.CR]-1))
				return bonus[:]
			},
		})
	}
	c.AddStatus(c6ICDKey, icd, false)
}

// Upon defeating an enemy affected by a Blood Blossom that Hu Tao applied
// herself, all nearby allies in the party (excluding Hu Tao herself) will have
// their CRIT Rate increased by 12% for 15s.
func (c *char) c4() {
	c.c4buff = make([]float64, attributes.EndStatType)
	c.c4buff[attributes.CR] = 0.12
	c.Core.Events.Subscribe(event.OnTargetDied, func(args ...any) {
		t, ok := args[0].(*enemy.Enemy)
		// do nothing if not an enemy
		if !ok {
			return
		}
		if !t.StatusIsActive(bbDebuff) {
			return
		}
		for i, char := range c.Core.Player.Chars() {
			// does not affect hutao
			if c.Index() == i {
				continue
			}
			char.AddStatMod(character.StatMod{
				Base:         modifier.NewBaseWithHitlag("hutao-c4", 900),
				AffectedStat: attributes.CR,
				Amount: func() []float64 {
					return c.c4buff
				},
			})
		}
	}, "hutao-c4")
}
