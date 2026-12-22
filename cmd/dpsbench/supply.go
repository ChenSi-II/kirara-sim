package main

import (
	"math"
	"strings"

	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
)

// Passive per-run records. A packet counts at receipt (not when queued).
// Its pre-cap gain and effective gain differ if the gauge fills up.
// Hydro applications are element events, not an estimate of aura uptime.
type supplyRow struct {
	Packets []supplyPacket  `json:"packets"`
	Members [4]supplyMember `json:"members"`
}

type supplyPacket struct {
	Source string  `json:"source"`
	Frame  int     `json:"frame"`
	Active int     `json:"active"`
	Count  float64 `json:"count"`
}

type supplyMember struct {
	FavRaw   float64   `json:"favRaw"`
	FavUsed  float64   `json:"favUsed"`
	Hydro    int       `json:"hydro"`
	Damage   float64   `json:"damage"`
	SwitchIn []float64 `json:"switchIn"`
	Skills   []float64 `json:"skills"`
	Bursts   []int     `json:"bursts"`
}

func (r *result) observeSupply(c *core.Core) {
	const key = "bench-supply"
	row := new(supplyRow)
	r.Supply = append(r.Supply, row)
	chars := c.Player.Chars()
	enter := func(slot int) {
		m := &row.Members[slot]
		m.SwitchIn = append(m.SwitchIn, chars[slot].Energy)
	}
	enter(c.Player.Active())
	c.Events.Subscribe(event.OnCharacterSwap, func(args ...any) {
		enter(args[1].(int))
	}, key)
	c.Events.Subscribe(event.OnActionExec, func(args ...any) {
		i := args[0].(int)
		m := &row.Members[i]
		switch args[1].(action.Action) {
		case action.ActionSkill:
			m.Skills = append(m.Skills, chars[i].Energy)
		case action.ActionBurst:
			m.Bursts = append(m.Bursts, c.F)
		}
	}, key)
	c.Events.Subscribe(event.OnEnergyChange, func(args ...any) {
		if !args[4].(bool) || !strings.HasPrefix(args[3].(string), "favonius-") {
			return
		}
		ch := args[0].(*character.CharWrapper)
		before, gain := args[1].(float64), args[2].(float64)
		m := &row.Members[ch.Index()]
		m.FavRaw += gain
		// No second stats query or energy mutation.
		m.FavUsed += math.Max(0, math.Min(gain, ch.EnergyMax-before))
	}, key)
	c.Events.Subscribe(event.OnParticleReceived, func(args ...any) {
		p := args[0].(character.Particle)
		if strings.HasPrefix(p.Source, "favonius-") && p.Ele == attributes.NoElement {
			row.Packets = append(row.Packets, supplyPacket{p.Source, c.F, c.Player.Active(), p.Num})
		}
	}, key)
	c.Events.Subscribe(event.OnElementApplied, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		i := a.Info.ActorIndex
		if !a.Info.SourceIsSim && i >= 0 && i < len(chars) && a.Info.Element == attributes.Hydro {
			row.Members[i].Hydro++
		}
	}, key)
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		i := a.Info.ActorIndex
		if d := args[2].(float64); !a.Info.SourceIsSim && i >= 0 && i < len(chars) && d > 0 {
			row.Members[i].Damage += d
		}
	}, key)
}
