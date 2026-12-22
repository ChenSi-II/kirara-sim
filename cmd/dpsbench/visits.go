package main

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

// One field visit, including any trailing damage until the next switch-in.
// The first element accounts for off-field hits before the first visit.
type visit struct {
	Start         int     `json:"start"`
	Energy        float64 `json:"energy"`
	Skills        []int   `json:"skills"`
	Bursts        []int   `json:"bursts"`
	Normals       int     `json:"normals"`
	Charges       int     `json:"charges"`
	Hits          int     `json:"hits"`
	Vapes         int     `json:"vapes"`
	During        int     `json:"during"`
	Song          int     `json:"song"`
	Overlap       int     `json:"overlap"`
	Amount        float64 `json:"damage"`
	Charged       float64 `json:"charged"`
	SkillAtEnergy float64 `json:"firstEnergy"`
}

func (r *result) observeVisits(c *core.Core, focus int) {
	const key = "bench-visits"
	ch := c.Player.Chars()[focus]
	v := &visit{Start: -1}
	if c.Player.Active() == focus {
		v.Start = 0
		v.Energy = ch.Energy
	}
	r.Windows = append(r.Windows, []*visit{v})
	row := &r.Windows[len(r.Windows)-1]
	c.Events.Subscribe(event.OnCharacterSwap, func(args ...any) {
		if args[1].(int) == focus {
			v = &visit{Start: c.F, Energy: ch.Energy}
			*row = append(*row, v)
		}
	}, key)
	c.Events.Subscribe(event.OnActionExec, func(args ...any) {
		if args[0].(int) != focus {
			return
		}
		switch args[1].(action.Action) {
		case action.ActionBurst:
			v.Bursts = append(v.Bursts, c.F)
		case action.ActionSkill:
			if len(v.Skills) == 0 {
				v.SkillAtEnergy = ch.Energy
			}
			v.Skills = append(v.Skills, c.F)
		case action.ActionAttack:
			v.Normals++
		case action.ActionCharge:
			v.Charges++
		}
	}, key)
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		d := args[2].(float64)
		if a.Info.SourceIsSim || a.Info.ActorIndex != focus || d <= 0 {
			return
		}
		v.Amount += d
		if a.Info.AttackTag == attacks.AttackTagExtra {
			v.Charged += d
		}
		if a.Info.Abil != "Charge Attack" {
			return
		}
		v.Hits++
		if a.Info.Amped && a.Info.AmpType == info.ReactionTypeVaporize {
			v.Vapes++
		}
		inQ := ch.StatusIsActive("yanfei-q")
		song := ch.StatusIsActive("widsith")
		if inQ {
			v.During++
		}
		if song {
			v.Song++
		}
		if inQ && song {
			v.Overlap++
		}
	}, key)
}
